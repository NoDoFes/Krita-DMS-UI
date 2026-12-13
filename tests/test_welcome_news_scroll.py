"""Focused regression test for the welcome page news scroll area.

Krita's original ``KisNewsPage.ui`` sets the news ``QScrollArea`` to
``ScrollBarAlwaysOff``. The plugin re-applies that policy because the global
theme QSS can increase the content's minimum width after the theme changes.

This test builds the minimal widget tree (``newsFrame`` -> ``QScrollArea``)
and calls ``patch_welcome_page()`` directly, without loading the whole Krita
plugin package.
"""

from __future__ import annotations

import importlib
import os
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_PATH = ROOT / "krita_dms_ui"


def _load_qt():
    try:
        import PyQt6  # noqa: F401
    except ImportError:
        try:
            import PyQt5  # noqa: F401
        except ImportError:
            return None
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return importlib.import_module("krita_dms_ui.qt_compat")


def _install_test_modules():
    """Import ``hacks`` without executing the plugin's ``__init__``."""
    if "krita" not in sys.modules:
        krita = types.ModuleType("krita")

        class Krita:
            @classmethod
            def instance(cls):
                return cls()

            def readSetting(self, _group, _key, default=""):
                return default

        krita.Krita = Krita
        sys.modules["krita"] = krita

    if "krita_dms_ui" not in sys.modules:
        package = types.ModuleType("krita_dms_ui")
        package.__path__ = [str(PACKAGE_PATH)]
        sys.modules["krita_dms_ui"] = package


class WelcomeNewsScrollTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _install_test_modules()
        qt = _load_qt()
        if qt is None:
            raise unittest.SkipTest("PyQt6/PyQt5 not available")
        cls.qt = qt
        cls.hacks = importlib.import_module("krita_dms_ui.hacks")
        cls.app = qt.QApplication.instance() or qt.QApplication([])

    def test_news_scroll_area_never_shows_horizontal_bar(self):
        qt = self.qt
        host = qt.QWidget()
        frame = qt.QFrame(host)
        frame.setObjectName("newsFrame")
        frame.resize(220, 260)

        scroll = qt.QScrollArea(frame)
        content = qt.QWidget()
        # Wider than the viewport: this is what used to bring the bar back
        # when the theme QSS changed font/padding metrics.
        content.setMinimumWidth(1200)
        scroll.setWidget(content)
        scroll.setWidgetResizable(False)
        scroll.setHorizontalScrollBarPolicy(qt.SCROLLBAR_AS_NEEDED)
        scroll.resize(200, 220)

        host.resize(280, 320)
        host.show()
        self.app.processEvents()
        self.assertGreater(
            scroll.horizontalScrollBar().maximum(),
            0,
            "test fixture should initially overflow horizontally",
        )

        # A theme stylesheet that increases the content's minimum width.
        self.app.setStyleSheet("QWidget { padding: 24px; }")
        self.app.processEvents()

        self.hacks.patch_welcome_page(
            host,
            {
                "OUTLINE_VARIANT": "#444444",
                "ITEM_BG": "#222222",
                "TEXT": "#eeeeee",
                "ACTIVE_BG": "#333333",
                "PRIMARY_CONTAINER": "#445566",
                "ON_PRIMARY_CONTAINER": "#ffffff",
                "FOCUS_BG": "#334455",
                "SURFACE_CONTAINER_HIGH": "#2a2a2a",
                "SURFACE_CONTAINER_HIGHEST": "#333333",
                "PRIMARY": "#667788",
                "HOVER_BG": "#3a3a3a",
            },
        )
        self.app.processEvents()

        self.assertEqual(
            scroll.horizontalScrollBarPolicy(),
            qt.SCROLLBAR_ALWAYS_OFF,
        )
        self.assertTrue(scroll.widgetResizable())
        self.assertFalse(
            scroll.horizontalScrollBar().isVisible(),
            "news area must not show a horizontal scrollbar",
        )

        host.close()

    def test_recent_card_hover_whitens_thumbnail(self):
        qt = self.qt
        if qt.IS_QT6:
            from PyQt6.QtGui import QStandardItem, QStandardItemModel
        else:
            from PyQt5.QtGui import QStandardItem, QStandardItemModel

        model = QStandardItemModel()
        item = QStandardItem("Selom.kra")
        image = qt.QPixmap(200, 200)
        image.fill(qt.QColor("#3a7f5a"))
        item.setData(qt.QIcon(image), qt.DECORATION_ROLE)
        model.appendRow(item)

        colors = {
            "PRIMARY_CONTAINER": "#334455",
            "ON_PRIMARY_CONTAINER": "#ffffff",
            "SURFACE_CONTAINER_HIGH": "#303030",
            "TEXT": "#eeeeee",
            "OUTLINE_VARIANT": "#555555",
        }
        delegate = self.hacks._RecentDocumentsDelegate(None, colors)
        index = model.index(0, 0)

        def render(state):
            canvas = qt.QPixmap(208, 234)
            canvas.fill(qt.QColor("#101010"))
            painter = qt.QPainter(canvas)
            option = qt.QStyleOptionViewItem()
            option.rect = qt.QRect(0, 0, 208, 234)
            option.font = self.app.font()
            option.state = state
            delegate.paint(painter, option, index)
            painter.end()
            return canvas.toImage()

        normal = render(qt.STATE_FLAG.State_Enabled)
        hovered = render(
            qt.STATE_FLAG.State_Enabled | qt.STATE_FLAG.State_MouseOver
        )
        center = qt.QPoint(100, 100)
        self.assertGreater(
            hovered.pixelColor(center).lightness(),
            normal.pixelColor(center).lightness(),
            "hover should add the same light overlay as list rows",
        )


if __name__ == "__main__":
    unittest.main()
