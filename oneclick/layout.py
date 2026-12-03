"""Per-scene split presets and verification of the actual visible Windows frames."""

from math import isfinite

from . import windows


RATIOS = (50, 60, 70)
TOLERANCE = 9


def edges(rect):
    x, y, width, height = rect
    return x, y, x + width, y + height


def overlap(first, second):
    x1, y1, r1, b1 = edges(first)
    x2, y2, r2, b2 = edges(second)
    return min(r1, r2) - max(x1, x2) > 0 and min(b1, b2) - max(y1, y2) > 0


def clean_layout(items, config):
    config = config if isinstance(config, dict) else {}
    ids = [item["id"] for item in items]
    pair = config.get("pair")
    if (not isinstance(pair, (list, tuple)) or len(pair) != 2
            or not all(isinstance(key, str) and key in ids for key in pair) or pair[0] == pair[1]):
        primary = next((item["id"] for item in items if item["type"] != "chat"), None)
        secondary = next((item["id"] for item in items if item["type"] == "chat" and item["id"] != primary), None)
        ordered = [key for key in (primary, secondary) if key is not None]
        pair = (ordered + [key for key in ids if key not in ordered])[:2]
    ratio = config.get("ratio")
    monitor = config.get("monitor")
    custom = config.get("custom")
    if (len(pair) != 2 or not isinstance(custom, dict) or set(custom) != set(pair)
            or any(not isinstance(rect, (list, tuple)) or len(rect) != 4
                   or not all(type(value) in (int, float) and isfinite(value) for value in rect)
                   or min(rect) < 0 or min(rect[2:]) <= 0 or max(edges(rect)) > 1.000001
                   for rect in custom.values()) or overlap(*custom.values())):
        custom = {}
    return {"pair": list(pair), "ratio": ratio if ratio in RATIOS else 60,
            "monitor": monitor if isinstance(monitor, str) and len(monitor) < 64 and monitor else "primary",
            "swapped": config.get("swapped") is True, "custom": custom}


def planned(preset, area):
    if not area or len(preset["pair"]) != 2:
        return {}
    x, y, right, bottom = area
    width, height = right - x, bottom - y
    if preset["custom"]:
        first, second = preset["pair"]
        positions = preset["custom"]
        if preset["swapped"]:
            positions = {first: positions[second], second: positions[first]}
        return {key: (x + round(left * width), y + round(top * height),
                      round((left + w) * width) - round(left * width),
                      round((top + h) * height) - round(top * height))
                for key, (left, top, w, h) in positions.items()}
    first, second = reversed(preset["pair"]) if preset["swapped"] else preset["pair"]
    left = round(width * preset["ratio"] / 100)
    return {first: (x, y, left, height), second: (x + left, y, width - left, height)}


def verify(targets, actual, area):
    if len(targets) != 2 or set(actual) != set(targets) or not all(actual.values()):
        return "有任务窗口未出现，或仍处于最小化状态。"
    if overlap(*actual.values()):
        return "窗口仍有重叠。应用可能限制了窗口尺寸。"
    x, y, right, bottom = area
    for key, rectangle in actual.items():
        left, top, end, base = edges(rectangle)
        if left < x - TOLERANCE or top < y - TOLERANCE or end > right + TOLERANCE or base > bottom + TOLERANCE:
            return "任务窗口未落在所选屏幕的可用区域。"
        if any(abs(value - target) > TOLERANCE for value, target in zip(edges(rectangle), edges(targets[key]))):
            return "窗口尺寸或位置未达到预设，可尝试调整分屏比例。"
    return ""


def exposure(claims, actual):
    return {key: windows.exposed_frame(claim, actual.get(key)) for key, claim in claims.items()}


def apply(preset, resources, area, cancelled, retries=2):
    targets = planned(preset, area)
    claims = {entry.resource_id: entry.claim for entry in resources
              if entry.resource_id in targets and entry.layout_proven and entry.claim}
    report = {"ok": False, "expected": targets, "actual": {key: windows.read_frame(claims.get(key)) for key in targets},
              "attempts": 0, "reason": "未能确认两个主要窗口，可手动排放或在分屏设置中更换主要窗口。"}
    if len(claims) != 2 or len({claim[0] for claim in claims.values()}) != 2:
        return report
    for attempt in range(retries + 1):
        if cancelled.is_set():
            report["reason"] = "分屏已取消。"
            break
        if attempt == 1 and report.get("exposed") and not all(report["exposed"].values()):
            windows.activate_owned(*claims[next(iter(targets))])
        for key, target in targets.items():
            windows.move_frame(claims[key], target, cancelled)
        if cancelled.wait(0.24 + attempt * 0.12):
            report["reason"] = "分屏已取消。"
            break
        report["attempts"] += 1
        report["actual"] = {key: windows.read_frame(claim) for key, claim in claims.items()}
        report["reason"] = verify(targets, report["actual"], area)
        if not report["reason"]:
            report["exposed"] = exposure(claims, report["actual"])
            if all(report["exposed"].values()):
                report["ok"] = True
                break
            report["reason"] = "窗口已排好，但仍被其他应用挡住。可从任务栏切回后重新分屏。"
    return report


def snapshot_custom(preset, claims, area):
    if not area or len(preset["pair"]) != 2:
        return None
    first, second = preset["pair"]
    if first not in claims or second not in claims or claims[first][0] == claims[second][0]:
        return None
    actual = {key: windows.read_frame(claims[key]) for key in (first, second)}
    if not all(actual.values()) or overlap(*actual.values()):
        return None
    left, top, right, bottom = area
    width, height = right - left, bottom - top
    custom = {}
    for key, (x, y, w, h) in actual.items():
        if x < left or y < top or x+w > right or y+h > bottom:
            return None
        custom[key] = [(x-left)/width, (y-top)/height, w/width, h/height]
    return custom
