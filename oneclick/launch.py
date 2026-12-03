"""Launch resources asynchronously and report only states OneClick can observe."""

from dataclasses import dataclass
from html import escape
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import subprocess
from threading import Event, Thread
import time
from uuid import uuid4

from . import layout as tiling, windows
from .storage import atomic_json, code_paths, effective_resources, from_legacy, TYPES, WEB_TYPES


WINDOW_TIMEOUT = 8.0


@dataclass
class Resource:
    label: str
    side: int | None
    url: str | None = None
    executable: Path | None = None
    marker: str = ""
    requested: bool = False
    window: bool = False
    layout: bool = False
    issue: str = ""
    redirected: bool = False
    resource_id: str = ""
    identity: tuple = ()
    claim: tuple | None = None
    reused: bool = False
    foreground: bool = False
    handoff_started: float = 0.0
    has_ticket: bool = False
    layout_proven: bool = False
    layout_report: dict | None = None

    def summary(self):
        if self.reused:
            return f"{self.label} · 已沿用任务窗口。" + (self.issue or "")
        if not self.requested:
            return f"{self.label} · 未提交。{self.issue}"
        status = "请求已提交"
        if self.window:
            status += " · 确认新窗口"
        if self.layout:
            status += " · 已排布"
        if self.issue:
            status += f"\n{self.issue}"
        if self.redirected:
            status += " · 已交接网址"
        if self.url:
            status += "\n网页可访问性待在浏览器确认"
        return f"{self.label} · {status}"


class BrowserHandoff:
    """Temporary loopback page ties a new window to a launch without reading browser data."""

    def __init__(self, browser_sessions=None, task_id=None, bridge_port=None):
        self.browser_sessions, self.task_id, self.bridge_port = browser_sessions, task_id, bridge_port
        self.routes = {}
        self.release = Event()
        routes, release = self.routes, self.release

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                check_ready = self.path.endswith("/ready")
                key = self.path.removesuffix("/ready") if check_ready else self.path.removesuffix("/go")
                resource = routes.get(key)
                if resource is None:
                    self.send_error(404)
                    return
                ready = release.is_set() and (not resource.has_ticket or
                        (resource.handoff_started and time.monotonic() - resource.handoff_started >= .58))
                if check_ready:
                    self.send_response(204 if ready else 202)
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if ready:
                    self.send_response(302)
                    self.send_header("Location", resource.url)
                    self.send_header("Referrer-Policy", "no-referrer")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    resource.redirected = True
                    return
                if not resource.handoff_started:
                    resource.handoff_started = time.monotonic()
                direct = escape(resource.url, quote=True)
                markup = (
                    '<!doctype html><meta charset="utf-8"><meta name="referrer" content="no-referrer">'
                    f'<title>{resource.marker}</title>'
                    f'<noscript><meta http-equiv="refresh" content="1;url={key}/go"></noscript>'
                    '<script>const poll=async()=>{try{'
                    'const r=await fetch(location.pathname+"/ready");'
                    'if(r.status===204){location.replace(location.pathname+"/go");return;}'
                    '}catch(e){}setTimeout(poll,300);};poll();</script>'
                    '<main style="font:16px system-ui;padding:32px"><p>OneClick 正在打开学习资源…</p>'
                    f'<a href="{direct}" rel="noreferrer">无法自动跳转时，直接打开目标网页</a></main>'
                ).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(markup)))
                self.end_headers()
                self.wfile.write(markup)

            def log_message(self, *_args):
                pass

        class LoopbackServer(ThreadingHTTPServer):
            def handle_error(self, _request, _address):
                pass

        self.server = LoopbackServer(("127.0.0.1", 0), Handler)
        self.thread = Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        self.thread.start()

    def url(self, resource):
        token = uuid4().hex
        resource.marker = f"OneClick {token}"
        self.routes[f"/{token}"] = resource
        marker_url = f"http://127.0.0.1:{self.server.server_port}/{token}"
        if self.browser_sessions and resource.resource_id:
            try:
                ticket = self.browser_sessions.issue(self.task_id, resource.resource_id, resource.url, marker_url)
            except ValueError:
                ticket = None
            if ticket:
                resource.has_ticket = True
                return f"{marker_url}#oneclick={self.bridge_port}.{ticket}"
        return marker_url

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()


def spawn(executable, *args):
    subprocess.Popen(
        [str(executable), *map(str, args)], cwd=executable.parent,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


def open_browser(resource, browser, handoff):
    try:
        if browser and handoff:
            resource.executable = browser
            spawn(browser, "--new-window", handoff.url(resource))
        elif browser:
            spawn(browser, "--new-window", resource.url)
            resource.issue = "已直接提交给所选浏览器，未尝试排布。"
        else:
            os.startfile(resource.url)
            resource.issue = "已交给系统默认浏览器，未尝试识别或排布该窗口。"
        resource.requested = True
    except OSError:
        resource.issue = "无法启动默认浏览器。请检查浏览器是否可以正常打开。"


def open_code(resource, task, item, directory):
    try:
        project, file = code_paths(item)
        executable = windows.code_executable()
        if not executable:
            resource.issue = "找不到 VS Code。请确认已安装桌面版。"
            return
        workspace = directory / "workspaces" / f'{task["id"]}-{item["id"]}.code-workspace'
        workspace.parent.mkdir(parents=True, exist_ok=True)
        resource.marker = f'OneClick {item["id"]}'
        if not workspace.exists():
            atomic_json(workspace, {
                "folders": [{"path": str(project)}],
                "settings": {"window.title": "${activeEditorShort} — [" + resource.marker + "] — ${appName}"},
            })
        resource.executable = executable
        target = f'{file}:{item["line"]}:{item["column"]}'
        spawn(executable, "--new-window", workspace, "--goto", target)
        resource.requested = True
    except ValueError as error:
        resource.issue = str(error)
    except OSError:
        resource.issue = "无法打开任务工作区。请检查 VS Code 和本地数据目录。"


def arrange(resources, baseline, area, cancelled, saved=None):
    pending = {
        index for index, resource in enumerate(resources)
        if resource.requested and resource.executable and resource.marker
    }
    if not pending:
        return
    locations = windows.split_area(area) if area else None
    previous = {}
    until = time.monotonic() + WINDOW_TIMEOUT
    while pending and time.monotonic() < until and not cancelled.is_set():
        for index in tuple(pending):
            resource = resources[index]

            def matches():
                return windows.candidates(baseline, resource.marker, resource.executable, not resource.url)

            found = matches()
            if len(found) > 1:
                resource.issue = "存在多个匹配窗口，已跳过排布。"
                pending.remove(index)
                continue
            if len(found) != 1 or previous.get(index) != found[0]:
                previous[index] = found[0] if found else None
                continue
            hwnd, pid = found[0]
            if matches() != [(hwnd, pid)]:
                previous.pop(index, None)
                continue
            resource.window = True
            token = secrets.randbits(48) or 1
            if resource.resource_id and windows.claim(hwnd, token):
                resource.claim = (hwnd, pid, token)
                resource.layout_proven = True
            fraction = (saved or {}).get(resource.resource_id)
            target = (windows.position_from_fraction(area, fraction) if area and fraction else
                      locations[resource.side] if locations and resource.side is not None else None)
            if target:
                resource.layout = windows.place(hwnd, target, lambda: matches() == [(hwnd, pid)], cancelled)
                if not resource.layout:
                    resource.issue = "已确认窗口，未能应用预设布局。"
            pending.remove(index)
        if pending:
            cancelled.wait(0.12)
    for index in pending:
        resources[index].issue = "未能唯一确认本次新窗口，已跳过排布。"


def open_local(outcome, item):
    path = Path(item["path"])
    try:
        if not (path.is_dir() if item["type"] == "folder" else path.is_file()):
            outcome.issue = "找不到资源，请检查任务中的路径。"
            return
        if item["type"] == "app":
            spawn(path)
        else:
            os.startfile(str(path))
        outcome.requested = True
    except OSError:
        outcome.issue = "Windows 未能打开该资源。"


def identity(item):
    if item["type"] in WEB_TYPES:
        return item["type"], item["id"]
    if item["type"] == "code":
        return item["type"], item["id"], os.path.normcase(item["project"])
    return item["type"], item["path"]


def run_task(task, directory, area, cancelled, remembered=None, browser_preference="system", bridge=None):
    if "kind" in task:
        task = from_legacy(task)
    config = task["devices"]["windows"]
    layout = config["layout"] == "split"
    preset = tiling.clean_layout(task["resources"], config.get("split"))
    targets = tiling.planned(preset, area) if layout else {}
    report = None
    try:
        baseline = windows.handles()
    except OSError:
        baseline = None
    browser = windows.browser_executable(browser_preference)
    handoff = None
    resources = []
    side = 0
    try:
        for item in effective_resources(task):
            kind = item["type"]
            managed = kind in WEB_TYPES | {"code"}
            outcome = Resource(item.get("name") or TYPES[kind], side if side < 2 and managed else None,
                               item.get("url"), resource_id=item["id"], identity=identity(item))
            resources.append(outcome)
            side += int(managed)
            if cancelled.is_set():
                outcome.issue = "应用正在退出。"
                continue
            record = (remembered or {}).get(item["id"])
            valid = bool(record and record.identity == outcome.identity and record.claim and windows.owned(*record.claim))
            marker = f"OneClick {uuid4().hex}" if item["id"] in targets and browser else None
            focused = bridge.browser.focus(task["id"], item["id"], marker) if bridge and kind in WEB_TYPES else None
            if focused:
                outcome.reused = outcome.window = True
                outcome.foreground = focused is True
                if focused == "tab-only":
                    outcome.issue = "目标标签仍在。共用窗口或扩展暂不支持重新分屏。"
                elif not outcome.foreground:
                    outcome.issue = "系统未允许前置，可从任务栏切回。"
                outcome.claim = record.claim if valid else None
                if marker and focused != "tab-only":
                    outcome.layout_proven = bool(outcome.claim)
                if marker and focused != "tab-only" and not outcome.claim:
                    candidates = windows.candidates(set(), marker, browser, False)
                    if len(candidates) == 1:
                        hwnd, pid = candidates[0]
                        token = secrets.randbits(48) or 1
                        if windows.claim(hwnd, token):
                            outcome.claim = (hwnd, pid, token)
                            outcome.layout_proven = True
                continue
            # A browser without extension proof may be left alone, never switched or raised natively.
            if valid and (kind == "code" or (focused is None and kind in WEB_TYPES and record.url == outcome.url)):
                outcome.reused, outcome.window, outcome.claim = True, True, record.claim
                if kind == "code":
                    outcome.foreground = windows.activate_owned(*record.claim)
                    outcome.layout_proven = True
                if not outcome.foreground:
                    outcome.issue = ("可从任务栏切回。重新分屏需要扩展确认标签页与窗口归属。"
                                     if kind in WEB_TYPES else "可从任务栏切回。")
                continue
            if kind in WEB_TYPES:
                if browser and baseline is not None and handoff is None:
                    try:
                        handoff = BrowserHandoff(bridge.browser, task["id"], bridge.server.server_port) if bridge else BrowserHandoff()
                    except OSError:
                        baseline = None
                open_browser(outcome, browser, handoff)
            elif kind == "code":
                open_code(outcome, task, item, directory)
            else:
                open_local(outcome, item)
        if baseline is not None:
            arrange(resources, baseline, None, cancelled)
        if targets:
            report = tiling.apply(preset, resources, area, cancelled)
    finally:
        if handoff:
            handoff.release.set()
            pending = [entry for entry in resources if entry.requested and entry.url and entry.marker]
            until = time.monotonic() + 2.5
            while pending and time.monotonic() < until:
                pending = [entry for entry in pending if not entry.redirected]
                if pending:
                    time.sleep(0.08)
            handoff.close()
            for entry in pending:
                if not entry.window and not cancelled.is_set():
                    try:
                        if browser:
                            spawn(browser, "--new-window", entry.url)
                        else:
                            os.startfile(entry.url)
                        entry.issue += " 已重新向浏览器提交真实网址。"
                    except OSError:
                        entry.issue += " 无法重新提交真实网址。"
                else:
                    if entry.claim:
                        windows.forget(*entry.claim)
                        entry.claim = None
                    entry.issue += " 可在已打开的临时页点击「直接打开目标网页」。"
    if report and report["ok"]:
        actual = {entry.resource_id: windows.read_frame(entry.claim)
                  for entry in resources if entry.resource_id in targets}
        reason = tiling.verify(targets, actual, area)
        claims = {entry.resource_id: entry.claim for entry in resources if entry.resource_id in targets}
        exposed = tiling.exposure(claims, actual)
        if reason or not all(exposed.values()):
            report = tiling.apply(preset, resources, area, cancelled, retries=0)
        else:
            report["actual"] = actual
            report["exposed"] = exposed
    if layout and len(preset["pair"]) == 2 and not area:
        report = {"ok": False, "reason": "所选显示器不可用，在任务布局中重新选择。"}
    if report:
        for entry in resources:
            if entry.resource_id in preset["pair"]:
                entry.layout_report = report
                entry.layout = report["ok"]
    return resources
