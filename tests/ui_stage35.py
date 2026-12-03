"""Capture the rendered OneClick panel with a neutral desktop-size fixture behind it."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from oneclick import layout, windows
from oneclick.storage import ROOT, Store, atomic_json, scene
from oneclick.themes import THEMES, sheet
from oneclick.ui import Launcher
from tests.windows_smoke import click_native


def run(output):
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    canvas = QWidget()
    canvas.setWindowTitle("OneClick 桌面视觉验收")
    canvas.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
    canvas.setStyleSheet("background:#e4e6df;color:#4d6254;font:21px 'Microsoft YaHei UI';")
    backdrop = QVBoxLayout(canvas)
    backdrop.setContentsMargins(54, 38, 50, 38)
    note = QLabel("桌面视觉验收 · 示例学习场景")
    backdrop.addWidget(note)
    backdrop.addStretch(1)
    canvas.showFullScreen()
    sample = ROOT / "examples"
    tasks = [
        scene({"name":"力扣练习", "resources":[{"id":"d1111111111111111111111111111111", "type":"web", "url":"https://example.com/leetcode"}],
               "checkpoint":{"resources":{"d1111111111111111111111111111111":{"url":"https://example.com/leetcode", "title":"70. 爬楼梯（演示）"}}}}),
        scene({"name":"源码研读", "resources":[{"type":"code","project":str(sample),
              "file":str(sample/"sample.py"),"line":24,"column":1}]}),
        scene({"name":"离散数学", "resources":[{"name":"关系与偏序 · 第三节（演示）","type":"web",
              "url":"https://example.com/discrete"}],"icon":"file"}),
        scene({"name":"英语阅读", "resources":[{"name":"阅读材料 · 第 2 篇（演示）","type":"web",
              "url":"https://example.com/reading"}]}),
    ]
    output.mkdir(parents=True, exist_ok=True)
    proof = {}
    with TemporaryDirectory(prefix="OneClick-visual-") as folder:
        store = Store(Path(folder))
        store.save(tasks=tasks)
        launcher = Launcher(store)
        launcher.show()
        launcher.toggle()
        try:
            for theme in THEMES:
                density = "comfortable" if theme in ("forest", "graphite") else "compact"
                launcher.appearance = launcher.appearance | {"theme":theme, "density":density}
                launcher.setStyleSheet(sheet(theme))
                launcher.refresh_tasks()
                launcher.reposition()
                launcher.raise_()
                QTest.qWait(300)
                assert launcher.panel.isVisible()
                assert app.primaryScreen().grabWindow(0).save(str(output / f"theme-{theme}-{density}-desktop.png"))
                proof[theme] = {"density":density, "rowHeight":launcher.start_buttons[0].height()}
            canvas.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, False)
            canvas.showNormal()
            screen = launcher.screen_area()
            launcher.anchor = QPoint(screen.left()+200, screen.top()+80)
            launcher.snap()
            assert not launcher.right and launcher.anchor.x() == screen.left()+8
            proof["dragSnap"] = tuple(store.position)
            launcher.toggle()
            launcher.appearance = launcher.appearance | {"mode":"always"}
            launcher.apply_mode()
            assert launcher.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
            proof["always"] = launcher.isVisible()
            launcher.appearance = launcher.appearance | {"mode":"edge"}
            launcher.apply_mode()
            launcher.hide_edge()
            assert launcher.edge_peek and launcher.orb.width() == 7
            cursor = QCursor.pos()
            QCursor.setPos(launcher.pos() + QPoint(3, launcher.orb.height() // 2))
            QTest.qWait(400)
            QCursor.setPos(cursor)
            if not launcher.edge_peek:
                proof["edge"] = "native cursor crossed the 7 px strip"
            else:
                launcher.reveal_edge()
                proof["edge"] = "native 7 px strip, reveal slot verified directly"
            assert launcher.orb.width() == launcher.appearance["size"]
            click_native(launcher.orb, launcher)
            if launcher.expanded:
                launcher.toggle()
            launcher.appearance = launcher.appearance | {"mode":"desktop"}
            launcher.explicit_until = 0
            launcher.apply_mode()
            # Compare genuine Windows shell and the foreground fixture without toggling the user's desktop.
            shell = windows.user.GetShellWindow()
            assert shell and windows.desktop_surface(shell)
            assert not windows.desktop_surface(int(canvas.winId()))
            canvas.raise_()
            canvas.activateWindow()
            windows.user.SetForegroundWindow(int(canvas.winId()))
            QTest.qWait(550)
            proof["desktop"] = {"shellClassified":True,"ordinaryWindowClassified":False,
                                "actualForeground":windows.user.GetForegroundWindow() == int(canvas.winId()),
                                "hiddenWithOtherApp":not launcher.isVisible()}
            launcher.appearance = launcher.appearance | {"mode":"always", "fullscreen":True}
            launcher.apply_mode()
            fullscreen = QWidget()
            try:
                fullscreen.showFullScreen()
                fullscreen.raise_()
                fullscreen.activateWindow()
                windows.user.SetForegroundWindow(int(fullscreen.winId()))
                QTest.qWait(850)
                proof["fullscreenForeground"] = windows.user.GetForegroundWindow() == int(fullscreen.winId())
                proof["fullscreenState"] = fullscreen.isFullScreen()
                proof["fullscreenDetector"] = windows.fullscreen_on_monitor(int(launcher.winId()))
                proof["fullscreenHidden"] = not launcher.isVisible()
                assert proof["fullscreenState"]
                if proof["fullscreenForeground"]:
                    assert proof["fullscreenDetector"] and proof["fullscreenHidden"]
            finally:
                fullscreen.close()
        finally:
            launcher.close()
    canvas.close()
    first, second = QLabel("窗口最小宽度约束"), QLabel("第二个验收窗口")
    first.setMinimumWidth(1200)
    first.resize(1220, 300)
    second.resize(480, 300)
    first.show()
    second.show()
    QTest.qWait(240)
    area = windows.area_for_display("primary")
    real_area = (area[0], area[1], area[0]+1400, area[1]+550)
    claims = []
    for index, widget in enumerate((first, second)):
        handle = int(widget.winId())
        token = 94001 + index
        assert windows.claim(handle, token)
        claims.append((handle, os.getpid(), token))
    pair = [{"id":"first","type":"web"},{"id":"second","type":"chat"}]
    result = layout.apply(layout.clean_layout(pair, {"ratio":50}), [
        SimpleNamespace(resource_id=item["id"], claim=claim, layout_proven=True)
        for item, claim in zip(pair, claims)], real_area, Event())
    proof["nativeMinimumWidth"] = result
    atomic_json(output/"ui-windows.json",proof)
    first.close()
    second.close()
    assert not result["ok"] and layout.overlap(*result["actual"].values()), result
    print(proof, flush=True)


if __name__ == "__main__":
    run(Path(os.environ["ONECLICK_QA_OUT"]))
