"""Compact editors for arbitrary resource lists and explicit capture review."""

from copy import deepcopy
from pathlib import Path
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout,
    QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton, QSpinBox, QVBoxLayout,
)

from .storage import MAX_POSITION, TYPES, WEB_TYPES, resource, scene
from . import windows
from .layout_ui import SplitEditor
from .themes import ICON_LABELS


def plain(text=""):
    item = QLabel(text)
    item.setTextFormat(Qt.TextFormat.PlainText)
    item.setWordWrap(True)
    return item


def buttons(dialog, save):
    box = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
    box.button(QDialogButtonBox.StandardButton.Save).setText("保存")
    box.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
    box.accepted.connect(save)
    box.rejected.connect(dialog.reject)
    return box


def describe(item):
    if item.get("name"):
        return item["name"]
    if item["type"] in WEB_TYPES:
        from urllib.parse import urlsplit
        return urlsplit(item["url"]).hostname or TYPES[item["type"]]
    return Path(item.get("file") or item.get("path") or item.get("project") or "").name


class ResourceEditor(QDialog):
    def __init__(self, parent, kind, item=None):
        super().__init__(parent)
        self.kind = kind
        self.item = item or {}
        self.value = None
        self.setWindowTitle(TYPES[kind])
        self.setMinimumWidth(445)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        layout.addLayout(form)
        self.name = QLineEdit(self.item.get("name", ""))
        self.name.setPlaceholderText("可选")
        form.addRow("资源名称", self.name)
        self.fields = {}
        if kind in WEB_TYPES:
            self.add_field(form, "网址", "url")
        elif kind == "code":
            self.add_field(form, "项目目录", "project", "folder")
            self.add_field(form, "代码文件", "file", "file")
            for key, title in (("line", "行"), ("column", "列")):
                number = QSpinBox()
                number.setRange(1, MAX_POSITION)
                number.setValue(self.item.get(key, 1))
                self.fields[key] = number
                form.addRow(title, number)
        else:
            self.add_field(form, "路径", "path", kind)
        self.error = plain()
        self.error.setObjectName("error")
        layout.addWidget(self.error)
        layout.addWidget(buttons(self, self.save))

    def add_field(self, form, label, key, chooser=None):
        field = QLineEdit(self.item.get(key, ""))
        self.fields[key] = field
        if chooser:
            row = QHBoxLayout()
            row.addWidget(field, 1)
            pick = QPushButton("浏览")
            pick.clicked.connect(lambda: self.pick(field, chooser))
            row.addWidget(pick)
            form.addRow(label, row)
        else:
            field.setPlaceholderText("https://")
            form.addRow(label, field)

    def pick(self, field, kind):
        if kind == "folder":
            path = QFileDialog.getExistingDirectory(self, "选择文件夹", field.text())
        else:
            filter_ = "应用程序 (*.exe)" if kind == "app" else "所有文件 (*)"
            path, _ = QFileDialog.getOpenFileName(self, "选择文件", "", filter_)
        if path:
            field.setText(path)

    def save(self):
        values = dict(id=self.item.get("id"), type=self.kind, name=self.name.text())
        values.update({key: field.value() if isinstance(field, QSpinBox) else field.text()
                       for key, field in self.fields.items()})
        try:
            self.value = resource(values, check_paths=True)
        except (ValueError, OSError) as error:
            self.error.setText(str(error) if isinstance(error, ValueError) else "无法访问指定路径。")
            return
        self.accept()


class SceneEditor(QDialog):
    def __init__(self, parent, task=None, captured=None, captured_state=None):
        super().__init__(parent)
        self.task = task or {}
        self.items = deepcopy(self.task.get("resources", [])) + (captured or [])
        self.captured_state = captured_state or {}
        self.value = None
        self.setWindowTitle("编辑学习场景" if task else "添加学习场景")
        self.setMinimumWidth(460)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        recommendation = ""
        if captured:
            first = captured[0]
            current = (captured_state or {}).get(first["id"], {})
            recommendation = (current.get("title") or describe(first))[:60]
        self.name = QLineEdit(self.task.get("name", recommendation))
        self.name.setMaxLength(60)
        self.name.setPlaceholderText("例如：今日算法练习")
        form.addRow("场景名称", self.name)
        self.icon = QComboBox()
        for key, title in ICON_LABELS.items():
            self.icon.addItem(title, key)
        self.icon.setCurrentIndex(self.icon.findData(self.task.get("icon", "auto")))
        form.addRow("图标", self.icon)
        layout.addLayout(form)
        self.resources = QListWidget()
        self.resources.itemDoubleClicked.connect(self.edit)
        layout.addWidget(self.resources)
        row = QHBoxLayout()
        for title, callback in (("添加资源", self.add), ("修改", self.edit), ("移除", self.remove),
                                ("上移", lambda: self.move_item(-1)), ("下移", lambda: self.move_item(1))):
            action = QPushButton(title)
            action.clicked.connect(callback)
            row.addWidget(action)
        layout.addLayout(row)
        config = self.task.get("devices", {}).get("windows", {})
        self.split_options = config.get("split")
        self.track = QCheckBox("自动保存学习进度")
        self.track.setChecked(config.get("tracking", not self.task))
        self.split = QCheckBox("打开时自动分屏")
        self.split.setChecked(config.get("layout", "split") == "split")
        layout.addWidget(self.track)
        layout.addWidget(self.split)
        preview = QPushButton("预览与调整分屏")
        preview.clicked.connect(self.edit_split)
        layout.addWidget(preview)
        self.error = plain()
        self.error.setObjectName("error")
        layout.addWidget(self.error)
        layout.addWidget(buttons(self, self.save))
        self.refresh()

    def edit_split(self):
        config = {"layout": "split" if self.split.isChecked() else "none", "split": self.split_options}
        editor = SplitEditor(self, self.items, config, describe)
        if editor.exec() == QDialog.DialogCode.Accepted:
            self.split.setChecked(editor.result_config["layout"] == "split")
            self.split_options = editor.result_config["split"]

    def refresh(self, row=0):
        self.resources.clear()
        for item in self.items:
            self.resources.addItem(f"{TYPES[item['type']]} · {describe(item)}")
        if self.items:
            self.resources.setCurrentRow(max(0, min(row, len(self.items) - 1)))

    def add(self):
        selected, ok = QInputDialog.getItem(self, "添加资源", "类型", list(TYPES.values()), 0, False)
        if ok:
            kind = next(key for key, text in TYPES.items() if text == selected)
            editor = ResourceEditor(self, kind)
            if editor.exec() == QDialog.DialogCode.Accepted:
                self.items.append(editor.value)
                self.refresh(len(self.items) - 1)

    def edit(self):
        index = self.resources.currentRow()
        if index < 0:
            return
        original = self.items[index]
        editor = ResourceEditor(self, original["type"], original)
        if editor.exec() == QDialog.DialogCode.Accepted:
            edited = editor.value
            identity_key = {"web": "url", "chat": "url", "code": "project"}.get(original["type"])
            if identity_key and original[identity_key] != edited[identity_key]:
                # An explicit change of original target invalidates the old extension binding.
                edited = resource(edited | {"id": None})
            self.items[index] = edited
            self.refresh(index)

    def remove(self):
        index = self.resources.currentRow()
        if index >= 0:
            self.items.pop(index)
            self.refresh(index)

    def move_item(self, offset):
        index = self.resources.currentRow()
        other = index + offset
        if index >= 0 and 0 <= other < len(self.items):
            self.items[index], self.items[other] = self.items[other], self.items[index]
            self.refresh(other)

    def save(self):
        original = {item["id"]: item for item in self.task.get("resources", [])}
        old = self.task.get("checkpoint", {})
        retained = {item["id"] for item in self.items if original.get(item["id"]) == item}
        recorded = {key: value for key, value in old.get("resources", {}).items() if key in retained}
        recorded.update(self.captured_state)
        try:
            self.value = scene(self.task | {
                "name": self.name.text(), "icon": self.icon.currentData(), "resources": self.items,
                "devices": self.task.get("devices", {}) | {"windows": {"tracking": self.track.isChecked(),
                    "layout": "split" if self.split.isChecked() else "none", "split": self.split_options}},
                "checkpoint": {"resources": recorded, "layout": old.get("layout", {})},
            })
        except (KeyError, TypeError, ValueError) as error:
            self.error.setText(str(error))
            return
        self.accept()


class CaptureDialog(QDialog):
    def __init__(self, parent, previews, tasks):
        super().__init__(parent)
        self.previews = previews
        self.value = None
        self.setWindowTitle("捕获当前场景")
        self.setMinimumSize(520, 400)
        layout = QVBoxLayout(self)
        layout.addWidget(plain("已授权的网页或编辑器会自动出现。仅有窗口标题的条目可保存为应用入口；网址或行列也能手动补充。"))
        self.target = QComboBox()
        self.target.addItem("保存为新任务", None)
        for task in tasks:
            self.target.addItem("更新 " + task["name"], task["id"])
        layout.addWidget(self.target)
        self.list = QListWidget()
        layout.addWidget(self.list, 1)
        refresh = QPushButton("刷新可捕获资源")
        refresh.clicked.connect(self.refresh)
        layout.addWidget(refresh)
        self.error = plain()
        self.error.setObjectName("error")
        layout.addWidget(self.error)
        layout.addWidget(buttons(self, self.save))
        self.refresh()

    def add_check(self, text, data):
        row = QListWidgetItem(text)
        row.setData(Qt.ItemDataRole.UserRole, data)
        row.setFlags(row.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        row.setCheckState(Qt.CheckState.Unchecked)
        self.list.addItem(row)

    def refresh(self):
        marked = {self.list.item(index).text() for index in range(self.list.count())
                  if self.list.item(index).checkState() == Qt.CheckState.Checked}
        self.list.clear()
        for event in self.previews():
            state = event["state"]
            name = state.get("title") or describe({"type": event["type"], **state})
            self.add_check(f"已捕获 {TYPES[event['type']]} · {name}", ("snapshot", event))
        for hwnd, pid, title in windows.visible_scene_windows(os.getpid(), int(self.winId())):
            self.add_check(f"窗口标题 · {title}", ("window", hwnd, pid))
        for index in range(self.list.count()):
            row = self.list.item(index)
            if row.text() in marked:
                row.setCheckState(Qt.CheckState.Checked)

    def save(self):
        chosen = []
        checkpoints = {}
        for index in range(self.list.count()):
            row = self.list.item(index)
            if row.checkState() != Qt.CheckState.Checked:
                continue
            mode, *data = row.data(Qt.ItemDataRole.UserRole)
            try:
                if mode == "snapshot":
                    event = data[0]
                    item = resource({"type": event["type"], **event["state"]})
                    checkpoints[item["id"]] = event["state"]
                else:
                    hwnd, pid = data
                    path = windows.process_path(pid) if windows.window_pid(hwnd) == pid else None
                    if not path:
                        raise ValueError
                    item = resource({"type": "app", "path": path}, check_paths=True)
                chosen.append(item)
            except (ValueError, TypeError, OSError):
                self.error.setText("有选中的窗口无法取得可用资源。请取消该项，再手动补充。")
                return
        if not chosen:
            self.error.setText("请至少选择一项。")
            return
        self.value = (self.target.currentData(), chosen, checkpoints)
        self.accept()
