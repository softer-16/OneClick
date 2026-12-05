"""Compact settings and one-time extension onboarding."""

import os
from pathlib import Path
import re
import shutil

from PySide6.QtCore import QProcess, QProcessEnvironment, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QFormLayout, QKeySequenceEdit, QLabel, QPushButton, QSpinBox, QTabWidget,
                               QVBoxLayout, QWidget)

from . import windows
from .autostart import autostart_enabled
from .hotkeys import COMMANDS, DEFAULTS
from .launch import spawn
from .portable_ui import export_tasks, import_tasks
from .storage import ROOT
from .themes import DENSITIES, THEMES


VSIX = "oneclick-breakpoints-0.3.0.vsix"


def code_cli():
    executable = windows.code_executable()
    if not executable:
        return None
    paths = [executable.parent / "resources/app/out/cli.js"]
    command = shutil.which("code.cmd")
    if command:
        match = re.search(r'%~dp0\.\.\\([^"\r\n]*resources\\app\\out\\cli\.js)',
                          Path(command).read_text(encoding="utf-8", errors="replace"), re.I)
        if match:
            paths.insert(0, executable.parent / match[1])
    return next(((executable, script) for script in paths if script.is_file()), None)


class Settings(QDialog):
    def __init__(self, parent, appearance, connection_tab=False):
        super().__init__(parent)
        self.app_window = parent
        self.appearance = appearance
        self.setWindowTitle("OneClick 设置")
        self.setMinimumWidth(448)
        self.proc = None
        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        layout.addWidget(tabs)
        general = QWidget()
        form = QFormLayout(general)
        self.theme = QComboBox()
        for key, text in THEMES.items():
            self.theme.addItem(text, key)
        self.theme.setCurrentIndex(self.theme.findData(appearance["theme"]))
        form.addRow("主题", self.theme)
        self.size = QSpinBox()
        self.size.setRange(40, 64)
        self.size.setValue(appearance["size"])
        self.size.setSuffix(" px")
        form.addRow("悬浮入口大小", self.size)
        self.opacity = QSpinBox()
        self.opacity.setRange(55, 100)
        self.opacity.setValue(appearance["opacity"])
        self.opacity.setSuffix("%")
        form.addRow("悬浮入口不透明度", self.opacity)
        self.browser = QComboBox()
        self.browser.addItem("优先使用 Google Chrome", "chrome")
        self.browser.addItem("跟随系统默认浏览器", "system")
        self.browser.setCurrentIndex(self.browser.findData(parent.store.browser))
        form.addRow("浏览器", self.browser)
        self.mode = QComboBox()
        for key, title in (("desktop", "仅桌面显示"), ("always", "始终悬浮"), ("edge", "贴边自动隐藏")):
            self.mode.addItem(title, key)
        if parent.mode == "legacy":
            self.mode.addItem("普通悬浮（旧设置）", "legacy")
        self.mode.setCurrentIndex(self.mode.findData(parent.mode))
        form.addRow("悬浮方式", self.mode)
        self.edge = QComboBox()
        for key, title in (("auto", "按拖动位置"), ("left", "靠左"), ("right", "靠右")):
            self.edge.addItem(title, key)
        self.edge.setCurrentIndex(self.edge.findData(appearance["edge"]))
        form.addRow("吸附边缘", self.edge)
        self.density = QComboBox()
        for key, title in DENSITIES.items():
            self.density.addItem(title, key)
        self.density.setCurrentIndex(self.density.findData(appearance["density"]))
        form.addRow("任务列表密度", self.density)
        suggestion = QLabel("个人推荐搭配：玫瑰画册 ＋ 舒适")
        suggestion.setObjectName("secondary")
        form.addRow("", suggestion)
        self.fullscreen = QCheckBox("同屏进入全屏时隐藏入口")
        self.fullscreen.setChecked(appearance["fullscreen"])
        form.addRow(self.fullscreen)
        self.autostart = QCheckBox("登录 Windows 时启动")
        try:
            self.autostart.setChecked(autostart_enabled())
        except OSError:
            self.autostart.setEnabled(False)
        form.addRow(self.autostart)
        tabs.addTab(general, "常规")

        shortcuts = QWidget()
        keys = QFormLayout(shortcuts)
        self.shortcuts = {}
        for action, text in COMMANDS.items():
            editor = QKeySequenceEdit(QKeySequence(appearance["hotkeys"].get(action, DEFAULTS[action])))
            editor.setMaximumSequenceLength(1)
            editor.setClearButtonEnabled(True)
            self.shortcuts[action] = editor
            keys.addRow(text, editor)
        keys.addRow(QLabel("清空某项可关闭。保存时会检查 Windows 快捷键冲突。"))
        tabs.addTab(shortcuts, "快捷键")

        integrations = QWidget()
        connect = QVBoxLayout(integrations)
        self.status = QLabel()
        self.status.setWordWrap(True)
        connect.addWidget(self.status)
        for title, callback in (
            ("打开浏览器扩展管理页", self.browser_setup),
            ("打开浏览器扩展文件夹", self.open_extension_folder),
            ("复制一次性配对码", self.copy_pairing),
            ("安装 VS Code 断点扩展", self.install_editor),
        ):
            button = QPushButton(title)
            button.clicked.connect(callback)
            connect.addWidget(button)
        note = QLabel("浏览器中加载解压目录后粘贴配对码。首次打开要跟踪的网站时，在 OneClick 扩展中选择允许该网站。")
        note.setWordWrap(True)
        connect.addWidget(note)
        connect.addStretch()
        tabs.addTab(integrations, "扩展与连接")
        transfer = QWidget()
        transfer_layout = QVBoxLayout(transfer)
        transfer_intro = QLabel("通过文件在设备间传递学习场景。先预览，再选择要携带的公开地址。")
        transfer_intro.setWordWrap(True)
        transfer_layout.addWidget(transfer_intro)
        for title, callback in (
            ("导出便携场景", lambda: export_tasks(self, self.app_window.store)),
            ("导入便携场景", lambda: import_tasks(self, self.app_window.progress)),
        ):
            button = QPushButton(title)
            button.clicked.connect(lambda _checked=False, action=callback: self.message.setText(action()))
            transfer_layout.addWidget(button)
        transfer_layout.addStretch()
        tabs.addTab(transfer, "跨设备")
        if connection_tab:
            tabs.setCurrentWidget(integrations)
        self.message = QLabel()
        self.message.setObjectName("error")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("保存")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("关闭")
        quit_button = buttons.addButton("退出 OneClick", QDialogButtonBox.ButtonRole.ActionRole)
        quit_button.clicked.connect(self.quit_oneclick)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.timer = QTimer(self, interval=1200)
        self.timer.timeout.connect(self.update_connection)
        self.timer.start()
        self.update_connection()

    def update_connection(self):
        bridge = self.app_window.progress.bridge
        if not bridge:
            self.status.setText("本机服务未启动。可退出后重新打开 OneClick。")
            return
        browser = "扩展已连接" if bridge.connected("browser") else "等待扩展连接"
        editor = "扩展已连接" if bridge.connected("vscode") else "等待扩展连接"
        self.status.setText(f"网页跟踪 · {browser}\n源码跟踪 · {editor}")

    def browser_setup(self):
        executable = windows.browser_executable(self.browser.currentData())
        if not executable:
            self.message.setText("请打开常用浏览器的扩展管理页，加载 OneClick 扩展目录。")
            return
        try:
            scheme = "edge" if executable.name.lower() == "msedge.exe" else "chrome"
            spawn(executable, f"{scheme}://extensions/")
        except OSError:
            self.message.setText("无法打开浏览器扩展管理页。")

    def open_extension_folder(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(ROOT / "extensions/browser")))

    def copy_pairing(self):
        bridge = self.app_window.progress.bridge
        if bridge:
            QApplication.clipboard().setText(bridge.pairing)
            self.message.setText("已复制。请粘贴到浏览器扩展。")
        else:
            self.message.setText("请重新打开 OneClick 后再配对。")

    def install_editor(self):
        if self.proc and self.proc.state() != QProcess.ProcessState.NotRunning:
            return
        package = ROOT / VSIX
        try:
            command = code_cli()
        except OSError:
            command = None
        if not command or not package.is_file():
            self.message.setText("请使用交接包中的 VSIX，在 VS Code 扩展菜单选择「从 VSIX 安装」。")
            return
        executable, script = command
        self.proc = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        env.insert("ELECTRON_RUN_AS_NODE", "1")
        self.proc.setProcessEnvironment(env)
        self.proc.errorOccurred.connect(lambda _: self.message.setText("无法运行 VS Code 安装命令。"))
        self.proc.finished.connect(lambda status, _: self.message.setText(
            "已安装。下次打开 OneClick 任务工作区会自动关联。" if status == 0 else "安装未完成，可用 VS Code 的「从 VSIX 安装」。"))
        self.proc.start(str(executable), [str(script), "--install-extension", str(package)])
        self.message.setText("正在安装 VS Code 扩展…")

    def quit_oneclick(self):
        self.reject()
        self.app_window.close()

    def save(self):
        mode = self.mode.currentData()
        settings = dict(mode=mode, edge=self.edge.currentData(), density=self.density.currentData(),
                        theme=self.theme.currentData(), size=self.size.value(), opacity=self.opacity.value(),
                        fullscreen=self.fullscreen.isChecked(), hotkeys={
                            action: editor.keySequence().toString(QKeySequence.SequenceFormat.PortableText)
                            for action, editor in self.shortcuts.items()
                        })
        error = self.app_window.apply_settings(settings, self.browser.currentData(),
                                               mode in ("always", "edge"), self.autostart.isChecked())
        if error:
            self.message.setText(error)
            return
        self.accept()
