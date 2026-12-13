"""运行平台能力检测。

补丁不再各自假设「一定有合成器 / 一定是 KDE / 菜单栏一定是 Qt 画的」。
这里集中回答几个问题，供菜单、动效和兼容模式使用：

- 当前系统是否有原生菜单栏（macOS）
- 当前窗口系统是否能安全地给 QMenu 加透明 / 无边框窗口
- 是否值得尝试截图淡出这类依赖合成器的效果

这里不导入 Qt，也不导入 Krita，方便单元测试和早期启动时使用。
"""

import ctypes
import os
import sys


def _desktop_name():
    return os.environ.get("XDG_CURRENT_DESKTOP", "").strip().lower()


def _session_type():
    return os.environ.get("XDG_SESSION_TYPE", "").strip().lower()


def _windows_composition_enabled():
    """Windows 上确认 DWM 合成是否开启。

    Windows 8 之后通常恒为开启，但远程桌面 / 兼容模式仍可能关闭。
    检测失败时按关闭处理：宁可少一层圆角，也不要画出黑角。
    """
    try:
        enabled = ctypes.c_int()
        result = ctypes.windll.dwmapi.DwmIsCompositionEnabled(ctypes.byref(enabled))
        return result == 0 and bool(enabled.value)
    except (AttributeError, OSError):
        return False


class PlatformProfile:
    """一次检测得到的平台能力快照。"""

    def __init__(self):
        self.platform = sys.platform
        self.desktop = _desktop_name()
        self.session_type = _session_type()
        self.is_windows = self.platform.startswith("win")
        self.is_macos = self.platform == "darwin"
        self.is_linux = self.platform.startswith("linux")
        self.is_kde = "kde" in self.desktop or "plasma" in self.desktop
        self.is_wayland = self.session_type == "wayland"
        self.is_x11 = self.session_type == "x11"

        # macOS 的顶部菜单栏由系统绘制，插件拿不到 QMenu 原生窗口。
        self.native_menu_bar = self.is_macos
        if self.is_windows:
            self.compositing = _windows_composition_enabled()
        else:
            # Wayland 一定经过合成器；X11 下大多数现代桌面也有合成器。
            # 这里保持乐观，失败时由菜单 chrome 的自身保护兜底。
            self.compositing = not self.is_macos

    @property
    def supports_menu_chrome(self):
        """能否安全地给 QMenu 加透明背景、无边框和无系统阴影。"""
        if self.native_menu_bar:
            return False
        if self.is_windows:
            return self.compositing
        return True

    @property
    def supports_menu_fade(self):
        """菜单淡入淡出是否可用。

        淡出依赖 ``menu.grab()`` 和主窗口内的覆盖层；没有原生菜单栏且
        有合成器时才启用，避免在 macOS 原生菜单或 Windows 无 DWM 时
        出现残影 / 黑块。
        """
        return not self.native_menu_bar and self.compositing


_profile = None


def get_platform_profile():
    """返回全局平台快照；检测只做一次。"""
    global _profile
    if _profile is None:
        _profile = PlatformProfile()
    return _profile
