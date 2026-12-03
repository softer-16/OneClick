"""Authenticated local capture endpoints. HTTP never opens files, processes, or URLs."""

from hmac import compare_digest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from queue import Empty, Full, Queue
import re
import secrets
from threading import Lock, Thread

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
                if not self.local_host() or not self.origin() or self.path not in ("/v2/control", "/v2/events"):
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
                if self.path != "/v2/control":
                    self.answer(404)
                    return
                with bridge.lock:
                    payload = {"targets": bridge.targets, "request": bridge.request}
                self.answer(200, payload)

            def do_POST(self):
                if not self.authorized():
                    return
                if self.path != "/v2/events":
                    self.answer(404)
                    return
                try:
                    length = int(self.headers.get("Content-Length", 0))
                    if not 1 <= length <= MAX_BODY or self.headers.get_content_type() != "application/json":
                        raise ValueError
                    event = bridge.normalize(json.loads(self.rfile.read(length)))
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
                    if item["type"] in WEB_TYPES and "scroll" in checkpoint:
                        entry["scroll"] = checkpoint["scroll"]
                        entry["url"] = checkpoint["url"]
                    public.append(entry)
        with self.lock:
            self.targets = public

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
        ticket = event.get("ticket")
        return {"source": source, "mode": mode, "task": task_id, "resource": resource_id,
                "type": target["type"], "state": checkpoint_state(target["type"], body),
                "ticket": None if ticket is None else stable_id(ticket)}

    def drain(self):
        while True:
            try:
                yield self.events.get_nowait()
            except Empty:
                break

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
