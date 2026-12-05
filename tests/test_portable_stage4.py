from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from oneclick.portable import MAX_BYTES, commit_import, load_file, plan_import, portable_url, project, validate, write_file
from oneclick.storage import ROOT, Store, scene


class PortableTaskTests(unittest.TestCase):
    def fixture(self):
        return load_file(ROOT / "examples" / "portable.json")

    def test_rejects_credentials_private_origins_and_ambiguous_addresses(self):
        addresses = (
            "javascript:alert(1)", "http://example.org/", "https://user@www.example.org/",
            "https://127.0.0.1/", "https://0x7f000001/", "https://private.local/",
            "https://example.org:8443/path", "https://example.org/a?session=example",
            "https://chatgpt.com/c/demo", "https://example.org/auth/next",
            "https://example.org/%61uth/next", "https://example.org/%2561uth/next",
            "https://example.org/a%2fb", "https://example.org/share/x",
            "https://example.org/#arbitrary", "https://example.org/\nwrong",
        )
        for address in addresses:
            with self.subTest(address=address), self.assertRaises(ValueError):
                portable_url(address)
        self.assertEqual(portable_url("https://github.com/python/cpython/blob/main/Lib/heapq.py#L129-L135"),
                         "https://github.com/python/cpython/blob/main/Lib/heapq.py#L129-L135")

    def test_projection_only_includes_approved_address_at_checkpoint(self):
        task = scene({"name":"示例", "resources":[
            {"type":"web","url":"https://example.org/before"},
            {"type":"chat","url":"https://chatgpt.com/c/demo"}]})
        lead, second = task["resources"]
        task["checkpoint"]["resources"][lead["id"]] = {"url":"https://example.org/now","title":"private fixture"}
        no_addresses = project([(task, set())])
        self.assertNotIn("link", no_addresses["tasks"][0]["resources"][0])
        data = project([(task, {lead["id"], second["id"]})])
        self.assertEqual(data["tasks"][0]["resources"][0]["link"], "https://example.org/now")
        raw = json.dumps(data)
        self.assertNotIn("private fixture", raw)
        self.assertNotIn("demo", raw)
        self.assertNotIn("devices", raw)

    def test_import_repeated_id_same_name_and_local_restore(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            store = Store(folder)
            original = store.tasks
            existing = deepcopy(original[0])
            data = self.fixture()
            same_id = data["tasks"][0] | {"id":existing["id"]}
            same_name = data["tasks"][1] | {"name":existing["name"]}
            file = folder / "example.json"
            write_file(file, data | {"tasks":[same_id, same_name, data["tasks"][2]]})
            rows = plan_import(load_file(file), store.tasks)
            self.assertIsNone(rows[0][2])
            self.assertEqual(rows[1][2]["name"], existing["name"])
            self.assertEqual(rows[1][2]["id"], same_name["id"])
            additions = [row[2] for row in rows if row[2]]
            backup = commit_import(store, additions)
            self.assertTrue(backup.is_file())
            reloaded = Store(folder)
            self.assertEqual(len(reloaded.tasks), len(original) + 2)
            self.assertTrue(all(row[2] is None for row in plan_import(data | {"tasks":[same_id, same_name]}, reloaded.tasks)))
            self.assertEqual(json.loads(backup.read_bytes())["tasks"], original)
            restored = folder / "recovery"
            restored.mkdir()
            (restored / "settings.json").write_bytes(backup.read_bytes())
            self.assertEqual(Store(restored).tasks, original)

    def test_failed_store_commit_keeps_settings_and_backup(self):
        with TemporaryDirectory() as temp:
            store = Store(Path(temp))
            store.save()
            previous = store.path.read_bytes()
            candidates = [candidate for _, _, candidate in plan_import(self.fixture(), store.tasks) if candidate]
            with patch.object(store, "save", side_effect=OSError), self.assertRaises(OSError):
                commit_import(store, candidates)
            self.assertEqual(store.path.read_bytes(), previous)
            self.assertEqual(len(list(store.directory.glob("settings.before-portable-*.json"))), 1)

    def test_unknown_fields_versions_duplicate_ids_and_size(self):
        data = self.fixture()
        for invalid in (data | {"version":2}, data | {"tasks":[data["tasks"][0]] * 2},
                        data | {"devices":{}}, data | {"tasks":[data["tasks"][0] | {"path":"fixture"}]}):
            with self.subTest(value=invalid), self.assertRaises(ValueError):
                validate(invalid)
        with TemporaryDirectory() as temp:
            file = Path(temp) / "oversized.json"
            file.write_bytes(b" " * (MAX_BYTES + 1))
            with self.assertRaises(ValueError):
                load_file(file)
