"""DMS UI 菜单与设置持久化。

设置键统一在这个文件里定义，避免字符串散落到各个模块。
"""

import re

from krita import Krita

# ---- 设置键 ------------------------------------------------------------

SETTINGS_GROUP = "DMS_UI"
SETTING_HIDE_SHORTCUTS = "hide_menu_shortcuts"
SETTING_MENU_ANIMATION = "menu_animation"
SETTING_TOOLBOX_HIDDEN = "toolbox_hidden_tools"
SETTING_TOOLBOX_WIDTH = "toolbox_width"
SETTING_TOOLBOX_ICON_SIZE = "toolbox_icon_size"
SETTING_TOOLBOX_PRESET_APPLIED = "toolbox_preset_applied"

DEFAULT_TOOLBOX_WIDTH = 80
DEFAULT_TOOLBOX_ICON_SIZE = 22
# Krita 右键菜单实际提供的尺寸；只允许这些值，才能安全触发布局重排。
TOOLBOX_ICON_SIZES = (12, 14, 16, 22, 32, 48, 64)

MENU_NAMES = (
    "文件", "编辑", "视图", "图像", "图层", "选择",
    "滤镜", "工具", "设置", "窗口", "帮助",
)

# 内部中文名 -> 英文名（Krita 英文界面下回退匹配用）
_MENU_EN = {
    "文件": "File", "编辑": "Edit", "视图": "View", "图像": "Image",
    "图层": "Layer", "选择": "Select", "滤镜": "Filter", "工具": "Tools",
    "设置": "Settings", "窗口": "Window", "帮助": "Help",
}


def read_bool_setting(key, default=True):
    raw = Krita.instance().readSetting(
        SETTINGS_GROUP, key, "true" if default else "false"
    )
    return str(raw).lower() == "true"


def write_bool_setting(key, value):
    Krita.instance().writeSetting(
        SETTINGS_GROUP, key, "true" if value else "false"
    )


def read_int_setting(key, default):
    raw = Krita.instance().readSetting(SETTINGS_GROUP, key, str(default))
    try:
        return int(str(raw))
    except (TypeError, ValueError):
        return default


def write_int_setting(key, value):
    Krita.instance().writeSetting(SETTINGS_GROUP, key, str(int(value)))


def nearest_icon_size(value, default=DEFAULT_TOOLBOX_ICON_SIZE):
    try:
        value = int(value)
    except (TypeError, ValueError):
        return default
    return min(TOOLBOX_ICON_SIZES, key=lambda size: abs(size - value))


def read_krita_icon_size(default=DEFAULT_TOOLBOX_ICON_SIZE):
    """Krita 自身保存的 Toolbox 图标尺寸；首次运行不要覆盖用户旧设置。"""
    raw = Krita.instance().readSetting(
        "KoToolBox", "iconSize", str(default)
    )
    return nearest_icon_size(raw, default)


# ---- 工具箱工具 --------------------------------------------------------

def read_hidden_tools():
    """读取被用户隐藏的工具 id 集合（逗号分隔存进 kritarc）。"""
    raw = Krita.instance().readSetting(
        SETTINGS_GROUP, SETTING_TOOLBOX_HIDDEN, ""
    )
    return {part.strip() for part in str(raw).split(",") if part.strip()}


def write_hidden_tools(hidden):
    Krita.instance().writeSetting(
        SETTINGS_GROUP, SETTING_TOOLBOX_HIDDEN, ",".join(sorted(hidden))
    )


# ---- 菜单文本 / 显隐 ---------------------------------------------------

def _clean_menu_text(text):
    """去掉 & 与末尾 (快捷键) 提示"""
    raw = text.replace("&", "")
    return re.sub(r'\s*[\(（][^\)）]*[\)）]$', '', raw).strip()


def _matches_menu(action_text, menu_name):
    """中文名优先，英文名回退，兼容 Krita 英文界面"""
    clean = _clean_menu_text(action_text)
    return clean == menu_name or clean == _MENU_EN.get(menu_name, "")


def toggle_top_menu(qwin, menu_name, visible):
    """控制顶部菜单项的显示与隐藏"""
    menubar = qwin.menuBar()
    for action in menubar.actions():
        if _matches_menu(action.text(), menu_name):
            action.setVisible(visible)
            break


def apply_menu_visibility_settings(qwin):
    """强制同步菜单显隐状态，防止被 Krita 内部重置"""
    for menu_name in MENU_NAMES:
        is_visible = read_bool_setting(f"show_{menu_name}", default=True)
        toggle_top_menu(qwin, menu_name, is_visible)


def apply_menu_text_settings(qwin):
    """应用菜单文本设置（是否隐藏快捷键提示）"""
    hide = read_bool_setting(SETTING_HIDE_SHORTCUTS, default=True)
    menubar = qwin.menuBar()

    for action in menubar.actions():
        text = action.text()
        if not text or "DMS UI" in text:
            continue

        if hide:
            if not action.property("dms_original_text"):
                action.setProperty("dms_original_text", text)

            orig = action.property("dms_original_text")
            clean = _clean_menu_text(orig)

            if action.text() != clean:
                action.setText(clean)
        else:
            if action.property("dms_original_text"):
                orig = action.property("dms_original_text")
                if action.text() != orig:
                    action.setText(orig)


# ---- DMS UI 菜单 -------------------------------------------------------

def setup_ui_settings(window, extension):
    """在菜单栏最右侧创建 DMS UI 入口（每个窗口一个）。

    直接做成 QAction 而不是 QMenu：点击一次就打开设置窗口，
    不再需要先展开菜单再点「设置…」。
    """
    qwin = window.qwindow()
    menubar = qwin.menuBar()

    # 多窗口安全：每个 menubar 只放一个 DMS UI 入口
    if any(
        action.objectName() == "dms_settings" for action in menubar.actions()
    ):
        return

    action_settings = window.createAction("dms_settings", "DMS UI", "")
    action_settings.setToolTip("打开 DMS UI 设置（工具箱）")
    action_settings.triggered.connect(
        lambda _checked=False, q=qwin, ext=extension: open_settings_dialog(
            q, ext, page=1
        )
    )
    menubar.addAction(action_settings)

    # 初次加载时应用一次
    apply_menu_text_settings(qwin)
    apply_menu_visibility_settings(qwin)


def open_settings_dialog(qwin, extension, page=1):
    """打开独立的 DMS UI 设置窗口，默认落在工具箱页。"""
    # 延迟导入：settings_dialog 依赖本模块的设置键与读写函数。
    from .settings_dialog import DMSSettingsDialog

    DMSSettingsDialog(qwin, extension, page=page).exec()
