"""Check the Pages build using independent browser storage and a version change."""

from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urljoin

from playwright.sync_api import expect, sync_playwright

from tools.build_ipad_pages import build

EXERCISE = "10000000000000000000000000000001"
OLD = "a" * 40
NEW = "b" * 40


class Handler(SimpleHTTPRequestHandler):
    def send_head(self):
        # The two fixture folders may be built in the same filesystem timestamp tick.
        if "If-Modified-Since" in self.headers:
            del self.headers["If-Modified-Since"]
        return super().send_head()

    def log_message(self, *_args):
        pass


def check(browser, base, *, switch=None):
    options = dict(viewport={"width":820,"height":1180}, is_mobile=True, has_touch=True)
    active = browser.new_context(**options)
    separate = browser.new_context(**options)
    test_url = base + "?task=" + EXERCISE
    diagnostics = test_url + "&diagnostics=1"
    direct = test_url + "&open=primary"
    alternate = "https://leetcode.com/problems/merge-sorted-array/"
    active.route("https://leetcode.com/problems/**", lambda route: route.fulfill(body="Test destination"))
    try:
        absent = separate.new_page()
        absent.goto(direct)
        expect(absent.get_by_role("heading", name="当前窗口找不到这个场景")).to_be_visible()
        expect(absent.get_by_role("link", name="打开固定公开示例")).to_have_attribute(
            "href", "https://leetcode.com/problems/climbing-stairs/")
        absent.goto(diagnostics)
        expect(absent.get_by_text("当前容器中的示例任务 · 未找到")).to_be_visible()

        page = active.new_page()
        response = page.goto(base)
        assert response.ok and page.evaluate("isSecureContext")
        build_id = page.locator('meta[name="oneclick-build"]').get_attribute("content")
        assert build_id and len(build_id) >= 12
        manifest = page.request.get(base + "manifest.webmanifest").json()
        manifest_url = base + "manifest.webmanifest"
        for property in ("start_url", "scope", "id"):
            assert urljoin(manifest_url, manifest[property]) == base
        for icon in manifest["icons"]:
            icon_url = urljoin(manifest_url, icon["src"])
            assert icon_url.startswith(base + "assets/" + build_id + "/")
            assert page.request.get(icon_url).ok
        assert page.locator("script[type=module]").get_attribute("src") == "./assets/" + build_id + "/app.js"
        expect(page.get_by_text("公开预览 · 请使用内置示例")).to_be_visible()
        assert not page.get_by_role("button", name="导入", exact=True).is_visible()
        assert not page.get_by_role("button", name="新建场景", exact=False).is_visible()

        page.get_by_role("button", name="载入三个示例").click()
        expect(page.locator(".scene")).to_have_count(3)
        page.wait_for_function("!!navigator.serviceWorker.controller")
        assert page.evaluate("navigator.serviceWorker.getRegistration().then(r => r.scope)") == base

        page.goto(test_url)
        page.get_by_role("button", name="设为下一题 · 合并两个有序数组").click()
        expect(page.get_by_text("合并两个有序数组", exact=True)).to_be_visible()
        fields = page.evaluate("""() => Object.keys(JSON.parse(localStorage.getItem(
          'oneclick-pages-demo-v1:' + new URL('./',location.href).pathname))).sort()""")
        assert fields == ["density", "enabled", "nextProblem", "recent", "theme"]

        route_tab = active.new_page()
        route_tab.goto(direct)
        assert route_tab.url == base
        expect(route_tab.get_by_role("link", name="网页 · leetcode.com")).to_have_attribute("href", alternate)
        assert route_tab.get_by_role("link", name="教学对话", exact=False).count() == 0
        route_tab.get_by_role("button", name="导出小组件配置").click()
        with route_tab.expect_download() as result:
            route_tab.get_by_role("button", name="保存配置").click()
        assert result.value.suggested_filename == f"oneclick-{EXERCISE}.json"
        assert json.loads(result.value.path().read_bytes()) == {"study":alternate, "chat":""}
        route_tab.reload()
        expect(route_tab.locator(".scene")).to_have_count(3)
        route_tab.close()
        absent.goto(diagnostics)
        expect(absent.get_by_text("当前容器中的示例任务 · 未找到")).to_be_visible()

        active.set_offline(True)
        page.goto(diagnostics)
        expect(page.get_by_text("离线缓存 · 可用")).to_be_visible()
        expect(page.get_by_text("当前容器中的示例任务 · 存在")).to_be_visible()
        page.goto(test_url)
        expect(page.get_by_text("合并两个有序数组", exact=True)).to_be_visible()
        active.set_offline(False)
        page.goto(base)
        proof = {"build":build_id, "scope":base, "secureContext":True, "manifestAndIcons":True,
                 "isolatedStorageFallback":True, "stableRouteAfterChange":True, "offlineReload":True}
        if switch:
            separate.close()
            page.evaluate("caches.open('other-project-do-not-remove')")
            switch()
            page.evaluate("navigator.serviceWorker.getRegistration().then(r => r.update())")
            for _ in range(40):
                has_waiting = page.evaluate("navigator.serviceWorker.getRegistration().then(r => !!r.waiting)")
                if has_waiting:
                    break
                page.wait_for_timeout(250)
            assert has_waiting, "The updated worker did not finish pre-caching."
            expect(page.locator('meta[name="oneclick-build"]')).to_have_attribute("content", OLD)
            page.get_by_role("button", name="设置").click()
            page.get_by_role("button", name="检查并更新").click()
            replacement = page
            expect(replacement.locator('meta[name="oneclick-build"]')).to_have_attribute("content", NEW)
            replacement.goto(diagnostics)
            expect(replacement.locator('meta[name="oneclick-build"]')).to_have_attribute("content", NEW)
            expect(replacement.get_by_text("离线缓存 · 可用")).to_be_visible()
            keys = replacement.evaluate("caches.keys()")
            assert "other-project-do-not-remove" in keys
            assert not any(key.endswith(":" + OLD) for key in keys)
            active.set_offline(True)
            replacement.goto(test_url)
            expect(replacement.get_by_text("合并两个有序数组", exact=True)).to_be_visible()
            proof["migration"] = {"previousShellUntilActivation":True, "activeBuild":NEW, "offlineAfterUpdate":True,
                                  "demoStatePreserved":True, "otherCachePreserved":True}
        return proof
    finally:
        active.close()
        separate.close()


def run():
    online = os.environ.get("ONECLICK_QA_PUBLIC_URL")
    proxy = os.environ.get("ONECLICK_QA_PROXY")
    with sync_playwright() as tool:
        browser = tool.chromium.launch(channel="chromium", proxy={"server":proxy} if proxy else None,
                                       downloads_path=Path.cwd() / ".qa" / "pages-downloads")
        if online:
            return check(browser, online)
        with TemporaryDirectory() as folder:
            first, second = (Path(folder) / version for version in ("old", "new"))
            build(first / "OneClick", OLD)
            build(second / "OneClick", NEW)
            active = [first]

            def handler(*args):
                return Handler(*args, directory=active[0])

            with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
                thread = Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    return check(browser, f"http://127.0.0.1:{server.server_port}/OneClick/",
                                 switch=lambda: active.__setitem__(0, second))
                finally:
                    server.shutdown()
                    thread.join()


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False))
