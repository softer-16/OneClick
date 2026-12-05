"""Exercise the real Windows setting and preview controls with a temporary store."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtCore import QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QTabWidget

from oneclick.portable import load_file
from oneclick.portable_ui import TransferPreview
from oneclick.settings_ui import Settings
from oneclick.storage import ROOT, Store
from oneclick.ui import Launcher


def run(output):
    app = QApplication([])
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as directory:
        folder = Path(directory)
        store = Store(folder)
        launcher = Launcher(store)
        settings = Settings(launcher, store.appearance)
        settings.show()
        tabs = settings.findChild(QTabWidget)
        index = next(i for i in range(tabs.count()) if tabs.tabText(i) == "跨设备")
        QTest.mouseClick(tabs.tabBar(), Qt.MouseButton.LeftButton, pos=tabs.tabBar().tabRect(index).center())
        assert tabs.currentIndex() == index
        controls = {button.text():button for button in tabs.currentWidget().findChildren(QPushButton)}
        errors = []

        def select_preview(importing):
            window = app.activeModalWidget()
            if not isinstance(window, TransferPreview):
                errors.append("TransferPreview did not open")
                if window:
                    window.reject()
                return
            _, row, candidate, links = window.rows[0]
            if row.checkState(0) != Qt.CheckState.Unchecked:
                errors.append("Privacy selections were pre-checked")
            row.setCheckState(0, Qt.CheckState.Checked)
            if not importing and links:
                links[0][1].setCheckState(0, Qt.CheckState.Checked)
            window.grab().save(str(output / ("windows-import.png" if importing else "windows-export.png")))
            if importing and not candidate:
                errors.append("The first import was not launchable")
            window.accept()

        exported = folder / "exported.json"
        with patch("oneclick.portable_ui.QFileDialog.getSaveFileName", return_value=(str(exported), "")):
            QTimer.singleShot(150, lambda: select_preview(False))
            QTest.mouseClick(controls["导出便携场景"], Qt.MouseButton.LeftButton)
        assert not errors, errors
        data = load_file(exported)
        assert len(data["tasks"]) == 1
        assert "link" in data["tasks"][0]["resources"][0]
        assert "link" not in data["tasks"][0]["resources"][1]

        source = ROOT / "examples" / "portable.json"
        before = len(store.tasks)
        with patch("oneclick.portable_ui.QFileDialog.getOpenFileName", return_value=(str(source), "")):
            QTimer.singleShot(150, lambda: select_preview(True))
            QTest.mouseClick(controls["导入便携场景"], Qt.MouseButton.LeftButton)
        assert not errors, errors
        assert len(store.tasks) == before + 1
        assert len(list(folder.glob("settings.before-portable-*.json"))) == 1
        settings.close()
        launcher.close()
    print("Windows settings: verified privacy preview, file export, selective import and rollback snapshot.")


if __name__ == "__main__":
    run(Path(os.environ["ONECLICK_QA_OUT"]))
