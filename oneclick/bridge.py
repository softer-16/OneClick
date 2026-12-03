"""Authenticated local capture endpoints. HTTP never opens files, processes, or URLs."""

from hmac import compare_digest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from queue import Empty, Full, Queue
import re
import secrets
from threading import Lock, Thread
from time import monotonic
from urllib.parse import urlsplit, parse_qs

from .browser_sessions import BrowserSessions, capture_address, origin

from .storage import atomic_json, checkpoint_state, stable_id, TYPES, WEB_TYPES


PORT = 17843
MAX_BODY = 16_384
EXTENSION_ORIGIN = re.compile(r"chrome-extension://[a-p]{32}")


class Bridge:
    def __init__(self, directory, port=PORT):
        path = directory / "bridge.json"
        try:
            stored = json.loads(path.read_bytes())["token"]
            if not isinstance(stored, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", stored):
                raise ValueError("Invalid bridge authentication")
            self.token = stored
        except (ValueError, OSError, TypeError, KeyError):
            self.token = secrets.token_urlsafe(32)
        self.lock = Lock()
        self.browser = BrowserSessions(directory)
        self.last_seen = {}
        self.capture = None
        self.targets = []
        self.request = None
        self.events = Queue(maxsize=128)
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            def setup(self):
                super().setup()
                self.connection.settimeout(2.5)

            def origin(self):
                origin = self.headers.get("Origin", "")
                return origin if EXTENSION_ORIGIN.fullmatch(origin) else ""

            def answer(self, status, payload=None):
                data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else b""
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(data)))
                if self.origin():
                    self.send_header("Access-Control-Allow-Origin", self.origin())
                    self.send_header("Vary", "Origin")
                self.end_headers()
                if data:
                    self.wfile.write(data)

            def local_host(self):
                return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

            def authorized(self):
                value = self.headers.get("Authorization", "")
                origin_allowed = not self.headers.get("Origin") or self.origin()
                if self.local_host() and origin_allowed and value.isascii() and compare_digest(value, "Bearer " + bridge.token):
                    return True
                self.answer(403)
                return False

            def do_OPTIONS(self):
                if not self.local_host() or not self.origin() or urlsplit(self.path).path not in ("/v2/control", "/v2/events", "/v2/browser"):
                    self.answer(403)
                    return
                self.send_response(204)
                self.send_header("Access-Control-Allow-Origin", self.origin())
                self.send_header("Access-Control-Allow-Methods", "GET, POST")
                self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
                self.send_header("Access-Control-Allow-Private-Network", "true")
                self.end_headers()

            def do_GET(self):
                if not self.authorized():
                    return
                route = urlsplit(self.path)
                if route.path != "/v2/control":
                    self.answer(404)
                    return
                peer = parse_qs(route.query).get("client", [""])[0]
                with bridge.lock:
                    if peer in ("browser", "vscode"):
                        bridge.last_seen[peer] = monotonic()
                    targets = [target for target in bridge.targets
                               if (peer != "browser" or target["type"] in WEB_TYPES)
                               and (peer != "vscode" or target["type"] == "code")]
                    payload = {"targets": targets, "request": bridge.request, "capture": bridge.capture}
                self.answer(200, payload)

            def do_POST(self):
                if not self.authorized():
                    return
                if self.path not in ("/v2/events", "/v2/browser"):
                    self.answer(404)
                    return
                try:
                    length = int(self.headers.get("Content-Length", 0))
                    if not 1 <= length <= MAX_BODY or self.headers.get_content_type() != "application/json":
                        raise ValueError
                    body = json.loads(self.rfile.read(length))
                    if self.path == "/v2/browser":
                        payload = bridge.browser_command(body)
                        self.answer(200, payload)
                        return
                    event = bridge.normalize(body)
                    bridge.events.put_nowait(event)
                except Full:
                    self.answer(429)
                except (ValueError, KeyError, TypeError, AttributeError, OSError):
                    self.answer(400)
                else:
                    # Receipt is distinct from application-side validation and persistence.
                    self.answer(202)

            def log_message(self, *_args):
                pass

        class Server(ThreadingHTTPServer):
            def handle_error(self, _request, _address):
                pass

        self.server = Server(("127.0.0.1", port), Handler)
        try:
            directory.mkdir(parents=True, exist_ok=True)
            atomic_json(path, {"token": self.token, "port": self.server.server_port})
        except OSError:
            self.server.server_close()
            raise
        self.thread = Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.15}, daemon=True)
        self.thread.start()

    def publish(self, tasks):
        public = []
        for task in tasks:
            for item in task["resources"]:
                if item["type"] in WEB_TYPES | {"code"}:
                    checkpoint = task["checkpoint"]["resources"].get(item["id"], {})
                    entry = {"task": task["id"], "resource": item["id"], "type": item["type"],
                             "label": task["name"] + " · " + item.get("name", TYPES[item["type"]]),
                             "tracking": task["devices"]["windows"]["tracking"]}
                    if item["type"] in WEB_TYPES:
                        entry["origin"] = origin(item["url"])
                        if "scroll" in checkpoint:
                            entry["scroll"] = checkpoint["scroll"]
                            entry["url"] = checkpoint["url"]
                    public.append(entry)
        self.browser.publish(public)
        with self.lock:
            self.targets = public

    def browser_command(self, body):
        mode = body["op"]
        with self.lock:
            self.last_seen["browser"] = monotonic()
        if mode == "claim":
            return self.browser.claim(stable_id(body["ticket"]), body["marker"])
        if mode == "manual":
            return {"lease": self.browser.bind_manual(stable_id(body["task"]), stable_id(body["resource"]))}
        if mode == "listen":
            return self.browser.listen(body["leases"], body.get("capture"))
        if mode == "focus":
            self.browser.acknowledge(body["lease"], body["ticket"], body.get("success"), body.get("confirmed"), body.get("layoutSafe"))
            return {}
        raise ValueError("Unknown browser operation")

    def connected(self, peer):
        with self.lock:
            return monotonic() - self.last_seen.get(peer, -100) < 65

    def ask_capture(self, ticket):
        with self.lock:
            self.capture = ticket
        self.browser.request_capture(ticket)

    def ask(self, task_id, ticket):
        with self.lock:
            self.request = None if task_id is None else {"task": task_id, "ticket": ticket}

    @property
    def pairing(self):
        return f"{self.server.server_port}.{self.token}"

    def normalize(self, event):
        source, mode = event["source"], event["mode"]
        if source not in ("browser", "vscode") or mode not in ("preview", "auto", "manual"):
            raise ValueError
        body = event["state"]
        if not isinstance(body, dict) or any(not isinstance(key, str) for key in body):
            raise ValueError
        if source == "browser":
            body = body | {"url": capture_address(body["url"])}
        eligible = WEB_TYPES if source == "browser" else {"code"}
        if mode == "preview":
            kind = "web" if source == "browser" else "code"
            return {"source": source, "mode": mode, "type": kind, "state": checkpoint_state(kind, body)}
        task_id, resource_id = stable_id(event["task"]), stable_id(event["resource"])
        with self.lock:
            target = next((item for item in self.targets
                           if item["task"] == task_id and item["resource"] == resource_id), None)
        if not target or target["type"] not in eligible or (mode == "auto" and not target["tracking"]):
            raise ValueError
        state = checkpoint_state(target["type"], body)
        if source == "browser" and not self.browser.accepts(task_id, resource_id, event.get("lease"), state["url"]):
            raise ValueError("Browser binding no longer current")
        ticket = event.get("ticket")
        return {"source": source, "mode": mode, "task": task_id, "resource": resource_id,
                "type": target["type"], "state": state, "lease": event.get("lease"),
                "ticket": None if ticket is None else stable_id(ticket)}

    def drain(self):
        while True:
            try:
                yield self.events.get_nowait()
            except Empty:
                break

    def close(self):
        self.browser.close()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
