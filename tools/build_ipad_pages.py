"""Build a public demo from an explicit allowlist. No local tasks enter the output."""

import argparse
import json
from pathlib import Path
import re
import shutil

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "ipad"
ASSETS = (
    "style.css", "app.js", "portable.js", "device.js", "demo.js",
    "icon-180.png", "icon-192.png", "icon-512.png",
)
PUBLIC_LINKS = {
    "https://leetcode.com/problems/climbing-stairs/",
    "https://github.com/python/cpython/blob/main/Lib/heapq.py#L129",
    "https://www.gutenberg.org/ebooks/1342",
}


def build(destination, release):
    if not re.fullmatch(r"[a-f0-9]{12,40}", release):
        raise ValueError("Release must be a hexadecimal commit identifier.")
    examples = json.loads((ROOT / "examples" / "portable.json").read_text(encoding="utf-8"))["tasks"]
    links = {item["link"] for task in examples for item in task["resources"] if "link" in item}
    if links != PUBLIC_LINKS or len(examples) != 3:
        raise ValueError("Review the public example allowlist.")
    first = examples[0]
    if first["resources"][0].get("link") != "https://leetcode.com/problems/climbing-stairs/":
        raise ValueError("The first public example supplies the changeable exercise.")
    if destination.exists() and any(destination.iterdir()):
        raise ValueError("Build into a new or empty directory.")
    prefix = f"./assets/{release}/"
    assets = destination / "assets" / release
    assets.mkdir(parents=True)
    for file in ASSETS:
        shutil.copyfile(SOURCE / file, assets / file)
    config = {"build":release, "publicPreview":True, "examples":examples}
    (assets / "release.js").write_text("export const release = " + json.dumps(config, ensure_ascii=False) + ";\n", encoding="utf-8")

    html = (SOURCE / "index.html").read_text(encoding="utf-8")
    html = html.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n  <meta name="oneclick-build" content="' + release + '">')
    for file in ("style.css", "app.js", "icon-180.png", "icon-192.png"):
        html = html.replace('"./' + file + '"', '"' + prefix + file + '"')
    (destination / "index.html").write_text(html, encoding="utf-8")

    manifest = json.loads((SOURCE / "manifest.webmanifest").read_text(encoding="utf-8"))
    for icon in manifest["icons"]:
        icon["src"] = prefix + icon["src"]
    (destination / "manifest.webmanifest").write_text(json.dumps(manifest, ensure_ascii=False) + "\n", encoding="utf-8")
    worker = (SOURCE / "sw.js").read_text(encoding="utf-8")
    worker = worker.replace('const release = "local-development";', f'const release = "{release}";')
    worker = worker.replace('const assetPrefix = "./";', f'const assetPrefix = "{prefix}";')
    (destination / "sw.js").write_text(worker, encoding="utf-8")
    (destination / ".nojekyll").touch()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("destination", type=Path)
    parser.add_argument("release")
    args = parser.parse_args()
    build(args.destination, args.release)
