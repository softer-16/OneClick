"""Short-lived launch proofs and one active browser lease per resource."""

from pathlib import Path
import json
import re
from secrets import token_hex
from threading import Condition, Event
from time import monotonic
from urllib.parse import parse_qsl, unquote, urlsplit

from .storage import atomic_json, checkpoint_state, WEB_TYPES


def origin(url):
    parts = urlsplit(url)
    host = parts.hostname or ""
    if ":" in host:
        host = f"[{host}]"
    port = parts.port
    if port is not None and port != {"http": 80, "https": 443}.get(parts.scheme):
        host += f":{port}"
    return f"{parts.scheme}://{host}"


def capture_address(url):
    address = checkpoint_state("web", {"url": url})["url"]
    parts = urlsplit(address)
    segments = (parts.hostname or "") + unquote(parts.path)
    if re.search(r"(?:^|[./_-])(?:oauth2?|oidc|sso|saml|signin|sign-in|login|logout|callback|authorize|authentication)(?:[./_-]|$)", segments, re.I):
        raise ValueError("已跳过登录或授权中间页。")
    for key, _ in parse_qsl(parts.query + "&" + parts.fragment.rsplit("?", 1)[-1], keep_blank_values=True):
        if re.search(r"token|^(?:state|ticket|assertion|secret|samlresponse)$|^x-amz-", key, re.I):
            raise ValueError("网址可能包含临时授权数据。")
    return address


class BrowserSessions:
    def __init__(self, directory):
        self.path = Path(directory) / "browser-bindings.json"
        try:
            saved = json.loads(self.path.read_bytes())
            self.leases = {key: lease for key, lease in saved.items()
                           if re.fullmatch(r"[0-9a-f]{32}/[0-9a-f]{32}", key)
                           and re.fullmatch(r"[0-9a-f]{32}", lease)}
        except (ValueError, OSError, AttributeError, TypeError):
            self.leases = {}
        self.lock = Condition()
        self.targets = {}
        self.launches = {}
        self.live = {}
        self.focus_requests = {}
        self.capture = None
        self.closed = False

    @staticmethod
    def key(task, resource):
        return f"{task}/{resource}"

    def publish(self, targets):
        by_id = {self.key(item["task"], item["resource"]): item for item in targets if item["type"] in WEB_TYPES}
        with self.lock:
            self.targets = by_id
            active = {key: lease for key, lease in self.leases.items() if key in by_id}
            if active != self.leases:
                try:
                    atomic_json(self.path, active)
                except OSError:
                    # Scope is still enforced by the current set of targets.
                    pass
                self.leases = active
            self.lock.notify_all()

    def issue(self, task, resource, url, marker):
        address = capture_address(url)
        with self.lock:
            key = self.key(task, resource)
            target = self.targets.get(key)
            if not target or target["origin"] != origin(address):
                return None
            now = monotonic()
            self.launches = {name: state for name, state in self.launches.items() if state[0] > now}
            ticket = token_hex(16)
            self.launches[ticket] = (now + 35, key, marker, address)
            return ticket

    def claim(self, ticket, marker):
        with self.lock:
            info = self.launches.get(ticket)
            if not info or info[0] < monotonic() or info[2] != marker:
                raise ValueError("Launch ticket unavailable")
            _, key, _, url = self.launches.pop(ticket)
            target = self.targets.get(key)
            if not target or target["origin"] != origin(url):
                raise ValueError("Resource no longer available")
            lease = self._replace_lease(key)
            return {"lease": lease, "task": target["task"], "resource": target["resource"],
                    "origin": target["origin"],
                    "restore": [url, target["scroll"]] if target.get("url") == url and "scroll" in target else None}

    def _replace_lease(self, key):
        lease = token_hex(16)
        saved = self.leases | {key: lease}
        atomic_json(self.path, saved)
        self.leases = saved
        self.lock.notify_all()
        return lease

    def bind_manual(self, task, resource):
        """Invalidate the previous launch lease after an explicit activeTab bind."""
        with self.lock:
            key = self.key(task, resource)
            if key not in self.targets:
                raise ValueError("Unknown resource")
            return self._replace_lease(key)

    def accepts(self, task, resource, lease, url):
        with self.lock:
            key = self.key(task, resource)
            target = self.targets.get(key)
            expected = self.leases.get(key)
            return bool(target and ((not lease and not expected) or
                        (lease and lease == expected and target["origin"] == origin(url))))

    def listen(self, leases, last_capture):
        if not isinstance(leases, list) or len(leases) > 128 or not all(
            isinstance(lease, str) and re.fullmatch(r"[0-9a-f]{32}", lease) for lease in leases
        ):
            raise ValueError
        with self.lock:
            permitted = set(self.leases.values()) & set(leases)
            self.live = {lease: stamp for lease, stamp in self.live.items() if monotonic() - stamp < 20}
            self.live.update(dict.fromkeys(permitted, monotonic()))
            self.lock.wait_for(lambda: self.closed or any(item in self.focus_requests for item in permitted)
                               or bool(self.capture and self.capture != last_capture), 8)
            permitted = set(self.leases.values()) & permitted
            return {"focus": [{"lease": lease, "ticket": self.focus_requests[lease][0], "marker": self.focus_requests[lease][3]}
                              for lease in permitted if lease in self.focus_requests],
                    "valid": list(permitted), "capture": self.capture if self.capture != last_capture else None}

    def focus(self, task, resource, marker=None):
        with self.lock:
            lease = self.leases.get(self.key(task, resource))
            if not lease or monotonic() - self.live.get(lease, -100) >= 17:
                return None
            ticket, done = token_hex(16), Event()
            record = [ticket, done, None, marker]
            self.focus_requests[lease] = record
            self.lock.notify_all()
        done.wait(1.35)
        with self.lock:
            if self.focus_requests.get(lease) is record:
                self.focus_requests.pop(lease)
            return record[2]

    def acknowledge(self, lease, ticket, success, confirmed=False, layout_safe=None):
        with self.lock:
            item = self.focus_requests.get(lease)
            if item and item[0] == ticket and lease in self.leases.values():
                item[2] = True if success is True else ("background" if confirmed is True else False)
                if item[3] and confirmed is True and layout_safe is not True:
                    item[2] = "tab-only"
                item[1].set()

    def request_capture(self, ticket):
        with self.lock:
            self.capture = ticket
            self.lock.notify_all()

    def close(self):
        with self.lock:
            self.closed = True
            self.lock.notify_all()
