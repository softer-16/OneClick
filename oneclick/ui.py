"""The floating launcher and its local task editor."""

from html import escape
from pathlib import Path
from threading import Event
from time import monotonic
from urllib.parse import urlsplit

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QRectF, QPropertyAnimation, QThread, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication, QBoxLayout, QDialog, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QInputDialog, QLabel, QLayout,
    QMenu, QMessageBox, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from . import windows
from .launch import run_task
from .storage import TYPES, WEB_TYPES, checkpoint_state
from .scene_ui import CaptureDialog, ResourceEditor, SceneEditor, describe
from .progress import Progress
from .autostart import autostart_enabled, set_autostart
from .hotkeys import Hotkeys
from .settings_ui import Settings
from .layout_ui import SplitEditor
from .themes import EDGE_WIDTH, MAX_LIST_HEIGHT, PANEL_PADDING, PANEL_WIDTH, ROW_HEIGHTS, badge, sheet


SIZE = 48
GAP = 9
MARGIN = 8


def label(text="", role=""):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(role)
    return widget


class TaskText(QLabel):
    def __init__(self, text, role, elide=Qt.TextElideMode.ElideRight):
        super().__init__(text)
        self.setObjectName(role)
        self.elide = elide
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setPen(self.palette().color(self.foregroundRole()))
        area = self.contentsRect()
        line = self.fontMetrics().elidedText(self.text(), self.elide, area.width())
        painter.drawText(area, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, line)


class TaskIcon(QWidget):
    paths = {
        "web": (((4,5),(4,15),(14,15),(14,10)), ((8,4),(15,4),(15,10)), ((8,11),(15,4))),
        "code": (((6,5),(2,9),(6,13)), ((12,5),(16,9),(12,13)), ((10,4),(8,14))),
        "file": (((4,2),(10,2),(14,6),(14,16),(4,16),(4,2)), ((10,2),(10,6),(14,6)),
                 ((7,9),(11,9)), ((7,12),(11,12))),
        "chat": (((3,4),(15,4),(15,12),(8,12),(4,15),(4,12),(3,12),(3,4)), ((6,8),(12,8))),
        "folder": (((2,5),(7,5),(9,7),(16,7),(16,14),(2,14),(2,5)),),
        "app": (((2,3),(16,3),(16,15),(2,15),(2,3)), ((2,7),(16,7))),
    }

    def __init__(self, kind, theme):
        super().__init__()
        self.kind = kind
        self.background, self.ink = map(QColor, badge(theme, kind))
        self.setFixedSize(32, 32)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self.background)
        painter.drawRoundedRect(QRectF(self.rect()), 7, 7)
        painter.translate(7, 7)
        painter.setPen(QPen(self.ink, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                            Qt.PenJoinStyle.RoundJoin))
        for path in self.paths[self.kind]:
            painter.drawPolyline([QPointF(x, y) for x, y in path])


class Orb(QPushButton):
    moved = Signal(QPoint)
    dropped = Signal()
    entered = Signal()

    def __init__(self):
        super().__init__("↗")
        self.setObjectName("orb")
        self.setFixedSize(SIZE, SIZE)
        self.setAccessibleName("展开或收起 OneClick")
        self.setToolTip("OneClick · 点击展开，拖动可移动")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start = None
        self.dragging = False

    def enterEvent(self, event):
        self.entered.emit()
        super().enterEvent(event)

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

    def __init__(self, task, directory, area, remembered, browser, parent, bridge=None):
        super().__init__(parent)
        self.task, self.directory, self.area = task, directory, area
        self.remembered = remembered
        self.browser = browser
        self.bridge = bridge
        self.cancelled = Event()

    def run(self):
        try:
            resources = run_task(self.task, self.directory, self.area, self.cancelled, self.remembered, self.browser, self.bridge)
        except Exception:
            # Unexpected platform errors should not leak commands, paths or URLs in the UI.
            resources = None
        self.completed.emit(resources)


class Launcher(QWidget):
    retired = Signal()

    def __init__(self, store, bridge=None, register_shortcuts=False):
        super().__init__()
        self.store = store
        self.appearance = store.appearance
        self.hidden_for_fullscreen = False
        self.edge_peek = False
        self.mode = self.appearance["mode"] or ("always" if store.topmost else "legacy")
        self.hotkeys = None
        self.progress = Progress(store, bridge, self)
        self.worker = None
        self.exiting = False
        self.expanded = False
        self.setWindowTitle("OneClick")
        self.setWindowFlags(self.flags(self.mode in ('always', 'edge')))
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(sheet(self.appearance['theme']))

        self.strip = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self.strip.setContentsMargins(0, 0, 0, 0)
        self.strip.setSpacing(GAP)
        self.strip.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)
        self.panel = QFrame()
        self.panel.setObjectName("panel")
        self.panel.setFixedWidth(PANEL_WIDTH)
        self.strip.addWidget(self.panel, alignment=Qt.AlignmentFlag.AlignTop)
        self.orb = Orb()
        self.orb.setFixedSize(self.appearance["size"], self.appearance["size"])
        self.fade = QGraphicsOpacityEffect(self.panel)
        self.fade.setOpacity(1.0)
        self.panel.setGraphicsEffect(self.fade)
        self.animation = QPropertyAnimation(self.fade, b"opacity", self)
        self.animation.setDuration(135)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.strip.addWidget(self.orb, alignment=Qt.AlignmentFlag.AlignTop)
        self.orb.clicked.connect(self.toggle)
        self.orb.moved.connect(self.drag)
        self.orb.dropped.connect(self.snap)
        self.orb.entered.connect(self.reveal_edge)
        self.orb.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.orb.customContextMenuRequested.connect(self.menu)

        panel = QVBoxLayout(self.panel)
        panel.setContentsMargins(PANEL_PADDING, 10, PANEL_PADDING, 11)
        panel.setSpacing(7)
        header = QHBoxLayout()
        header.addWidget(label("OneClick", "heading"))
        header.addStretch()
        settings = QPushButton("设置")
        settings.setObjectName("secondaryAction")
        settings.clicked.connect(self.settings_menu)
        header.addWidget(settings)
        panel.addLayout(header)
        panel.addWidget(label("学习场景", "sectionHeading"))
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.viewport().setAutoFillBackground(False)
        panel.addWidget(self.scroll)
        self.status = label("", "status")
        self.status.setWordWrap(True)
        self.status.hide()
        panel.addWidget(self.status)
        self.fix_button = QPushButton("查看分屏设置")
        self.fix_button.setObjectName("secondaryAction")
        self.fix_button.clicked.connect(self.open_failed_layout)
        self.fix_button.hide()
        self.failed_task = None
        self.failed_layout = False
        panel.addWidget(self.fix_button)
        add = QPushButton("＋ 添加学习场景")
        add.setObjectName("addScene")
        add_menu = QMenu(add)
        add_menu.addAction("保存我正在做的事情", self.capture_scene)
        add_menu.addAction("手动创建学习场景", lambda: self.edit_task())
        add.setMenu(add_menu)
        tools = QFrame()
        tools.setObjectName("taskTools")
        tool_row = QHBoxLayout(tools)
        tool_row.setContentsMargins(3, 2, 3, 2)
        tool_row.addWidget(add)
        panel.addWidget(tools)

        self.toast = label("", "status")
        self.toast.setWindowFlags(
            Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.toast.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.toast.setStyleSheet(sheet(self.appearance['theme']))
        self.toast_timer = QTimer(self, singleShot=True)
        self.toast_timer.timeout.connect(self.toast.hide)
        self.status_timer = QTimer(self, singleShot=True)
        self.status_timer.timeout.connect(self.clear_status)
        self.explicit_until = 0.0

        screen = QGuiApplication.primaryScreen().availableGeometry()
        self.anchor = (QPoint(*store.position) if store.position else
                       QPoint(screen.right() - self.orb.width() - MARGIN, screen.top() + screen.height() // 3))
        self.right = True
        self.progress.changed.connect(self.refresh_tasks)
        self.progress.message.connect(self.set_status)
        self.refresh_tasks()
        self.panel.hide()
        self.snap(persist=False)
        for display in QGuiApplication.screens():
            display.availableGeometryChanged.connect(self.recheck_position)
        QGuiApplication.instance().screenRemoved.connect(self.recheck_position)
        QGuiApplication.instance().screenAdded.connect(self.screen_added)
        self.visibility_timer = QTimer(self, interval=400)
        self.visibility_timer.timeout.connect(self.check_visibility)
        self.visibility_timer.start()
        self.edge_timer = QTimer(self, interval=620, singleShot=True)
        self.edge_timer.timeout.connect(self.hide_edge)
        self.setWindowOpacity(self.appearance["opacity"] / 100)
        self.hide_edge()
        if register_shortcuts:
            self.hotkeys = Hotkeys({"panel": self.toggle, "capture": self.capture_scene, "save": self.save_active})
            issue = self.hotkeys.apply(self.appearance["hotkeys"], allow_partial=True)
            if issue:
                self.set_status(issue)

    def screen_added(self, screen):
        screen.availableGeometryChanged.connect(self.recheck_position)
        self.snap(persist=False)

    def check_visibility(self):
        if self.exiting or QApplication.activeModalWidget():
            return
        hwnd = int(self.winId())
        full = self.appearance["fullscreen"] and windows.fullscreen_on_monitor(hwnd)
        foreground = windows.user.GetForegroundWindow()
        desktop_hidden = (self.mode == "desktop" and monotonic() >= self.explicit_until
                          and not windows.desktop_surface(foreground)
                          and foreground != hwnd)
        hidden = full or desktop_hidden
        if hidden and self.isVisible():
            if self.expanded:
                self.expanded = False
                self.panel.hide()
                self.reposition()
            self.toast.hide()
            self.hide()
        elif not hidden and self.hidden_for_fullscreen:
            self.show()
        self.hidden_for_fullscreen = hidden
        if self.mode == "edge" and not self.expanded and not self.edge_peek and not self.edge_timer.isActive():
            if not self.geometry().contains(QCursor.pos()):
                self.edge_timer.start()

    def reveal_edge(self):
        self.edge_timer.stop()
        if self.edge_peek:
            self.edge_peek = False
            self.update_orb()

    def hide_edge(self):
        if self.mode == "edge" and not self.expanded and not self.orb.dragging:
            if self.geometry().contains(QCursor.pos()):
                return
            self.edge_peek = True
            self.update_orb()

    def update_orb(self):
        size = self.appearance["size"]
        self.orb.setFixedSize(EDGE_WIDTH if self.edge_peek else size, size)
        self.orb.setProperty("peek", self.edge_peek)
        self.orb.setText("" if self.edge_peek else "↗")
        self.orb.style().unpolish(self.orb)
        self.orb.style().polish(self.orb)
        self.reposition()

    def save_active(self):
        active = self.progress.active
        recent = next((task["id"] for task in self.ordered_tasks() if task["last_used"]), None)
        if active or recent:
            self.progress.manual(active or recent)
        else:
            self.set_status("先启动一项任务，再保存进度。")

    def recheck_position(self, _change):
        self.snap(persist=False)

    @staticmethod
    def flags(topmost):
        flags = Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
        return flags | Qt.WindowType.WindowStaysOnTopHint if topmost else flags

    def screen_area(self):
        screen = QGuiApplication.screenAt(self.anchor + QPoint(self.appearance['size'] // 2, self.appearance['size'] // 2))
        return (screen or QGuiApplication.primaryScreen()).availableGeometry()

    def reposition(self):
        visible_panel = self.expanded and self.panel.isVisibleTo(self)
        self.strip.setDirection(QBoxLayout.Direction.LeftToRight if self.right
                                else QBoxLayout.Direction.RightToLeft)
        self.strip.activate()
        self.adjustSize()
        area = self.screen_area()
        x = self.anchor.x() - (self.panel.width() + GAP if visible_panel and self.right else 0)
        y = self.anchor.y()
        if visible_panel:
            y = min(y, area.bottom() - self.height() + 1 - MARGIN)
        if self.edge_peek and not visible_panel:
            x = area.right() - EDGE_WIDTH + 1 if self.right else area.left()
        self.move(max(area.left(), x), max(area.top(), y))

    def toggle(self):
        self.explicit_until = monotonic() + 8
        self.reveal_edge()
        if self.hidden_for_fullscreen:
            self.hidden_for_fullscreen = False
            self.show()
        self.expanded = not self.expanded
        self.setWindowOpacity(1.0 if self.expanded else self.appearance["opacity"] / 100)
        self.animation.stop()
        if self.expanded:
            self.animation.setStartValue(.67)
            self.animation.setEndValue(1.0)
            self.animation.start()
        self.toast.hide()
        self.panel.setVisible(self.expanded)
        self.reposition()

    def drag(self, delta):
        self.anchor += delta
        self.reposition()

    def snap(self, persist=True):
        area = self.screen_area()
        side = self.appearance["edge"]
        size = self.appearance["size"]
        self.right = side == "right" or (side == "auto" and self.anchor.x() + size // 2 >= area.center().x())
        x = area.right() - size + 1 - MARGIN if self.right else area.left() + MARGIN
        y = max(area.top() + MARGIN, min(self.anchor.y(), area.bottom() - size + 1 - MARGIN))
        self.anchor = QPoint(x, y)
        self.reposition()
        if persist:
            self.persist(position=[x, y])

    def set_topmost(self, value):
        if self.persist(topmost=value, appearance=self.appearance | {"mode": None}):
            self.appearance = self.store.appearance
            self.apply_mode()

    def apply_mode(self):
        self.mode = self.appearance["mode"] or ("always" if self.store.topmost else "legacy")
        topmost = self.mode in ("always", "edge")
        if bool(self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint) != topmost:
            self.setWindowFlags(self.flags(topmost))
            self.show()
        self.edge_peek = False
        self.update_orb()
        self.snap(persist=False)
        self.check_visibility()

    def menu(self, point):
        menu = QMenu(self)
        menu.addAction("收起" if self.expanded else "展开", self.toggle)
        menu.addAction("设置", self.settings_menu)
        menu.addSeparator()
        menu.addAction("退出 OneClick", self.close)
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

    def summary_for(self, task):
        states = task["checkpoint"]["resources"]
        ordered = sorted(task["resources"], key=lambda item: item["type"] == "chat")
        for item in ordered:
            state = states.get(item["id"])
            if state is None:
                continue
            if item["type"] == "code":
                return f"{Path(state['file']).name} 第 {state['line']} 行"
            if item["type"] in WEB_TYPES:
                address = urlsplit(state["url"])
                return " ".join(state.get("title", "").split()) or (address.hostname or "") + address.path
        if ordered:
            primary = ordered[0]
            if primary["type"] == "code":
                return f"{Path(primary['file']).name} 第 {primary['line']} 行"
            return describe(primary)
        return ""

    def task_detail(self, task):
        config = task["devices"]["windows"]
        roles = dict.fromkeys(TYPES[item["type"]] for item in task["resources"])
        detail = "、".join(roles)
        split = config["split"]
        if config["layout"] == "split" and len(split["pair"]) == 2:
            ratio = split["ratio"]
            description = "自定义布局" if split["custom"] else f"{ratio}:{100-ratio} 分屏"
            detail = f"{detail} · {description}"
        return detail

    def refresh_tasks(self):
        body = QWidget()
        body.setObjectName("taskRows")
        rows = QVBoxLayout(body)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(0)
        self.start_buttons = []
        density = self.appearance["density"]
        height = ROW_HEIGHTS[density]
        for task in self.ordered_tasks():
            start = QPushButton()
            start.setObjectName("taskAction")
            start.setFixedHeight(height)
            start.setAccessibleName("启动 " + task["name"])
            summary = self.summary_for(task)
            detail = self.task_detail(task)
            start.setAccessibleDescription("，".join((summary, detail)))
            start.setToolTip("<qt>" + "<br>".join(map(escape, (task["name"], summary, detail))) + "</qt>")
            start.setCursor(Qt.CursorShape.PointingHandCursor)
            start.setEnabled(self.worker is None)
            start.clicked.connect(lambda _checked=False, selected=task: self.start_task(selected))
            start.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            start.customContextMenuRequested.connect(
                lambda point, button=start, selected=task: self.task_menu(selected, button.mapToGlobal(point)))
            row = QHBoxLayout(start)
            row.setContentsMargins(7, 3, 9, 3)
            row.setSpacing(11)
            kind = task.get("icon", "auto")
            if kind == "auto":
                kind = next((item["type"] for item in task["resources"] if item["type"] != "chat"), "chat")
            row.addWidget(TaskIcon(kind, self.appearance["theme"]))
            words = QVBoxLayout()
            words.setSpacing(0)
            words.addWidget(TaskText(task["name"], "taskTitle"))
            words.addWidget(TaskText(summary, "taskSummary", Qt.TextElideMode.ElideMiddle))
            if density == "comfortable":
                words.addWidget(TaskText(detail, "taskMeta"))
            row.addLayout(words, 1)
            arrow = label("›", "taskArrow")
            arrow.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            row.addWidget(arrow)
            rows.addWidget(start)
            self.start_buttons.append(start)
        if not self.store.tasks:
            rows.addWidget(label("添加你的第一个学习场景。", "secondary"))
        rows.addStretch()
        self.scroll.setWidget(body)
        self.scroll.setFixedHeight(max(36, min(MAX_LIST_HEIGHT, len(self.store.tasks) * height)))

    def task_menu(self, task, position):
        menu = QMenu(self)
        menu.addAction("编辑场景", lambda: self.edit_task(task))
        menu.addAction("分屏设置", lambda: self.edit_layout(task))
        menu.addAction("重新分屏", lambda: self.start_task(self.progress.task(task["id"]) or task))
        menu.addAction("保存当前布局", lambda: self.progress.save_layout(task["id"]))
        menu.addSeparator()
        menu.addAction("保存学习进度", lambda: self.progress.manual(task["id"]))
        menu.addAction("补录断点", lambda: self.enter_progress(task["id"]))
        menu.addAction("删除", lambda: self.delete_task(task))
        menu.exec(position)

    def edit_layout(self, task):
        editor = SplitEditor(self, task["resources"], task["devices"]["windows"], describe)
        if editor.exec() == QDialog.DialogCode.Accepted:
            configs = task["devices"]
            self.progress.save_task(task | {"devices": configs | {"windows": configs["windows"] | editor.result_config}})

    def open_failed_layout(self):
        task = self.progress.task(self.failed_task)
        if task:
            (self.edit_layout if self.failed_layout else self.edit_task)(task)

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
        self.progress.preview_ready.connect(dialog.refresh)
        self.progress.request_capture()
        try:
            accepted = dialog.exec() == QDialog.DialogCode.Accepted
        finally:
            self.progress.preview_ready.disconnect(dialog.refresh)
        if accepted:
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
    def settings_menu(self, position=None):
        Settings(self, self.appearance).exec()

    def apply_settings(self, appearance, browser, topmost, startup):
        old = self.appearance
        if self.hotkeys:
            error = self.hotkeys.apply(appearance["hotkeys"])
            if error:
                return error
        try:
            if autostart_enabled() != startup:
                set_autostart(startup)
            self.store.save(appearance=appearance, browser=browser, topmost=topmost)
        except OSError:
            if self.hotkeys:
                self.hotkeys.apply(old["hotkeys"], allow_partial=True)
            return "无法保存设置，请重试。"
        self.appearance = self.store.appearance
        style = sheet(self.appearance["theme"])
        self.setStyleSheet(style)
        self.toast.setStyleSheet(style)
        self.setWindowOpacity(1.0 if self.expanded else self.appearance["opacity"] / 100)
        self.apply_mode()
        self.refresh_tasks()
        self.reposition()
        return ""

    def delete_task(self, task):
        response = QMessageBox.question(
            self, "删除任务", "删除这项 OneClick 任务？对应的资源和文件会保留。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
        )
        if response == QMessageBox.StandardButton.Yes:
            if self.persist(tasks=[item for item in self.store.tasks if item["id"] != task["id"]]):
                self.refresh_tasks()
                self.reposition()

    def clear_status(self):
        self.status.hide()
        self.reposition()

    def set_status(self, message, persistent=False):
        self.status.setText(message)
        self.status.setToolTip("")
        self.status.show()
        if persistent:
            self.status_timer.stop()
        else:
            self.status_timer.start(4600)
        if not self.expanded and self.isVisible() and not self.edge_peek:
            self.toast.setText(message)
            self.toast.adjustSize()
            area = self.screen_area()
            x = self.anchor.x() - self.toast.width() - GAP if self.right else self.anchor.x() + self.orb.width() + GAP
            self.toast.move(max(area.left(), x), self.anchor.y() + 7)
            self.toast.show()
            self.toast_timer.start(4600)
        self.reposition()

    def start_task(self, task):
        if self.worker is not None:
            self.set_status("正在打开学习场景。")
            return
        preset = task["devices"]["windows"]["split"]
        area = windows.area_for_display(preset["monitor"])
        self.fix_button.hide()
        self.failed_task = None
        self.worker = LaunchThread(task, self.store.directory, area, self.progress.claims.get(task["id"], {}),
                                   self.store.browser, self, self.progress.bridge)
        self.progress.used(task["id"])
        if self.expanded:
            self.toggle()
        self.orb.setText("…")
        self.worker.completed.connect(self.show_result)
        self.worker.finished.connect(self.after_launch)
        self.worker.start()

    def show_result(self, resources):
        if self.exiting:
            return
        headline = "打开场景时遇到问题，请检查已打开的资源。"
        persistent = False
        details = ""
        if resources is not None:
            task_id = self.worker.task["id"]
            self.progress.remember(task_id, resources)
            details = "\n".join(entry.summary() for entry in resources)
            report = next((entry.layout_report for entry in resources if entry.layout_report), None)
            opened = sum(entry.requested or entry.reused for entry in resources)
            focus_missing = all(entry.reused and not entry.foreground for entry in resources)
            if opened == len(resources):
                headline = "已请求打开"
            elif opened:
                headline = "部分资源未能打开"
            else:
                headline = "场景资源未能打开"
            if report and report["ok"]:
                headline = "已分屏" if opened == len(resources) else "已分屏，部分其他资源未打开"
            if report and not report["ok"]:
                self.failed_task = task_id
                self.failed_layout = True
                self.fix_button.setText("查看分屏设置")
                self.fix_button.show()
                headline = report["reason"] if opened else "场景未打开。请检查资源地址或文件位置。"
                persistent = True
            elif opened != len(resources):
                self.failed_task = task_id
                self.failed_layout = False
                self.fix_button.setText("编辑场景")
                self.fix_button.show()
                persistent = True
            if focus_missing and (not report or report["ok"]):
                headline += "，可从任务栏切回窗口"
        self.update_orb()
        self.set_status(headline, persistent)
        self.status.setToolTip(details)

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
            self.visibility_timer.stop()
            self.edge_timer.stop()
            if self.hotkeys:
                self.hotkeys.close()
                self.hotkeys = None
            self.progress.close()
            self.retired.emit()
