"""Run stage 3 relaunch, focus, and isolation against a disposable Chrome profile."""

from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic
from unittest.mock import patch

from playwright.sync_api import Error as PlaywrightError, sync_playwright
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from oneclick import launch, windows
from oneclick.bridge import Bridge
from oneclick.storage import ROOT, Store, atomic_json, scene
from oneclick.ui import Launcher
from tests.browser_smoke import Pages
from tests.windows_smoke import click_task


def run(out):
    out.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    pages = Pages()
    try:
        with TemporaryDirectory(prefix="OneClick-stage3-QA-", ignore_cleanup_errors=True) as temp:
            root = Path(temp)
            profile = root / "chrome-profile"
            data = root / "data"
            fixture = root / "extension"
            shutil.copytree(ROOT / "extensions/browser", fixture)
            manifest = json.loads((fixture / "manifest.json").read_bytes())
            assert manifest["host_permissions"] == ["http://127.0.0.1/*"]
            # The QA copy seeds consent for the sole synthetic hostname. Production requests
            # an optional grant via the user's toolbar action and does not ship this change.
            manifest["host_permissions"].append("http://localhost/*")
            atomic_json(fixture / "manifest.json", manifest)
            bridge = Bridge(data, 0)
            store = Store(data)
            task_a, task_b = (
                scene({"name": title, "resources": [{"type":"web", "url": pages.origin + path}],
                       "devices": {"windows":{"tracking":True}}})
                for title, path in (("题目专用 A", "/a"), ("教学专用 B", "/chat"))
            )
            store.save(tasks=[task_a, task_b])
            launcher = Launcher(store, bridge)
            launcher.setWindowTitle("OneClick Stage 3 QA")
            launcher.show()
            with sync_playwright() as tool:
                exe = Path(tool.chromium.executable_path)
                if not exe.exists():
                    exe = next(Path(os.environ["PLAYWRIGHT_BROWSERS_PATH"]).glob("chromium-*/chrome-win64/chrome.exe"))
                context = tool.chromium.launch_persistent_context(
                    str(profile), channel="chromium", headless=False,
                    args=[f"--load-extension={fixture}", f"--disable-extensions-except={fixture}", "--remote-debugging-port=0"],
                )
                try:
                    worker = context.service_workers[0] if context.service_workers else context.wait_for_event("serviceworker")
                    worker.evaluate("(pair)=>chrome.storage.local.set({pair})", bridge.pairing)

                    def spawn(path, *args):
                        assert path == exe
                        subprocess.Popen([str(path), f"--user-data-dir={profile}", *map(str, args)],
                                         creationflags=subprocess.CREATE_NO_WINDOW,
                                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

                    def wait_for(predicate, timeout=12):
                        end = monotonic() + timeout
                        while monotonic() < end:
                            launcher.progress.tick()
                            app.processEvents()
                            value = predicate()
                            if value:
                                return value
                            context.pages[0].wait_for_timeout(110)
                        raise AssertionError("Stage 3 Chrome condition did not occur")

                    def pick(task):
                        idx = next(index for index, entry in enumerate(launcher.ordered_tasks()) if entry["id"] == task["id"])
                        return click_task(launcher, idx)

                    def page_at(path):
                        return next((page for page in context.pages if page.url == pages.origin + path), None)

                    def state(task):
                        return launcher.progress.task(task["id"])["checkpoint"]["resources"].get(task["resources"][0]["id"], {})

                    def binding_count():
                        return worker.evaluate("""async () => Object.keys(await chrome.storage.session.get(null))
                                                  .filter(key => key.startsWith("bind_")).length""")

                    with patch.object(windows, "browser_executable", return_value=exe), patch.object(launch, "spawn", spawn):
                        first, first_seconds = pick(task_a)
                        a = wait_for(lambda: page_at("/a"))
                        wait_for(lambda: state(task_a).get("url") == a.url)
                        b_results, _ = pick(task_b)
                        b = wait_for(lambda: page_at("/chat"))
                        wait_for(lambda: state(task_b).get("url") == b.url)
                        assert first[0].requested and b_results[0].requested and binding_count() == 2
                        a.locator("#next").click()
                        wait_for(lambda: state(task_a).get("url") == pages.origin + "/b" and
                                 state(task_a).get("scroll", [0,0])[1] == 680)
                        assert state(task_b)["url"] == pages.origin + "/chat"
                        unrelated = context.new_page()
                        unrelated.goto(pages.origin + "/a")
                        unrelated.locator("#next").click()
                        unrelated.goto(pages.origin + "/chat")
                        unrelated.wait_for_timeout(2400)
                        assert binding_count() == 2 and state(task_a)["url"] == pages.origin + "/b"
                        unrelated.close()

                        a.bring_to_front()
                        launcher.progress.request_capture()
                        assert wait_for(lambda: next((e for e in launcher.progress.recent_previews()
                                                      if e["state"].get("url") == a.url), None))
                        worker.evaluate("""async () => {
                          const [tab] = await chrome.tabs.query({active:true,lastFocusedWindow:true});
                          await chrome.windows.update(tab.windowId, {state:"minimized"});
                        }""")
                        existing_tabs = len(context.pages)
                        revived, revive_seconds = pick(task_a)
                        assert revived[0].reused and revived[0].foreground and len(context.pages) == existing_tabs

                        # Stop only the OneClick extension worker in the isolated QA profile.
                        debug_port = int((profile / "DevToolsActivePort").read_text().splitlines()[0])
                        lab_browser = tool.chromium.connect_over_cdp(f"http://127.0.0.1:{debug_port}")
                        debug = lab_browser.new_browser_cdp_session()
                        filter_ = {"filter":[{"type":"service_worker"},{"exclude":True}]}
                        targets = debug.send("Target.getTargets", filter_)["targetInfos"]
                        found = [info for info in targets if info["url"] == worker.url]
                        assert len(found) == 1
                        initial_worker = found[0]["targetId"]
                        worker_url = worker.url
                        initial_boot = worker.evaluate("performance.timeOrigin")
                        assert debug.send("Target.closeTarget", {"targetId":initial_worker})["success"]
                        a.evaluate("dispatchEvent(new Event('pageshow'))")

                        def restarted_worker():
                            for candidate in context.service_workers:
                                if candidate.url == worker_url:
                                    try:
                                        if candidate.evaluate("performance.timeOrigin") != initial_boot:
                                            return candidate
                                    except PlaywrightError:
                                        pass
                            return None

                        worker = wait_for(restarted_worker, 24)
                        wait_for(lambda: binding_count() == 2)
                        worker_restart_reused, _ = pick(task_a)
                        assert worker_restart_reused[0].reused and len(context.pages) == existing_tabs
                        debug.detach()

                        # Keep Chrome alive, cycle the real OneClick bridge, and prove browser
                        # leases remain usable after their on-disk state is loaded again.
                        port = bridge.server.server_port
                        launcher.close()
                        bridge.close()
                        store = Store(data)
                        bridge = Bridge(data, port)
                        launcher = Launcher(store, bridge)
                        launcher.show()
                        wait_for(lambda: bool(bridge.browser.live), 27)
                        reused, _ = pick(task_b)
                        assert reused[0].reused and len(context.pages) == existing_tabs
                        b.bring_to_front()
                        evidence = {"firstSingleCardClickSeconds": first_seconds, "existingMinimizedReused": True,
                                    "reviveSingleCardClickSeconds": revive_seconds,
                                    "oneClickBridgeRestartReused": True, "extensionWorkerRestartReused":True, "automaticCapture":True,
                                    "sameSiteResourcesKeptSeparate": True, "unrelatedSameSiteUnbound": True,
                                    "relaunch": []}
                        for round_number in range(1, 4):
                            a.close()
                            result, seconds = pick(task_a)
                            assert result[0].requested and not result[0].reused
                            a = wait_for(lambda: page_at("/b"))
                            wait_for(lambda: a.evaluate("window.scrollY") >= 670)
                            a.wait_for_timeout(2400)
                            wait_for(lambda: state(task_a).get("scroll", [0, 0])[1] >= 670)
                            evidence["relaunch"].append({"round":round_number,"seconds":seconds,
                                                        "path":"/b", "scroll":a.evaluate("scrollY"),
                                                        "taskCardClicks":1, "manualBindingActions":0})
                        a.screenshot(path=str(out / "chrome-resumed-scroll.png"))
                        other_origin = pages.origin.replace("localhost", "127.0.0.1")
                        a.goto(other_origin + "/a")
                        wait_for(lambda: binding_count() == 1)
                        a.goto(pages.origin + "/a")
                        a.wait_for_timeout(2350)
                        assert binding_count() == 1 and state(task_a)["url"] == pages.origin + "/b"
                        evidence["crossOriginThenBackDoesNotRebind"] = True
                        atomic_json(out / "browser-stage3.json", evidence)
                        print(json.dumps(evidence, ensure_ascii=False), flush=True)
                finally:
                    launcher.close()
                    bridge.close()
                    context.close()
    finally:
        pages.close()


if __name__ == "__main__":
    run(Path(sys.argv[1]))
