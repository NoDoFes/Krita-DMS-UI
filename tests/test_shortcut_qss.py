"""QSS regression tests for the Krita shortcut editor table.

These tests intentionally inspect ``MODERN_QSS`` from ``styles.py`` without
importing the plugin package: importing ``krita_dms_ui`` requires Krita's
``krita`` module, which is not available in a normal Python test runner.

The shortcut table is special: Krita keeps the clicked shortcut cell selected
even after the mouse leaves, so the selected state must not paint an accent
background. Hover is the only state that should show the hover layer.
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STYLES_PATH = ROOT / "krita_dms_ui" / "styles.py"

ITEM = "KisShortcutsEditor QTreeView::item"
GENERIC_ITEM = "QTreeView::item"
SELECTED = f"{ITEM}:selected"
HOVER = f"{ITEM}:hover"

CANVAS_ITEM = "KisInputConfigurationPageItem QTreeView::item"
CANVAS_SELECTED = f"{CANVAS_ITEM}:selected"
CANVAS_HOVER = f"{CANVAS_ITEM}:hover"


def load_qss() -> str:
    """Read MODERN_QSS without importing the Krita-dependent package."""
    tree = ast.parse(STYLES_PATH.read_text(encoding="utf-8"))
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id == "MODERN_QSS":
                value = ast.literal_eval(node.value)
                if not isinstance(value, str):
                    raise AssertionError("MODERN_QSS is not a string")
                return value
    raise AssertionError("MODERN_QSS assignment not found in styles.py")


def rule_body(qss: str, selector: str) -> str:
    """Return the declaration block containing a selector, or fail clearly.

    Selectors can be grouped on one comma-separated line, e.g.
    ``QTreeView::item, QListView::item, QListWidget::item { ... }``.
    Parsing is line-based because QSS token values contain braces and some
    rules are written on a single line.
    """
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


class ShortcutEditorQssTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.qss = load_qss()

    def test_selected_cell_has_no_accent_background(self) -> None:
        decls = declarations(rule_body(self.qss, SELECTED))
        background = decls.get("background-color", decls.get("background", ""))
        self.assertEqual(background.lower(), "transparent")
        self.assertNotIn("PRIMARY_CONTAINER", background)
        self.assertNotIn("HOVER_BG", background)

    def test_hover_cell_uses_hover_layer(self) -> None:
        decls = declarations(rule_body(self.qss, HOVER))
        background = decls.get("background-color", decls.get("background", ""))
        self.assertEqual(background, "{{HOVER_BG}}")

    def test_hover_rule_follows_selected_rule(self) -> None:
        # Both selectors have the same specificity; if selected comes later it
        # would paint transparent over the hover layer.
        self.assertLess(self.qss.index(SELECTED), self.qss.index(HOVER))

    def test_shortcut_rows_have_no_vertical_gap_and_square(self) -> None:
        generic = declarations(rule_body(self.qss, GENERIC_ITEM))
        specific = declarations(rule_body(self.qss, ITEM))
        effective = {**generic, **specific}
        self.assertEqual(effective.get("border-radius"), "0px")
        self.assertEqual(effective.get("margin"), "0px")
        self.assertEqual(effective.get("padding"), "8px 6px")

    def test_canvas_shortcut_rows_match_shortcut_editor(self) -> None:
        generic = declarations(rule_body(self.qss, GENERIC_ITEM))
        specific = declarations(rule_body(self.qss, CANVAS_ITEM))
        effective = {**generic, **specific}
        self.assertEqual(effective.get("border-radius"), "0px")
        self.assertEqual(effective.get("margin"), "0px")
        self.assertEqual(effective.get("padding"), "8px 6px")

        selected = declarations(rule_body(self.qss, CANVAS_SELECTED))
        background = selected.get("background-color", selected.get("background", ""))
        self.assertEqual(background.lower(), "transparent")

        hover = declarations(rule_body(self.qss, CANVAS_HOVER))
        background = hover.get("background-color", hover.get("background", ""))
        self.assertEqual(background, "{{HOVER_BG}}")


if __name__ == "__main__":
    unittest.main()
