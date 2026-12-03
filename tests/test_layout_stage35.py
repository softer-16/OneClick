from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from oneclick import layout


class SplitLayoutTests(unittest.TestCase):
    items = [{"id":"notes","type":"file"}, {"id":"site","type":"web"}, {"id":"tutor","type":"chat"}]
    area = (-1440, 48, 0, 900)

    def test_default_resources_and_presets(self):
        preset = layout.clean_layout(self.items, None)
        self.assertEqual(preset["pair"], ["notes", "tutor"])
        self.assertEqual(layout.planned(preset, self.area), {
            "notes": (-1440, 48, 864, 852), "tutor": (-576, 48, 576, 852),
        })
        swapped = layout.clean_layout(self.items, {"pair":["site","tutor"], "ratio":70, "swapped":True})
        self.assertEqual(layout.planned(swapped, self.area), {
            "tutor": (-1440, 48, 1008, 852), "site": (-432, 48, 432, 852),
        })

    def test_old_overlap_is_not_an_eligible_custom_layout(self):
        preset = layout.clean_layout(self.items, {"custom": {"notes":[0,0,.6,1], "tutor":[0,0,.6,1]}})
        self.assertFalse(preset["custom"])
        self.assertEqual(layout.clean_layout([], {"custom": {}})["pair"], [])

    def test_refuses_single_or_shared_native_identity(self):
        preset = layout.clean_layout(self.items, None)
        for claims in ([(1, 12, 5), None], [(1, 12, 5), (1, 12, 5)]):
            entries = [SimpleNamespace(resource_id=key, claim=proof, layout_proven=True)
                       for key, proof in zip(preset["pair"], claims)]
            with patch.object(layout.windows, "read_frame", return_value=None), patch.object(layout.windows, "move_frame") as move:
                report = layout.apply(preset, entries, self.area, Event())
                self.assertFalse(report["ok"])
                self.assertEqual(report["attempts"], 0)
                move.assert_not_called()

    def test_native_readback_validates_each_side_and_display(self):
        target = layout.planned(layout.clean_layout(self.items, None), self.area)
        self.assertFalse(layout.verify(target, target, self.area))
        for bad in (None, target["notes"], (100, 48, 576, 852), (-560, 48, 560, 852)):
            with self.subTest(bad=bad):
                self.assertTrue(layout.verify(target, target | {"tutor":bad}, self.area))


if __name__ == "__main__":
    unittest.main()
