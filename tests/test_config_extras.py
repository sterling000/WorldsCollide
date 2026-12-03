import os
import subprocess
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)

from data.config_menu import text_position

class TestConfigExtrasFlag(unittest.TestCase):
    def parse_flags(self, *flags):
        return subprocess.run(
            [sys.executable, os.path.join("args", "arguments.py"), "-i", "rom.smc", *flags],
            cwd = REPO_ROOT,
            capture_output = True,
            text = True,
            timeout = 60,
        )

    def test_flag_round_trips(self):
        result = self.parse_flags("-cfgx")
        self.assertEqual(result.returncode, 0, msg = result.stderr)
        self.assertIn("-cfgx", result.stdout)

    def test_flag_absent_by_default(self):
        result = self.parse_flags()
        self.assertEqual(result.returncode, 0, msg = result.stderr)
        self.assertNotIn("-cfgx", result.stdout)

class TestConfigTextPosition(unittest.TestCase):
    def test_matches_vanilla_config_strings(self):
        # position words in front of vanilla US v1.0 config strings (BG1A {x, y})
        vanilla = {
            (3, 5): 0x398f,     # Bat.Mode
            (3, 15): 0x3c0f,    # Sound
            (14, 13): 0x3ba5,   # Gauge On
            (22, 13): 0x3bb5,   # Gauge Off
            (14, 15): 0x3c25,   # Stereo
            (22, 19): 0x3d35,   # Empty
        }
        for (x, y), position in vanilla.items():
            self.assertEqual(text_position(x, y), position, msg = f"{{{x}, {y}}}")

if __name__ == "__main__":
    unittest.main()
