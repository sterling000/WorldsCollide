import os
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)

from menus import flags_groups

class TestVisibleGroups(unittest.TestCase):
    def test_off_options_are_dropped(self):
        groups = [("Characters", [("Start Naked", False, "start_naked"), ("Start Level", 3, "start_level")])]
        self.assertEqual(flags_groups.visible_groups(groups),
                         [("Characters", [("Start Level", 3, "start_level")])])

    def test_on_and_falsy_non_bool_values_stay(self):
        options = [("Fast SwdTech", True, "a"), ("Boss Percent", 0, "b"), ("Steveify", "None", "c"), ("Gap", "", "d")]
        self.assertEqual(flags_groups.visible_groups([("Misc.", options)]), [("Misc.", options)])

    def test_group_with_only_off_options_is_dropped(self):
        groups = [
            ("Bug Fixes", [("Sketch", True, "a")]),
            ("Challenges", [("Permadeath", False, "b"), ("No Saves", False, "c")]),
        ]
        self.assertEqual([name for name, _ in flags_groups.visible_groups(groups)], ["Bug Fixes"])

if __name__ == "__main__":
    unittest.main()
