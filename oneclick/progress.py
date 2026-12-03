"""Collect explicitly linked live state and save it independently of launch configuration."""

from pathlib import Path
from time import monotonic
from uuid import uuid4

from PySide6.QtCore import QObject, QTimer, Signal

from . import windows
from .storage import layout_rect, now


class Progress(QObject):
    changed = Signal()
    message = Signal(str)
    preview_ready = Signal()

    def __init__(self, store, bridge, parent):
        super().__init__(parent)
        self.store, self.bridge = store, bridge
        self.claims = {}
        self.active = None
        self.preview = {}
        self.pending = {}
        self.request = None
        self.next_save = 0
        self.next_layout = 0
        self.capture_until = 0
        self.last_save_error = -100
        self.publish()
        self.timer = QTimer(self, interval=500)
        self.timer.timeout.connect(self.tick)
        self.timer.start()

    def publish(self):
        if self.bridge:
            self.bridge.publish(self.store.tasks)

    def task(self, task_id):
        return next((task for task in self.store.tasks if task["id"] == task_id), None)

    def save_task(self, task):
        records = [task if item["id"] == task["id"] else item for item in self.store.tasks]
        try:
            self.store.save(tasks=records)
        except OSError:
            moment = monotonic()
            if moment - self.last_save_error >= 8:
                self.message.emit("保存失败，系统会保留待写入的进度并重试。")
                self.last_save_error = moment
            return False
        self.publish()
        self.changed.emit()
        return True

    def used(self, task_id):
        if self.active and self.active != task_id:
            self.flush()
            self.save_layout(self.active)
        self.active = task_id
        task = self.task(task_id)
        if task:
            self.save_task(task | {"last_used": now()})

    def remember(self, task_id, results):
        previous = self.claims.get(task_id, {})
        current = {entry.resource_id: entry for entry in results if entry.claim}
        for key, entry in previous.items():
            if key not in current or entry.claim != current[key].claim:
                windows.forget(*entry.claim)
        self.claims[task_id] = current

    def request_capture(self):
        if self.bridge:
            self.capture_until = monotonic() + 5
            self.bridge.ask_capture(uuid4().hex)

    def recent_previews(self):
        moment = monotonic()
        self.preview = {key: (stamp, event) for key, (stamp, event) in self.preview.items()
                        if moment - stamp < 120}
        return [event for _, event in reversed(list(self.preview.values()))]

    def save_layout(self, task_id):
        task = self.task(task_id)
        if not task or task["devices"]["windows"]["layout"] == "none":
            return 0
        layout = task["checkpoint"]["layout"].copy()
        count = 0
        for key, entry in self.claims.get(task_id, {}).items():
            if windows.owned(*entry.claim):
                hwnd = entry.claim[0]
                fraction = windows.normalized_window(hwnd, windows.work_area(hwnd))
                if layout_rect(fraction):
                    layout[key] = fraction
                    count += 1
        if layout != task["checkpoint"]["layout"]:
            if not self.save_task(task | {"checkpoint": task["checkpoint"] | {"layout": layout}}):
                return 0
        return count

    def manual(self, task_id):
        count = self.save_layout(task_id)
        if not self.bridge:
            self.message.emit(f"已读取 {count} 个任务窗口位置。捕获连接不可用，网页与编辑器进度未保存。")
            return
        ticket = uuid4().hex
        self.request = {"task": task_id, "ticket": ticket, "until": monotonic() + 6,
                        "received": set(), "layout": count}
        self.bridge.ask(task_id, ticket)
        self.message.emit("正在读取已绑定页面和编辑器的当前位置…")

    def flush(self):
        grouped = {}
        for event in self.pending.values():
            grouped.setdefault(event["task"], []).append(event)
        self.pending.clear()
        for task_id, events in grouped.items():
            task = self.task(task_id)
            if not task:
                continue
            states = task["checkpoint"]["resources"].copy()
            items = {item["id"]: item for item in task["resources"]}
            observed = set()
            for event in events:
                item = items.get(event["resource"])
                if not item or item["type"] != event["type"]:
                    continue
                if event["mode"] == "auto" and not task["devices"]["windows"]["tracking"]:
                    continue
                state = event["state"]
                if self.bridge and event["source"] == "browser" and not self.bridge.browser.accepts(
                        task_id, item["id"], event.get("lease"), state["url"]):
                    continue
                if item["type"] == "code" and Path(item["project"]) != Path(state["project"]):
                    continue
                states[item["id"]] = state
                if self.request and event.get("ticket") == self.request["ticket"] and task_id == self.request["task"]:
                    observed.add(item["id"])
            changed = states != task["checkpoint"]["resources"]
            if changed and not self.save_task(task | {"checkpoint": task["checkpoint"] | {"resources": states}}):
                for event in events:
                    self.pending.setdefault((task_id, event["resource"]), event)
                continue
            if self.request:
                self.request["received"].update(observed)

    def tick(self):
        moment = monotonic()
        if self.bridge:
            for event in self.bridge.drain():
                if event["mode"] == "preview":
                    state = event["state"]
                    key = (event["source"], state.get("url") or state.get("file"))
                    self.preview.pop(key, None)
                    self.preview[key] = (moment, event)
                    self.preview_ready.emit()
                    if len(self.preview) > 24:
                        self.preview.pop(next(iter(self.preview)))
                else:
                    key = (event["task"], event["resource"])
                    previous = self.pending.get(key)
                    if previous is None or event.get("ticket") or not previous.get("ticket"):
                        self.pending[key] = event
        if self.capture_until and moment >= self.capture_until:
            self.bridge.ask_capture(None)
            self.capture_until = 0
        if self.pending and moment >= self.next_save:
            self.flush()
            self.next_save = moment + 1.75
        if self.request and moment >= self.request["until"]:
            count = len(self.request["received"])
            layout = self.request["layout"]
            self.bridge.ask(None, None)
            self.request = None
            details = "请确认扩展已连接、当前资源已绑定。" if not count else "已读取实时状态。"
            self.message.emit(f"保存进度 · 资源 {count} 项 · 窗口位置 {layout} 项。{details}")
        if self.active and moment >= self.next_layout:
            self.next_layout = moment + 5
            task = self.task(self.active)
            if task and task["devices"]["windows"]["tracking"]:
                self.save_layout(self.active)

    def close(self):
        self.timer.stop()
        self.tick()
        self.flush()
        if self.active:
            self.save_layout(self.active)
        for entries in self.claims.values():
            for entry in entries.values():
                windows.forget(*entry.claim)
        self.claims.clear()
