"""Double-click OneClick.vbs to run the Windows launcher."""

import os
from pathlib import Path
import sys

from PySide6.QtCore import QLockFile
from PySide6.QtWidgets import QApplication, QMessageBox

from oneclick.storage import Store
from oneclick.bridge import Bridge
from oneclick.ui import Launcher


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("OneClick")
    directory = Path(os.environ["LOCALAPPDATA"]) / "OneClick"
    try:
        directory.mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(directory / "instance.lock"))
        lock.setStaleLockTime(0)
        if not lock.tryLock(0):
            if lock.error() == QLockFile.LockError.LockFailedError:
                if "--startup" not in sys.argv:
                    QMessageBox.information(None, "OneClick", "OneClick 已在运行，可使用桌面悬浮入口。")
                return 0
            raise OSError("Unable to lock data directory")
        store = Store(directory)
        try:
            bridge = Bridge(directory)
        except OSError:
            bridge = None
        launcher = Launcher(store, bridge, register_shortcuts=True)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        QMessageBox.warning(None, "OneClick", "无法读取或写入本地配置。请检查 OneClick 数据目录。")
        return 1
    launcher.retired.connect(app.quit)
    launcher.show()
    try:
        return app.exec()
    finally:
        if bridge:
            bridge.close()
        lock.unlock()


if __name__ == "__main__":
    sys.exit(main())
