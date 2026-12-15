"""Regression tests for syncing Krita icons after a theme hot reload.

Krita caches light/dark icon variants in ``KisIconUtils``.  The theme watcher
must clear that cache before changing the application palette and refresh the
main window's actions after it; otherwise toolbar and toolbox icons keep the
old theme variant.  These tests read the sources without importing Krita.
"""

from __future__ import annotations

import ast
import tempfile
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "krita_dms_ui"
ICON_PATH = PACKAGE / "theme_icons.py"
WATCHER_PATH = PACKAGE / "theme_watcher.py"
COMPAT_PATH = PACKAGE / "qt_compat.py"


def _parse(path: Path):
    return ast.parse(path.read_text(encoding="utf-8"))


def _function(tree, name: str):
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError(f"{name} function not found")


def _class_method(tree, class_name: str, method_name: str):
    for node in tree.body:
        if not isinstance(node, ast.ClassDef) or node.name != class_name:
            continue
        for item in node.body:
            if isinstance(item, ast.FunctionDef) and item.name == method_name:
                return item
    raise AssertionError(f"{class_name}.{method_name} not found")


def _dotted(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = _dotted(node.value)
        if parent is not None:
            return f"{parent}.{node.attr}"
    return None


class _CtypesStub:
    def __init__(self, libraries=None, find_result=None, find_error=None):
        self.libraries = libraries or {}
        self.find_result = find_result
        self.find_error = find_error
        self.cdll_calls = []
        self.find_calls = []
        self.util = types.SimpleNamespace(find_library=self._find_library)

    def _find_library(self, name):
        self.find_calls.append(name)
        if self.find_error is not None:
            raise self.find_error
        return self.find_result

    def CDLL(self, name):
        self.cdll_calls.append(name)
        value = self.libraries.get(name)
        if isinstance(value, BaseException):
            raise value
        if value is None:
            raise OSError(f"cannot load {name}")
        return value


class _ClearFunction:
    def __init__(self, error=None):
        self.error = error
        self.calls = 0

    def __call__(self):
        self.calls += 1
        if self.error is not None:
            raise self.error


def _native_library(namespace, function):
    library = types.SimpleNamespace()
    setattr(library, namespace["_ICON_CLEAR_SYMBOL"], function)
    return library


def _load_theme_icons(
    ctypes_stub=None,
    sys_platform="linux",
    direct_connection="direct",
):
    tree = _parse(ICON_PATH)
    body = [
        node
        for node in tree.body
        if isinstance(node, (ast.Assign, ast.FunctionDef))
    ]
    namespace = {
        "Path": Path,
        "sys": types.SimpleNamespace(platform=sys_platform),
        "ctypes": ctypes_stub if ctypes_stub is not None else _CtypesStub(),
        "QMetaObject": _FakeMetaObject,
        "DIRECT_CONNECTION": direct_connection,
    }
    module = ast.Module(body=body, type_ignores=[])
    exec(compile(module, str(ICON_PATH), "exec"), namespace)
    return namespace


class _MetaInfo:
    def __init__(self, methods):
        self.methods = set(methods)

    def indexOfMethod(self, signature):
        return 0 if signature in self.methods else -1


class _FakeWidget:
    def __init__(
        self,
        methods,
        main_window=False,
        inherits_error=None,
    ):
        self.methods = set(methods)
        self._main_window = main_window
        self._inherits_error = inherits_error

    def metaObject(self):
        return _MetaInfo(self.methods)

    def inherits(self, class_name):
        if self._inherits_error is not None:
            raise self._inherits_error
        return self._main_window and class_name == "KisMainWindow"


class _FakeApp:
    def __init__(self, windows):
        self._windows = windows

    def topLevelWidgets(self):
        return list(self._windows)


class _FakeMetaObject:
    calls = []
    results = {}

    @classmethod
    def reset(cls):
        cls.calls = []
        cls.results = {}

    @classmethod
    def invokeMethod(cls, widget, name, connection):
        cls.calls.append((widget, name, connection))
        value = cls.results.get(name, None)
        if isinstance(value, BaseException):
            raise value
        return value


class ThemeIconTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.watcher_tree = _parse(WATCHER_PATH)
        cls.compat_tree = _parse(COMPAT_PATH)

    def setUp(self) -> None:
        _FakeMetaObject.reset()

    def _write_maps(self, content):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "maps"
        path.write_text(content, encoding="utf-8")
        return path

    def test_mapped_paths_keep_spaces_strip_deleted_and_dedupe(self) -> None:
        maps = self._write_maps(
            "\n".join(
                [
                    "7f00-7f10 r-xp 00000000 08:01 1 "
                    "/opt/Krita App/lib/libkritawidgetutils.so.20.0.0",
                    "7f10-7f20 r-xp 00000000 08:01 2 "
                    "/tmp/old lib/libkritawidgetutils.so.21 (deleted)",
                    "7f20-7f30 r-xp 00000000 08:01 3 "
                    "/usr/lib/libQt6Core.so.6",
                    "7f30-7f40 r-xp 00000000 08:01 4 "
                    "/opt/Krita App/lib/libkritawidgetutils.so.20.0.0",
                    "malformed line",
                ]
            )
        )
        namespace = _load_theme_icons()
        self.assertEqual(
            namespace["_mapped_library_paths"](str(maps)),
            [
                "/opt/Krita App/lib/libkritawidgetutils.so.20.0.0",
                "/tmp/old lib/libkritawidgetutils.so.21",
            ],
        )
        missing = Path(tempfile.gettempdir()) / "dms-no-such-maps-file"
        self.assertEqual(namespace["_mapped_library_paths"](str(missing)), [])

    def test_linux_candidates_only_use_mapped_libraries(self) -> None:
        maps = self._write_maps(
            "7f00-7f10 r-xp 00000000 08:01 1 "
            "/tmp/loaded/libkritawidgetutils.so.20.0.0\n"
        )
        stub = _CtypesStub(find_result="/usr/lib/libkritawidgetutils.so.21")
        namespace = _load_theme_icons(ctypes_stub=stub, sys_platform="linux")
        self.assertEqual(
            namespace["_library_candidates"](str(maps)),
            ["/tmp/loaded/libkritawidgetutils.so.20.0.0"],
        )
        empty_maps = self._write_maps("")
        namespace["_library_candidates"] = (
            lambda maps_path="/proc/self/maps": list(
                namespace["_mapped_library_paths"](str(empty_maps))
            )
        )
        self.assertIsNone(namespace["_resolve_clear_function"]())
        self.assertEqual(stub.find_calls, [])
        self.assertEqual(stub.cdll_calls, [])
        self.assertFalse(namespace["_icon_clear_checked"])

    def test_non_linux_candidates_use_find_library_fallback(self) -> None:
        stub = _CtypesStub(find_result="libkritawidgetutils.so.21")
        namespace = _load_theme_icons(ctypes_stub=stub, sys_platform="win32")
        self.assertEqual(
            namespace["_library_candidates"]("unused"),
            ["libkritawidgetutils.so.21", "libkritawidgetutils.so", "kritawidgetutils.dll"],
        )
        self.assertEqual(stub.find_calls, ["kritawidgetutils"])

    def test_resolution_retries_after_failure_then_marks_initialized(self) -> None:
        stub = _CtypesStub(libraries={"lib": OSError("not ready")})
        namespace = _load_theme_icons(ctypes_stub=stub)
        namespace["_library_candidates"] = (
            lambda maps_path="/proc/self/maps": ["lib"]
        )
        self.assertFalse(namespace["clear_krita_icon_cache"]())
        self.assertFalse(namespace["_icon_clear_checked"])

        function = _ClearFunction()
        stub.libraries["lib"] = _native_library(namespace, function)
        self.assertTrue(namespace["clear_krita_icon_cache"]())
        self.assertTrue(namespace["_icon_clear_checked"])
        self.assertEqual(function.calls, 1)
        self.assertEqual(stub.cdll_calls, ["lib", "lib"])

        self.assertTrue(namespace["clear_krita_icon_cache"]())
        self.assertEqual(function.calls, 2)
        self.assertEqual(stub.cdll_calls, ["lib", "lib"])

    def test_clear_falls_back_when_no_library_candidates(self) -> None:
        namespace = _load_theme_icons()
        namespace["_library_candidates"] = (
            lambda maps_path="/proc/self/maps": []
        )
        self.assertFalse(namespace["clear_krita_icon_cache"]())
        self.assertFalse(namespace["_icon_clear_checked"])

    def test_clear_falls_back_when_cdll_fails(self) -> None:
        stub = _CtypesStub(libraries={"lib": OSError("missing")})
        namespace = _load_theme_icons(ctypes_stub=stub)
        namespace["_library_candidates"] = (
            lambda maps_path="/proc/self/maps": ["lib"]
        )
        self.assertFalse(namespace["clear_krita_icon_cache"]())
        self.assertFalse(namespace["_icon_clear_checked"])
        self.assertEqual(stub.cdll_calls, ["lib"])

    def test_clear_falls_back_when_symbol_is_missing(self) -> None:
        stub = _CtypesStub(libraries={"lib": types.SimpleNamespace()})
        namespace = _load_theme_icons(ctypes_stub=stub)
        namespace["_library_candidates"] = (
            lambda maps_path="/proc/self/maps": ["lib"]
        )
        self.assertFalse(namespace["clear_krita_icon_cache"]())
        self.assertFalse(namespace["_icon_clear_checked"])
        self.assertEqual(stub.cdll_calls, ["lib"])

    def test_clear_returns_false_when_native_call_raises(self) -> None:
        function = _ClearFunction(error=RuntimeError("native failure"))
        stub = _CtypesStub()
        namespace = _load_theme_icons(ctypes_stub=stub)
        namespace["_library_candidates"] = (
            lambda maps_path="/proc/self/maps": ["lib"]
        )
        stub.libraries["lib"] = _native_library(namespace, function)
        self.assertFalse(namespace["clear_krita_icon_cache"]())
        self.assertTrue(namespace["_icon_clear_checked"])
        self.assertEqual(function.calls, 1)

    def test_invoke_accepts_pyqt5_and_pyqt6_success_returns(self) -> None:
        for connection in ("Qt.DirectConnection", "Qt.ConnectionType.DirectConnection"):
            namespace = _load_theme_icons(direct_connection=connection)
            widget = _FakeWidget({"updateTheme()"})
            _FakeMetaObject.reset()
            self.assertTrue(
                namespace["_invoke_no_arg"](widget, "updateTheme()")
            )
            self.assertEqual(
                _FakeMetaObject.calls,
                [(widget, "updateTheme", connection)],
            )
            for result in (None, True):
                _FakeMetaObject.reset()
                _FakeMetaObject.results["updateTheme"] = result
                self.assertTrue(
                    namespace["_invoke_no_arg"](widget, "updateTheme()")
                )

    def test_invoke_failure_paths_return_false(self) -> None:
        namespace = _load_theme_icons()
        missing = _FakeWidget(set())
        self.assertFalse(namespace["_invoke_no_arg"](missing, "updateTheme()"))
        self.assertEqual(_FakeMetaObject.calls, [])

        widget = _FakeWidget({"updateTheme()"})
        for result in (False, 0, RuntimeError("failed"), TypeError("bad")):
            _FakeMetaObject.reset()
            _FakeMetaObject.results["updateTheme"] = result
            self.assertFalse(
                namespace["_invoke_no_arg"](widget, "updateTheme()")
            )

    def test_refresh_returns_zero_without_visible_windows(self) -> None:
        namespace = _load_theme_icons()
        self.assertEqual(
            namespace["refresh_krita_theme_icons"](_FakeApp([])), 0
        )
        self.assertEqual(
            namespace["refresh_krita_theme_icons"](None), 0
        )
        self.assertEqual(_FakeMetaObject.calls, [])

    def test_refresh_updates_theme_then_emits_signal(self) -> None:
        namespace = _load_theme_icons()
        window = _FakeWidget(
            {"updateTheme()", "themeChanged()"}, main_window=True
        )
        other = _FakeWidget({"updateTheme()", "themeChanged()"})
        changed = namespace["refresh_krita_theme_icons"](
            _FakeApp([other, window])
        )
        self.assertEqual(changed, 1)
        self.assertEqual(
            [call[1] for call in _FakeMetaObject.calls],
            ["updateTheme", "themeChanged"],
        )
        self.assertTrue(all(call[0] is window for call in _FakeMetaObject.calls))

    def test_refresh_reflects_theme_changed_failure(self) -> None:
        namespace = _load_theme_icons()
        window = _FakeWidget(
            {"updateTheme()", "themeChanged()"}, main_window=True
        )
        _FakeMetaObject.results["themeChanged"] = False
        self.assertEqual(
            namespace["refresh_krita_theme_icons"](_FakeApp([window])), 0
        )
        self.assertEqual(
            [call[1] for call in _FakeMetaObject.calls],
            ["updateTheme", "themeChanged"],
        )

    def test_refresh_skips_widget_with_broken_inherits(self) -> None:
        namespace = _load_theme_icons()
        broken = _FakeWidget(
            {"updateTheme()", "themeChanged()"},
            main_window=True,
            inherits_error=AttributeError("deleted"),
        )
        window = _FakeWidget(
            {"updateTheme()", "themeChanged()"}, main_window=True
        )
        self.assertEqual(
            namespace["refresh_krita_theme_icons"](
                _FakeApp([broken, window])
            ),
            1,
        )
        self.assertTrue(all(call[0] is window for call in _FakeMetaObject.calls))

    def test_apply_executes_clear_before_palette_and_refresh_after(self) -> None:
        events = []

        def clear_cache():
            events.append("clear")

        def refresh_icons(app):
            events.append(("refresh", app))
            return 1

        namespace = {
            "clear_krita_icon_cache": clear_cache,
            "refresh_krita_theme_icons": refresh_icons,
        }
        method = _class_method(self.watcher_tree, "ThemeWatcher", "_apply")
        module = ast.Module(body=[method], type_ignores=[])
        exec(
            compile(module, str(WATCHER_PATH), "exec"),
            namespace,
        )

        class FakeApp:
            def setProperty(self, name, value):
                events.append(("property", name, value))

            def setPalette(self, palette):
                events.append(("palette", palette))

        app = FakeApp()
        namespace["_apply"](
            types.SimpleNamespace(app=app),
            "/tmp/dms-test.colors",
            "PALETTE",
        )
        self.assertEqual(
            events,
            [
                "clear",
                (
                    "property",
                    "KDE_COLOR_SCHEME_PATH",
                    "/tmp/dms-test.colors",
                ),
                ("palette", "PALETTE"),
                ("refresh", app),
            ],
        )

    def test_compat_exposes_invoke_method_for_both_qt_bindings(self) -> None:
        imports = {}
        for node in ast.walk(self.compat_tree):
            if isinstance(node, ast.ImportFrom):
                if node.module in ("PyQt6.QtCore", "PyQt5.QtCore"):
                    imports.setdefault(node.module, set()).update(
                        alias.name for alias in node.names
                    )
        for module in ("PyQt6.QtCore", "PyQt5.QtCore"):
            self.assertIn("QMetaObject", imports.get(module, set()))

        value = None
        for node in self.compat_tree.body:
            if isinstance(node, ast.Assign):
                if any(
                    isinstance(target, ast.Name)
                    and target.id == "DIRECT_CONNECTION"
                    for target in node.targets
                ):
                    value = node.value
                    break
        self.assertIsInstance(value, ast.IfExp)
        self.assertEqual(_dotted(value.test), "IS_QT6")
        self.assertEqual(
            _dotted(value.body), "Qt.ConnectionType.DirectConnection"
        )
        self.assertEqual(_dotted(value.orelse), "Qt.DirectConnection")


if __name__ == "__main__":
    unittest.main()
