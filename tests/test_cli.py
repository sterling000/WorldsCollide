import os
import subprocess
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

class TestCli(unittest.TestCase):
    def test_help_exits_successfully(self):
        # smoke test: importing args parses all 30+ flag modules, so -h
        # exercises the entire argument interface without needing a ROM
        result = subprocess.run(
            [sys.executable, "wc.py", "-h"],
            cwd = REPO_ROOT,
            capture_output = True,
            text = True,
            timeout = 60,
        )
        self.assertEqual(result.returncode, 0, msg = result.stderr)
        self.assertIn("usage", result.stdout)

class TestStartLevelRandom(unittest.TestCase):
    def parse_flags(self, *flags):
        return subprocess.run(
            [sys.executable, os.path.join("args", "arguments.py"), "-i", "rom.smc", *flags],
            cwd = REPO_ROOT,
            capture_output = True,
            text = True,
            timeout = 60,
        )

    def test_valid_bounds(self):
        result = self.parse_flags("-stlr", "10", "50")
        self.assertEqual(result.returncode, 0, msg = result.stderr)
        self.assertIn("-stlr 10 50", result.stdout)

    def test_reversed_bounds_normalized(self):
        result = self.parse_flags("-stlr", "50", "10")
        self.assertEqual(result.returncode, 0, msg = result.stderr)
        self.assertIn("-stlr 10 50", result.stdout)

    def test_identical_bounds(self):
        result = self.parse_flags("-stlr", "20", "20")
        self.assertEqual(result.returncode, 0, msg = result.stderr)
        self.assertIn("-stlr 20 20", result.stdout)

    def test_mutually_exclusive_with_stl(self):
        result = self.parse_flags("-stl", "10", "-stlr", "20", "30")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not allowed with argument -stl", result.stderr)

    def test_out_of_bounds_rejected(self):
        # Minimum level is 3, maximum is 99
        for bounds in [("2", "50"), ("10", "100"), ("0", "10")]:
            result = self.parse_flags("-stlr", *bounds)
            self.assertNotEqual(result.returncode, 0, msg = f"Expected failure for bounds {bounds}")

    def test_options_formatting(self):
        script = """
import sys
sys.argv = ["wc.py", "-i", "rom.smc", "-stlr", "15", "45"]
import args
import args.characters as char_args
opts = dict((name, val) for name, val, _ in char_args.options(args))
assert opts["Start Level"] == "Random 15-45", f"Unexpected option: {opts.get('Start Level')}"
assert args.start_level_random_min == 15
assert args.start_level_random_max == 45
print("ok")
"""
        result = subprocess.run(
            [sys.executable, "-c", script],
            cwd = REPO_ROOT,
            capture_output = True,
            text = True,
            timeout = 60,
        )
        self.assertEqual(result.returncode, 0, msg = result.stderr)
        self.assertIn("ok", result.stdout)

class TestDesperationFlags(unittest.TestCase):
    def parse_flags(self, *flags):
        return subprocess.run(
            [sys.executable, os.path.join("args", "arguments.py"), "-i", "rom.smc", *flags],
            cwd = REPO_ROOT,
            capture_output = True,
            text = True,
            timeout = 60,
        )

    def test_values_round_trip(self):
        result = self.parse_flags("-dpc", "4", "-dpw", "0", "-dpsr", "150")
        self.assertEqual(result.returncode, 0, msg = result.stderr)
        self.assertIn("-dpc 4", result.stdout)
        self.assertIn("-dpw 0", result.stdout)
        self.assertIn("-dpsr 150", result.stdout)

    def test_strago_relm_default_power(self):
        result = self.parse_flags("-dpsr")
        self.assertEqual(result.returncode, 0, msg = result.stderr)
        self.assertIn("-dpsr 140", result.stdout)

    def test_original_values_omitted(self):
        result = self.parse_flags("-dpc", "16", "-dpw", "3")
        self.assertEqual(result.returncode, 0, msg = result.stderr)
        self.assertNotIn("-dpc", result.stdout)
        self.assertNotIn("-dpw", result.stdout)

    def test_wait_help_mentions_relic_block(self):
        result = subprocess.run(
            [sys.executable, os.path.join("args", "arguments.py"), "-h"],
            cwd = REPO_ROOT, capture_output = True, text = True, timeout = 60,
        )
        self.assertEqual(result.returncode, 0, msg = result.stderr)
        self.assertIn("Offering or Genji Glove", " ".join(result.stdout.split()))

    def test_chance_must_be_power_of_two(self):
        result = self.parse_flags("-dpc", "3")
        self.assertNotEqual(result.returncode, 0)

    def test_vigor_default_characters(self):
        result = self.parse_flags("-dpv")
        self.assertEqual(result.returncode, 0, msg = result.stderr)
        self.assertIn("-dpv locke.cyan.shadow.sabin", result.stdout)

    def test_vigor_canonical_order(self):
        result = self.parse_flags("-dpv", "Sabin.locke.sabin")
        self.assertEqual(result.returncode, 0, msg = result.stderr)
        self.assertIn("-dpv locke.sabin", result.stdout)

    def test_vigor_rejects_characters_without_attack(self):
        result = self.parse_flags("-dpv", "umaro")
        self.assertNotEqual(result.returncode, 0)

class TestSummonCommandFlag(unittest.TestCase):
    def parse_flags(self, *flags):
        return subprocess.run(
            [sys.executable, os.path.join("args", "arguments.py"), "-i", "rom.smc", *flags],
            cwd = REPO_ROOT,
            capture_output = True,
            text = True,
            timeout = 60,
        )

    def test_flag_round_trips(self):
        result = self.parse_flags("-scmd")
        self.assertEqual(result.returncode, 0, msg = result.stderr)
        self.assertIn("-scmd", result.stdout)

    def test_flag_absent_by_default(self):
        result = self.parse_flags()
        self.assertEqual(result.returncode, 0, msg = result.stderr)
        self.assertNotIn("-scmd", result.stdout)

class TestRunicFlags(unittest.TestCase):
    def parse_flags(self, *flags):
        return subprocess.run(
            [sys.executable, os.path.join("args", "arguments.py"), "-i", "rom.smc", *flags],
            cwd = REPO_ROOT,
            capture_output = True,
            text = True,
            timeout = 60,
        )

    def test_flags_round_trip(self):
        result = self.parse_flags("-runp", "-runk")
        self.assertEqual(result.returncode, 0, msg = result.stderr)
        self.assertIn("-runp", result.stdout)
        self.assertIn("-runk", result.stdout)

    def test_flags_absent_by_default(self):
        result = self.parse_flags()
        self.assertEqual(result.returncode, 0, msg = result.stderr)
        self.assertNotIn("-runp", result.stdout)
        self.assertNotIn("-runk", result.stdout)
        self.assertNotIn("-runc", result.stdout)

    def test_counter_round_trips(self):
        result = self.parse_flags("-runc", "3")
        self.assertEqual(result.returncode, 0, msg = result.stderr)
        self.assertIn("-runc 3", result.stdout)

    def test_counter_range(self):
        for value in ("0", "4"):
            result = self.parse_flags("-runc", value)
            self.assertNotEqual(result.returncode, 0, msg = value)

class TestItemBuffFlags(unittest.TestCase):
    def parse_flags(self, *flags):
        return subprocess.run(
            [sys.executable, os.path.join("args", "arguments.py"), "-i", "rom.smc", *flags],
            cwd = REPO_ROOT,
            capture_output = True,
            text = True,
            timeout = 60,
        )

    def test_flags_round_trip(self):
        result = self.parse_flags("-rrb", "-bzv", "20", "-bio", "-gmc", "-wbp", "-snp", "90", "-esp")
        self.assertEqual(result.returncode, 0, msg = result.stderr)
        for flag in ("-rrb", "-bzv 20", "-bio", "-gmc", "-wbp", "-snp 90", "-esp"):
            self.assertIn(flag, result.stdout)

    def test_flags_absent_by_default(self):
        result = self.parse_flags()
        self.assertEqual(result.returncode, 0, msg = result.stderr)
        for flag in ("-rrb", "-bzv", "-bio", "-gmc", "-wbp", "-snp", "-esp"):
            self.assertNotIn(flag + " ", result.stdout + " ")

    def test_value_ranges(self):
        for flags in (("-bzv", "0"), ("-bzv", "64"), ("-snp", "0"), ("-snp", "101")):
            result = self.parse_flags(*flags)
            self.assertNotEqual(result.returncode, 0, msg = flags)

if __name__ == "__main__":
    unittest.main()

