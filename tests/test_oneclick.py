"""Automated tests for task data, launch outcomes and the Qt Widgets entry."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

from PySide6.QtCore import QLockFile, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from oneclick import launch, windows
from oneclick.storage import Store, scene, validated_task, web_url
from oneclick.ui import Launcher
from oneclick.scene_ui import ResourceEditor, SceneEditor


class TaskTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)

    def test_url_validation(self):
        for invalid in ("", "file:///C:/x", "https://", "https://host:99999/",
                        "https://a:b@host/", "https://host/has space", "https://host/\r\n"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                web_url(invalid)
        self.assertEqual(web_url("https://example.org/中文?q=题"), "https://example.org/%E4%B8%AD%E6%96%87?q=%E9%A2%98")

    def test_fresh_store_and_update_preserve_the_id(self):
        store = Store(self.path)
        self.assertEqual([item["resources"][0]["type"] for item in store.tasks], ["web", "code"])
        task = store.tasks[0]
        updated = scene({**task, "name": "改名"})
        store.save(tasks=[updated], position=[42, 84], topmost=False)
        reopened = Store(self.path)
        self.assertEqual(reopened.tasks, [updated])
        self.assertEqual(reopened.tasks[0]["id"], task["id"])
        self.assertEqual(reopened.position, [42, 84])
        self.assertFalse(reopened.topmost)
        self.assertEqual(json.loads(reopened.path.read_text(encoding="utf-8"))["version"], 2)
        reopened.save(tasks=[])
        self.assertEqual(Store(self.path).tasks, [])

    def test_bad_config_is_preserved(self):
        path = self.path / "settings.json"
        path.write_text('{"version": 99}', encoding="utf-8")
        with self.assertRaises(ValueError):
            Store(self.path)
        self.assertEqual(path.read_text(encoding="utf-8"), '{"version": 99}')

    def test_code_path_can_be_relative_and_removed(self):
        project = self.path / "中文 space"
        project.mkdir()
        file = project / "demo.py"
        file.write_text("pass\n", encoding="utf-8")
        task = dict(kind="code", name="示例", chat_url="https://example.org/",
                    project=str(project), file="demo.py", line=1, column=1)
        self.assertEqual(validated_task(task, check_paths=True)["file"], "demo.py")
        file.unlink()
        with self.assertRaisesRegex(ValueError, "代码文件"):
            validated_task(task, check_paths=True)
        task["line"] = 0
        with self.assertRaisesRegex(ValueError, "整数"):
            validated_task(task)

    def test_failed_atomic_save_preserves_previous_config(self):
        store = Store(self.path)
        store.save(topmost=False)
        with patch("oneclick.storage.os.replace", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                store.save(topmost=True)
        self.assertFalse(Store(self.path).topmost)
        self.assertFalse(store.topmost)


class LayoutTests(unittest.TestCase):
    def test_60_40_with_negative_monitor_origin(self):
        self.assertEqual(windows.split_area((-1600, -30, 0, 870)),
                         ((-1600, -30, 960, 900), (-640, -30, 640, 900)))

    def test_preexisting_windows_are_excluded_before_matching(self):
        with patch.object(windows, "handles", return_value={10, 12}), patch.object(
                windows, "matches", return_value=401) as match:
            self.assertEqual(windows.candidates({10}, "marker", Path("browser.exe"), False), [(12, 401)])
            match.assert_called_once_with(12, "marker", Path("browser.exe"), False)

    def test_duplicate_candidates_are_not_placed(self):
        task = launch.Resource("LeetCode", 0, "https://example.org/", Path("browser.exe"),
                               "marker", requested=True)
        with patch.object(windows, "candidates", return_value=[(10, 12), (11, 12)]), patch.object(
                windows, "place") as place:
            launch.arrange([task], set(), (0, 0, 1000, 800), Event())
        place.assert_not_called()
        self.assertIn("多个匹配", task.issue)

    def test_timeout_does_not_undo_request(self):
        task = launch.Resource("LeetCode", 0, "https://example.org/", Path("browser.exe"),
                               "marker", requested=True)
        with patch.object(launch, "WINDOW_TIMEOUT", 0.01), patch.object(
                windows, "candidates", return_value=[]), patch.object(windows, "place") as place:
            launch.arrange([task], set(), (0, 0, 1000, 800), Event())
        place.assert_not_called()
        self.assertTrue(task.requested)
        self.assertFalse(task.window)
        self.assertIn("未能唯一确认", task.issue)

    def test_one_of_two_resources_can_fail_without_blocking_the_other(self):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            task = Store(directory).tasks[1]
            task["resources"][0]["project"] = str(directory / "missing")
            with patch.object(windows, "handles", return_value=set()), patch.object(
                    windows, "browser_executable", return_value=None), patch.object(
                    launch.os, "startfile") as startfile:
                left, right = launch.run_task(task, directory, None, Event())
        self.assertFalse(left.requested)
        self.assertIn("项目文件夹", left.issue)
        self.assertTrue(right.requested)
        startfile.assert_called_once_with(task["resources"][1]["url"])


class WidgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)

    def test_panel_orb_and_position_restore(self):
        launcher = Launcher(Store(self.path))
        launcher.show()
        self.app.processEvents()
        self.assertEqual((launcher.orb.width(), launcher.orb.height()), (48, 48))
        self.assertEqual(launcher.width(), 48)
        QTest.mouseClick(launcher.orb, Qt.MouseButton.LeftButton)
        self.assertTrue(launcher.panel.isVisible())
        self.assertEqual(len(launcher.start_buttons), 2)
        QTest.mouseClick(launcher.orb, Qt.MouseButton.LeftButton)
        self.assertFalse(launcher.panel.isVisible())
        old_position = QPoint(launcher.anchor)
        QTest.mousePress(launcher.orb, Qt.MouseButton.LeftButton, pos=QPoint(20, 14))
        QTest.mouseMove(launcher.orb, QPoint(21, 36))
        QTest.mouseRelease(launcher.orb, Qt.MouseButton.LeftButton, pos=QPoint(21, 36))
        position = launcher.anchor
        self.assertGreater(position.y(), old_position.y())
        self.assertFalse(launcher.expanded)
        launcher.pin.setChecked(False)
        launcher.close()
        restored = Launcher(Store(self.path))
        restored.show()
        self.app.processEvents()
        self.assertEqual(restored.anchor, position)
        self.assertFalse(restored.pin.isChecked())
        restored.close()

    def test_task_editor_blocks_bad_url_and_supports_edit(self):
        launcher = Launcher(Store(self.path))
        entry = ResourceEditor(launcher, "web")
        entry.fields["url"].setText("invalid")
        entry.save()
        self.assertIsNone(entry.value)
        self.assertTrue(entry.error.text())
        entry.fields["url"].setText("https://example.org/problem")
        entry.save()
        editor = SceneEditor(launcher, captured=[entry.value])
        editor.name.setText("测试任务")
        editor.save()
        saved = editor.value
        self.assertEqual(saved["name"], "测试任务")
        edit = SceneEditor(launcher, saved)
        edit.name.setText("已修改")
        edit.save()
        self.assertEqual(edit.value["id"], saved["id"])
        self.assertEqual(edit.value["name"], "已修改")
        launcher.close()

    def test_confirm_delete_only_changes_the_task_list(self):
        launcher = Launcher(Store(self.path))
        task = launcher.store.tasks[1]
        file = Path(task["resources"][0]["project"]) / task["resources"][0]["file"]
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
            launcher.delete_task(task)
        self.assertEqual(len(launcher.store.tasks), 2)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            launcher.delete_task(task)
        self.assertEqual(len(Store(self.path).tasks), 1)
        self.assertTrue(file.is_file())
        launcher.close()

    def test_main_entry_uses_the_installed_qt_lock_api(self):
        import main

        def leave():
            widgets = [widget for widget in self.app.topLevelWidgets() if isinstance(widget, Launcher) and widget.isVisible()]
            self.assertEqual(len(widgets), 1)
            widgets[0].close()
            return 0

        with patch.dict(os.environ, {"LOCALAPPDATA": str(self.path)}), patch.object(
                main, "QApplication", return_value=self.app), patch.object(
                self.app, "exec", side_effect=leave), patch.object(QMessageBox, "warning") as warning:
            self.assertEqual(main.main(), 0)
        warning.assert_not_called()
        self.assertFalse((self.path / "OneClick" / "instance.lock").exists())

    def test_single_instance_lock_recovers_after_exit(self):
        lockfile = str(self.path / "instance.lock")
        first, next_app = QLockFile(lockfile), QLockFile(lockfile)
        self.assertTrue(first.tryLock(0))
        self.assertFalse(next_app.tryLock(0))
        first.unlock()
        self.assertTrue(next_app.tryLock(0))
        next_app.unlock()


if __name__ == "__main__":
    unittest.main()
