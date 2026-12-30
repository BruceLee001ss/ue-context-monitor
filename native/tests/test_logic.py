"""Small dependency-light tests for the native app's pure logic."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "native"))
sys.path.insert(0, str(ROOT / "server"))

from ue_survival.pages import compute_burn  # noqa: E402
from ue_survival.shell import AutostartManager  # noqa: E402
from ue_survival.theme import format_bytes, format_duration_ms, format_int  # noqa: E402


class FormattingTests(unittest.TestCase):
    def test_int_formatting(self):
        self.assertEqual(format_int(41887), "41,887")
        self.assertEqual(format_int(None), "—")
        self.assertEqual(format_int("bad"), "—")

    def test_bytes_and_duration(self):
        self.assertEqual(format_bytes(512), "512 B")
        self.assertEqual(format_bytes(1536), "1.5 KB")
        self.assertEqual(format_duration_ms(11901), "11.9 s")
        self.assertEqual(format_duration_ms(30440), "30.4 s")
        self.assertEqual(format_duration_ms(None), "—")


class BurnEstimateTests(unittest.TestCase):
    def test_rate_from_recent_points(self):
        history = [[0, 100], [60, 130], [120, 160]]
        usage = {"threshold": 1000, "untilThreshold": 840}
        self.assertAlmostEqual(compute_burn(history, usage, None), 30.0)

    def test_no_threshold_means_no_eta(self):
        history = [[0, 100], [60, 130], [120, 160]]
        self.assertIsNone(compute_burn(history, {"threshold": None}, None))
        self.assertIsNone(compute_burn([[0, 100]], {"threshold": 1000}, None))

    def test_compaction_cuts_old_burn(self):
        history = [[0, 100], [60, 500], [120, 100], [180, 130]]
        usage = {"threshold": 1000, "untilThreshold": 900}
        # Only the post-compaction interval counts: 30 tokens / 1 minute.
        self.assertAlmostEqual(compute_burn(history, usage, 100), 30.0)


class ShellTests(unittest.TestCase):
    def test_autostart_command_targets_this_app(self):
        command = AutostartManager().command_line()
        self.assertIn("run.py", command)
        self.assertIn("--minimized", command)


if __name__ == "__main__":
    unittest.main()
