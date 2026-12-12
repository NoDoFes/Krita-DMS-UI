"""DMS ToolKit：按用途分组的现代左侧工具栏。

左侧只显示每个分组的代表工具（默认工具），单击直接激活默认工具，
双击在工具栏右侧打开本插件的工具选择窗口，列出该分组里的全部工具。
分组数据保存在 ``kritarc``，可在 DMS UI 设置里新建、删除和编辑。

分组思路参考 GPLv3 的 ``scottpetrovic/krita-toolbox``：
每个分组有一个默认工具，其余工具作为分组的子工具，通过默认工具进入。
这里没有复制它的源代码，只沿用「分类 + 主工具 + 子工具入口」的结构。
"""

import json

from krita import Krita

from .qt_compat import (
    ALIGN_HCENTER,
    ANTIALIASING,
    COLOR_ROLE,
    DROP_ACTION_MOVE,
    HIDE_EVENT,
    NO_BRUSH,
    NO_FRAME,
    NO_FOCUS,
    POINTING_HAND,
    SCROLLBAR_ALWAYS_OFF,
    ROUND_CAP,
    ROUND_JOIN,
    SHOW_EVENT,
    TEXT_UNDER_ICON,
    QApplication,
    QDrag,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMimeData,
    QObject,
    QPainter,
    QPainterPath,
    QPen,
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

_MIME = "application/x-dms-tool"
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


def _event_pos(event):
    if hasattr(event, "position"):
        return event.position().toPoint()
    return event.pos()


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
    """工具选择窗口里的一个工具磁贴（图标 + 名称）。单击选择，可拖到其他组。"""

    def __init__(self, native, popup):
        super().__init__(popup)
        self.native = native
        self.popup = popup
        self._press = None
        self.setObjectName("dmsToolkitToolTile")
        self.setIcon(native.icon())
        icon_size = max(12, int(getattr(popup.owner, "icon_size", _ICON)))
        self.setIconSize(QSize(icon_size, icon_size))
        self.setText(tool_label(native))
        self.setToolButtonStyle(TEXT_UNDER_ICON)
        self.setToolTip(native.toolTip() or tool_label(native))
        self.setEnabled(native.isEnabled())
        self.setCheckable(True)
        self.setChecked(native.isChecked())
        self.setAutoRaise(True)
        self.setCursor(POINTING_HAND)
        self.setFocusPolicy(NO_FOCUS)
        # 磁贴比旧版更宽、图标与左侧栏一致，避免中文被省略号截断，
        # 也避免组内工具图标看起来比默认工具更大。
        self.setFixedSize(112, max(60, icon_size + 38))
        self.clicked.connect(self._clicked)

    def _clicked(self):
        if not self.native.isEnabled():
            return
        self.popup.owner.choose_tool(
            self.popup.group, self.native.objectName()
        )

    def mousePressEvent(self, event):
        if event.button() == _LEFT_BUTTON:
            self._press = _event_pos(event)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self._press = None
        super().mouseReleaseEvent(event)

    def mouseMoveEvent(self, event):
        if self._press is None:
            return super().mouseMoveEvent(event)
        if (_event_pos(event) - self._press).manhattanLength() < QApplication.startDragDistance():
            return super().mouseMoveEvent(event)
        self._press = None
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData(_MIME, self.native.objectName().encode("utf-8"))
        drag.setMimeData(mime)
        pixmap = self.icon().pixmap(self.iconSize())
        if not pixmap.isNull():
            drag.setPixmap(pixmap)
        owner = self.popup.owner
        # A Qt.Popup keeps the mouse grab while it is visible, which can stop
        # the rail buttons from receiving the drop. Close it for the duration
        # of the drag (without deleting the tile that owns this QDrag) and
        # clean it up afterwards.
        self.popup.close()
        drag.exec(DROP_ACTION_MOVE)
        owner._close_popup()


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

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(8)
        title = QLabel(group["name"])
        title.setObjectName("dmsToolkitPopupTitle")
        header.addWidget(title)
        hint = QLabel("选择组内工具")
        hint.setObjectName("dmsToolkitPopupHint")
        header.addWidget(hint)
        header.addStretch(1)
        close = QToolButton()
        close.setObjectName("dmsToolkitPopupClose")
        close.setText("✕")
        close.setCursor(POINTING_HAND)
        close.setFocusPolicy(NO_FOCUS)
        close.setToolTip("关闭")
        close.clicked.connect(self.close)
        header.addWidget(close)
        layout.addLayout(header)

        tools = [
            buttons[tool_id]
            for tool_id in group["tools"]
            if tool_id in buttons and not buttons[tool_id].isHidden()
        ]
        if tools:
            # 少于 6 个工具时不挤成三列，给中文名称留足宽度。
            count = len(tools)
            if count <= 2:
                columns = count
            elif count <= 6:
                columns = 2
            else:
                columns = 3
            grid = QGridLayout()
            grid.setContentsMargins(0, 2, 0, 0)
            grid.setHorizontalSpacing(4)
            grid.setVerticalSpacing(4)
            for index, native in enumerate(tools):
                grid.addWidget(
                    PopupToolButton(native, self),
                    index // columns,
                    index % columns,
                )
            layout.addLayout(grid)

            footer = QLabel("拖动工具图标可以移动到其他分组")
            footer.setObjectName("dmsToolkitPopupHint")
            layout.addWidget(footer)
        else:
            empty = QLabel("当前图层没有可用的分组工具。")
            empty.setObjectName("dmsToolkitPopupHint")
            layout.addWidget(empty)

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
    """左侧分组按钮：一个代表图标 + 右下角小三角提示还有子工具。"""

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
        self.setAcceptDrops(True)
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

    def default_native(self):
        native = self.native(self.group.get("default"))
        if native is None or not native.isEnabled() or native.isHidden():
            for tool_id in self.group.get("tools", []):
                native = self.native(tool_id)
                if (
                    native is not None
                    and native.isEnabled()
                    and not native.isHidden()
                ):
                    break
        return native

    def refresh(self):
        native = self.default_native()
        visible = any(
            self.native(tool_id) is not None
            and not self.native(tool_id).isHidden()
            for tool_id in self.group.get("tools", [])
        )
        self.setVisible(visible)
        if native is not None:
            self.setIcon(native.icon())
            self.setToolTip(
                f"{self.group['name']} · 单击使用默认工具，双击选择组内工具"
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

    def _set_drag_over(self, active):
        if bool(self.property("dragOver")) == active:
            return
        self.setProperty("dragOver", active)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def mouseDoubleClickEvent(self, event):
        if event.button() == _LEFT_BUTTON:
            self.owner.open_popup(self)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(_MIME):
            self._set_drag_over(True)
            event.setDropAction(DROP_ACTION_MOVE)
            event.accept()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat(_MIME):
            event.setDropAction(DROP_ACTION_MOVE)
            event.accept()
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self._set_drag_over(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self._set_drag_over(False)
        if event.mimeData().hasFormat(_MIME):
            tool_id = bytes(event.mimeData().data(_MIME)).decode("utf-8")
            self.owner.move_tool(tool_id, self.group["id"])
            event.setDropAction(DROP_ACTION_MOVE)
            event.accept()

    def paintEvent(self, event):
        super().paintEvent(event)
        if len(self.group.get("tools", [])) <= 1:
            return
        painter = QPainter(self)
        painter.setRenderHint(ANTIALIASING, True)
        role = (
            COLOR_ROLE.HighlightedText
            if self.isChecked()
            else COLOR_ROLE.WindowText
        )
        color = self.palette().color(role)
        color.setAlphaF(0.72 if self.isChecked() else 0.52)
        width = self.width()
        height = self.height()
        # 右下角用内缩的小折角，而不是顶到圆角上的实心三角，
        # 这样和 10px 圆角按钮的轮廓更协调。
        size = max(7.0, min(12.0, width * 0.18))
        margin = max(4.0, width * 0.11)
        right = width - margin
        bottom = height - margin
        left = right - size
        top = bottom - size * 0.56
        path = QPainterPath()
        path.moveTo(QPointF(left, top))
        path.lineTo(QPointF((left + right) / 2, bottom))
        path.lineTo(QPointF(right, top))
        pen = QPen(color, max(1.3, size * 0.16))
        pen.setCapStyle(ROUND_CAP)
        pen.setJoinStyle(ROUND_JOIN)
        painter.setPen(pen)
        painter.setBrush(NO_BRUSH)
        painter.drawPath(path)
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
        self.popup = None
        self._syncing = False
        self.icon_size = next(
            (b.iconSize().width() for b in self.native if b.iconSize().width() > 0),
            _ICON,
        )
        self.icon_size = max(12, min(64, self.icon_size))
        self.setMinimumWidth(self.icon_size + 24)

        self.setObjectName("dmsToolkit")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 4)
        outer.setSpacing(4)

        self.scroll = QScrollArea()
        self.scroll.setObjectName("dmsToolkitScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(NO_FRAME)
        self.scroll.setHorizontalScrollBarPolicy(SCROLLBAR_ALWAYS_OFF)
        outer.addWidget(self.scroll, 1)

        content = QWidget()
        content.setObjectName("dmsToolkitContent")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(3)
        layout.addStretch(1)
        self.scroll.setWidget(content)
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

    def _rebuild(self):
        for button in self.group_buttons.values():
            self.group_layout.removeWidget(button)
            button.setParent(None)
            button.deleteLater()
        self.group_buttons = {}
        for group in self.groups:
            button = GroupButton(group, self)
            self.group_buttons[group["id"]] = button
            self.group_layout.insertWidget(
                self.group_layout.count() - 1, button, 0, ALIGN_HCENTER
            )
        self.sync_states()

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
        native = self.buttons.get(tool_id)
        if native is None or not native.isEnabled():
            return
        if tool_id in group.get("tools", []):
            group["default"] = tool_id
            save_groups(self.groups)
        self._close_popup()
        self.activate_tool(native)
        # The group icon must immediately show the newly chosen default tool.
        self._rebuild()
        button = self.group_buttons.get(group.get("id"))
        if button is not None:
            button.setIcon(native.icon())
            button.update()

    def move_tool(self, tool_id, target_group):
        if tool_id not in self.buttons:
            return
        target = next((g for g in self.groups if g["id"] == target_group), None)
        if target is None or tool_id in target["tools"]:
            return

        for group in self.groups:
            if tool_id in group["tools"]:
                group["tools"].remove(tool_id)
                if group.get("default") == tool_id:
                    group["default"] = group["tools"][0] if group["tools"] else ""
        target["tools"].append(tool_id)
        if not target.get("default"):
            target["default"] = tool_id
        self.groups = [
            group for group in self.groups if group.get("tools")
        ]
        save_groups(self.groups)
        self._rebuild()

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
        if self.docker is not None:
            # 图标变大时给左侧栏留出足够的宽度；变小时保留当前宽度。
            self.docker.setMinimumWidth(width + 24)
        for button in self.group_buttons.values():
            button.apply_icon_size()
        self._close_popup()

    def _connect(self):
        self.toolbox.installEventFilter(self)
        for native in self.native:
            native.toggled.connect(self.sync_states)
            native.installEventFilter(self)

    def eventFilter(self, obj, event):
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
