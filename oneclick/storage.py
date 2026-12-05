"""Versioned task configuration and separately stored learning checkpoints."""

from datetime import datetime, timezone
import ipaddress
import json
import os
from pathlib import Path
import re
from urllib.parse import parse_qsl, quote, urlsplit, urlunsplit
from uuid import uuid4


from .layout import clean_layout
from .themes import THEMES

ROOT = Path(__file__).resolve().parents[1]
KINDS = {"web": "LeetCode 学习", "code": "本地源码学习"}
TYPES = {"web": "网页", "chat": "ChatGPT 对话", "file": "文件", "folder": "文件夹",
         "code": "VS Code", "app": "应用程序"}
WEB_TYPES = {"web", "chat"}
MAX_POSITION = 1_000_000
PRIVATE_FIELDS = {"access_token", "refresh_token", "token", "id_token", "api_key", "password",
                  "authorization", "session", "session_id", "code", "samlresponse", "signature", "sig"}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def web_url(value):
    value = value.strip(" ")
    if not value or len(value) > 8192 or any(character.isspace() or ord(character) < 32 for character in value):
        raise ValueError("请输入完整的 HTTP 或 HTTPS 网页地址。")
    try:
        parts = urlsplit(value)
        host, port = parts.hostname, parts.port
        if parts.scheme not in ("http", "https") or not host or "@" in parts.netloc or "\\" in parts.netloc:
            raise ValueError
        if ":" in host:
            host = f"[{ipaddress.IPv6Address(host)}]"
        else:
            host = host.encode("idna").decode("ascii")
            if not re.fullmatch(r"[a-zA-Z0-9._-]+", host):
                raise ValueError
        netloc = host if port is None else f"{host}:{port}"
    except (ValueError, UnicodeError):
        raise ValueError("请输入有效的 HTTP 或 HTTPS 网页地址。") from None
    return urlunsplit((
        parts.scheme, netloc, quote(parts.path, safe="/%:@!$&'()*+,;=-._~"),
        quote(parts.query, safe="/?%:@!$&'()*+,;=-._~"),
        quote(parts.fragment, safe="/?%:@!$&'()*+,;=-._~"),
    ))


def stable_id(value=None):
    if value is None:
        return uuid4().hex
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{32}", value):
        raise ValueError("任务或资源 ID 无效。")
    return value


def line_number(value):
    if type(value) is not int or not 1 <= value <= MAX_POSITION:
        raise ValueError("行和列须为从 1 开始的整数。")
    return value


def code_paths(task):
    project = Path(task["project"])
    file = project / task["file"]
    if not project.is_dir():
        raise ValueError("找不到项目文件夹。请修改任务中的项目路径。")
    if not file.is_file():
        raise ValueError("找不到指定代码文件。请修改文件路径。")
    return project, file


def resource(values, check_paths=False):
    kind = values["type"]
    if kind not in TYPES:
        raise ValueError("资源类型无效。")
    result = {"id": stable_id(values.get("id")), "type": kind}
    name = values.get("name", "").strip()
    if name:
        result["name"] = name[:80]
    if kind in WEB_TYPES:
        return result | {"url": web_url(values["url"])}
    if kind == "code":
        project, file = Path(values["project"].strip()), Path(values["file"].strip())
        if not project.is_absolute() or str(file) == "." or (file.anchor and not file.is_absolute()):
            raise ValueError("请选择绝对项目路径，再填写文件的绝对路径或项目内相对路径。")
        result.update(project=str(project), file=str(file), line=line_number(values["line"]),
                      column=line_number(values["column"]))
        if check_paths:
            code_paths(result)
        return result
    path = Path(values["path"].strip())
    if not path.is_absolute() or (kind == "app" and path.suffix.lower() != ".exe"):
        raise ValueError("请输入完整路径。应用程序须选择 .exe 文件。")
    if check_paths and not (path.is_dir() if kind == "folder" else path.is_file()):
        raise ValueError("找不到指定文件、文件夹或应用程序。")
    return result | {"path": str(path)}


def validated_task(values, task_id=None, check_paths=False):
    """Validate the phase 1 format before converting it."""
    name, kind = values["name"].strip(), values["kind"]
    if not name or len(name) > 60 or kind not in KINDS:
        raise ValueError("请选择任务类型，并填写 1 至 60 字的名称。")
    result = dict(id=stable_id(task_id), kind=kind, name=name, chat_url=web_url(values["chat_url"]))
    if kind == "web":
        return result | {"problem_url": web_url(values["problem_url"])}
    code = resource(values | {"type": "code"}, check_paths)
    return result | {key: code[key] for key in ("project", "file", "line", "column")}


def from_legacy(values):
    old = validated_task(values, values.get("id"))
    first = ({"type": "web", "name": "题目", "url": old["problem_url"]} if old["kind"] == "web"
             else {key: old[key] for key in ("project", "file", "line", "column")} | {"type": "code"})
    # Resource identities remain stable even if the backup is converted again.
    from uuid import UUID, uuid5
    second = {"type": "chat", "url": old["chat_url"]}
    for number, item in enumerate((first, second)):
        item["id"] = uuid5(UUID(hex=old["id"]), str(number)).hex
    return scene({"id": old["id"], "name": old["name"], "resources": [first, second]})


def checkpoint_state(kind, payload):
    if kind in WEB_TYPES:
        url = web_url(payload["url"])
        parts = urlsplit(url)
        if any(key.casefold().replace("-", "_") in PRIVATE_FIELDS
               for key, _ in parse_qsl(parts.query + "&" + parts.fragment, keep_blank_values=True)):
            raise ValueError("网址包含疑似登录凭据，未捕获。")
        title = payload.get("title", "")
        state = {"url": url, "title": str(title)[:300]}
        scroll = payload.get("scroll")
        if isinstance(scroll, list) and len(scroll) == 2 and all(type(n) is int and 0 <= n <= 100_000_000 for n in scroll):
            state["scroll"] = scroll
        return state
    if kind == "code":
        given = {key: payload[key] for key in ("project", "file", "line", "column")}
        code = resource(given | {"type": "code"})
        state = {key: code[key] for key in ("project", "file", "line", "column")}
        visible = payload.get("visible")
        if isinstance(visible, list) and len(visible) == 2 and all(type(n) is int and 1 <= n <= MAX_POSITION for n in visible) and visible[0] <= visible[1]:
            state["visible"] = visible
        return state
    raise ValueError("此资源暂不支持内部断点。")


def layout_rect(value):
    return (isinstance(value, list) and len(value) == 4 and
            all(type(i) in (int, float) and 0 <= i <= 1 for i in value) and
            min(value[2:]) >= 0.08 and value[0] + value[2] <= 1.001 and value[1] + value[3] <= 1.001)


def scene(values, check_paths=False):
    name = values["name"].strip()
    items = [resource(entry, check_paths) for entry in values["resources"]]
    if not name or len(name) > 60 or not 1 <= len(items) <= 16:
        raise ValueError("请输入任务名称，并添加 1 至 16 项资源。")
    by_id = {item["id"]: item for item in items}
    if len(items) != len(by_id):
        raise ValueError("资源 ID 重复。")
    device = values.get("devices", {}).get("windows", {})
    record = values.get("checkpoint", {})
    states = {}
    for key, state in record.get("resources", {}).items():
        if key in by_id and by_id[key]["type"] in WEB_TYPES | {"code"}:
            states[key] = checkpoint_state(by_id[key]["type"], state)
    used = values.get("last_used")
    icon = values.get("icon", "auto")
    if icon not in ("auto", "web", "code", "file", "chat", "folder", "app"):
        icon = "auto"
    return dict(id=stable_id(values.get("id")), name=name, resources=items, icon=icon,
                devices={"windows": {"tracking": device.get("tracking") is True,
                                      "layout": device.get("layout", "split") if device.get("layout") in ("split", "none") else "split",
                                      "split": clean_layout(items, device.get("split"))}},
                last_used=used if isinstance(used, str) else None, checkpoint={
                    "resources": states, "layout": {key: rect for key, rect in record.get("layout", {}).items()
                                                     if key in by_id and layout_rect(rect)},
                })


def effective_resources(task):
    for item in task["resources"]:
        state = task["checkpoint"]["resources"].get(item["id"], {})
        if item["type"] == "code" and state:
            # A stale breakpoint must not prevent opening a still-existing initial file.
            try:
                code_paths(item | state)
            except (ValueError, OSError):
                state = {}
        yield item | state


def atomic_json(path, data):
    temporary = path.with_suffix(".tmp")
    try:
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def appearance_options(data):
    from .hotkeys import DEFAULTS
    if not isinstance(data, dict):
        data = {}
    theme = data.get("theme", "lilac")
    size, opacity = data.get("size"), data.get("opacity")
    hotkeys = data.get("hotkeys") if isinstance(data.get("hotkeys"), dict) else {}
    return {
        "theme": theme if isinstance(theme, str) and theme in THEMES else "paper",
        "density": data.get("density") if data.get("density") in ("compact", "comfortable") else "compact",
        "mode": data.get("mode") if data.get("mode") in ("always", "desktop", "edge") else None,
        "edge": data.get("edge") if data.get("edge") in ("auto", "left", "right") else "auto",
        "size": size if type(size) is int and 40 <= size <= 64 else 48,
        "opacity": opacity if type(opacity) is int and 55 <= opacity <= 100 else 100,
        "fullscreen": data.get("fullscreen") is True,
        "hotkeys": {key: hotkeys[key][:60] if isinstance(hotkeys.get(key), str) else default
                    for key, default in DEFAULTS.items()},
    }


class Store:
    def __init__(self, directory):
        self.directory = directory
        self.path = directory / "settings.json"
        self.backup = directory / "settings.v1.backup.json"
        exists = self.path.exists()
        original = self.path.read_bytes() if exists else None
        data = json.loads(original if exists else (ROOT / "examples" / "tasks.json").read_bytes())
        version = data.get("version")
        if type(version) is not int or version not in (1, 2):
            raise ValueError("无法识别现有任务数据版本。")
        if not exists:
            for item in data["tasks"]:
                if item["kind"] == "code":
                    item["project"] = str(ROOT / item["project"])
        self.tasks = [from_legacy(item) if version == 1 else scene(item) for item in data["tasks"]]
        if len({item["id"] for item in self.tasks}) != len(self.tasks):
            raise ValueError("现有任务数据包含重复 ID。")
        self.topmost = data.get("topmost", True) is not False
        self.appearance = appearance_options(data.get("appearance"))
        self.browser = "system" if data.get("browser") == "system" else "chrome"
        position = data.get("position")
        self.position = (position if isinstance(position, list) and len(position) == 2
                         and all(type(value) is int for value in position) else None)
        if exists and version == 1:
            if not self.backup.exists():
                backup_tmp = self.backup.with_suffix(".tmp")
                try:
                    backup_tmp.write_bytes(original)
                    os.replace(backup_tmp, self.backup)
                finally:
                    backup_tmp.unlink(missing_ok=True)
            self.save()

    def save(self, *, tasks=None, topmost=None, position=None, browser=None, appearance=None):
        next_tasks = self.tasks if tasks is None else tasks
        next_topmost = self.topmost if topmost is None else topmost
        next_position = self.position if position is None else position
        next_browser = self.browser if browser is None else browser
        next_appearance = self.appearance if appearance is None else appearance_options(appearance)
        if next_browser not in ("chrome", "system"):
            raise ValueError("无效的浏览器选项。")
        self.directory.mkdir(parents=True, exist_ok=True)
        atomic_json(self.path, dict(version=2, tasks=next_tasks, topmost=next_topmost, position=next_position, browser=next_browser,
                                   appearance=next_appearance))
        self.tasks, self.topmost = next_tasks, next_topmost
        self.position, self.browser = next_position, next_browser
        self.appearance = next_appearance
