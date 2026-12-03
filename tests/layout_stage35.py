"""Real Windows split checks with isolated Chromium windows and fixture pages."""

import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic
from unittest.mock import patch

from playwright.sync_api import sync_playwright
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel

from oneclick import launch, layout, windows
from oneclick.bridge import Bridge
from oneclick.storage import ROOT, Store, atomic_json, scene
from oneclick.ui import Launcher
from tests.browser_smoke import Pages
from tests.windows_smoke import click_task


def check(output):
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    pages = Pages()
    evidence = {}
    output.mkdir(parents=True, exist_ok=True)
    desktop = QLabel("OneClick 分屏验收 · 独立测试窗口")
    desktop.setStyleSheet("background:#e7e6de;color:#3d5147;padding:24px;font-size:19px")
    desktop.setAlignment(Qt.AlignmentFlag.AlignTop)
    desktop.showFullScreen()
    desktop.lower()
    try:
        with TemporaryDirectory(prefix="OneClick-split-", ignore_cleanup_errors=True) as folder, sync_playwright() as pw:
            root = Path(folder)
            data, profile, extension = (root / name for name in ("data", "chrome", "extension"))
            shutil.copytree(ROOT / "extensions/browser", extension)
            manifest = json.loads((extension / "manifest.json").read_bytes())
            manifest["host_permissions"].append("http://localhost/*")
            atomic_json(extension / "manifest.json", manifest)
            bridge, store = Bridge(data, 0), Store(data)
            task = scene({"name": "窗口位置验收", "resources": [
                {"type": "web", "url": pages.origin + "/a"},
                {"type": "chat", "url": pages.origin + "/chat"}], "devices":{"windows":{"tracking":True}}})
            other = scene({"name":"独立阅读场景", "resources":[
                {"type":"web","url":pages.origin+"/b"}], "devices":{"windows":{"tracking":True}}})
            store.save(tasks=[task, other])
            widget = Launcher(store, bridge)
            widget.show()
            exe = Path(pw.chromium.executable_path)
            context = pw.chromium.launch_persistent_context(
                str(profile), channel="chromium", headless=False,
                args=[f"--load-extension={extension}", f"--disable-extensions-except={extension}"])
            cancel = Event()
            area = windows.area_for_display("primary")
            evidence["display"] = windows.displays()
            evidence["qt_dpr"] = app.primaryScreen().devicePixelRatio()
            worker = context.service_workers[0] if context.service_workers else context.wait_for_event("serviceworker")
            worker.evaluate("(pair)=>chrome.storage.local.set({pair})", bridge.pairing)

            def spawn(path, *args):
                subprocess.Popen([str(path), f"--user-data-dir={profile}", *map(str, args)],
                                 creationflags=subprocess.CREATE_NO_WINDOW, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            def pick(name, expected_reused, screenshot=None):
                index = [item["id"] for item in widget.ordered_tasks()].index(task["id"])
                result, seconds = click_task(widget, index)
                report = next(entry.layout_report for entry in result if entry.layout_report)
                evidence[name] = report | {"seconds": seconds, "reuseCount":sum(entry.reused for entry in result),
                                           "issues":[entry.issue for entry in result]}
                atomic_json(output / "layout-windows.json", evidence)
                assert report["ok"], evidence[name]
                assert all(entry.layout for entry in result)
                assert sum(entry.reused for entry in result) == expected_reused, evidence[name]
                if screenshot:
                    QTest.qWait(400)
                    assert all(windows.exposed_frame(entry.claim, windows.read_frame(entry.claim)) for entry in result)
                    assert app.primaryScreen().grabWindow(0).save(str(output / screenshot))
                return result

            def page_at(path):
                end = monotonic() + 7
                while monotonic() < end:
                    for page in context.pages:
                        if page.url == pages.origin + path:
                            return page
                    context.pages[0].wait_for_timeout(120)
                raise AssertionError(f"QA target page did not load: {path}; visits={pages.visits}")

            def wait_live(*tasks):
                keys = [bridge.browser.key(item["id"], resource["id"])
                        for item in tasks for resource in item["resources"]]
                end = monotonic() + 12
                while monotonic() < end:
                    with bridge.browser.lock:
                        if all(bridge.browser.leases.get(key) in bridge.browser.live for key in keys):
                            return
                    context.pages[0].wait_for_timeout(120)
                raise AssertionError("Current browser leases did not all become live")

            try:
                with patch.object(windows, "browser_executable", return_value=exe), patch.object(launch, "spawn", spawn):
                    entries = pick("cold", 0, "split-cold-desktop.png")
                    for path in ("/a", "/chat"):
                        page_at(path)
                    wait_live(task)
                    left, right = layout.planned(task["devices"]["windows"]["split"], area).values()
                    for entry in entries:
                        assert windows.move_frame(entry.claim, left, cancel)
                    QTest.qWait(270)
                    before = [windows.read_frame(entry.claim) for entry in entries]
                    assert layout.overlap(*before)
                    evidence["overlapBeforeReuse"] = before
                    entries = pick("overlapReuse", 2, "split-overlap-repaired-desktop.png")
                    page_at("/chat").close()
                    entries = pick("oneClosed", 1)
                    page_at("/chat")
                    wait_live(task)
                    for entry in entries:
                        windows.user.ShowWindowAsync(entry.claim[0], 6)
                    QTest.qWait(400)
                    assert all(windows.user.IsIconic(entry.claim[0]) for entry in entries)
                    entries = pick("bothMinimized", 2)
                    other_index = [item["id"] for item in widget.ordered_tasks()].index(other["id"])
                    other_entries, _ = click_task(widget, other_index)
                    wait_live(task, other)
                    other_before = windows.read_frame(other_entries[0].claim)
                    entries = pick("afterSwitch", 2)
                    assert windows.read_frame(other_entries[0].claim) == other_before
                    assert windows.move_frame(entries[1].claim, left, cancel)
                    QTest.qWait(280)
                    entries = pick("manuallyMoved", 2)
                    small_left = (left[0]+16, left[1]+18, left[2]-32, left[3]-36)
                    small_right = (right[0]+18, right[1]+19, right[2]-36, right[3]-38)
                    for entry, target in zip(entries, (small_left, small_right)):
                        assert windows.move_frame(entry.claim, target, cancel)
                    QTest.qWait(350)
                    assert widget.progress.save_layout(task["id"]) == 2
                    assert not store.tasks[0]["checkpoint"]["layout"]
                    entries = pick("custom", 2)
                    assert list(evidence["custom"]["expected"].values()) == [small_left, small_right]
                    # The target tab keeps its exact association, but the window is now shared.
                    worker.evaluate("""async () => {
                      const windows = await chrome.windows.getAll({populate:true});
                      const target = windows.find(w => w.tabs.some(t => t.url?.endsWith('/chat')));
                      await chrome.tabs.create({windowId:target.id, url:'about:blank', active:false});
                    }""")
                    QTest.qWait(200)
                    right_hwnd = entries[1].claim[0]
                    right_before = windows.frame(right_hwnd)
                    index = [item["id"] for item in widget.ordered_tasks()].index(task["id"])
                    shared, _ = click_task(widget, index)
                    same_window = windows.frame(right_hwnd) == right_before
                    evidence["sharedWindow"] = next(entry.layout_report for entry in shared if entry.layout_report) | {
                        "unchanged":same_window, "reused":[entry.reused for entry in shared],
                        "issues":[entry.issue for entry in shared],
                    }
                    atomic_json(output / "layout-windows.json", evidence)
                    assert not any(entry.layout for entry in shared) and same_window and all(entry.reused for entry in shared), evidence["sharedWindow"]
            finally:
                widget.close()
                bridge.close()
                context.close()
            atomic_json(output / "layout-windows.json", evidence)
            print("Verified Windows scenarios:", ", ".join(evidence), flush=True)
    finally:
        pages.close()
        desktop.close()


if __name__ == "__main__":
    check(Path(os.environ["ONECLICK_QA_OUT"]))
