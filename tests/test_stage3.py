"""Stage 3 resource ownership, layout and privacy regressions."""

from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
import unittest
from unittest.mock import patch

from oneclick import windows
from oneclick.browser_sessions import BrowserSessions, capture_address
from oneclick.hotkeys import virtual_key
from oneclick.launch import Resource, identity, run_task
from oneclick.storage import Store, scene


class BindingsTests(unittest.TestCase):
    def setUp(self):
        fixture = TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        self.path = Path(fixture.name)
        self.a, self.b = "1" * 32, "2" * 32
        self.r = "3" * 32
        self.marker = "http://127.0.0.1:4850/" + "4" * 32
        self.targets = [{"task": key, "resource": self.r, "type": "web", "tracking": True,
                         "origin": "https://example.test", "url": "https://example.test/b", "scroll": [0, 42]}
                        for key in (self.a, self.b)]
        self.sessions = BrowserSessions(self.path)
        self.sessions.publish(self.targets)

    def issue(self, key):
        return self.sessions.issue(key, self.r, "https://example.test/b", self.marker)

    def test_ticket_checks_marker_and_single_use(self):
        ticket = self.issue(self.a)
        with self.assertRaises(ValueError):
            self.sessions.claim(ticket, self.marker + "x")
        claim = self.sessions.claim(ticket, self.marker)
        self.assertEqual(claim["restore"], ["https://example.test/b", [0, 42]])
        with self.assertRaises(ValueError):
            self.sessions.claim(ticket, self.marker)
        self.assertTrue(self.sessions.accepts(self.a, self.r, claim["lease"], "https://example.test/b"))
        self.assertFalse(self.sessions.accepts(self.b, self.r, claim["lease"], "https://example.test/b"))

    def test_old_lease_is_rejected_after_reclaim_and_restart(self):
        old = self.sessions.claim(self.issue(self.a), self.marker)["lease"]
        new = self.sessions.claim(self.issue(self.a), self.marker)["lease"]
        reopened = BrowserSessions(self.path)
        reopened.publish(self.targets)
        self.assertFalse(reopened.accepts(self.a, self.r, old, "https://example.test/a"))
        self.assertTrue(reopened.accepts(self.a, self.r, new, "https://example.test/a"))
        self.assertFalse(reopened.accepts(self.a, self.r, new, "https://other.test/a"))
        reopened.publish(self.targets[1:])
        self.assertFalse(reopened.accepts(self.a, self.r, new, "https://example.test/a"))

    def test_focus_requires_live_lease_and_authenticated_receipt(self):
        lease = self.sessions.claim(self.issue(self.a), self.marker)["lease"]
        self.assertIsNone(self.sessions.focus(self.a, self.r))
        self.sessions.request_capture("query")
        self.sessions.listen([lease], None)
        outcome = []
        thread = Thread(target=lambda: outcome.append(self.sessions.focus(self.a, self.r)))
        thread.start()
        calls = self.sessions.listen([lease], "query")["focus"]
        self.assertEqual(len(calls), 1)
        self.sessions.acknowledge(lease, "wrong", True)
        self.sessions.acknowledge(lease, calls[0]["ticket"], True)
        thread.join(3)
        self.assertEqual(outcome, [True])

    def test_private_or_intermediate_urls_are_not_captured(self):
        for address in ("https://example.test/oauth/authorize", "https://login.example.test/",
                        "https://example.test/lesson?state=temporary",
                        "https://example.test/a#/callback?id_token=demo"):
            with self.subTest(address=address), self.assertRaises(ValueError):
                capture_address(address)
        self.assertEqual(capture_address("https://example.test/lesson?section=arrays"),
                         "https://example.test/lesson?section=arrays")

    def test_v2_appearance_addition_and_code_switch_reuse(self):
        store = Store(self.path)
        code = store.tasks[1]
        first = code["resources"][0]
        edited = scene(code | {"resources": [first], "checkpoint": {"resources": {
            first["id"]: {"project":first["project"],"file":"sample_b.py","line":8,"column":12},
        }}})
        store.save(tasks=[edited], appearance={"theme":"graphite","hotkeys":{"save":""}})
        reopened = Store(self.path)
        self.assertEqual(reopened.appearance["theme"], "graphite")
        self.assertEqual(reopened.appearance["hotkeys"]["save"], "")
        saved = Resource("VS Code", 0, claim=(20, 40, 60), identity=identity(first))
        with patch.object(windows, "owned", return_value=True), patch.object(
                windows, "activate_owned", return_value=True) as activate:
            result = run_task(reopened.tasks[0], self.path, None, Event(), {first["id"]:saved})[0]
        self.assertTrue(result.reused and result.foreground and not result.requested)
        activate.assert_called_once_with(20, 40, 60)

    def test_shortcut_shape(self):
        self.assertEqual(virtual_key("Ctrl+Alt+K"), (0x4003, 75))
        self.assertEqual(virtual_key("Ctrl+Alt+F9"), (0x4003, 0x78))
        for text in ("K", "Alt+Ctrl+F12", "Ctrl+K, Ctrl+D", "Meta+Ctrl+K"):
            with self.assertRaises(ValueError, msg=text):
                virtual_key(text)

class ProgressTests(unittest.TestCase):
    def test_browser_and_editor_retry_and_ignore_deleted_task(self):
        from PySide6.QtCore import QObject
        from PySide6.QtWidgets import QApplication
        from oneclick.bridge import Bridge
        from oneclick.progress import Progress

        app = QApplication.instance() or QApplication([])
        parent = QObject()
        with TemporaryDirectory() as folder:
            directory = Path(folder)
            store = Store(directory)
            browser, source = store.tasks
            text, code = browser["resources"][0], source["resources"][0]
            task = scene({"name":"QA linked scene", "resources":[text, code]})
            store.save(tasks=[task])
            bridge = Bridge(directory, 0)
            progress = Progress(store, bridge, parent)
            try:
                events = [
                    {"source":"browser", "mode":"manual", "resource":text["id"],
                     "state":{"url":"https://example.test/continued", "title":"QA page"}},
                    {"source":"vscode", "mode":"manual", "resource":code["id"],
                     "state":{"project":code["project"], "file":"sample_b.py", "line":8, "column":12}},
                ]
                for data in events:
                    normalized = bridge.normalize(data | {"task":task["id"]})
                    progress.pending[(task["id"], data["resource"])] = normalized
                with patch.object(store, "save", side_effect=OSError):
                    progress.flush()
                self.assertEqual(len(progress.pending), 2)
                progress.flush()
                states = Store(directory).tasks[0]["checkpoint"]["resources"]
                self.assertEqual(states[text["id"]]["title"], "QA page")
                self.assertEqual(states[code["id"]]["column"], 12)

                progress.pending[(task["id"], code["id"])] = normalized
                store.save(tasks=[])
                progress.publish()
                progress.flush()
                self.assertEqual(Store(directory).tasks, [])
            finally:
                progress.close()
                bridge.close()
