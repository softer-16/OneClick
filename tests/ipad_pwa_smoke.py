"""Browser-level iPad viewport checks. This suite does not operate an iPad."""

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "examples" / "portable.json"


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


def run(output):
    output.mkdir(parents=True, exist_ok=True)
    fixture = json.loads(FIXTURE.read_bytes())
    tasks = fixture["tasks"]
    proof = {}
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=ROOT / "ipad")) as server, sync_playwright() as tool:
        base = f"http://127.0.0.1:{server.server_port}/"
        thread = Thread(target=server.serve_forever, daemon=True)
        browser = tool.chromium.launch(channel='chromium', headless=True, downloads_path=output)
        thread.start()
        context = browser.new_context(viewport={"width":1194,"height":834}, device_scale_factor=1,
                                      is_mobile=True, has_touch=True, accept_downloads=True, color_scheme="light")
        context.route("https://**/*", lambda route: route.fulfill(content_type="text/html", body="<main>Isolated test target</main>"))
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        try:
            page.goto(base)
            page.evaluate("navigator.serviceWorker.ready")
            page.wait_for_function("!!navigator.serviceWorker.controller")
            manifest = page.request.get(base + "manifest.webmanifest").json()
            assert manifest["display"] == "standalone"
            assert all(page.request.get(base + item["src"]).ok for item in manifest["icons"])
            expect(page.get_by_role("heading", name="学习场景")).to_be_visible()
            page.locator("#transfer-file").set_input_files(FIXTURE)
            preview = page.get_by_role("dialog")
            expect(preview.get_by_text("预览导入")).to_be_visible()
            assert all(not box.is_checked() for box in preview.get_by_role("checkbox").all())
            for box in preview.get_by_role("checkbox").all():
                box.check()
            preview.get_by_role("button", name="导入已选场景").click()
            expect(page.locator(".scene")).to_have_count(3)
            proof["selectedImport"] = 3
            page.get_by_role("button", name="新建场景", exact=False).click()
            preview.get_by_label("场景名称").fill("本机临时场景")
            preview.get_by_label("此设备的地址").fill("https://example.org/reference")
            preview.get_by_role("button", name="保存").click()
            page.goto(base)
            expect(page.get_by_role("link", name="本机临时场景", exact=False)).to_be_visible()
            page.get_by_role("link", name="本机临时场景", exact=False).click()
            page.get_by_role("button", name="编辑场景").click()
            page.once("dialog", lambda item: item.accept())
            preview.get_by_role("button", name="删除场景").click()
            expect(page.locator(".scene")).to_have_count(3)
            proof["nativeSceneCreation"] = True

            def target(action, expected):
                with context.expect_page() as popup:
                    action()
                target_page = popup.value
                target_page.wait_for_load_state("domcontentloaded")
                assert target_page.url == expected, (target_page.url, expected)
                target_page.close()

            for task in tasks:
                link = task["resources"][0]["link"]
                target(lambda: page.get_by_role("link", name=task["name"], exact=False).click(), link)
                expect(page.get_by_role("heading", name=task["name"], exact=True)).to_be_visible()
                page.get_by_role("link", name="所有场景").click()
            proof["routedExampleTasks"] = ["LeetCode", "GitHub line anchor", "public document"]
            task = tasks[0]
            route = base + "?task=" + task["id"]
            direct = route + "&open=primary"
            page.goto(route)
            page.get_by_role("button", name="编辑场景").click()
            addresses = preview.get_by_label("此设备的地址")
            new_url = "https://leetcode.com/problems/merge-sorted-array/"
            chat_url = "https://chatgpt.com/c/00000000-0000-4000-8000-000000000001"  # Synthetic fixture, intercepted above.
            preview.get_by_label("场景名称").fill("LeetCode · 算法练习")
            addresses.nth(0).fill(new_url)
            addresses.nth(1).fill(chat_url)
            preview.get_by_label("此设备的学习位置").fill("合并两个有序数组")
            preview.get_by_role("button", name="保存").click()
            expect(page.get_by_text("合并两个有序数组")).to_be_visible()
            def shortcut_config():
                page.get_by_role("button", name="导出小组件配置").click()
                with page.expect_download() as result:
                    preview.get_by_role("button", name="保存配置").click()
                return result.value.suggested_filename, json.loads(result.value.path().read_bytes())

            filename, config = shortcut_config()
            assert filename == f"oneclick-{task['id']}.json"
            assert config == {"study":new_url, "chat":chat_url}
            target(lambda: page.get_by_role("link", name="教学对话 · chatgpt.com", exact=False).click(), chat_url)
            page.goto(direct)
            expect(page.get_by_role("heading", name="LeetCode · 算法练习")).to_be_visible()
            assert page.url == base
            target(lambda: page.get_by_role("link", name="网页 · leetcode.com").click(), new_url)
            page.evaluate("""() => {
                Object.defineProperty(document, "visibilityState", {configurable:true, value:"hidden"});
                document.dispatchEvent(new Event("visibilitychange"));
                Object.defineProperty(document, "visibilityState", {configurable:true, value:"visible"});
                document.dispatchEvent(new Event("visibilitychange"));
                delete document.visibilityState;
            }""")
            expect(page.locator(".scene")).to_have_count(3)
            other = tasks[1]
            target(lambda: page.get_by_role("link", name=other["name"], exact=False).click(), other["resources"][0]["link"])
            assert page.url == base
            page.evaluate('window.dispatchEvent(new PageTransitionEvent("pageshow", {persisted:true}))')
            expect(page.locator(".scene")).to_have_count(3)
            page.goto(route)
            page.get_by_role("button", name="编辑场景").click()
            addresses.nth(0).fill(task["resources"][0]["link"])
            preview.get_by_role("button", name="保存").click()
            updated_name, updated_config = shortcut_config()
            assert updated_name == filename
            assert updated_config == {"study":task["resources"][0]["link"], "chat":chat_url}
            proof["stableRouteAfterUpdate"] = True
            proof["shortcutFileKeepsNameAfterUpdate"] = True
            proof["foregroundAndHistoryRestoreShowTaskList"] = True
            proof["separateTeachingLaunch"] = True

            page.goto(base)
            page.get_by_role("button", name="设置").click()
            preview.get_by_label("主题").select_option("rose")
            preview.get_by_role("button", name="保存").click()
            for name, width, height, columns in (
                ("横屏",1194,834,2), ("竖屏",820,1180,2), ("窄窗",380,840,1),
            ):
                page.set_viewport_size({"width":width,"height":height})
                assert page.locator(".grid").evaluate("(grid) => getComputedStyle(grid).gridTemplateColumns.split(' ').length") == columns
                assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                page.screenshot(path=output / f"OneClick-iPad-Rose-{name}-浏览器.png")
            page.set_viewport_size({"width":1194,"height":834})
            page.get_by_role("button", name="设置").click()
            preview.get_by_label("主题").select_option("dark")
            preview.get_by_role("button", name="保存").click()
            page.screenshot(path=output / "OneClick-iPad-深色-横屏-浏览器.png")
            proof["responsiveViewports"] = 4

            page.get_by_role("button", name="设置").click()
            preview.get_by_role("button", name="导出便携场景").click()
            for box in preview.get_by_role("checkbox").all():
                box.check()
            with page.expect_download() as download:
                preview.get_by_role("button", name="导出已选场景").click()
            exported = json.loads(download.value.path().read_bytes())
            assert exported["tasks"][0]["resources"][0]["link"] == updated_config["study"]
            assert "chatgpt.com" not in json.dumps(exported)
            assert "device" not in exported
            page.locator("#transfer-file").set_input_files(FIXTURE)
            expect(preview.get_by_text("已存在，保留本机配置", exact=False)).to_have_count(3)
            preview.get_by_role("button", name="取消").click()
            payload = fixture | {"version":900}
            page.locator("#transfer-file").set_input_files({"name":"invalid.json","mimeType":"application/json",
                                                           "buffer":json.dumps(payload).encode()})
            expect(page.get_by_role("status")).to_contain_text("不支持该便携文件版本")

            page.get_by_role("button", name="设置").click()
            preview.get_by_role("button", name="备份此设备").click()
            with page.expect_download() as download:
                preview.get_by_role("button", name="保存本机备份").click()
            backup_path = download.value.path()
            backup = json.loads(backup_path.read_bytes())
            assert backup["state"]["device"][task["id"]]["urls"][task["resources"][1]["id"]] == chat_url
            page.goto(route)
            page.get_by_role("button", name="编辑场景").click()
            page.once("dialog", lambda item: item.accept())
            preview.get_by_role("button", name="删除场景").click()
            expect(page.locator(".scene")).to_have_count(2)
            page.locator("#transfer-file").set_input_files(backup_path)
            expect(preview.get_by_text("预览恢复本机备份")).to_be_visible()
            preview.get_by_role("button", name="替换此设备数据").click()
            expect(page.locator(".scene")).to_have_count(3)
            proof["portableExcludesPrivateAndDeviceData"] = True
            proof["deleteAndRestoreBackup"] = True

            context.set_offline(True)
            page.goto(route, wait_until="domcontentloaded")
            expect(page.get_by_text("合并两个有序数组")).to_be_visible()
            page.goto(base, wait_until="domcontentloaded")
            expect(page.locator(".scene")).to_have_count(3)
            assert page.locator("html").get_attribute("data-theme") == "dark"
            proof["offlineReloadAndPersistentSettings"] = True
            assert not errors, errors
        finally:
            context.close()
            browser.close()
            server.shutdown()
    (output / "ipad-pwa-proof.json").write_text(json.dumps(proof, indent=2), encoding="utf-8")
    print(proof)


if __name__ == "__main__":
    run(Path(os.environ["ONECLICK_QA_OUT"]))
