"""The floating launcher and its local task editor."""

from threading import Event

from PySide6.QtCore import QPoint, QThread, QTimer, Qt, Signal
from PySide6.QtGui import QActionGroup, QGuiApplication
from PySide6.QtWidgets import (
    QApplication, QBoxLayout, QCheckBox, QDialog, QFrame, QHBoxLayout, QInputDialog, QLabel, QLayout,
    QMenu, QMessageBox, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from . import windows
from .launch import run_task
from .storage import TYPES, WEB_TYPES, checkpoint_state
from .scene_ui import CaptureDialog, ResourceEditor, SceneEditor, describe
from .progress import Progress
from .autostart import autostart_enabled, set_autostart


STYLE = """
QWidget { color:#242132; font: 13px 'Microsoft YaHei UI'; }
QFrame#panel, QDialog, QMenu {
    background:#fcfbfe; border:1px solid #ded9ea; border-radius:15px;
}
QLabel#heading { font: bold 19px 'Segoe UI'; }
QLabel#secondary { color:#615b72; font-size:12px; }
QLabel#status { background:#eeeaf6; border-radius:9px; padding:8px; color:#403850; }
QLabel#error { color:#9e2944; }
QFrame#task { background:#fff; border:1px solid #e9e4f0; border-radius:10px; }
QPushButton {
    background:#f0edf6; border:1px solid transparent; border-radius:8px; padding:5px 10px;
}
QPushButton:hover { background:#e5ddf2; }
QPushButton:focus { border-color:#695784; }
QPushButton:disabled { color:#777083; background:#edebf2; }
QPushButton#primary, QPushButton#orb {
    background:#514365; color:#fff; font-weight:bold;
}
QPushButton#primary:hover, QPushButton#orb:hover { background:#665381; }
QPushButton#orb { border-radius:16px; padding:0; font: bold 22px 'Segoe UI'; }
QLineEdit, QComboBox, QSpinBox {
    background:#fff; border:1px solid #d9d1e5; border-radius:7px; padding:5px;
    min-height:19px; selection-background-color:#6d568b;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus { border-color:#6d568b; }
QScrollArea { border:none; background:transparent; }
QMenu::item { padding:6px 18px; }
QMenu::item:selected { background:#e8e1f1; color:#242132; }
"""

SIZE = 48
GAP = 9
MARGIN = 8


def label(text="", role=""):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(role)
    return widget


class Orb(QPushButton):
    moved = Signal(QPoint)
    dropped = Signal()

    def __init__(self):
        super().__init__("↗")
        self.setObjectName("orb")
        self.setFixedSize(SIZE, SIZE)
        self.setAccessibleName("展开或收起 OneClick")
        self.setToolTip("OneClick · 点击展开，拖动可移动")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start = None
        self.dragging = False

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.start = event.globalPosition().toPoint()
            self.dragging = False
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.start is None:
            return super().mouseMoveEvent(event)
        current = event.globalPosition().toPoint()
        delta = current - self.start
        if self.dragging or delta.manhattanLength() >= QApplication.startDragDistance():
            self.dragging = True
            self.setDown(False)
            self.start = current
            self.moved.emit(delta)
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.start = None
            if self.dragging:
                self.dragging = False
                self.setDown(False)
                self.dropped.emit()
                event.accept()
                return
        super().mouseReleaseEvent(event)


class LaunchThread(QThread):
    completed = Signal(object)

    def __init__(self, task, directory, area, remembered, browser, parent):
        super().__init__(parent)
        self.task, self.directory, self.area = task, directory, area
        self.remembered = remembered
        self.browser = browser
        self.cancelled = Event()

    def run(self):
        try:
            resources = run_task(self.task, self.directory, self.area, self.cancelled, self.remembered, self.browser)
        except Exception:
            # Unexpected platform errors should not leak commands, paths or URLs in the UI.
            resources = None
        self.completed.emit(resources)


class Launcher(QWidget):
    retired = Signal()

    def __init__(self, store, bridge=None):
        super().__init__()
        self.store = store
        self.progress = Progress(store, bridge, self)
        self.worker = None
        self.exiting = False
        self.expanded = False
        self.setWindowTitle("OneClick")
        self.setWindowFlags(self.flags(store.topmost))
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(STYLE)

        self.strip = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self.strip.setContentsMargins(0, 0, 0, 0)
        self.strip.setSpacing(GAP)
        self.strip.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)
        self.panel = QFrame()
        self.panel.setObjectName("panel")
        self.panel.setFixedWidth(342)
        self.strip.addWidget(self.panel, alignment=Qt.AlignmentFlag.AlignTop)
        self.orb = Orb()
        self.strip.addWidget(self.orb, alignment=Qt.AlignmentFlag.AlignTop)
        self.orb.clicked.connect(self.toggle)
        self.orb.moved.connect(self.drag)
        self.orb.dropped.connect(self.snap)
        self.orb.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.orb.customContextMenuRequested.connect(self.menu)

        panel = QVBoxLayout(self.panel)
        panel.setContentsMargins(14, 12, 14, 12)
        panel.setSpacing(10)
        header = QHBoxLayout()
        header.addWidget(label("OneClick", "heading"))
        header.addStretch(1)
        add = QPushButton("＋ 新建任务")
        add.setObjectName("primary")
        add.clicked.connect(lambda: self.edit_task())
        header.addWidget(add)
        panel.addLayout(header)
        actions = QHBoxLayout()
        self.resume = QPushButton("继续上次")
        self.resume.clicked.connect(self.resume_latest)
        actions.addWidget(self.resume)
        capture = QPushButton("捕获当前场景")
        capture.clicked.connect(self.capture_scene)
        actions.addWidget(capture)
        panel.addLayout(actions)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.viewport().setAutoFillBackground(False)
        panel.addWidget(self.scroll)
        self.status = label("", "status")
        self.status.setWordWrap(True)
        self.status.hide()
        panel.addWidget(self.status)
        self.details = label("", "secondary")
        self.details.setWordWrap(True)
        self.details.hide()
        self.details_button = QPushButton("详细结果")
        self.details_button.setCheckable(True)
        self.details_button.toggled.connect(self.toggle_details)
        self.details_button.hide()
        panel.addWidget(self.details_button)
        panel.addWidget(self.details)
        footer = QHBoxLayout()
        self.pin = QCheckBox("保持置顶")
        self.pin.setChecked(store.topmost)
        self.pin.toggled.connect(self.set_topmost)
        footer.addWidget(self.pin)
        footer.addStretch(1)
        settings = QPushButton("设置")
        settings.clicked.connect(lambda: self.settings_menu(settings.mapToGlobal(settings.rect().bottomLeft())))
        footer.addWidget(settings)
        quit_button = QPushButton("退出")
        quit_button.clicked.connect(self.close)
        footer.addWidget(quit_button)
        panel.addLayout(footer)

        self.toast = label("", "status")
        self.toast.setWindowFlags(
            Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.toast.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.toast.setStyleSheet(STYLE)
        self.toast_timer = QTimer(self, singleShot=True)
        self.toast_timer.timeout.connect(self.toast.hide)

        screen = QGuiApplication.primaryScreen().availableGeometry()
        self.anchor = (QPoint(*store.position) if store.position else
                       QPoint(screen.right() - SIZE - MARGIN, screen.top() + screen.height() // 3))
        self.right = True
        self.progress.changed.connect(self.refresh_tasks)
        self.progress.message.connect(self.set_status)
        self.refresh_tasks()
        self.panel.hide()
        self.snap(persist=False)
        for display in QGuiApplication.screens():
            display.availableGeometryChanged.connect(self.recheck_position)
        QGuiApplication.instance().screenRemoved.connect(self.recheck_position)

    def recheck_position(self, _change):
        self.snap(persist=False)

    @staticmethod
    def flags(topmost):
        flags = Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
        return flags | Qt.WindowType.WindowStaysOnTopHint if topmost else flags

    def screen_area(self):
        screen = QGuiApplication.screenAt(self.anchor + QPoint(SIZE // 2, SIZE // 2))
        return (screen or QGuiApplication.primaryScreen()).availableGeometry()

    def reposition(self):
        visible_panel = self.expanded and self.panel.isVisibleTo(self)
        self.strip.setDirection(QBoxLayout.Direction.LeftToRight if self.right
                                else QBoxLayout.Direction.RightToLeft)
        self.strip.activate()
        area = self.screen_area()
        x = self.anchor.x() - (self.panel.width() + GAP if visible_panel and self.right else 0)
        y = self.anchor.y()
        if visible_panel:
            y = min(y, area.bottom() - self.height() + 1 - MARGIN)
        self.move(max(area.left(), x), max(area.top(), y))

    def toggle(self):
        self.expanded = not self.expanded
        self.toast.hide()
        self.panel.setVisible(self.expanded)
        self.reposition()

    def drag(self, delta):
        self.anchor += delta
        self.reposition()

    def snap(self, persist=True):
        area = self.screen_area()
        self.right = self.anchor.x() + SIZE // 2 >= area.center().x()
        x = area.right() - SIZE + 1 - MARGIN if self.right else area.left() + MARGIN
        y = max(area.top() + MARGIN, min(self.anchor.y(), area.bottom() - SIZE + 1 - MARGIN))
        self.anchor = QPoint(x, y)
        self.reposition()
        if persist:
            self.persist(position=[x, y])

    def set_topmost(self, value):
        if not self.persist(topmost=value):
            self.pin.blockSignals(True)
            self.pin.setChecked(self.store.topmost)
            self.pin.blockSignals(False)
            return
        self.setWindowFlags(self.flags(value))
        self.show()
        self.reposition()

    def menu(self, point):
        menu = QMenu(self)
        toggle = menu.addAction("收起任务" if self.expanded else "展开任务")
        toggle.triggered.connect(self.toggle)
        pin = menu.addAction("保持置顶")
        pin.setCheckable(True)
        pin.setChecked(self.pin.isChecked())
        pin.toggled.connect(self.pin.setChecked)
        menu.addSeparator()
        menu.addAction("退出", self.close)
        menu.addAction("设置", lambda: self.settings_menu(self.orb.mapToGlobal(point)))
        menu.exec(self.orb.mapToGlobal(point))

    def persist(self, **changes):
        try:
            self.store.save(**changes)
            self.progress.publish()
            return True
        except OSError:
            QMessageBox.warning(self, "保存失败", "无法写入 OneClick 本地配置。已有配置保持原状。")
            return False

    def ordered_tasks(self):
        return sorted(self.store.tasks, key=lambda task: task["last_used"] or "", reverse=True)

    def resume_latest(self):
        latest = next((task for task in self.ordered_tasks() if task["last_used"]), None)
        if latest:
            self.start_task(latest)

    def refresh_tasks(self):
        body = QWidget()
        rows = QVBoxLayout(body)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(6)
        self.start_buttons = []
        self.resume.setEnabled(self.worker is None and any(task["last_used"] for task in self.store.tasks))
        for task in self.ordered_tasks():
            card = QFrame()
            card.setObjectName("task")
            card.setFixedHeight(57)
            row = QHBoxLayout(card)
            row.setContentsMargins(4, 3, 4, 3)
            states = task["checkpoint"]["resources"]
            code = next((state for state in states.values() if "line" in state), None)
            summary = (f"{describe({'type': 'code', **code})} · {code['line']}:{code['column']}" if code else
                       f"{len(states)} 项已保存断点" if states else
                       f"{len(task['resources'])} 项资源")
            start = QPushButton(f"{task['name'].replace('&', '&&')}\n{summary.replace('&', '&&')}")
            start.setStyleSheet("text-align:left; padding:5px 8px;")
            start.setSizePolicy(QSizePolicy.Policy.Ignored,
                                start.sizePolicy().verticalPolicy())
            start.setMaximumHeight(51)
            start.setAccessibleName("启动 " + task["name"])
            start.setEnabled(self.worker is None)
            start.clicked.connect(lambda _checked=False, selected=task: self.start_task(selected))
            self.start_buttons.append(start)
            row.addWidget(start, 1)
            more = QPushButton("…")
            more.setAccessibleName("管理 " + task["name"])
            menu = QMenu(more)
            menu.addAction("保存当前进度", lambda task_id=task["id"]: self.progress.manual(task_id))
            menu.addAction("补录断点", lambda task_id=task["id"]: self.enter_progress(task_id))
            menu.addAction("修改", lambda selected=task: self.edit_task(selected))
            menu.addAction("删除", lambda selected=task: self.delete_task(selected))
            more.setMenu(menu)
            row.addWidget(more)
            rows.addWidget(card)
        if not self.store.tasks:
            rows.addWidget(label("新建任务或捕获当前场景。", "secondary"))
        rows.addStretch()
        self.scroll.setWidget(body)
        self.scroll.setFixedHeight(max(40, min(245, len(self.store.tasks) * 63 - 6)))

    def edit_task(self, task=None, captured=None, captured_state=None):
        editor = SceneEditor(self, task, captured, captured_state)
        if editor.exec() == QDialog.DialogCode.Accepted:
            tasks = self.store.tasks
            updated = ([editor.value if item["id"] == task["id"] else item for item in tasks]
                       if task else [*tasks, editor.value])
            if self.persist(tasks=updated):
                self.refresh_tasks()
                self.reposition()

    def capture_scene(self):
        dialog = CaptureDialog(self, self.progress.recent_previews, self.store.tasks)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            task_id, items, states = dialog.value
            self.edit_task(self.progress.task(task_id), items, states)

    def enter_progress(self, task_id):
        task = self.progress.task(task_id)
        items = [item for item in task["resources"] if item["type"] in WEB_TYPES | {"code"}]
        if not items:
            self.set_status("该任务没有可以补录断点的网页或源码。")
            return
        labels = [f"{index + 1}. {describe(item)}" for index, item in enumerate(items)]
        label_text, confirmed = QInputDialog.getItem(self, "补录断点", "选择资源", labels, 0, False)
        if not confirmed:
            return
        item = items[labels.index(label_text)]
        checkpoint = task["checkpoint"]
        states = checkpoint["resources"]
        editor = ResourceEditor(self, item["type"], item | states.get(item["id"], {}))
        if editor.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            state = checkpoint_state(item["type"], editor.value)
        except ValueError as error:
            self.set_status(str(error))
            return
        if item["type"] == "code" and state["project"] != item["project"]:
            self.set_status("源码断点须属于原项目。可在「修改」中更换项目。")
            return
        updated = task | {"checkpoint": checkpoint | {"resources": states | {item["id"]: state}}}
        if self.progress.save_task(updated):
            self.set_status("已保存补录的断点，初始资源配置已保留。")
    def settings_menu(self, position):
        menu = QMenu(self)
        autostart = menu.addAction("登录 Windows 时启动")
        autostart.setCheckable(True)
        try:
            autostart.setChecked(autostart_enabled())
        except OSError:
            autostart.setEnabled(False)
        autostart.toggled.connect(self.update_autostart)
        browser_menu = menu.addMenu("网页打开方式")
        group = QActionGroup(browser_menu)
        for key, text in (("chrome", "优先使用 Google Chrome"), ("system", "跟随系统默认浏览器")):
            choice = browser_menu.addAction(text)
            choice.setCheckable(True)
            choice.setChecked(key == self.store.browser)
            group.addAction(choice)
            choice.triggered.connect(lambda checked, selected=key: self.persist(browser=selected))
        pairing = menu.addAction("复制浏览器扩展配对码")
        pairing.setEnabled(self.progress.bridge is not None)
        pairing.triggered.connect(self.copy_pairing)
        menu.exec(position)

    def copy_pairing(self):
        if self.progress.bridge:
            QApplication.clipboard().setText(self.progress.bridge.pairing)
            self.set_status("配对码已复制，请粘贴到 OneClick 浏览器扩展。")

    def update_autostart(self, enable):
        try:
            set_autostart(enable)
        except OSError:
            self.set_status("无法更新当前用户的启动项。")

    def delete_task(self, task):
        response = QMessageBox.question(
            self, "删除任务", "删除这项 OneClick 任务？对应的资源和文件会保留。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
        )
        if response == QMessageBox.StandardButton.Yes:
            if self.persist(tasks=[item for item in self.store.tasks if item["id"] != task["id"]]):
                self.refresh_tasks()
                self.reposition()

    def toggle_details(self, visible):
        self.details.setVisible(visible)
        self.reposition()

    def set_status(self, text):
        self.status.setText(text)
        self.status.show()
        self.orb.setToolTip(text)
        self.reposition()

    def start_task(self, task):
        if self.worker is not None:
            self.set_status("任务正在启动，请等待本次结果。")
            return
        area = windows.work_area(int(self.winId()))
        self.details_button.setChecked(False)
        self.details_button.hide()
        self.worker = LaunchThread(task, self.store.directory, area, self.progress.claims.get(task['id'], {}), self.store.browser, self)
        self.progress.used(task['id'])
        self.resume.setEnabled(False)
        self.worker.completed.connect(self.show_result)
        self.worker.finished.connect(self.after_launch)
        for button in self.start_buttons:
            button.setEnabled(False)
        if self.expanded:
            self.toggle()
        self.set_status("正在启动并确认任务窗口…")
        self.orb.setText("…")
        self.worker.start()

    def show_result(self, resources):
        if self.exiting:
            return
        if resources is None:
            headline = "启动检测中断，请检查已打开的资源"
            details = headline
        else:
            self.progress.remember(self.worker.task["id"], resources)
            reused = sum(entry.reused for entry in resources)
            requested = sum(entry.requested for entry in resources)
            placed = sum(entry.layout for entry in resources)
            headline = f"已提交 {requested} 项 · 沿用 {reused} 项"
            if placed:
                headline += f" · 排布 {placed} 个窗口"
            if requested + reused < len(resources):
                headline += " · 部分资源未启动"
            details = "\n\n".join(resource.summary() for resource in resources)
        self.set_status(headline)
        self.details.setText(details)
        self.details_button.show()
        self.orb.setText("↗")
        if not self.expanded:
            self.toast.setText(headline)
            self.toast.adjustSize()
            area = self.screen_area()
            x = self.anchor.x() - self.toast.width() - GAP if self.right else self.anchor.x() + SIZE + GAP
            self.toast.move(max(area.left(), x), self.anchor.y() + 7)
            self.toast.show()
            self.toast_timer.start(4600)

    def after_launch(self):
        self.worker.deleteLater()
        self.worker = None
        self.refresh_tasks()
        if self.exiting:
            self.close()

    def closeEvent(self, event):
        self.toast.hide()
        if self.worker is not None:
            self.exiting = True
            self.worker.cancelled.set()
            self.hide()
            event.ignore()
        else:
            event.accept()
            self.progress.close()
            self.retired.emit()
