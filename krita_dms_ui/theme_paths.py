"""定位 Krita 配置文件和颜色方案目录。

优先使用 Krita 自己的 API 和 Qt 的标准路径，不再把
``~/.local/share/krita/color-schemes`` / ``/usr/share/krita/color-schemes``
当成唯一来源。Linux 安装目录只作为最后的只读兜底，不参与热重载。
"""

from pathlib import Path

from .qt_compat import STANDARD_PATH, QStandardPaths

_CONFIG_NAME = "kritarc"
_SCHEME_DIR = "color-schemes"


def _krita_instance():
    try:
        from krita import Krita
    except Exception:  # noqa: BLE001 - 测试 / 非 Krita 环境
        return None
    try:
        return Krita.instance()
    except Exception:  # noqa: BLE001
        return None


def _krita_app_data():
    instance = _krita_instance()
    getter = getattr(instance, "getAppDataLocation", None)
    if getter is None:
        return None
    try:
        value = getter()
    except Exception:  # noqa: BLE001
        return None
    return Path(value).expanduser() if value else None


def _krita_resource_dir():
    instance = _krita_instance()
    reader = getattr(instance, "readSetting", None)
    if reader is None:
        return None
    try:
        value = reader("", "ResourceDirectory", "")
    except Exception:  # noqa: BLE001
        return None
    if not value:
        return None
    try:
        return Path(value).expanduser()
    except TypeError:
        return None


def _dedupe(paths):
    seen = set()
    result = []
    for path in paths:
        if path is None:
            continue
        try:
            key = str(path)
        except Exception:  # noqa: BLE001
            continue
        if not key or key in seen:
            continue
        seen.add(key)
        result.append(path)
    return result


def _writable(location):
    value = QStandardPaths.writableLocation(location)
    return Path(value) if value else None


def _standard_locations(location):
    result = []
    for value in QStandardPaths.standardLocations(location):
        if value:
            result.append(Path(value))
    return result


def config_candidates():
    """kritarc 的候选路径，用户可写配置目录优先。"""
    bases = []
    for location in (
        STANDARD_PATH.AppConfigLocation,
        STANDARD_PATH.GenericConfigLocation,
    ):
        base = _writable(location)
        if base is not None:
            bases.append(base / _CONFIG_NAME)

    app_data = _krita_app_data()
    if app_data is not None:
        bases.append(app_data / _CONFIG_NAME)

    if not bases:
        bases.append(Path.home() / ".config" / _CONFIG_NAME)
    return _dedupe(bases)


def config_path():
    """返回实际使用的 kritarc；不存在时返回第一个候选路径。"""
    candidates = config_candidates()
    for candidate in candidates:
        try:
            if candidate.is_file():
                return candidate
        except OSError:
            continue
    return candidates[0]


def scheme_candidates():
    """Krita 可能搜索颜色方案的目录，用户目录优先。"""
    candidates = []

    # Krita 自己知道用户资源目录在哪里；这是跨平台最可靠的一条。
    for base in (_krita_app_data(), _krita_resource_dir()):
        if base is not None:
            candidates.append(base / _SCHEME_DIR)

    # Qt 的 AppData / GenericData 路径：覆盖 Linux 的 ~/.local/share，
    # Windows 的 AppData，以及各平台的只读安装目录。
    for location in (
        STANDARD_PATH.AppDataLocation,
        STANDARD_PATH.GenericDataLocation,
    ):
        for base in _standard_locations(location):
            candidates.append(base / "krita" / _SCHEME_DIR)
            candidates.append(base / _SCHEME_DIR)

    # 兜底：某些 Krita 版本的 AppDataLocation 仍以应用名结尾。
    for base in (
        _writable(STANDARD_PATH.AppDataLocation),
        _writable(STANDARD_PATH.GenericDataLocation),
    ):
        if base is not None:
            candidates.append(base / _SCHEME_DIR)

    return _dedupe(candidates)


def scheme_dirs():
    """只返回当前真实存在的颜色方案目录。"""
    result = []
    for candidate in scheme_candidates():
        try:
            if candidate.is_dir():
                result.append(candidate)
        except OSError:
            continue
    return _dedupe(result)


def hot_reload_roots():
    """允许热重载的用户目录。

    只包含用户可写目录；``/usr/share`` 这类安装目录由 Krita 自己管理，
    不应该被插件反复 ``setPalette``。
    """
    candidates = []
    for base in (
        _krita_app_data(),
        _krita_resource_dir(),
        _writable(STANDARD_PATH.GenericDataLocation),
        _writable(STANDARD_PATH.AppDataLocation),
    ):
        if base is None:
            continue
        candidates.append(base / _SCHEME_DIR)
        candidates.append(base / "krita" / _SCHEME_DIR)
    return _dedupe(candidates)
