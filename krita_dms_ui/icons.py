"""SVG 图标素材库。

``assets/icons/`` 里放带 ``{{COLOR}}`` 占位的模板；主题变化时按当前语义
token 渲染成真实文件，再由 QSS 用 ``image: url(...)`` 引用。

这样既不用为浅色 / 深色各准备一套图片，也不需要 PNG：图标颜色永远等于
``styles.get_theme_colors()`` 里的文字色 / 禁用色。渲染结果按颜色命名缓存在
用户缓存目录，颜色没变时不会重复写盘。
"""

import hashlib
import os
import time
from pathlib import Path

from .qt_compat import STANDARD_PATH, QStandardPaths

_TEMPLATE_DIR = Path(__file__).with_name("assets") / "icons"
_cache_root = QStandardPaths.writableLocation(STANDARD_PATH.CacheLocation)
_CACHE_DIR = (
    Path(_cache_root) if _cache_root else Path.home() / ".cache"
) / "dms_ui_icons"

# 缓存目录按用户共享，多个 Krita 实例可能各用一套配色；
# 只清理超过一天的文件，避免删掉另一个实例正在引用的图标。
_STALE_AGE_SECONDS = 24 * 60 * 60

# QSS token → (模板文件名, 颜色 token)
_SPECS = {
    "SPIN_UP_ICON": ("arrow_up", "TEXT"),
    "SPIN_DOWN_ICON": ("arrow_down", "TEXT"),
    "SPIN_UP_DISABLED_ICON": ("arrow_up", "TEXT_DISABLED"),
    "SPIN_DOWN_DISABLED_ICON": ("arrow_down", "TEXT_DISABLED"),
    "MENU_DOWN_ICON": ("arrow_down", "TEXT"),
    "MENU_DOWN_DISABLED_ICON": ("arrow_down", "TEXT_DISABLED"),
}


def _safe_color(value):
    """只接受 ``#RRGGBB``，避免把任意字符串写进 SVG / 文件名。"""
    value = (value or "").strip()
    if len(value) == 7 and value.startswith("#"):
        try:
            int(value[1:], 16)
        except ValueError:
            return None
        return value
    return None


def _write_icon(template_name, color):
    """渲染单个图标，返回路径；失败返回 None（QSS 会退回不显示）。"""
    try:
        template = (_TEMPLATE_DIR / f"{template_name}.svg").read_text(encoding="utf-8")
    except OSError:
        return None

    # 模板内容参与缓存名：改了 SVG 后旧缓存不会被继续复用。
    digest = hashlib.sha1(template.encode("utf-8")).hexdigest()[:10]
    path = _CACHE_DIR / f"{template_name}-{digest}-{color[1:].lower()}.svg"
    if path.exists():
        return path

    # 先写临时文件再原子替换：另一个 Krita 实例可能正在读同名文件，
    # 直接 write_text 会让对方读到写了一半的 SVG。
    temp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        _CACHE_DIR.mkdir(parents=True, exist_ok=True)
        temp.write_text(template.replace("{{COLOR}}", color), encoding="utf-8")
        os.replace(temp, path)
    except OSError:
        try:
            temp.unlink()
        except OSError:
            pass
        return None
    return path


def _drop_stale(keep):
    """清掉其它主题留下的旧文件。

    只删超过一天的：另一个 Krita 实例可能正用另一套配色渲染同一批图标，
    立刻删会让对方的 QSS 指向不存在的文件（图标直接消失）。
    """
    try:
        now = time.time()
        for item in _CACHE_DIR.iterdir():
            if item.name in keep or item.suffix != ".svg":
                continue
            try:
                if now - item.stat().st_mtime < _STALE_AGE_SECONDS:
                    continue
            except OSError:
                continue
            item.unlink()
    except OSError:
        pass


def prepare_icons(colors):
    """按当前主题渲染图标，返回 ``{QSS token: url(...)}``。

    只在颜色变化时写盘；写入失败时对应 token 退化为 ``none``，
    不影响其余样式加载。
    """
    tokens = {}
    keep = set()

    for token, (template_name, color_token) in _SPECS.items():
        color = _safe_color(colors.get(color_token))
        path = _write_icon(template_name, color) if color else None
        if path is None:
            tokens[token] = "none"
            continue
        keep.add(path.name)
        tokens[token] = f'url("{path.as_posix()}")'

    _drop_stale(keep)
    return tokens


__all__ = ["prepare_icons"]
