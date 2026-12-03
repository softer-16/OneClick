"""Extra Stage 2 Windows checks using non-private files and an owned crash fixture."""

import ctypes as ct
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest.mock import patch
from uuid import uuid4
import winreg

from oneclick import autostart, windows
from oneclick.launch import run_task
from oneclick.storage import atomic_json, scene
from tests.windows_smoke import TestPages


def pdf_bytes():
    stream = b"BT /F1 16 Tf 40 120 Td (OneClick QA - PDF fixture) Tj ET\n"
    objects = (
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 320 180] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"endstream",
    )
    output = b"%PDF-1.4\n"
    offsets = []
    for index, body in enumerate(objects, 1):
        offsets.append(len(output))
        output += f"{index} 0 obj\n".encode() + body + b"\nendobj\n"
    start = len(output)
    output += b"xref\n0 6\n0000000000 65535 f \n"
    output += b"".join(f"{offset:010} 00000 n \n".encode() for offset in offsets)
    return output + f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode()


def wait_for(predicate, seconds=10):
    deadline = monotonic() + seconds
    while monotonic() < deadline:
        value = predicate()
        if value:
            return value
        sleep(.1)
    return None


def fixture_window(process):
    for hwnd in windows.handles():
        if windows.window_pid(hwnd) == process.pid and windows.user.IsWindowVisible(hwnd):
            text = ct.create_unicode_buffer(128)
            if windows.user.GetWindowTextW(hwnd, text, len(text)) and text.value == "OneClick QA owned crash fixture":
                return hwnd
    return None


def retry_after_crash():
    code = """
import sys
sys.path.insert(0, sys.argv[1])
from PySide6.QtWidgets import QApplication, QLabel
app = QApplication([])
window = QLabel("OneClick QA owned crash fixture")
window.setWindowTitle("OneClick QA owned crash fixture")
window.resize(270, 60)
window.show()
app.exec()
"""
    process = subprocess.Popen([sys._base_executable, "-c", code, str(Path(sys.prefix) / "Lib" / "site-packages")],
                               creationflags=subprocess.CREATE_NO_WINDOW,
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        hwnd = wait_for(lambda: fixture_window(process))
        assert hwnd and windows.claim(hwnd, 0x4372A)
        assert windows.owned(hwnd, process.pid, 0x4372A)
        # Deliberately stop only the subprocess created here, to exercise stale HWND handling.
        process.kill()
        process.wait(timeout=4)
        assert wait_for(lambda: not windows.owned(hwnd, process.pid, 0x4372A), 3)
        return True
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=4)


def check_startup_registry():
    key = r"Software\OneClick.QA." + uuid4().hex
    try:
        with patch.object(autostart, "KEY", key):
            assert not autostart.autostart_enabled()
            autostart.set_autostart(True)
            assert autostart.autostart_enabled()
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as reg:
                value, kind = winreg.QueryValueEx(reg, autostart.NAME)
                assert kind == winreg.REG_SZ and "OneClick.vbs" in value and "/startup" in value
            autostart.set_autostart(False)
            assert not autostart.autostart_enabled()
        return True
    finally:
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)
        except FileNotFoundError:
            pass


def check_slow_page(directory):
    arrived, release = Event(), Event()

    class Slow(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/delayed":
                self.send_error(404)
                return
            arrived.set()
            if release.wait(15):
                self.send_response(204)
                self.end_headers()

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Slow)
    worker = Thread(target=server.serve_forever, kwargs={"poll_interval": .1}, daemon=True)
    worker.start()
    try:
        task = scene({"name": "缓慢加载测试", "resources": [
            {"type": "web", "url": f"http://127.0.0.1:{server.server_port}/delayed"},
        ]})
        result = run_task(task, directory, None, Event(), browser_preference="chrome")[0]
        assert result.requested and result.redirected and arrived.wait(5)
        assert not release.is_set() and "网页可访问性" in result.summary()
        return True
    finally:
        release.set()
        server.shutdown()
        server.server_close()
        worker.join()


def run(output):
    pages = TestPages()
    try:
        with TemporaryDirectory(prefix="OneClick-system-QA-", ignore_cleanup_errors=True) as temp:
            directory = Path(temp)
            pdf = directory / f"OneClick-QA-{uuid4().hex[:8]}.pdf"
            pdf.write_bytes(pdf_bytes())
            task = scene({"name": "文件、网页和教学页 · QA", "resources": [
                {"type": "file", "path": str(pdf)}, {"type": "web", "url": pages.url("problem")},
                {"type": "chat", "url": pages.url("chat")},
            ]})
            results = run_task(task, directory, None, Event(), browser_preference="chrome")
            assert len(results) == 3 and all(item.requested for item in results)
            assert wait_for(lambda: len(pages.received) >= 2, 5), [entry.summary() for entry in results]
            proof = {"genericScenario": {"pdfShellRequest": results[0].requested,
                                         "syntheticPagesReached": len(pages.received)},
                     "slowTargetDidNotImplyLoadedContent": check_slow_page(directory),
                     "ownedWindowClaimInvalidAfterProcessCrash": retry_after_crash(),
                     "currentUserStartupToggleInIsolatedKey": check_startup_registry()}
            output.mkdir(parents=True, exist_ok=True)
            atomic_json(output / "windows-system.json", proof)
            print(proof, flush=True)
    finally:
        pages.close()


if __name__ == "__main__":
    run(Path(sys.argv[1]))
