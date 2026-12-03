"""Phase 2 requirements that need explicit regression coverage."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from oneclick import windows
from oneclick.bridge import Bridge
from oneclick.launch import BrowserHandoff, Resource, identity, run_task
from oneclick.storage import ROOT, Store, effective_resources, scene


class SceneTests(unittest.TestCase):
    def setUp(self):
        home = TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.path = Path(home.name)

    def legacy(self):
        data = json.loads((ROOT / "examples" / "tasks.json").read_bytes())
        data["tasks"][1]["project"] = str(ROOT / "examples")
        data.update(topmost=False, position=[105, 302])
        original = json.dumps(data, ensure_ascii=False).encode("utf8")
        (self.path / "settings.json").write_bytes(original)
        return data, original

    def test_migration_preserves_exact_backup_tasks_and_orb_position(self):
        old, original = self.legacy()
        store = Store(self.path)
        self.assertEqual(store.backup.read_bytes(), original)
        self.assertEqual([item["id"] for item in old["tasks"]], [item["id"] for item in store.tasks])
        self.assertEqual(store.position, [105, 302])
        self.assertFalse(store.topmost)
        self.assertEqual(Store(self.path).tasks, store.tasks)

    def test_failed_migration_leaves_original_bytes(self):
        _, original = self.legacy()
        with patch("oneclick.storage.atomic_json", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                Store(self.path)
        self.assertEqual((self.path / "settings.json").read_bytes(), original)
        self.assertEqual((self.path / "settings.v1.backup.json").read_bytes(), original)

    def test_initial_state_and_resume_are_independent(self):
        store = Store(self.path)
        old = store.tasks[0]
        updated = scene(old | {"checkpoint": {"resources": {
            old["resources"][0]["id"]: {"url": "https://example.com/after", "scroll": [0, 790]}
        }}})
        store.save(tasks=[updated])
        reopened = Store(self.path).tasks[0]
        self.assertEqual(reopened["resources"][0]["url"], old["resources"][0]["url"])
        self.assertEqual(next(effective_resources(reopened))["url"], "https://example.com/after")

    def test_missing_checkpoint_file_falls_back_to_initial(self):
        task = Store(self.path).tasks[1]
        original = task["resources"][0]
        task["checkpoint"]["resources"][original["id"]] = {"file": str(self.path / "absent.py")}
        self.assertEqual(next(effective_resources(task))["file"], original["file"])

    def test_generic_scene_opens_pdf_website_and_chat(self):
        pdf = self.path / "study.pdf"
        pdf.write_bytes(b"%PDF-1.4\n")
        task = scene({"name": "pdf example", "resources": [
            {"type": "file", "path": str(pdf)}, {"type": "web", "url": "https://example.org/"},
            {"type": "chat", "url": "https://chatgpt.com/"},
        ]})
        with patch.object(windows, "browser_executable", return_value=None), patch(
                "oneclick.launch.os.startfile") as shell:
            outcome = run_task(task, self.path, None, Event())
        self.assertTrue(all(entry.requested for entry in outcome))
        self.assertEqual(shell.call_count, 3)

    def test_runtime_claim_controls_repeat_and_recovery(self):
        task = Store(self.path).tasks[0]
        item = task["resources"][0]
        key = item["id"]
        cached = Resource("网页", 0, item["url"], claim=(110, 32, 99), identity=identity(item))
        for still_open in (True, False):
            with patch.object(windows, "owned", return_value=still_open), patch.object(
                    windows, "browser_executable", return_value=None), patch("oneclick.launch.os.startfile") as shell:
                outcome = run_task(task, self.path, None, Event(), {key: cached})
            self.assertEqual(outcome[0].reused, still_open)
            self.assertEqual(shell.call_count, 1 if still_open else 2)

    def test_handoff_page_has_direct_recovery_link(self):
        server = BrowserHandoff()
        target = Resource("test", 0, "https://example.org/?a=1&b=2")
        try:
            with urlopen(server.url(target), timeout=3) as response:
                page = response.read().decode("utf8")
        finally:
            server.close()
        self.assertFalse(target.redirected)
        self.assertIn('href="https://example.org/?a=1&amp;b=2"', page)

    def test_lost_bridge_cannot_fake_a_capture(self):
        bridge = Bridge(self.path, 0)
        request = Request(f"http://127.0.0.1:{bridge.server.server_port}/v2/control",
                          headers={"Authorization": "Bearer " + bridge.token})
        with urlopen(request, timeout=2) as response:
            self.assertEqual(response.status, 200)
        bridge.close()
        with self.assertRaises(URLError):
            urlopen(request, timeout=2)
        self.assertEqual(list(bridge.drain()), [])

    def test_recognized_but_unhanded_window_offers_recovery_without_reuse(self):
        task = Store(self.path).tasks[0]
        task["resources"] = task["resources"][:1]

        def mark(entries, *_args):
            entries[0].window = True
            entries[0].claim = (12, 45, 67)

        with patch.object(windows, "browser_executable", return_value=Path("chrome.exe")), patch(
                "oneclick.launch.spawn") as spawn, patch("oneclick.launch.arrange", side_effect=mark), patch.object(
                windows, "forget") as forget:
            result = run_task(task, self.path, None, Event())[0]
        self.assertTrue(result.window)
        self.assertFalse(result.redirected)
        self.assertIsNone(result.claim)
        self.assertIn("直接打开目标网页", result.issue)
        spawn.assert_called_once()
        forget.assert_called_once_with(12, 45, 67)

    def test_auth_origin_and_user_tracking(self):
        bridge = Bridge(self.path, 0)
        self.addCleanup(bridge.close)
        task = Store(self.path).tasks[0]
        bridge.publish([task])
        address = f"http://127.0.0.1:{bridge.server.server_port}/v2/events"

        def post(event, token=None, origin=None):
            headers = {"Content-Type": "application/json"}
            if token:
                headers["Authorization"] = "Bearer " + token
            if origin:
                headers["Origin"] = origin
            request = Request(address, json.dumps(event).encode(), headers)
            with urlopen(request, timeout=3) as response:
                return response.status

        item = task["resources"][0]
        event = {"source": "browser", "mode": "manual", "task": task["id"], "resource": item["id"],
                 "state": {"url": "https://example.org/new", "title": "Test page", "scroll": [0, 100]}}
        for token, origin in ((None, None), (bridge.token, "https://example.invalid")):
            with self.assertRaises(HTTPError) as denied:
                post(event, token, origin)
            self.assertEqual(denied.exception.code, 403)
        with self.assertRaises(HTTPError):
            post(event | {"mode": "auto"}, bridge.token)
        with self.assertRaises(HTTPError):
            post(event | {"state": {"url": "https://example.org/?access_token=fixture"}}, bridge.token)
        self.assertEqual(post(event, bridge.token, "chrome-extension://" + "a" * 32), 202)
        self.assertEqual(list(bridge.drain())[0]["state"]["scroll"], [0, 100])
