"""Per-scene layout controls and a lightweight side-by-side preview."""

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QLabel, QWidget)

from . import windows
from .layout import RATIOS, clean_layout, planned
from .themes import PALETTES


class SplitPreview(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.cells = []
        self.theme = parent.parent().appearance.get("theme", "paper") if hasattr(parent.parent(), "appearance") else "paper"

    def minimumSizeHint(self):
        return QSize(240, 86)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        text, _, _, surface, border, _, _, _, _ = PALETTES[self.theme]
        backdrop = QRectF(1, 1, self.width() - 2, self.height() - 2)
        painter.setPen(QColor(border))
        painter.setBrush(QColor(surface))
        painter.drawRoundedRect(backdrop, 9, 9)
        if not self.cells:
            painter.setPen(QColor(text))
            painter.drawText(backdrop, Qt.AlignmentFlag.AlignCenter, "添加两个主要资源后，可预览分屏")
            return
        for fraction, title in self.cells:
            x, y, w, h = fraction
            rect = QRectF(7 + x * (self.width() - 14), 7 + y * (self.height() - 14),
                          w * (self.width() - 14), h * (self.height() - 14)).adjusted(2, 2, -2, -2)
            painter.setBrush(QColor(PALETTES[self.theme][2]))
            painter.setPen(QColor(border))
            painter.drawRoundedRect(rect, 6, 6)
            painter.setPen(QColor(text))
            label = painter.fontMetrics().elidedText(title, Qt.TextElideMode.ElideRight, max(12,int(rect.width()-8)))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)


class SplitEditor(QDialog):
    def __init__(self, parent, items, config, title_for):
        super().__init__(parent)
        self.items = items
        self.result_config = None
        self.original = clean_layout(items, config.get("split"))
        self.setWindowTitle("学习场景分屏")
        self.resize(414, 300)
        form = QFormLayout(self)
        self.enabled = QCheckBox("打开场景时自动分屏")
        self.enabled.setChecked(config.get("layout", "split") == "split")
        form.addRow(self.enabled)
        self.primary, self.secondary = QComboBox(), QComboBox()
        self.titles = {item["id"]: title_for(item) for item in items}
        for combo, label, index in ((self.primary, "主要资料", 0), (self.secondary, "第二个窗口", 1)):
            for item in items:
                combo.addItem(self.titles[item["id"]], item["id"])
            current = self.original["pair"]
            combo.setCurrentIndex(combo.findData(current[index]) if len(current) > index else -1)
            form.addRow(label, combo)
        self.display = QComboBox()
        self.display.addItem("主显示器", "primary")
        for name, _, _ in windows.displays():
            self.display.addItem(name.replace("\\\\.\\DISPLAY", "显示器 "), name)
        device = self.original["monitor"]
        if self.display.findData(device) < 0:
            self.display.addItem("原显示器暂不可用", device)
        self.display.setCurrentIndex(self.display.findData(device))
        form.addRow("打开到", self.display)
        self.ratio = QComboBox()
        for ratio in RATIOS:
            self.ratio.addItem(f"{ratio}:{100-ratio}", ratio)
        if self.original["custom"]:
            self.ratio.addItem("已保存的自定义位置", "custom")
        self.ratio.setCurrentIndex(self.ratio.findData("custom" if self.original["custom"] else self.original["ratio"]))
        form.addRow("左右比例", self.ratio)
        self.swap = QCheckBox("交换左右")
        self.swap.setChecked(self.original["swapped"])
        form.addRow(self.swap)
        self.preview = SplitPreview(self)
        form.addRow(self.preview)
        self.error = QLabel()
        self.error.setObjectName("error")
        form.addRow(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("保存")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        for combo in (self.primary, self.secondary, self.ratio, self.display):
            combo.currentIndexChanged.connect(self.refresh)
        self.swap.toggled.connect(self.refresh)
        self.enabled.toggled.connect(self.refresh)
        self.refresh()

    def chosen(self):
        return [self.primary.currentData(), self.secondary.currentData()]

    def preset(self):
        pair = self.chosen()
        ratio = self.ratio.currentData()
        return clean_layout(self.items, {"pair":pair, "ratio":ratio, "monitor":self.display.currentData(),
                           "swapped":self.swap.isChecked(),
                           "custom":self.original["custom"] if ratio == "custom" else None})

    def refresh(self):
        pair = self.chosen()
        bounds = planned(self.preset(), (0, 0, 1000, 1000)) if self.enabled.isChecked() and None not in pair and pair[0] != pair[1] else {}
        self.preview.cells = [(tuple(value / 1000 for value in rect), self.titles[key]) for key, rect in bounds.items()]
        self.preview.update()

    def save(self):
        first, second = self.chosen()
        if self.enabled.isChecked() and len(self.items) > 1 and (not first or not second or first == second):
            self.error.setText("请选择两个不同的窗口。")
            return
        self.result_config = {"layout":"split" if self.enabled.isChecked() else "none", "split":self.preset()}
        self.accept()
