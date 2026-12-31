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
from ue_survival.pages import DetailsPage, OverviewPage, SettingsPage  # noqa: E402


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


class PageFillTests(unittest.TestCase):
    PAGES = (OverviewPage, DetailsPage, SettingsPage)

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def _page(self, page_class, height: int):
        page = page_class()
        self.addCleanup(page.deleteLater)
        page.resize(1100, height)
        page.show()
        self.app.processEvents()
        return page

    def test_pages_use_the_remaining_viewport_height(self):
        for page_class in self.PAGES:
            with self.subTest(page=page_class.__name__):
                page = self._page(page_class, 900)
                items = [page.body.itemAt(index) for index in range(page.body.count())]
                self.assertGreater(page.body.stretch(len(items) - 1), 0)
                self.assertIsNone(items[-1].spacerItem())
                content_bottom = max(item.geometry().bottom() for item in items) + 1
                self.assertEqual(
                    page.inner.height() - content_bottom,
                    page.body.contentsMargins().bottom(),
                )
                page.close()

    def test_pages_scroll_instead_of_squeezing_below_minimum_height(self):
        for page_class in self.PAGES:
            with self.subTest(page=page_class.__name__):
                page = self._page(page_class, 500)
                self.assertGreater(page.verticalScrollBar().maximum(), 0)
                page.close()


if __name__ == "__main__":
    unittest.main()
