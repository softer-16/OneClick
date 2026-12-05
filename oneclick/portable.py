"""Explicit, offline task transfer. The portable format is not a settings backup."""

from datetime import datetime, timezone
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from urllib.parse import unquote, urlsplit

from .storage import scene

FORMAT = "oneclick-portable"
MAX_BYTES = 512_000
MAX_TASKS = 100
ROLES = ("web", "chat", "code", "file", "folder", "app")
ICONS = ("auto", *ROLES)
ID = re.compile(r"[a-f0-9]{32}")
HOST = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", re.ASCII)
PRIVATE_ROUTE = re.compile(r"(?:^|/)(?:account|auth|callback|invite|login|oauth|session|share|signin|token)(?:/|$)", re.I)
OPAQUE_SEGMENT = re.compile(r"(?:^|/)[a-z0-9_-]{24,}(?:/|$)", re.I)


def portable_url(value):
    """Conservative allowlist. The user must also confirm that the link is public."""
    if not isinstance(value, str) or not 0 < len(value) <= 2048:
        raise ValueError("网址太长或格式无效。")
    if any(ord(char) <= 32 or ord(char) == 127 or char == "\\" for char in value) or "?" in value:
        raise ValueError("便携网址不能包含查询字符串、空白或反斜杠。")
    try:
        parts = urlsplit(value)
        hostname = parts.hostname or ""
        if (parts.scheme != "https" or not HOST.fullmatch(hostname) or parts.netloc.lower() != hostname
                or hostname.endswith((".local", ".localhost", ".internal", ".test", ".invalid", ".example", ".home.arpa"))
                or hostname == "chatgpt.com" or hostname.endswith(".chatgpt.com")
                or hostname == "chat.openai.com" or hostname.endswith(".chat.openai.com")):
            raise ValueError
        path = unquote(parts.path, errors="strict")
        if (";" in path or "%25" in parts.path.lower() or re.search(r"%(?![0-9a-f]{2})", parts.path, re.I) or re.search(r"%(?:2f|5c|3f|23)", parts.path, re.I)
                or re.search(r"[\x00-\x20\x7f\\]", path)
                or PRIVATE_ROUTE.search(path) or OPAQUE_SEGMENT.search(path)):
            raise ValueError
        if "#" in value and not (hostname == "github.com" and "/blob/" in parts.path
                                 and re.fullmatch(r"L[1-9]\d{0,6}(?:-L[1-9]\d{0,6})?", parts.fragment, re.ASCII)):
            raise ValueError
    except (ValueError, UnicodeError):
        raise ValueError("仅可携带安全的公开 HTTPS 地址，GitHub 文件可携带行号锚点。") from None
    return value


def fields(value, required, optional=()):
    if not isinstance(value, dict) or not set(required) <= value.keys() <= set((*required, *optional)):
        raise ValueError("便携文件含缺失或未支持的字段。")


def valid_id(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise ValueError("便携 ID 必须为 32 位小写十六进制。")
    return value


def validate(data):
    fields(data, ("format", "version", "tasks"))
    if data["format"] != FORMAT or type(data["version"]) is not int or data["version"] != 1:
        raise ValueError("不支持该便携文件版本。")
    tasks = data["tasks"]
    if not isinstance(tasks, list) or len(tasks) > MAX_TASKS:
        raise ValueError("便携文件最多包含 100 个场景。")
    task_ids = set()
    for task in tasks:
        fields(task, ("id", "name", "icon", "resources"))
        key = valid_id(task["id"])
        name = task["name"]
        if (key in task_ids or not isinstance(name, str) or name != name.strip() or not 1 <= len(name) <= 60
                or any(ord(char) < 32 or ord(char) == 127 for char in name) or task["icon"] not in ICONS):
            raise ValueError("场景重复，或名称、图标不合法。")
        task_ids.add(key)
        items = task["resources"]
        if not isinstance(items, list) or not 1 <= len(items) <= 16:
            raise ValueError("每个场景须有 1 至 16 个资源。")
        resource_ids = set()
        for item in items:
            fields(item, ("id", "role"), ("link",))
            resource_key = valid_id(item["id"])
            if resource_key in resource_ids or item["role"] not in ROLES:
                raise ValueError("资源重复或用途不受支持。")
            resource_ids.add(resource_key)
            if "link" in item:
                portable_url(item["link"])
    return data


def load_file(path):
    with Path(path).open("rb") as source:
        raw = source.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("便携文件超过 500 KB。")
    try:
        return validate(json.loads(raw.decode("utf-8-sig")))
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise ValueError("无法读取该便携 JSON 文件。") from None


def write_file(path, data):
    validate(data)
    raw = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if len(raw) > MAX_BYTES:
        raise ValueError("便携文件超过 500 KB，请减少场景数量。")
    temporary = None
    target = Path(path)
    try:
        with NamedTemporaryFile(dir=target.parent, prefix=".oneclick-", delete=False) as file:
            temporary = Path(file.name)
            file.write(raw)
        temporary.replace(target)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


def suggested_link(task, resource):
    state = task["checkpoint"]["resources"].get(resource["id"], {})
    for candidate in (state.get("url"), resource.get("url")):
        try:
            return portable_url(candidate)
        except ValueError:
            pass
    return None


def project(picks):
    tasks = []
    for task, approved in picks:
        resources = []
        for item in task["resources"]:
            entry = {"id": item["id"], "role": item["type"]}
            link = suggested_link(task, item) if item["id"] in approved else None
            resources.append(entry | {"link": link} if link else entry)
        tasks.append({"id": task["id"], "name": task["name"], "icon": task.get("icon", "auto"), "resources": resources})
    return validate({"format": FORMAT, "version": 1, "tasks": tasks})


def plan_import(data, current):
    seen = {task["id"] for task in current}
    rows = []
    for item in validate(data)["tasks"]:
        web = [{"id": entry["id"], "type": "chat" if entry["role"] == "chat" else "web", "url": entry["link"]}
               for entry in item["resources"] if "link" in entry]
        candidate = None
        if item["id"] in seen:
            note = "同一 ID 已存在，保留本机配置"
        elif not web:
            note = "没有可在 Windows 启动的地址，跳过"
        else:
            note = f"新增 {len(web)} 项网页资源"
            if len(web) < len(item["resources"]):
                note += f" · 跳过 {len(item['resources']) - len(web)} 项无地址资源"
            candidate = scene(item | {"resources":web})
        rows.append((item, note, candidate))
    return rows


def commit_import(store, additions):
    if not additions:
        return None
    store.directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    backup = store.directory / f"settings.before-portable-{stamp}.json"
    with backup.open("xb") as destination:
        if store.path.exists():
            destination.write(store.path.read_bytes())
        else:
            original = dict(version=2, tasks=store.tasks, appearance=store.appearance,
                            topmost=store.topmost, browser=store.browser, position=store.position)
            destination.write((json.dumps(original, ensure_ascii=False) + "\n").encode("utf-8"))
    store.save(tasks=[*store.tasks, *additions])
    return backup
