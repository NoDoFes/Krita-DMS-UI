"""对 Krita 自身硬编码样式的补丁。

按界面区域拆成子模块，对外仍从 ``hacks`` 导入同一组函数：

- ``welcome`` / ``workspace`` / ``presets``：欢迎页与资源选择界面
- ``tooltips`` / ``node_tooltip`` / ``composite``：弹窗与悬浮信息
- ``layers`` / ``indicators``：图层面板与勾选控件
- ``menus``：菜单、停靠面板与全局事件过滤器
- ``common``：调色板同步等共享小工具

本包只消费 ``styles`` 产出的 token，不自己决定配色。
"""

from .common import inherit_app_palette
from .indicators import ensure_indicator_style
from .layers import patch_angle_spinbox, patch_layer_editor
from .menus import MenuFilter, patch_dock_titles, patch_menus
from .node_tooltip import patch_node_tooltips
from .presets import patch_preset_views
from .tooltips import patch_popups
from .welcome import _RecentDocumentsDelegate, patch_welcome_page
from .widget_chooser import (
    handle_widget_chooser_event,
    patch_widget_chooser_popups,
)
from .workspace import patch_workspace_chooser

__all__ = [
    "MenuFilter",
    "_RecentDocumentsDelegate",
    "ensure_indicator_style",
    "handle_widget_chooser_event",
    "inherit_app_palette",
    "patch_angle_spinbox",
    "patch_dock_titles",
    "patch_layer_editor",
    "patch_menus",
    "patch_node_tooltips",
    "patch_popups",
    "patch_preset_views",
    "patch_welcome_page",
    "patch_widget_chooser_popups",
    "patch_workspace_chooser",
]
