"""Regression tests for the Krita toolbar widget-chooser popup styling.

The opacity/size dropdown arrows open a native ``KisWidgetChooser`` popup:
a top-level ``QFrame`` with ``Qt::Popup`` containing angle and slider
spinboxes.  Without a local patch it keeps the native square frame and
unstyled ``+`` buttons.  These tests read the source without importing the
Krita-dependent package.
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HACKS = ROOT / "krita_dms_ui" / "hacks"
MODULE_PATH = HACKS / "widget_chooser.py"
MENUS_PATH = HACKS / "menus.py"
INIT_PATH = ROOT / "krita_dms_ui" / "__init__.py"


def _parse(path: Path):
    return ast.parse(path.read_text(encoding="utf-8"))


def _assignment(tree, name: str):
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id == name:
                return ast.literal_eval(node.value)
    raise AssertionError(f"{name} assignment not found")


def _function(tree, name: str):
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError(f"{name} function not found")


class WidgetChooserPopupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tree = _parse(MODULE_PATH)
        cls.qss_source = MENUS_PATH.read_text(encoding="utf-8")
        cls.init_source = INIT_PATH.read_text(encoding="utf-8")

        # Execute only the constants and the pure QSS builder so this test
        # stays independent of PyQt / Krita imports.
        namespace = {}
        declarations = [
            node
            for node in cls.tree.body
            if isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id
            in {
                "_WIDGET_CHOOSER_POPUP_NAME",
                "_WIDGET_CHOOSER_RADIUS",
            }
        ]
        declarations.append(_function(cls.tree, "_widget_chooser_popup_qss"))
        module = ast.Module(body=declarations, type_ignores=[])
        exec(compile(module, str(MODULE_PATH), "exec"), namespace)
        cls.popup_name = _assignment(cls.tree, "_WIDGET_CHOOSER_POPUP_NAME")
        cls.radius = _assignment(cls.tree, "_WIDGET_CHOOSER_RADIUS")
        tokens = {
            "SURFACE_CONTAINER_HIGH": "SURFACE_CONTAINER_HIGH",
            "BORDER": "BORDER",
            "TEXT": "TEXT",
            "HOVER_BG": "HOVER_BG",
            "PRIMARY_CONTAINER": "PRIMARY_CONTAINER",
            "ON_PRIMARY_CONTAINER": "ON_PRIMARY_CONTAINER",
            "TEXT_DISABLED": "TEXT_DISABLED",
        }
        cls.qss = namespace["_widget_chooser_popup_qss"](tokens)

    def test_popup_is_identified_by_private_frame_classes(self) -> None:
        source = MODULE_PATH.read_text(encoding="utf-8")
        self.assertIn("POPUP_WINDOW", source)
        self.assertIn('widget.objectName() == "KisPopupButtonFrame"', source)
        for cls_name in (
            "KisAngleSelector",
            "KisDoubleSliderSpinBox",
            "KisMultipliersDoubleSliderSpinBox",
        ):
            self.assertIn(cls_name, source)

    def test_panel_is_rounded_with_theme_surface_and_border(self) -> None:
        selector = f"QFrame#{self.popup_name}"
        self.assertIn(f"{selector} {{", self.qss)
        self.assertIn(f"border-radius: {self.radius}px;", self.qss)
        self.assertIn("background-color: SURFACE_CONTAINER_HIGH;", self.qss)
        self.assertIn("border: 1px solid BORDER;", self.qss)

    def test_plus_buttons_get_m3_hover_and_pressed_states(self) -> None:
        button = f"{self.popup_name} > QToolButton"
        self.assertIn(f"{button}:hover", self.qss)
        self.assertIn(f"{button}:pressed", self.qss)
        self.assertIn("background-color: HOVER_BG;", self.qss)
        self.assertIn("background-color: PRIMARY_CONTAINER;", self.qss)
        self.assertIn("border-radius: 6px;", self.qss)

    def test_layout_adds_padding_before_popup_is_shown(self) -> None:
        source = MODULE_PATH.read_text(encoding="utf-8")
        self.assertIn("setContentsMargins(", source)
        self.assertIn("layout.setSpacing(_WIDGET_CHOOSER_SPACING)", source)
        self.assertIn("frame.adjustSize()", source)
        self.assertIn("availableGeometry()", source)

    def test_filter_and_refresh_patch_are_wired(self) -> None:
        self.assertIn("_is_widget_chooser_popup(obj)", self.qss_source)
        self.assertIn("handle_widget_chooser_event(obj, event", self.qss_source)
        self.assertIn('patches.register("widget_chooser"', self.init_source)
        self.assertIn('self.patches.run("widget_chooser"', self.init_source)


if __name__ == "__main__":
    unittest.main()
