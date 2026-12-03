"""Render the three themes and check native Windows shortcut delivery on test data."""

import ctypes as ct
from ctypes import wintypes as w
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from PySide6.QtCore import QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from oneclick import windows
from oneclick.bridge import Bridge
from oneclick.scene_ui import CaptureDialog
from oneclick.settings_ui import Settings, code_cli
from oneclick.storage import Store, atomic_json, now
from oneclick.themes import THEMES, sheet
from oneclick.ui import Launcher


QA_KEYS = {"panel":"Ctrl+Alt+F8", "capture":"Ctrl+Alt+F9", "save":"Ctrl+Alt+F10"}


def keypress(key):
    # The QA launcher first verifies ownership of every combination at RegisterHotKey.
    # Actual Windows input produces WM_HOTKEY; no event is posted directly to the app.
    send = windows.user.keybd_event
    send.argtypes = [w.BYTE, w.BYTE, w.DWORD, ct.c_size_t]
    for item in (0x11, 0x12, key):
        send(item, 0, 0, 0)
    for item in (key, 0x12, 0x11):
        send(item, 0, 2, 0)


def snap_widget(widget, file):
    QApplication.processEvents()
    QTest.qWait(170)
    assert widget.grab().save(str(file))


def run(output, capture_only=False):
    output.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    with TemporaryDirectory(prefix="OneClick-ui3-") as temp:
        directory = Path(temp)
        bridge = Bridge(directory, 0)
        window = None
        try:
            store = Store(directory)
            web, code = store.tasks
            web["name"] = "算法练习"
            web["last_used"] = now()
            web["checkpoint"]["resources"][web["resources"][0]["id"]] = {
                "url":"https://example.test/two-sum", "title":"两数之和 · 继续上次阅读",
            }
            code["name"] = "源码阅读"
            code["checkpoint"]["resources"][code["resources"][0]["id"]] = {
                "project":code["resources"][0]["project"], "file":"sample_b.py", "line":8, "column":12,
            }
            store.save(tasks=[web, code], appearance={"hotkeys":QA_KEYS})
            window = Launcher(store, bridge, register_shortcuts=not capture_only)
            window.setWindowTitle("OneClick Stage 3 UI QA")
            window.show()
            app.processEvents()
            proof = {"qtDpr":window.devicePixelRatioF(), "themes":list(THEMES)}
            if not capture_only:
                assert window.hotkeys.installed == QA_KEYS
                assert window.hotkeys.apply(QA_KEYS | {"capture":QA_KEYS["panel"]})
                assert window.hotkeys.installed == QA_KEYS
                held = windows.user.RegisterHotKey(None, 0x4799, 0x4003, 0x7a)
                assert held
                try:
                    assert window.hotkeys.apply(QA_KEYS | {"capture":"Ctrl+Alt+F11"})
                    assert window.hotkeys.installed == QA_KEYS
                finally:
                    windows.user.UnregisterHotKey(None, 0x4799)
                proof["nativeConflictPreservedOldKeys"] = True
                keypress(0x77)
                QTest.qWait(200)
                assert window.expanded, "Native panel shortcut not delivered"
                captured = []
                def dismiss_capture():
                    dialog = QApplication.activeModalWidget()
                    if isinstance(dialog, CaptureDialog):
                        captured.append(True)
                        dialog.reject()
                QTimer.singleShot(350, dismiss_capture)
                keypress(0x78)
                QTest.qWait(520)
                assert captured and bridge.capture
                keypress(0x79)
                QTest.qWait(220)
                assert bridge.request and bridge.request["task"] == web["id"]
                proof["nativeHotkeys"] = ["panel", "capture", "save"]
                for suffix, fullscreen in (("normal", False), ("fullscreen", True)):
                    fixture = QWidget()
                    fixture.resize(240, 120)
                    fixture.setWindowTitle("OneClick QA foreground fixture")
                    if fullscreen:
                        fixture.showFullScreen()
                    else:
                        fixture.show()
                    fixture.raise_()
                    fixture.activateWindow()
                    QTest.qWait(200)
                    actual = windows.user.GetForegroundWindow() == int(fixture.winId())
                    proof[suffix] = windows.fullscreen_on_monitor(int(window.winId())) if actual else None
                    fixture.close()
                assert proof["normal"] is not True
                assert proof["fullscreen"] is not False
            if not window.expanded:
                window.toggle()
            window.status.hide()
            window.reposition()
            for theme in THEMES:
                window.appearance = store.appearance | {"theme":theme}
                window.setStyleSheet(sheet(theme))
                snap_widget(window, output / f"{theme}.png")
            dialog = Settings(window, window.appearance, connection_tab=True)
            dialog.show()
            snap_widget(dialog, output / "settings-connections.png")
            dialog.close()
            assert code_cli(), "VS Code installer path unavailable"
            atomic_json(output / "ui-stage3.json", proof)
            print(proof, flush=True)
        finally:
            if window:
                window.close()
            bridge.close()


if __name__ == "__main__":
    run(Path(sys.argv[1]), "--capture-only" in sys.argv[2:])
