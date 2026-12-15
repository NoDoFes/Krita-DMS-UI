"""Krita 主题切换时的图标缓存与窗口刷新。

Krita 的图标通过 ``KisIconUtils::loadIcon`` 按当前调色板明暗选择
``light_`` / ``dark_`` 变体并缓存在静态表里。原生 ``ThemeManager`` 在
``setPalette`` 前清缓存，切完调色板后再调用主窗口的 ``updateTheme()``
并发出 ``themeChanged`` 信号，动作、工具栏和工具箱才会重新加载图标。

插件热重载只改了 QApplication 调色板，这两步都需要补上；否则已有图标
会一直停留在旧主题的变体上。
"""

import ctypes
import ctypes.util
import sys
from pathlib import Path

from .qt_compat import DIRECT_CONNECTION, QMetaObject

_ICON_CLEAR_SYMBOL = "_ZN12KisIconUtils14clearIconCacheEv"
_MAPPED_LIBRARY = "libkritawidgetutils.so"
_DELETED_SUFFIX = " (deleted)"
_icon_library = None
_icon_clear = None
_icon_clear_checked = False


def _mapped_library_paths(maps_path="/proc/self/maps"):
    """从 maps 中提取已加载的 Krita 图标库路径，保留含空格路径。"""
    try:
        lines = Path(maps_path).read_text(
            encoding="utf-8", errors="replace"
        ).splitlines()
    except OSError:
        return []

    paths = []
    for line in lines:
        fields = line.split(maxsplit=5)
        if len(fields) < 6:
            continue
        path = fields[5].strip()
        if path.endswith(_DELETED_SUFFIX):
            path = path[: -len(_DELETED_SUFFIX)]
        if not path:
            continue
        if _MAPPED_LIBRARY not in Path(path).name:
            continue
        if path not in paths:
            paths.append(path)
    return paths


def _library_candidates(maps_path="/proc/self/maps"):
    # Linux 只加载当前进程已经映射的 Krita 库：绝不回退到系统
    # find_library 的同名库，避免 AppImage / 多版本环境下跨 ABI 调用。
    if sys.platform.startswith("linux"):
        return _mapped_library_paths(maps_path)

    names = []
    try:
        found = ctypes.util.find_library("kritawidgetutils")
    except Exception:
        found = None
    if found:
        names.append(found)

    for name in ("libkritawidgetutils.so", "kritawidgetutils.dll"):
        if name not in names:
            names.append(name)
    return names


def _resolve_clear_function():
    global _icon_library, _icon_clear, _icon_clear_checked
    if _icon_clear_checked:
        return _icon_clear
    for name in _library_candidates():
        try:
            library = ctypes.CDLL(name)
            function = getattr(library, _ICON_CLEAR_SYMBOL)
            function.argtypes = []
            function.restype = None
        except (OSError, AttributeError):
            continue
        _icon_library = library  # 保持库句柄存活
        _icon_clear = function
        # 只有成功解析后才缓存“已初始化”状态，失败时允许之后重试。
        _icon_clear_checked = True
        break
    return _icon_clear


def clear_krita_icon_cache():
    """在改调色板前清掉 Krita 的图标缓存；没有 Krita 库时安全跳过。"""
    function = _resolve_clear_function()
    if function is None:
        return False
    try:
        function()
    except Exception:
        return False
    return True


def _invoke_no_arg(widget, signature):
    try:
        meta = widget.metaObject()
        if meta.indexOfMethod(signature) < 0:
            return False
        # PyQt6 的 invokeMethod 只接受不带括号的方法名；传 "foo()" 会
        # 直接抛 RuntimeError，方法不会执行。PyQt6 成功时返回 None，
        # PyQt5 返回 bool，因此只有明确失败才返回 False。
        name = signature[:-2] if signature.endswith("()") else signature
        result = QMetaObject.invokeMethod(widget, name, DIRECT_CONNECTION)
        return result is None or bool(result)
    except (AttributeError, RuntimeError, TypeError):
        return False


def refresh_krita_theme_icons(app):
    """刷新主窗口图标，返回 updateTheme 与 themeChanged 都成功的窗口数。"""
    if app is None:
        return 0

    windows = []
    for widget in app.topLevelWidgets():
        try:
            if widget.inherits("KisMainWindow"):
                windows.append(widget)
        except (AttributeError, RuntimeError, TypeError):
            continue

    updated = []
    for window in windows:
        try:
            updated.append(_invoke_no_arg(window, "updateTheme()"))
        except RuntimeError:
            updated.append(False)

    refreshed = 0
    for window, update_ok in zip(windows, updated):
        try:
            changed_ok = _invoke_no_arg(window, "themeChanged()")
        except RuntimeError:
            changed_ok = False
        if update_ok and changed_ok:
            refreshed += 1
    return refreshed
