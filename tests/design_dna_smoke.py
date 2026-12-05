"""Render and inspect each OneClick theme and density with isolated data."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontInfo
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QWidget

from oneclick.storage import Store, scene
from oneclick.themes import DENSITIES, PALETTES, THEMES, badge, sheet
from oneclick.ui import Launcher, TaskText


def luminance(color):
    values = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in values]
    return sum(v * weight for v, weight in zip(linear, (.2126, .7152, .0722)))


def contrast(first, second):
    low, high = sorted(map(luminance, (first, second)))
    return (high + .05) / (low + .05)


def run(output):
    app = QApplication([])
    output.mkdir(parents=True, exist_ok=True)
    backdrop = QWidget()
    backdrop.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
    backdrop.setStyleSheet("background:#E4E6DF;color:#37493D;font:15px 'Microsoft YaHei UI';")
    note = QLabel("OneClick 实机验收 · 示例场景", backdrop)
    note.move(44, 36)
    note.adjustSize()
    backdrop.showFullScreen()
    proof = {}
    try:
        with TemporaryDirectory(prefix="OneClick-DesignDNA-") as temp:
            store = Store(Path(temp))
            web = scene({"name":"算法练习", "resources":[{"type":"web","url":"https://example.org/algorithm"},
                         {"type":"chat","url":"https://example.org/tutor"}]})
            web["checkpoint"]["resources"][web["resources"][0]["id"]] = {
                "url":"https://example.org/algorithm/next", "title":"二分查找 · 边界条件（示例）",
            }
            code = scene({"name":"源码阅读", "resources":[{
                "type":"code","project":temp,"file":"supporting_module_with_a_long_name_for_editor_checks.py",
                "line":1,"column":1,
            }]})
            code["checkpoint"]["resources"][code["resources"][0]["id"]] = {
                "project":temp, "file":"segment_tree_with_lazy_propagation_for_query_and_assignment.py",
                "line":128, "column":1,
            }
            media = scene({"name":"离散数学", "resources":[{"type":"file","path":str(Path(temp) / "图论讲义.pdf")}]})
            store.save(tasks=[web, code, media], appearance=store.appearance | {"theme":"forest","density":"compact"})
            store = Store(Path(temp))
            assert (store.appearance["theme"], store.appearance["density"]) == ("forest", "compact")
            launcher = Launcher(store)
            launcher.show()
            launcher.toggle()
            try:
                for theme in THEMES:
                    fg, muted, panel, surface, _, hover, accent, solid, button = PALETTES[theme]
                    pairs = [(ink, bg) for ink in (fg, muted, accent) for bg in (panel, surface, hover)]
                    pairs += [(solid, button)] + [badge(theme, kind) for kind in ("web","code","file","chat","folder","app")]
                    contrast_min = min(contrast(*pair) for pair in pairs)
                    assert contrast_min >= 4.5, (theme, contrast_min)
                    for density in DENSITIES:
                        launcher.appearance = store.appearance | {"theme":theme,"density":density}
                        launcher.setStyleSheet(sheet(theme))
                        launcher.refresh_tasks()
                        launcher.reposition()
                        launcher.raise_()
                        QTest.qWait(180)
                        assert launcher.panel.isVisible()
                        first, second, _ = launcher.start_buttons
                        summary = second.findChild(TaskText, "taskSummary")
                        assert summary.text().endswith("第 128 行")
                        elided = summary.fontMetrics().elidedText(summary.text(), summary.elide, summary.width())
                        assert "…" in elided and "128 行" in elided, elided
                        assert summary.palette().color(summary.foregroundRole()).name() == muted.lower()
                        assert launcher.findChild(QWidget, "addScene").parent().objectName() == "taskTools"
                        meta = first.findChild(TaskText, "taskMeta")
                        assert bool(meta) == (density == "comfortable")
                        if meta:
                            assert meta.text().endswith("60:40 分屏")
                            assert meta.geometry().bottom() < first.height()
                        first.setFocus()
                        QTest.keyClick(first, Qt.Key.Key_Tab)
                        assert launcher.focusWidget() is second
                        font = QFontInfo(summary.font()).family()
                        assert launcher.panel.grab().save(str(output / f"{theme}-{density}-panel.png"))
                        proof[f"{theme}/{density}"] = {
                            "minimumContrast":round(contrast_min, 2), "font":font,
                            "elidedText":elided, "rowHeight":first.height(), "keyboardFocus":True,
                        }
                        if (theme, density) == ("rose", "comfortable"):
                            second.clearFocus()
                            QTest.qWait(130)
                            screen = app.primaryScreen()
                            assert screen.grabWindow(0).save(str(output / "Rose-舒适-完整桌面-原始.png"))
                            proof["desktop"] = {"screen":[screen.size().width(),screen.size().height()],
                                                "dpr":screen.devicePixelRatio()}
                store.save(appearance=store.appearance | {"theme":"rose","density":"comfortable"})
                reloaded = Store(Path(temp))
                assert (reloaded.appearance["theme"], reloaded.appearance["density"]) == ("rose", "comfortable")
            finally:
                launcher.close()
    finally:
        backdrop.close()
    (output / "design-dna.json").write_text(json.dumps(proof, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Rendered {len(THEMES) * len(DENSITIES)} theme/density pairs; verified focus, contrast and persistence.")


if __name__ == "__main__":
    run(Path(os.environ["ONECLICK_QA_OUT"]))
