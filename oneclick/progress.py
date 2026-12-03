"""Collect explicitly linked live state and save it independently of launch configuration."""

from pathlib import Path
from time import monotonic
from uuid import uuid4

from PySide6.QtCore import QObject, QTimer, Signal

from . import windows
from .layout import clean_layout, snapshot_custom
from .storage import now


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
        if not task:
            return 0
        config = task["devices"]["windows"]
        preset = clean_layout(task["resources"], config.get("split"))
        claims = {key: entry.claim for key, entry in self.claims.get(task_id, {}).items()
                  if entry.claim and entry.layout_proven}
        custom = snapshot_custom(preset, claims, windows.area_for_display(preset["monitor"]))
        if custom is None:
            self.message.emit("请先把两个已识别的任务窗口放在所选屏幕上，并避免重叠。")
            return 0
        device = config | {"split": preset | {"custom": custom, "swapped": False}, "layout": "split"}
        if not self.save_task(task | {"devices": task["devices"] | {"windows": device}}):
            return 0
        self.message.emit("已保存当前窗口布局。")
        return 2

    def manual(self, task_id):
        if not self.bridge:
            self.message.emit("扩展暂未连接，学习进度未保存。可在设置中检查连接。")
            return
        ticket = uuid4().hex
        self.request = {"task": task_id, "ticket": ticket, "until": monotonic() + 6,
                        "received": set()}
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
            self.bridge.ask(None, None)
            self.request = None
            self.message.emit(f"已保存 {count} 项学习进度。" if count else
                              "没有读到新进度。请检查扩展连接和网页权限。")

    def close(self):
        self.timer.stop()
        self.tick()
        self.flush()
        for entries in self.claims.values():
            for entry in entries.values():
                windows.forget(*entry.claim)
        self.claims.clear()
