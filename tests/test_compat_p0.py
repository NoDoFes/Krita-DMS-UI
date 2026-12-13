"""P0 compatibility tests: platform gating and per-patch isolation."""

from __future__ import annotations

import importlib
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_PATH = ROOT / "krita_dms_ui"


def _install_test_modules():
    if "krita_dms_ui" not in sys.modules:
        package = types.ModuleType("krita_dms_ui")
        package.__path__ = [str(PACKAGE_PATH)]
        sys.modules["krita_dms_ui"] = package


class PatchRegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _install_test_modules()
        cls.module = importlib.import_module("krita_dms_ui.patch_registry")

    def test_safe_mode_skips_private_patches(self):
        called = []
        registry = self.module.PatchRegistry(safe_mode=True)
        registry.register("safe", 0, lambda: called.append("safe"))
        registry.register("private", 1, lambda: called.append("private"))

        registry.run("safe")
        registry.run("private")

        self.assertEqual(called, ["safe"])

    def test_one_patch_failure_does_not_escape(self):
        registry = self.module.PatchRegistry()
        registry.register("bad", 1, lambda: 1 / 0)
        registry.register("good", 1, lambda: "ok")

        self.assertIsNone(registry.run("bad"))
        self.assertEqual(registry.run("good"), "ok")
        self.assertIn("bad", registry.failures)

    def test_duplicate_and_unknown_patch_names(self):
        registry = self.module.PatchRegistry()
        registry.register("once", 0, lambda: None)
        with self.assertRaises(ValueError):
            registry.register("once", 0, lambda: None)
        with self.assertRaises(KeyError):
            registry.run("missing")


class PlatformProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _install_test_modules()
        cls.module = importlib.import_module("krita_dms_ui.platform_profile")

    def test_macos_uses_native_menu_bar(self):
        with mock.patch.object(self.module.sys, "platform", "darwin"):
            profile = self.module.PlatformProfile()
        self.assertTrue(profile.native_menu_bar)
        self.assertFalse(profile.supports_menu_chrome)
        self.assertFalse(profile.supports_menu_fade)

    def test_windows_without_dwm_keeps_native_menu(self):
        with mock.patch.object(self.module.sys, "platform", "win32"), mock.patch.object(
            self.module, "_windows_composition_enabled", return_value=False
        ):
            profile = self.module.PlatformProfile()
        self.assertFalse(profile.compositing)
        self.assertFalse(profile.supports_menu_chrome)

    def test_linux_wayland_allows_chrome_and_fade(self):
        with mock.patch.object(self.module.sys, "platform", "linux"), mock.patch.dict(
            self.module.os.environ,
            {"XDG_CURRENT_DESKTOP": "KDE", "XDG_SESSION_TYPE": "wayland"},
        ):
            profile = self.module.PlatformProfile()
        self.assertTrue(profile.is_kde)
        self.assertTrue(profile.is_wayland)
        self.assertTrue(profile.supports_menu_chrome)
        self.assertTrue(profile.supports_menu_fade)


if __name__ == "__main__":
    unittest.main()
