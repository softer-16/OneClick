"""Optional Windows demo run with the normal browser and dedicated local test URLs."""

from time import perf_counter, process_time

START = perf_counter()

import ctypes as ct
from ctypes import wintypes as w
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from uuid import uuid4

from PySide6.QtCore import QEventLoop, QPoint, QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication, QLabel, QToolTip

from oneclick import windows
from oneclick.storage import Store, atomic_json
from oneclick.ui import Launcher
from oneclick.scene_ui import ResourceEditor


def capture(widget, path):
    if not widget.grab().save(str(path)):
        raise RuntimeError("Could not save the rendered Qt window.")


class TestPages:
    def __init__(self):
        self.received = set()
        self.prefix = "/" + uuid4().hex
        self.prefix_length = len(self.prefix)
        allowed = {
            self.prefix + "/problem": "OneClick QA · LeetCode 示例",
            self.prefix + "/chat": "OneClick QA · 教学对话示例",
            self.prefix + "/code-chat": "OneClick QA · 源码教学示例",
        }
        received = self.received

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path not in allowed:
                    self.send_error(404)
                    return
                title = allowed[self.path]
                body = (
                    '<!doctype html><meta charset="utf-8">'
                    f'<title>{title}</title><h1>{title}</h1>'
                    '<p>这是 OneClick 本地验收页，仅用于确认任务跳转。</p>'
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                received.add(self.path)

            def log_message(self, *_args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        self.thread.start()

    def url(self, name):
        return f"http://127.0.0.1:{self.server.server_port}{self.prefix}/{name}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()


def click_native(button, launcher):
    """Send an OS click only when it will hit our actual QA launcher."""
    center = button.rect().center()
    offsets = (0, -(button.width() // 4), button.width() // 4)
    targets = [button.mapToGlobal(center + QPoint(offset, 0)) for offset in offsets]
    original = QCursor.pos()
    QToolTip.hideText()
    launcher.raise_()
    launcher.activateWindow()
    point = w.POINT()
    for target in targets:
        QCursor.setPos(target)
        QTest.qWait(60)
        windows.user.GetCursorPos(ct.byref(point))
        actual = windows.user.WindowFromPoint(point)
        if actual and windows.user.GetAncestor(actual, 2) == int(launcher.winId()):
            break
    else:
        QCursor.setPos(original)
        raise AssertionError("Native QA click target is obstructed.")
    try:
        windows.user.mouse_event(0x0002, 0, 0, 0, 0)
        windows.user.mouse_event(0x0004, 0, 0, 0, 0)
        QTest.qWait(120)
    finally:
        QCursor.setPos(original)


def click_task(launcher, index):
    if not launcher.expanded:
        QTest.mouseClick(launcher.orb, Qt.MouseButton.LeftButton)
    expected = len(launcher.ordered_tasks()[index]["resources"])
    button = launcher.start_buttons[index]
    tick = perf_counter()
    observed, workers = [], []

    def started():
        if launcher.worker is not None and not workers:
            workers.append(launcher.worker)
            launcher.worker.completed.connect(observed.extend)

    launcher.progress.changed.connect(started)
    try:
        click_native(button, launcher)
        if not workers and launcher.expanded:
            click_native(launcher.start_buttons[index], launcher)
    finally:
        launcher.progress.changed.disconnect(started)
    assert workers and not launcher.expanded, "Native click did not start the expected scene."
    original = workers[0]
    if launcher.worker is original:
        assert all(not candidate.isEnabled() for candidate in launcher.start_buttons)
        launcher.start_task(launcher.store.tasks[index])
        assert launcher.worker is original
        loop = QEventLoop()
        original.finished.connect(loop.quit)
        cutoff = QTimer(singleShot=True)
        cutoff.timeout.connect(loop.quit)
        cutoff.start(24000)
        loop.exec()
        cutoff.stop()
    if launcher.worker is not None:
        original.cancelled.set()
        original.wait()
        QApplication.processEvents()
        raise RuntimeError("Task exceeded the Windows smoke test deadline.")
    assert len(observed) == expected, "Task did not return a complete result."
    assert all(candidate.isEnabled() for candidate in launcher.start_buttons)
    return observed, round(perf_counter() - tick, 2)


def memory_mib():
    class Counters(ct.Structure):
        _fields_ = [("size", w.DWORD), ("faults", w.DWORD)] + [
            (name, ct.c_size_t) for name in (
                "peak_working", "working", "peak_paged", "paged", "peak_nonpaged",
                "nonpaged", "pagefile", "peak_pagefile", "private",
            )
        ]

    info = Counters(size=ct.sizeof(Counters))
    current_process = ct.windll.kernel32.GetCurrentProcess
    current_process.restype = w.HANDLE
    fn = ct.WinDLL("psapi").GetProcessMemoryInfo
    fn.argtypes = [w.HANDLE, ct.POINTER(Counters), w.DWORD]
    if not fn(current_process(), ct.byref(info), info.size):
        raise RuntimeError("GetProcessMemoryInfo failed.")
    return info.working / 2**20, info.private / 2**20


def run(output):
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    pages = TestPages()
    try:
        with TemporaryDirectory(prefix="OneClickQA-") as home:
            store = Store(Path(home))
            web, code = store.tasks
            web["resources"][0]["url"] = pages.url("problem")
            web["resources"][1]["url"] = pages.url("chat")
            code.update(id=uuid4().hex)
            code["resources"][0]["id"] = uuid4().hex
            code["resources"][1]["url"] = pages.url("code-chat")
            launcher = Launcher(store)
            launcher.setWindowTitle("OneClick QA Launcher")
            launcher.show()
            app.processEvents()
            startup = round((perf_counter() - START) * 1000)
            capture(launcher, output / "launcher.png")
            QTest.mouseClick(launcher.orb, Qt.MouseButton.LeftButton)
            app.processEvents()
            capture(launcher, output / "task-panel.png")
            editor = ResourceEditor(launcher, "code")
            editor.show()
            app.processEvents()
            capture(editor, output / "task-editor.png")
            editor.close()
            QTest.mouseClick(launcher.orb, Qt.MouseButton.LeftButton)

            idle_start, idle_cpu = perf_counter(), process_time()
            QTest.qWait(5000)
            idle_wall = perf_counter() - idle_start
            idle_cpu = process_time() - idle_cpu
            working, private = memory_mib()
            print(f"Metrics PID={os.getpid()} startup_ms={startup} idle_s={idle_wall:.2f} "
                  f"cpu_s={idle_cpu:.4f} cpu_percent_one_core={100 * idle_cpu / idle_wall:.3f} "
                  f"working_mib={working:.1f} private_mib={private:.1f}",
                  flush=True)

            sentinel = QLabel("专用安全测试窗口")
            sentinel.setWindowTitle("OneClick QA sentinel")
            sentinel.setWindowFlags(Qt.WindowType.Window)
            sentinel.setGeometry(105, 125, 320, 170)
            sentinel.show()
            app.processEvents()
            sentinel_id = int(sentinel.winId())
            initial_geometry = windows.geometry(sentinel_id)
            assert initial_geometry is not None
            result = []
            for index, name in enumerate(("web", "code")):
                resources, elapsed = click_task(launcher, index)
                QTest.qWait(750)
                current = windows.geometry(sentinel_id)
                assert sentinel.isVisible() and current == initial_geometry, "Unrelated window changed."
                case = dict(case=name, elapsed_s=elapsed, resources=[
                    dict(label=item.label, request=item.requested, window=item.window,
                         layout=item.layout, handoff=item.redirected, issue=item.issue)
                    for item in resources
                ], unrelated_window_unchanged=True)
                case["split"] = next((item.layout_report for item in resources if item.layout_report), None)
                result.append(case)
                atomic_json(output / "native-split.json", {"cases":result})
                print(json.dumps(case, ensure_ascii=False), flush=True)
                if case["split"] and case["split"]["ok"]:
                    assert all(windows.exposed_frame(entry.claim, windows.read_frame(entry.claim)) for entry in resources)
                    app.primaryScreen().grabWindow(0).save(str(output / f"split-{name}-desktop.png"))
                QTest.mouseClick(launcher.orb, Qt.MouseButton.LeftButton)
                app.processEvents()
                capture(launcher, output / f"result-{name}.png")
            delivered = sorted(path[pages.prefix_length:] for path in pages.received)
            print(json.dumps({"synthetic_targets_visited": delivered, "platform": app.platformName()},
                             ensure_ascii=False), flush=True)
            sentinel.close()
            launcher.close()
            if not all(case["split"] and case["split"]["ok"] and all(item["request"] for item in case["resources"]) for case in result):
                return 1
            return 0
    finally:
        pages.close()


if __name__ == "__main__":
    import sys

    output_directory = Path(sys.argv[1]).resolve()
    output_directory.mkdir(parents=True, exist_ok=True)
    sys.exit(run(output_directory))
