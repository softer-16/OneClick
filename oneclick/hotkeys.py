"""Windows global hotkeys, with transactional changes and collision feedback."""

import ctypes as ct
from ctypes import wintypes as w

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication, Qt, QTimer
from PySide6.QtGui import QKeySequence

from .windows import user

DEFAULTS = {"panel": "Ctrl+Alt+Space", "capture": "Ctrl+Alt+K", "save": "Ctrl+Alt+S"}
COMMANDS = {"panel": "唤出或收起面板", "capture": "捕获当前场景", "save": "保存当前任务进度"}
user.RegisterHotKey.argtypes = [w.HWND, ct.c_int, w.UINT, w.UINT]
user.UnregisterHotKey.argtypes = [w.HWND, ct.c_int]


def virtual_key(text):
    sequence = QKeySequence.fromString(text, QKeySequence.SequenceFormat.PortableText)
    if sequence.count() != 1:
        raise ValueError("请填写单组组合键")
    key = sequence[0]
    mods = key.keyboardModifiers()
    flags = 0x4000
    for qt, win in ((Qt.KeyboardModifier.ShiftModifier, 4), (Qt.KeyboardModifier.ControlModifier, 2),
                    (Qt.KeyboardModifier.AltModifier, 1)):
        if mods & qt:
            flags |= win
    if not flags & 3 or mods & Qt.KeyboardModifier.MetaModifier:
        raise ValueError("快捷键需使用 Ctrl 或 Alt")
    char = key.key().value
    if Qt.Key.Key_F1 <= key.key() <= Qt.Key.Key_F11:
        char = 0x70 + char - Qt.Key.Key_F1.value
    elif not (0x30 <= char <= 0x39 or 0x41 <= char <= 0x5A or char == 0x20):
        raise ValueError("主键请用字母、数字、空格或 F1–F11")
    return flags, char


class Hotkeys(QAbstractNativeEventFilter):
    def __init__(self, callbacks):
        super().__init__()
        self.callbacks = callbacks
        self.ids = {key: 0x4731 + index for index, key in enumerate(COMMANDS)}
        self.installed = {}
        self.app = QCoreApplication.instance()
        self.app.installNativeEventFilter(self)

    def apply(self, choices, allow_partial=False):
        previous = self.installed.copy()
        try:
            decoded = {key: virtual_key(choices[key]) for key in COMMANDS if choices.get(key)}
        except ValueError as error:
            return str(error)
        if len(set(decoded.values())) != len(decoded):
            return "三项操作不能使用同一组合键。"
        self.clear()
        errors = []
        for key, (mods, code) in decoded.items():
            if user.RegisterHotKey(None, self.ids[key], mods, code):
                self.installed[key] = choices[key]
            else:
                errors.append(f"{COMMANDS[key]}的快捷键 {choices[key]} 被占用")
        if errors and not allow_partial:
            self.clear()
            self.apply(previous, allow_partial=True)
        return "；".join(errors)

    def nativeEventFilter(self, _kind, message):
        info = w.MSG.from_address(int(message))
        if info.message == 0x0312:
            for action, ident in self.ids.items():
                if action in self.installed and info.wParam == ident:
                    QTimer.singleShot(0, self.callbacks[action])
                    return True, 0
        return False, 0

    def clear(self):
        for key in self.installed:
            user.UnregisterHotKey(None, self.ids[key])
        self.installed.clear()

    def close(self):
        self.clear()
        self.app.removeNativeEventFilter(self)
