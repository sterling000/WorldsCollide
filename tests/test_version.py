import unittest

import version
from bump_version import VERSION, bump
from menus.pregame_labels import LABELS_SIZE, MAX_VERSION_CHARS, TITLE, title_version


class TestBumpVersion(unittest.TestCase):
    def test_bumps_the_letter(self):
        self.assertEqual(bump("1.4.5b"), "1.4.5c")

    def test_rolls_to_the_next_patch_after_z(self):
        self.assertEqual(bump("1.4.5z"), "1.4.6a")
        self.assertEqual(bump("1.4.9z"), "1.4.10a")

    def test_adds_a_letter_to_a_plain_version(self):
        self.assertEqual(bump("1.4.6"), "1.4.6a")

    def test_refuses_other_formats(self):
        for bad in ("1.4", "1.4.5B", "1.4.5ab", "v1.4.5", "1.4.5 (dev)"):
            with self.assertRaises(ValueError, msg=bad):
                bump(bad)

    def test_the_current_version_is_bumpable(self):
        self.assertRegex(version.__version__, VERSION)


class TestPregameVersionFits(unittest.TestCase):
    def test_the_current_version_fits(self):
        self.assertLessEqual(len(title_version()), MAX_VERSION_CHARS)

    def test_eight_characters_fit_and_nine_do_not(self):
        self.assertEqual(title_version("1.4.10a"), "v1.4.10a")
        with self.assertRaises(ValueError):
            title_version("1.4.100a")

    def test_the_labels_block_holds_the_longest_version(self):
        # position (2) + text + end byte, for the title and for the longest version
        self.assertEqual(LABELS_SIZE, (2 + len(TITLE) + 1) + (2 + MAX_VERSION_CHARS + 1))
        self.assertGreaterEqual(LABELS_SIZE, 32)  # never smaller than the 32 bytes it replaced


if __name__ == "__main__":
    unittest.main()
