"""QSS regression tests for Krita toolbar split buttons.

Split ``QToolButton`` controls (``MenuButtonPopup``) contain a separate
``::menu-button`` subcontrol and a native ``::menu-indicator``.  Without
explicit styling the subcontrol falls back to the platform style, which shows
a Breeze focus/outline box on Qt5 and a native bordered pill on Qt6.
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STYLES_PATH = ROOT / "krita_dms_ui" / "styles.py"
ICONS_PATH = ROOT / "krita_dms_ui" / "icons.py"

SPLIT_BUTTON = 'QToolBar QToolButton[popupMode="1"]'
MENU_BUTTON = f"{SPLIT_BUTTON}::menu-button"
MENU_BUTTON_HOVER = f"{MENU_BUTTON}:hover"
MENU_BUTTON_PRESSED = f"{MENU_BUTTON}:pressed"
MENU_BUTTON_DISABLED = f"{MENU_BUTTON}:disabled"
MENU_INDICATOR = f"{SPLIT_BUTTON}::menu-indicator"


def _literal_assignment(path: Path, name: str):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id == name:
                return ast.literal_eval(node.value)
    raise AssertionError(f"{name} assignment not found in {path.name}")


def rule_body(qss: str, selector: str) -> str:
    line_start = 0
    while True:
        line_end = qss.find("\n", line_start)
        if line_end == -1:
            break
        line = qss[line_start:line_end]
        if "{" in line:
            selectors = [part.strip() for part in line.split("{", 1)[0].split(",")]
            if selector in selectors:
                body_start = line_end + 1
                body_end = qss.find("\n}", body_start)
                if body_end == -1:
                    raise AssertionError(f"unterminated QSS rule: {selector}")
                return qss[body_start:body_end]
        line_start = line_end + 1
    raise AssertionError(f"missing QSS rule: {selector}")


def declarations(body: str) -> dict[str, str]:
    result = {}
    for line in body.splitlines():
        line = line.strip()
        if not line or line.startswith("/*") or ":" not in line:
            continue
        name, value = line.split(":", 1)
        result[name.strip().lower()] = value.strip().rstrip(";").strip()
    return result


class SplitButtonQssTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.qss = _literal_assignment(STYLES_PATH, "MODERN_QSS")
        cls.icon_specs = _literal_assignment(ICONS_PATH, "_SPECS")

    def test_split_button_reserves_space_for_menu_button(self) -> None:
        decls = declarations(rule_body(self.qss, SPLIT_BUTTON))
        self.assertEqual(decls.get("padding-right"), "18px")

    def test_menu_button_replaces_native_chrome_and_uses_theme_arrow(self) -> None:
        decls = declarations(rule_body(self.qss, MENU_BUTTON))
        self.assertEqual(decls.get("border"), "none")
        self.assertEqual(decls.get("background-color"), "transparent")
        self.assertEqual(decls.get("background-image"), "{{MENU_DOWN_ICON}}")
        self.assertEqual(decls.get("background-position"), "center")
        self.assertEqual(decls.get("background-repeat"), "no-repeat")
        self.assertEqual(decls.get("width"), "14px")

    def test_menu_button_states_follow_theme_tokens(self) -> None:
        hover = declarations(rule_body(self.qss, MENU_BUTTON_HOVER))
        self.assertEqual(hover.get("background-color"), "{{HOVER_BG}}")

        pressed = declarations(rule_body(self.qss, MENU_BUTTON_PRESSED))
        self.assertEqual(pressed.get("background-color"), "{{PRIMARY_CONTAINER}}")

        disabled = declarations(rule_body(self.qss, MENU_BUTTON_DISABLED))
        self.assertEqual(
            disabled.get("background-image"), "{{MENU_DOWN_DISABLED_ICON}}"
        )

    def test_native_menu_indicator_is_hidden(self) -> None:
        decls = declarations(rule_body(self.qss, MENU_INDICATOR))
        self.assertEqual(decls.get("image"), "none")
        self.assertEqual(decls.get("width"), "0px")
        self.assertEqual(decls.get("height"), "0px")

    def test_menu_icons_render_with_text_tokens(self) -> None:
        self.assertEqual(self.icon_specs.get("MENU_DOWN_ICON"), ("arrow_down", "TEXT"))
        self.assertEqual(
            self.icon_specs.get("MENU_DOWN_DISABLED_ICON"),
            ("arrow_down", "TEXT_DISABLED"),
        )
        self.assertTrue(
            (ROOT / "krita_dms_ui" / "assets" / "icons" / "arrow_down.svg").exists()
        )


if __name__ == "__main__":
    unittest.main()
