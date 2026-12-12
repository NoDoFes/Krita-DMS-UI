"""DMS ToolKit：按用途分组的现代左侧工具栏。

左侧只显示每个分组的代表工具（默认工具），单击直接激活默认工具，
双击在工具栏右侧打开本插件的工具选择窗口，列出该分组里的全部工具。
分组数据保存在 ``kritarc``，可在 DMS UI 设置里新建、删除和编辑。

分组思路参考 GPLv3 的 ``scottpetrovic/krita-toolbox``：
每个分组有一个默认工具，其余工具作为分组的子工具，通过默认工具进入。
这里没有复制它的源代码，只沿用「分类 + 主工具 + 子工具入口」的结构。
"""

import json
import math

from krita import Krita

from .qt_compat import (
    ALIGN_HCENTER,
    ALIGN_LEFT,
    ALIGN_TOP,
    ALIGN_VCENTER,
    ANTIALIASING,
    COLOR_ROLE,
    HIDE_EVENT,
    MOUSE_BUTTON_DBLCLICK_EVENT,
    NO_FRAME,
    NO_FOCUS,
    NO_PEN,
    POINTING_HAND,
    SCROLLBAR_ALWAYS_OFF,
    SHOW_EVENT,
    QApplication,
    QFrame,
    QGridLayout,
    QObject,
    QPainter,
    QPoint,
    QPointF,
    QScrollArea,
    QSize,
    QTimer,
    QToolButton,
    QVBoxLayout,
    QWidget,
    Qt,
    WA_TRANSLUCENT_BACKGROUND,
)
from .settings_ui import (
    SETTINGS_GROUP,
    SETTING_TOOLKIT_LAYOUT,
    SETTING_TOOLKIT_LAYOUT_VERSION,
    TOOLKIT_LAYOUT_VERSION,
)
from .toolbox_tools import (
    find_toolbox,
    find_toolbox_docker,
    iter_tool_buttons,
    tool_label,
)

_ICON = 22

# (id, 名称, objectName 关键词, 工具短名关键词, 默认工具)
# objectName 比 toolTip 稳定，优先按 id 分组；短名只作为翻译/兼容回退。
_GROUP_DEFS = (
    (
        "transform",
        "变换",
        ("KisToolTransform", "KisToolMove", "KisToolCrop"),
        ("移动", "变形", "裁剪"),
        "KisToolTransform",
    ),
    (
        "vector",
        "矢量与文本",
        (
            "InteractionTool",
            "SvgTextTool",
            "PathTool",
            "KarbonCalligraphyTool",
            "KisToolKnife",
        ),
        ("文本", "形状选择", "路径编辑", "西文书法", "锚点", "刻刀"),
        "InteractionTool",
    ),
    (
        "paint",
        "绘制",
        (
            "KisToolBrush",
            "KisToolDyna",
            "KisToolMultiBrush",
            "KisToolSmartPatch",
            "KisToolPencil",
        ),
        ("手绘笔刷", "力学笔刷", "多路笔刷", "智能补丁", "手绘路径"),
        "KisToolBrush",
    ),
    (
        "fill",
        "填充与颜色",
        (
            "KisToolFill",
            "KisToolEnclose",
            "KisToolColorSampler",
            "KisToolLazyBrush",
            "KisToolGradient",
        ),
        ("填充工具", "闭合填充", "拾色器", "智能填色", "渐变"),
        "KisToolFill",
    ),
    (
        "shape",
        "形状",
        (
            "KisToolRectangle",
            "KisToolLine",
            "KisToolEllipse",
            "KisToolPolygon",
            "KisToolPolyline",
            "KisToolPath",
            "KisToolComic",
        ),
        ("矩形工具", "直线", "椭圆工具", "多边形工具", "多段线", "曲线工具", "漫画格子"),
        "KisToolRectangle",
    ),
    (
        "autoselect",
        "智能选区",
        (
            "KisToolSelectOutline",
            "KisToolSelectContiguous",
            "KisToolSelectSimilar",
            "KisToolSelectMagnetic",
            "KisToolSelectMagic",
        ),
        ("轮廓选区", "相连颜色", "相似颜色", "磁性曲线", "魔棒"),
        "KisToolSelectContiguous",
    ),
    (
        "select",
        "选区",
        (
            "KisToolSelectRectangular",
            "KisToolSelectElliptical",
            "KisToolSelectPolygonal",
            "KisToolSelectPath",
            "KisToolSelectFreehand",
            "KisToolSelectLasso",
        ),
        ("矩形选区", "椭圆选区", "多边形选区", "曲线选区", "手绘选区", "套索"),
        "KisToolSelectRectangular",
    ),
    (
        "reference",
        "参考与辅助",
        ("ToolReferenceImages", "KisAssistantTool", "KisToolMeasure"),
        ("参考图像", "辅助尺", "测量"),
        "ToolReferenceImages",
    ),
    (
        "navigation",
        "导航",
        ("PanTool", "KisToolPan", "ZoomTool", "KisToolZoom"),
        ("视图平移", "缩放"),
        "PanTool",
    ),
)

_LEFT_BUTTON = (
    Qt.MouseButton.LeftButton if hasattr(Qt, "MouseButton") else Qt.LeftButton
)
_POPUP_FLAGS = (
    Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint
    if hasattr(Qt, "WindowType")
    else Qt.Popup | Qt.FramelessWindowHint
)


def activate_native(native):
    """Activate a Krita tool.

    Krita exposes each tool as a ``QAction`` named after its tool id. Calling
    the action is more reliable than synthesising ``QToolButton.click()``;
    the latter can emit ``clicked`` without asking ``KoToolManager`` to switch
    the active tool. Keep the button click as a fallback for tests or older
    Krita builds.
    """
    tool_id = native.objectName()
    try:
        action = Krita.instance().action(tool_id)
        if action is not None and action.isEnabled():
            action.trigger()
            return
    except Exception:
        pass
    native.click()


def _matches(button, id_keywords, label_keywords):
    tool_id = button.objectName()
    if any(word in tool_id for word in id_keywords):
        return True
    label = tool_label(button)
    return any(word in label for word in label_keywords)


def _default_group(button):
    for group_id, _name, id_keywords, label_keywords, _default in _GROUP_DEFS:
        if _matches(button, id_keywords, label_keywords):
            return group_id
    return "other"


def _preferred_default(group_id, tool_ids):
    """优先使用分组定义里的默认工具；匹配不到时取组内第一个。"""
    for defined_id, _name, _ids, _labels, default_id in _GROUP_DEFS:
        if defined_id != group_id:
            continue
        for tool_id in tool_ids:
            if default_id in tool_id:
                return tool_id
    return tool_ids[0] if tool_ids else ""


def new_group_id(groups):
    used = {group.get("id") for group in groups}
    index = 1
    while f"g{index}" in used:
        index += 1
    return f"g{index}"


def default_groups(buttons):
    """按工具用途生成默认分组，所有工具只出现一次。"""
    groups = [
        {
            "id": group_id,
            "name": name,
            "default": "",
            "tools": [],
        }
        for group_id, name, _ids, _labels, _default in _GROUP_DEFS
    ]
    by_id = {group["id"]: group for group in groups}
    other_tools = []
    for button in buttons:
        group = by_id.get(_default_group(button))
        if group is None:
            other_tools.append(button.objectName())
        else:
            group["tools"].append(button.objectName())
    for group in groups:
        if group["tools"]:
            group["default"] = _preferred_default(group["id"], group["tools"])
    groups = [group for group in groups if group["tools"]]
    if other_tools:
        groups.append(
            {
                "id": "other",
                "name": "其他",
                "default": other_tools[0],
                "tools": other_tools,
            }
        )
    return groups


def normalize_groups(data, buttons):
    """整理分组数据：过滤无效工具、去重、补齐默认工具和「其他」。"""
    valid = {button.objectName() for button in buttons}
    groups = []
    used = set()
    for item in data:
        if not isinstance(item, dict):
            continue
        tools = []
        for tool_id in item.get("tools", []):
            tool_id = str(tool_id)
            if tool_id in valid and tool_id not in used:
                tools.append(tool_id)
                used.add(tool_id)
        if not tools:
            continue
        default = str(item.get("default", ""))
        if default not in tools:
            default = tools[0]
        group_id = str(item.get("id") or new_group_id(groups))
        if group_id in {group["id"] for group in groups}:
            group_id = new_group_id(groups)
        groups.append(
            {
                "id": group_id,
                "name": str(item.get("name") or "未命名组"),
                "default": default,
                "tools": tools,
            }
        )

    # 未归类的工具放进「其他」，避免升级或旧配置丢工具。
    rest = [button.objectName() for button in buttons if button.objectName() not in used]
    if rest:
        other = next((group for group in groups if group["id"] == "other"), None)
        if other is None:
            other = {
                "id": "other",
                "name": "其他",
                "default": rest[0],
                "tools": [],
            }
            groups.append(other)
        other["tools"].extend(rest)
        if not other["default"]:
            other["default"] = rest[0]
    return groups


def load_groups(buttons):
    """读取分组；布局版本变化时用新的默认分类覆盖旧结构。"""
    stored_version = str(
        Krita.instance().readSetting(
            SETTINGS_GROUP, SETTING_TOOLKIT_LAYOUT_VERSION, "0"
        )
    )
    if stored_version != str(TOOLKIT_LAYOUT_VERSION):
        return default_groups(buttons)

    raw = Krita.instance().readSetting(SETTINGS_GROUP, SETTING_TOOLKIT_LAYOUT, "")
    if raw:
        try:
            data = json.loads(str(raw))
        except (TypeError, ValueError):
            data = None
        if isinstance(data, list):
            groups = normalize_groups(data, buttons)
            if groups:
                return groups
    return default_groups(buttons)


def save_groups(groups):
    instance = Krita.instance()
    instance.writeSetting(
        SETTINGS_GROUP,
        SETTING_TOOLKIT_LAYOUT_VERSION,
        str(TOOLKIT_LAYOUT_VERSION),
    )
    instance.writeSetting(
        SETTINGS_GROUP,
        SETTING_TOOLKIT_LAYOUT,
        json.dumps(groups, ensure_ascii=False, separators=(",", ":")),
    )


class PopupToolButton(QToolButton):
    """工具选择窗口里的纯图标磁贴。单击选择当前分组工具。"""

    def __init__(self, native, popup):
        super().__init__(popup)
        self.native = native
        self.popup = popup
        self.setObjectName("dmsToolkitToolTile")
        self.setIcon(native.icon())
        icon_size = max(12, int(getattr(popup.owner, "icon_size", _ICON)))
        self.setIconSize(QSize(icon_size, icon_size))
        self.setToolTip(native.toolTip() or tool_label(native))
        self.setEnabled(native.isEnabled())
        self.setCheckable(True)
        self.setChecked(native.isChecked())
        self.setAutoRaise(True)
        self.setCursor(POINTING_HAND)
        self.setFocusPolicy(NO_FOCUS)
        # 纯图标磁贴：只比图标多留一点点击边距，让弹窗尽量紧凑。
        tile = max(40, icon_size + 18)
        self.setFixedSize(tile, tile)
        self.clicked.connect(self._clicked)

    def _clicked(self):
        if not self.native.isEnabled():
            return
        self.popup.owner.choose_tool(
            self.popup.group, self.native.objectName()
        )


class ToolPopup(QWidget):
    """双击分组图标后，在工具栏右侧打开的工具选择窗口。"""

    def __init__(self, group, buttons, owner):
        super().__init__(owner, _POPUP_FLAGS)
        self.group = group
        self.owner = owner
        self._buttons = buttons
        self.setAttribute(WA_TRANSLUCENT_BACKGROUND, True)
        self.setObjectName("dmsToolkitPopup")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        panel = QFrame()
        panel.setObjectName("dmsToolkitPopupPanel")
        outer.addWidget(panel)

        # Show every configured tool, independent of Krita's per-document
        # hidden state. Unavailable tools stay visible but disabled.
        tools = [
            buttons[tool_id]
            for tool_id in group["tools"]
            if tool_id in buttons
        ]
        if not tools:
            self.setFixedSize(56, 56)
            return

        # 纯图标网格：1 个一行，2-4 个两列，5-9 个三列，更多用四列。
        count = len(tools)
        if count == 1:
            columns = 1
        elif count <= 4:
            columns = 2
        elif count <= 9:
            columns = 3
        else:
            columns = 4
        grid = QGridLayout(panel)
        grid.setContentsMargins(6, 6, 6, 6)
        grid.setHorizontalSpacing(3)
        grid.setVerticalSpacing(3)
        for index, native in enumerate(tools):
            grid.addWidget(
                PopupToolButton(native, self),
                index // columns,
                index % columns,
            )

        self.adjustSize()

    def keyPressEvent(self, event):
        # Esc 关闭，保留 Popup 原有的点击外部关闭行为。
        if event.key() == (
            Qt.Key.Key_Escape if hasattr(Qt, "Key") else Qt.Key_Escape
        ):
            self.close()
            event.accept()
            return
        super().keyPressEvent(event)

    def popup_at(self, anchor):
        screen = QApplication.screenAt(anchor) or QApplication.primaryScreen()
        area = screen.availableGeometry()
        pos = QPoint(anchor.x() + 8, anchor.y())
        if pos.x() + self.width() > area.right():
            pos.setX(anchor.x() - self.width() - 8)
        pos.setY(max(area.top(), min(pos.y(), area.bottom() - self.height())))
        self.move(pos)
        self.show()
        self.raise_()


class GroupButton(QToolButton):
    """左侧分组按钮：一个代表图标 + 右下角圆点提示还有子工具。"""

    def __init__(self, group, owner):
        super().__init__(owner)
        self.group = group
        self.owner = owner
        self._press = None
        self.setObjectName("dmsToolkitGroupButton")
        self.setCheckable(True)
        self.setAutoRaise(True)
        self.setCursor(POINTING_HAND)
        self.setFocusPolicy(NO_FOCUS)
        self.clicked.connect(self._activate)
        self.apply_icon_size()

    def apply_icon_size(self):
        """跟随 Krita 工具栏右键菜单里的图标尺寸。"""
        size = max(12, int(self.owner.icon_size))
        self.setIconSize(QSize(size, size))
        tile = max(38, size + 16)
        self.setFixedSize(tile, tile)
        self.refresh()

    def native(self, tool_id):
        return self.owner.buttons.get(tool_id)

    def configured_native(self):
        """Return the icon source for this group.

        A tool selected from the picker changes the icon for the current
        window only; the default stored in ``kritarc`` is left untouched.
        """
        tool_id = self.owner.display_defaults.get(
            self.group["id"], self.group.get("default")
        )
        native = self.native(tool_id)
        if native is not None:
            return native
        for tool_id in self.group.get("tools", []):
            native = self.native(tool_id)
            if native is not None:
                return native
        return None

    def default_native(self):
        """Return a usable tool for activation, falling back only if disabled."""
        native = self.configured_native()
        if native is not None and native.isEnabled():
            return native
        for tool_id in self.group.get("tools", []):
            candidate = self.native(tool_id)
            if candidate is not None and candidate.isEnabled():
                return candidate
        return native

    def refresh(self):
        # The rail is global: ignore Krita's per-document hidden tool buttons.
        # Otherwise a new canvas can show different group icons than the layout
        # configured in DMS UI.
        native = self.configured_native()
        visible = any(
            self.native(tool_id) is not None
            for tool_id in self.group.get("tools", [])
        )
        self.setVisible(visible)
        if native is not None:
            self.setIcon(native.icon())
            self.setToolTip(
                f"{self.group['name']} · 单击使用当前图标工具，双击选择组内工具"
            )
        self.setChecked(
            any(
                self.native(tool_id) is not None
                and self.native(tool_id).isChecked()
                for tool_id in self.group.get("tools", [])
            )
        )

    def _activate(self):
        native = self.default_native()
        if native is not None:
            self.owner.activate_tool(native)

    def mouseDoubleClickEvent(self, event):
        if event.button() == _LEFT_BUTTON:
            self.owner.open_popup(self)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if len(self.group.get("tools", [])) <= 1:
            return
        painter = QPainter(self)
        painter.setRenderHint(ANTIALIASING, True)
        # 右下角圆点徽标：外圈用高对比文字色保证选中时仍可见，内圈用
        # 主题强调色；两圈叠在一起，即使强调色与选中底色接近也不会消失。
        if self.isChecked():
            core = self.palette().color(COLOR_ROLE.Highlight)
            core.setAlphaF(1.0)
            # WindowText is guaranteed to contrast with the surface; using
            # HighlightedText can still blend into PRIMARY_CONTAINER in some
            # Krita themes.
            halo = self.palette().color(COLOR_ROLE.WindowText)
            halo.setAlphaF(0.92)
        else:
            core = self.palette().color(COLOR_ROLE.WindowText)
            core.setAlphaF(0.55)
            halo = self.palette().color(COLOR_ROLE.WindowText)
            halo.setAlphaF(0.16)
        width = self.width()
        height = self.height()
        radius = max(2.2, min(3.6, width * 0.065))
        margin = max(4.5, width * 0.12)
        center = QPointF(width - margin, height - margin)
        painter.setPen(NO_PEN)
        painter.setBrush(halo)
        painter.drawEllipse(center, radius + 1.2, radius + 1.2)
        painter.setBrush(core)
        painter.drawEllipse(center, radius, radius)
        painter.end()


class DMSToolKitWidget(QWidget):
    def __init__(self, toolbox, docker):
        super().__init__(docker)
        self.toolbox = toolbox
        self.docker = docker
        self.native = list(iter_tool_buttons(toolbox))
        self.buttons = {button.objectName(): button for button in self.native}
        self.groups = load_groups(self.native)
        self.group_buttons = {}
        self.display_defaults = {}
        self.popup = None
        self._syncing = False
        self.icon_size = next(
            (b.iconSize().width() for b in self.native if b.iconSize().width() > 0),
            _ICON,
        )
        self.icon_size = max(12, min(64, self.icon_size))
        self.setMinimumWidth(self.icon_size + 24)
        self.setMinimumHeight(self.icon_size + 20)

        self.setObjectName("dmsToolkit")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(2, 2, 2, 2)
        outer.setSpacing(2)

        self.scroll = QScrollArea()
        self.scroll.setObjectName("dmsToolkitScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(NO_FRAME)
        self.scroll.setHorizontalScrollBarPolicy(SCROLLBAR_ALWAYS_OFF)
        outer.addWidget(self.scroll, 1)

        content = QWidget()
        content.setObjectName("dmsToolkitContent")
        content.setToolTip("双击空白处切换浮动 / 停靠")
        layout = QGridLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)
        layout.setAlignment(ALIGN_HCENTER | ALIGN_TOP)
        self.scroll.setWidget(content)
        self._content = content
        content.installEventFilter(self)
        self.scroll.viewport().installEventFilter(self)
        self.group_layout = layout
        self._connect()
        self._rebuild()
        # Krita 的工具栏右键菜单只更新原生按钮的 iconSize，没有可连接的
        # 信号；原生工具箱此时又是隐藏的，收不到 LayoutRequest。这里轻量
        # 轮询一次，保证右键菜单改尺寸后左侧栏能立即跟上。
        self._icon_timer = QTimer(self)
        self._icon_timer.setInterval(250)
        self._icon_timer.timeout.connect(self._sync_icon_size)
        self._icon_timer.start()
        self._reflow_timer = QTimer(self)
        self._reflow_timer.setSingleShot(True)
        self._reflow_timer.setInterval(0)
        self._reflow_timer.timeout.connect(self._layout_groups)

    def _rebuild(self):
        self.display_defaults.clear()
        for button in self.group_buttons.values():
            self.group_layout.removeWidget(button)
            button.setParent(None)
            button.deleteLater()
        self.group_buttons = {}
        for group in self.groups:
            button = GroupButton(group, self)
            self.group_buttons[group["id"]] = button
        self._layout_groups()
        self.sync_states()

    def _layout_groups(self):
        """Reflow the rail for left/right vertical or top/bottom horizontal docks.

        Krita moves the same toolbox docker between narrow side docks and wide
        top/bottom docks. A fixed single column wastes that space, so choose a
        grid that uses the current viewport width and height while keeping the
        group order. A narrow side dock still gets one column.
        """
        if not hasattr(self, "group_layout") or not self.group_buttons:
            return
        while self.group_layout.count():
            self.group_layout.takeAt(0)
        buttons = list(self.group_buttons.values())
        count = len(buttons)
        tile = max(max(button.width(), button.height()) for button in buttons)
        spacing = max(1, self.group_layout.spacing())
        viewport = self.scroll.viewport()
        margins = self.group_layout.contentsMargins()
        width = max(
            tile,
            viewport.width() - margins.left() - margins.right(),
        )
        height = max(
            tile,
            viewport.height() - margins.top() - margins.bottom(),
        )
        fit_columns = max(1, (width + spacing) // (tile + spacing))
        fit_rows = max(1, (height + spacing) // (tile + spacing))
        # Prefer a balanced grid (roughly square) instead of one long strip,
        # but never exceed the rows that actually fit in the dock.
        target_rows = max(
            1,
            min(count, fit_rows, int(math.ceil(math.sqrt(count)))),
        )
        columns = max(1, min(fit_columns, int(math.ceil(count / target_rows))))
        # A top/bottom dock reads like a native toolbar: start at the left.
        # A vertical side rail stays centered in its narrow column.
        horizontal = viewport.width() > viewport.height()
        self.group_layout.setAlignment(
            (ALIGN_LEFT if horizontal else ALIGN_HCENTER) | ALIGN_TOP
        )
        for index, button in enumerate(buttons):
            self.group_layout.addWidget(
                button,
                index // columns,
                index % columns,
                ALIGN_HCENTER | ALIGN_VCENTER,
            )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._layout_groups()

    def showEvent(self, event):
        super().showEvent(event)
        # The dock can be shown before its final geometry is applied, especially
        # when switching workspaces. Reflow once more after the layout settles.
        self._reflow_timer.start()

    def toggle_floating(self):
        """Double-clicking empty toolkit space floats or docks the docker."""
        if self.docker is None:
            return
        self.docker.setFloating(not self.docker.isFloating())

    def open_popup(self, group_button):
        self._close_popup()
        self.popup = ToolPopup(group_button.group, self.buttons, self)
        anchor = group_button.mapToGlobal(
            QPoint(group_button.width(), 0)
        )
        self.popup.popup_at(anchor)
        self.popup.destroyed.connect(
            lambda _obj=None, popup=self.popup: self._popup_closed(popup)
        )

    def _close_popup(self):
        popup = self.popup
        self.popup = None
        if popup is not None:
            popup.close()
            popup.deleteLater()

    def _popup_closed(self, popup):
        if self.popup is popup:
            self.popup = None

    def activate_tool(self, native):
        activate_native(native)
        self.sync_states()

    def choose_tool(self, group, tool_id):
        """Activate a picker tool and update this window's group icon.

        This is a runtime display change only: the default saved in
        ``kritarc`` is edited exclusively in DMS UI → Settings → Toolbar, so a
        new canvas still opens with the configured group icons.
        """
        native = self.buttons.get(tool_id)
        if (
            native is None
            or not native.isEnabled()
            or tool_id not in group.get("tools", [])
        ):
            return
        self.display_defaults[group["id"]] = tool_id
        self._close_popup()
        self.activate_tool(native)

    def sync_states(self, *_):
        if self._syncing:
            return
        self._syncing = True
        try:
            for button in self.group_buttons.values():
                button.refresh()
        finally:
            self._syncing = False

    def _sync_icon_size(self):
        width = next(
            (b.iconSize().width() for b in self.native if b.iconSize().width() > 0),
            0,
        )
        if width > 0:
            self._set_icon_size(width)

    def _set_icon_size(self, width):
        width = max(12, min(64, int(width)))
        if width == self.icon_size:
            return
        self.icon_size = width
        self.setMinimumWidth(width + 24)
        self.setMinimumHeight(width + 20)
        if self.docker is not None:
            # 图标变大时给左侧栏留出足够的宽度；变小时保留当前宽度。
            self.docker.setMinimumWidth(width + 24)
            self.docker.setMinimumHeight(width + 20)
        for button in self.group_buttons.values():
            button.apply_icon_size()
        self._layout_groups()
        self._close_popup()

    def _connect(self):
        self.toolbox.installEventFilter(self)
        for native in self.native:
            native.toggled.connect(self.sync_states)
            native.installEventFilter(self)

    def eventFilter(self, obj, event):
        if (
            event.type() == MOUSE_BUTTON_DBLCLICK_EVENT
            and obj in (self._content, self.scroll.viewport())
            and event.button() == _LEFT_BUTTON
        ):
            self.toggle_floating()
            return True
        if event.type() in (SHOW_EVENT, HIDE_EVENT):
            self.sync_states()
        return False


class ToolKitController(QObject):
    def __init__(self, qwin):
        super().__init__(qwin)
        self.qwin = qwin
        self.toolbox = None
        self.docker = None
        self.original = None
        self.custom = None

    def apply(self, enabled):
        self.toolbox = find_toolbox(self.qwin)
        self.docker = find_toolbox_docker(self.toolbox)
        if self.docker is None:
            return
        if enabled:
            self._install()
        else:
            self._uninstall()

    def reload(self):
        if self.custom is not None:
            self._uninstall()
            self._install()

    def _install(self):
        if self.custom is not None:
            return
        current = self.docker.widget()
        if current is None:
            return
        self.docker.setWidget(None)
        self.original = current
        self.original.hide()
        self.custom = DMSToolKitWidget(self.toolbox, self.docker)
        self.docker.setWidget(self.custom)
        self.docker.setWindowTitle("DMS ToolKit")

    def _uninstall(self):
        if self.custom is None:
            return
        self.docker.setWidget(None)
        self.custom.setParent(None)
        self.custom.deleteLater()
        self.custom = None
        if self.original is not None:
            self.docker.setWidget(self.original)
            self.original.show()
        self.docker.setWindowTitle("Toolbox")
