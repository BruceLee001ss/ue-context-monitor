"""Headless regression tests for Mini geometry.

These exercise the real MiniWindow methods using Qt's offscreen platform, so
they run in CI without a visible desktop. Full tray/hotkey/session integration
still needs the manual Windows smoke flow.
"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QRect  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "native"))

from ue_survival.mini_window import MiniWindow  # noqa: E402


class MiniGeometryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.window = MiniWindow()
        self.screen = QRect(100, 50, 1000, 800)
        self.window._screen_geometry_for = lambda _point: self.screen

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()

    def test_collapsed_returns_to_saved_base(self):
        self.window._base_pos = QPoint(200, 200)
        target, width, height = self.window._target_geometry(False)
        self.assertEqual((target.x(), target.y(), width, height), (200, 200, MiniWindow.WIDTH, MiniWindow.COLLAPSED_H))

    def test_expand_prefers_downward_and_keeps_top_left(self):
        self.window._base_pos = QPoint(200, 200)
        target, width, height = self.window._target_geometry(True)
        self.assertEqual((target.x(), target.y(), width, height), (200, 200, MiniWindow.WIDTH, MiniWindow.EXPANDED_H))
        self.assertFalse(self.window._panel_above)

    def test_bottom_edge_opens_upward_without_moving_the_pill(self):
        base = QPoint(200, 750)
        self.window._base_pos = base
        target, _width, height = self.window._target_geometry(True)
        self.assertTrue(self.window._panel_above)
        self.assertEqual(height, MiniWindow.EXPANDED_H)
        self.assertEqual(target.y() + MiniWindow.EXPANDED_H - MiniWindow.COLLAPSED_H, base.y())
        self.assertGreaterEqual(target.y(), self.screen.top())

    def test_set_expanded_changes_only_height_when_it_fits(self):
        self.window._base_pos = QPoint(200, 200)
        self.window._set_expanded(True, animate=False)
        self.assertEqual(
            (self.window.x(), self.window.y(), self.window.width(), self.window.height()),
            (200, 200, MiniWindow.WIDTH, MiniWindow.EXPANDED_H),
        )
        self.window._set_expanded(False, animate=False)
        self.assertEqual(
            (self.window.x(), self.window.y(), self.window.width(), self.window.height()),
            (200, 200, MiniWindow.WIDTH, MiniWindow.COLLAPSED_H),
        )
        self.assertFalse(self.window._panel_above)


if __name__ == "__main__":
    unittest.main()
