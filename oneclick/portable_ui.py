"""Preview and confirm a local portable transfer from Settings."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog, QHeaderView, QLabel,
                               QMessageBox, QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from .portable import commit_import, load_file, plan_import, project, suggested_link, write_file
from .storage import TYPES

CHECKED = Qt.CheckState.Checked


class TransferPreview(QDialog):
    def __init__(self, parent, rows, importing):
        super().__init__(parent)
        self.setWindowTitle("预览导入" if importing else "预览便携导出")
        self.resize(680, 420)
        self.rows = []
        layout = QVBoxLayout(self)
        text = ("选择要新增的场景。现有同 ID 场景保留，写入前会保存本机备份。"
                if importing else "选择要携带的任务和公开网址。请核查任务名称；本机地址、私人对话和设备配置留在此设备。")
        info = QLabel(text)
        info.setWordWrap(True)
        layout.addWidget(info)
        tree = QTreeWidget(self)
        tree.setHeaderLabels(["场景 / 资源", "预览"])
        tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(tree)
        for task, note, candidate in rows:
            parent_item = QTreeWidgetItem(tree, [task["name"], note])
            entries = []
            if not importing or candidate:
                parent_item.setCheckState(0, Qt.CheckState.Unchecked)
            if importing:
                for item in task["resources"]:
                    QTreeWidgetItem(parent_item, [TYPES[item["role"]], item.get("link", "未携带地址")])
            else:
                for item in task["resources"]:
                    value = suggested_link(task, item)
                    node = QTreeWidgetItem(parent_item, [TYPES[item["type"]], value or "仅携带资源用途"])
                    if value:
                        node.setCheckState(0, Qt.CheckState.Unchecked)
                        entries.append((item["id"], node))
            self.rows.append((task, parent_item, candidate, entries))
        tree.expandAll()
        controls = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        controls.button(QDialogButtonBox.StandardButton.Ok).setText("确认导入" if importing else "继续保存")
        controls.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        controls.accepted.connect(self.accept)
        controls.rejected.connect(self.reject)
        layout.addWidget(controls)

    def additions(self):
        return [candidate for _, row, candidate, _ in self.rows
                if candidate and row.checkState(0) == CHECKED]

    def exports(self):
        return [(task, {key for key, node in entries if node.checkState(0) == CHECKED})
                for task, row, _, entries in self.rows if row.checkState(0) == CHECKED]


def export_tasks(parent, store):
    preview = TransferPreview(parent, [(task, "", None) for task in store.tasks], importing=False)
    if preview.exec() != QDialog.DialogCode.Accepted or not preview.exports():
        return "请选择要导出的场景。"
    try:
        bundle = project(preview.exports())
        target, _ = QFileDialog.getSaveFileName(parent, "保存便携场景", "oneclick-scenes.json", "JSON (*.json)")
        if target:
            write_file(Path(target), bundle)
            return f"已保存 {len(bundle['tasks'])} 个便携场景。"
    except (OSError, ValueError) as error:
        QMessageBox.warning(parent, "导出失败", str(error))
    return ""


def import_tasks(parent, progress):
    source, _ = QFileDialog.getOpenFileName(parent, "选择便携场景文件", "", "JSON (*.json)")
    if not source:
        return ""
    try:
        store = progress.store
        preview = TransferPreview(parent, plan_import(load_file(source), store.tasks), importing=True)
        if preview.exec() != QDialog.DialogCode.Accepted or not preview.additions():
            return "没有选择可导入的新场景。"
        known = {item["id"] for item in store.tasks}
        additions = [task for task in preview.additions() if task["id"] not in known]
        progress.flush()
        if not commit_import(store, additions):
            return "所选场景已存在。"
        progress.publish()
        progress.changed.emit()
        return f"已导入 {len(additions)} 个场景，并保存了本机备份。"
    except (OSError, ValueError) as error:
        QMessageBox.warning(parent, "导入失败", str(error))
        return ""
