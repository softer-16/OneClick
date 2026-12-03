"""Desktop/Chromium end-to-end test using a new owned browser profile and local pages."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import os
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic
from unittest.mock import patch

from playwright.sync_api import sync_playwright
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from oneclick import launch, windows
from oneclick.bridge import Bridge
from oneclick.scene_ui import CaptureDialog, SceneEditor
from oneclick.storage import ROOT, Store, atomic_json, scene
from oneclick.ui import Launcher
from tests.windows_smoke import click_task


class Pages:
    def __init__(self):
        self.visits = []
        visits = self.visits

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                labels = {"/a": "OneClick QA · 题目 A", "/b": "OneClick QA · 题目 B", "/chat": "OneClick QA · 教学页"}
                if self.path not in labels:
                    self.send_error(404)
                    return
                visits.append(self.path)
                title = labels[self.path]
                content = (f'<!doctype html><meta charset=utf-8><title>{title}</title>'
                           '<main style="font:24px system-ui;min-height:2200px;padding:30px;color:#514365">'
                           f'<h1 style="position:sticky;top:0;background:white;padding:12px 0">{title}</h1><p>独立浏览器验收数据</p>'
                           '<button id=next onclick="history.pushState({}, \'\', \'/b\');'
                           'document.title=\'OneClick QA · 题目 B\';'
                           'document.querySelector(\'h1\').textContent=document.title;'
                           'window.scrollTo(0, 680)">切换到下一题</button></main>')
                body = content.encode("utf8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = Thread(target=self.server.serve_forever, kwargs={"poll_interval": .1}, daemon=True)
        self.thread.start()
        # Different from the numeric loopback host permission, so activeTab must grant access.
        self.origin = f"http://localhost:{self.server.server_port}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()


def run(output, use_edge=False):
    output.mkdir(parents=True, exist_ok=True)
    pages = Pages()
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    evidence = {}
    try:
        with TemporaryDirectory(prefix="OneClick-Browser-QA-", ignore_cleanup_errors=True) as temp:
            home = Path(temp)
            data, profile = home / "data", home / "profile"
            bridge = Bridge(data, 0)
            launcher = None
            try:
                with sync_playwright() as tool:
                    folder = ROOT / "extensions" / "browser"
                    executable = windows.browser_executable() if use_edge else Path(tool.chromium.executable_path)
                    if not use_edge and not executable.exists():
                        shared = Path(os.environ["PLAYWRIGHT_BROWSERS_PATH"])
                        executable = next(shared.glob("chromium-*/chrome-win64/chrome.exe"))
                    settings = {"channel": "msedge" if use_edge else "chromium", "headless": False,
                                "args": [f"--disable-extensions-except={folder}", f"--load-extension={folder}", "--enable-unsafe-extension-debugging", "--remote-debugging-port=0"]}
                    context = tool.chromium.launch_persistent_context(str(profile), **settings)
                    try:
                        worker = context.service_workers[0] if context.service_workers else context.wait_for_event("serviceworker", timeout=7000)
                        store = Store(data)
                        task = scene({"name":"动态网页 · QA", "resources":[
                            {"type":"web", "name":"待续学题目", "url":pages.origin + "/a"},
                            {"type":"chat", "name":"专用教学页", "url":pages.origin + "/chat"},
                        ], "devices":{"windows":{"tracking":True}}})
                        store.save(tasks=[task])
                        launcher = Launcher(store, bridge)
                        launcher.setWindowTitle("OneClick QA browser launcher")
                        launcher.show()

                        def spawn(exe, *args):
                            assert exe == executable
                            subprocess.Popen([str(exe), f"--user-data-dir={profile}", *map(str, args)],
                                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                             stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)

                        def wait_for(predicate, seconds=12):
                            until = monotonic() + seconds
                            while monotonic() < until:
                                launcher.progress.tick()
                                app.processEvents()
                                value = predicate()
                                if value:
                                    return value
                                for view in context.pages[:1]:
                                    view.wait_for_timeout(100)
                            raise RuntimeError("Browser integration condition timed out.")

                        def page_at(suffix):
                            return next((entry for entry in context.pages if entry.url == pages.origin + suffix), None)

                        path_key = task["resources"][0]["id"]
                        with patch.object(windows, "browser_executable", return_value=executable), patch.object(launch, "spawn", spawn):
                            first, elapsed = click_task(launcher, 0)
                            assert all(item.requested and item.window for item in first)
                            page = wait_for(lambda: page_at("/a"))
                            chat = wait_for(lambda: page_at("/chat"))
                            page.evaluate("localStorage.setItem('oneclick-qa-profile', 'present')")
                            if not launcher.expanded:
                                QTest.mouseClick(launcher.orb, Qt.MouseButton.LeftButton)
                            launcher.grab().save(str(output / "web-task-panel.png"))
                            await_probe = """async () => {
                              const [tab] = await chrome.tabs.query({active:true, lastFocusedWindow:true});
                              try { const state = await snapshot(tab.id); return state.title; }
                              catch { return null; }
                            }"""
                            worker.evaluate("(pair) => chrome.storage.local.set({pair})", bridge.pairing)
                            page.bring_to_front()
                            assert worker.evaluate(await_probe) is None, "Target was readable before the browser gesture."
                            if "--keyboard-action" in sys.argv:
                                print("ACTION_READY: focus QA topic A and open toolbar action with Alt+Shift+Y", flush=True)
                            else:
                                # Fire the actual Chrome toolbar action in this disposable profile.
                                # activeTab must still be denied before, and granted only after this action.
                                extension_id = worker.url.split("/")[2]
                                # This endpoint exists only in the freshly-created QA profile.
                                port = int((profile / "DevToolsActivePort").read_text().splitlines()[0])
                                qa_browser = tool.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
                                browser_session = qa_browser.new_browser_cdp_session()
                                tabs = browser_session.send("Target.getTargets", {
                                    "filter": [{"type": "tab"}, {"exclude": True}]
                                })["targetInfos"]
                                candidates = [tab for tab in tabs if tab["type"] == "tab" and tab["url"] == page.url]
                                assert len(candidates) == 1, "Could not uniquely identify the one synthetic QA tab."
                                browser_session.send("Extensions.triggerAction", {
                                    "id": extension_id, "targetId": candidates[0]["targetId"],
                                })
                                browser_session.detach()
                                evidence["activeTabGesture"] = "Chrome toolbar action in isolated test profile"
                            granted = wait_for(lambda: worker.evaluate(await_probe) == "OneClick QA · 题目 A", 95)
                            assert granted

                            call = """async message => action(message, {url: chrome.runtime.getURL("popup.html")})"""
                            worker.evaluate(call, {"action":"bind", "task":task["id"], "resource":path_key})
                            window_move = """async () => {
                                const [tab] = await chrome.tabs.query({active:true, lastFocusedWindow:true});
                                return chrome.windows.update(tab.windowId, {state:"normal", left:45, top:90, width:740, height:610});
                            }"""
                            old_fraction = windows.normalized_window(first[0].claim[0], windows.work_area(first[0].claim[0]))
                            worker.evaluate(window_move)
                            wait_for(lambda: windows.normalized_window(first[0].claim[0], windows.work_area(first[0].claim[0]))
                                     not in (None, old_fraction))
                            assert launcher.progress.save_layout(task["id"]) == 2
                            restored_fraction = store.tasks[0]["devices"]["windows"]["split"]["custom"].get(path_key)
                            assert restored_fraction and restored_fraction != old_fraction
                            evidence["movedWindowCheckpoint"] = restored_fraction
                            repeat, _ = click_task(launcher, 0)
                            assert all(item.reused for item in repeat)
                            evidence["firstLaunch"] = {"layout":sum(item.layout for item in first), "seconds":elapsed,
                                                       "ownedWindowsReused":sum(item.reused for item in repeat)}
                            worker.evaluate(call, {"action":"preview"})
                            wait_for(lambda: launcher.progress.recent_previews())
                            dialog = CaptureDialog(launcher, launcher.progress.recent_previews, store.tasks)
                            dialog.list.item(0).setCheckState(Qt.CheckState.Checked)
                            dialog.save()
                            assert dialog.value[1][0]["url"] == pages.origin + "/a"
                            captured = SceneEditor(launcher, captured=dialog.value[1], captured_state=dialog.value[2])
                            captured.name.setText("从实际浏览器页捕获 · QA")
                            captured.save()
                            assert captured.value and captured.value["resources"][0]["url"] == pages.origin + "/a"
                            store.save(tasks=[*store.tasks, captured.value])
                            launcher.progress.publish()
                            assert any(entry["id"] == captured.value["id"] for entry in Store(data).tasks)
                            evidence["captureReview"] = {"selected": "web", "initialPath": "/a", "persisted": True}
                            page.screenshot(path=str(output / "browser-before.png"))

                            page.locator("#next").click()
                            assert page.url == pages.origin + "/b"
                            wait_for(lambda: store.tasks[0]["checkpoint"]["resources"].get(path_key, {}).get("url")
                                     == pages.origin + "/b")
                            launcher.progress.manual(task["id"])
                            wait_for(lambda: bool(launcher.progress.request and launcher.progress.request["received"]))
                            saved = store.tasks[0]["checkpoint"]["resources"][path_key]
                            evidence["savedLive"] = {"path": "/b", "scroll":saved.get("scroll"),
                                                     "manualAcknowledged": True, "autoObserved": True}
                            assert saved.get("scroll", [0,0])[1] > 500
                            page.screenshot(path=str(output / "browser-after-navigation.png"))

                            page.close()
                            chat.close()
                            launcher.close()
                            verify_disk = (
                                "import sys; from pathlib import Path; from oneclick.storage import Store; "
                                "task = Store(Path(sys.argv[1])).tasks[0]; "
                                "assert task['checkpoint']['resources'][sys.argv[2]]['url'].endswith('/b'); "
                                "assert task['resources'][0]['url'].endswith('/a')"
                            )
                            subprocess.run([sys.executable, "-c", verify_disk, str(data), path_key],
                                           check=True, timeout=8, creationflags=subprocess.CREATE_NO_WINDOW)
                            evidence["freshProcessReadCheckpoint"] = True
                            store = Store(data)
                            launcher = Launcher(store, bridge)
                            launcher.show()
                            second, _ = click_task(launcher, 0)
                            assert all(item.requested and not item.reused for item in second)
                            assert second[0].layout
                            resumed = wait_for(lambda: page_at("/b"))
                            wait_for(lambda: pages.visits.count("/b") >= 1)
                            assert resumed.evaluate("localStorage.getItem('oneclick-qa-profile')") == "present"
                            assert store.tasks[0]["resources"][0]["url"] == pages.origin + "/a"
                            resumed.screenshot(path=str(output / "browser-resumed.png"))
                            evidence["reopened"] = {"path":"/b", "initialPath":"/a", "sameProfileMarker":True,
                                                    "targetServerObserved":True, "savedLayoutApplied":second[0].layout}
                        print(json.dumps(evidence, ensure_ascii=False), flush=True)
                        atomic_json(output / "browser-live.json", evidence)
                    finally:
                        context.close()
            finally:
                if launcher:
                    launcher.close()
                bridge.close()
    finally:
        pages.close()


if __name__ == "__main__":
    run(Path(sys.argv[1]), "--edge" in sys.argv[2:])
