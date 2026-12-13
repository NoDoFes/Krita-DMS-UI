"""工作区切换面板：M3 圆角弹窗与资源列表代理。"""



from ..qt_compat import (
    ALIGN_LEFT,
    ALIGN_VCENTER,
    ANTIALIASING,
    COLOR_ROLE,
    ITEM_USER_ROLE,
    NO_FRAME,
    NO_PEN,
    STATE_FLAG,
    WA_STYLED_BACKGROUND,
    WA_TRANSLUCENT_BACKGROUND,
    QColor,
    QListView,
    QRectF,
    QSize,
    QStyledItemDelegate,
    QWidget,
    sip,
)
from .common import _object_key, _restyle

# ---------------------------------------------------------------------------
# 工作区切换面板：M3 圆角弹窗
# ---------------------------------------------------------------------------
#
# 右上角的工作区按钮是 ``KisPopupButton``，点击后显示一个
# ``KisPopupButtonFrame``（Qt::Popup）弹窗，里面装着 ``KisWorkspaceChooser``。
# 这个 frame 是私有类，所有 popup button 共用，所以不能写全局 QRule；
# 这里只处理「直接包着工作区选择器」的那一个 frame，并把样式挂在选择器上。
#
# 两个资源列表使用 Krita 自己的 ``KisWorkspaceDelegate``：它直接 fillRect
# 调色板的 Base / Highlight，QSS 的 ``::item`` 根本碰不到。这里换成只作用于
# 工作区弹窗的轻量 delegate，保留原来的行高、文字角色和选择逻辑，只把
# 选中 / 悬停画成 M3 圆角状态层。

_WORKSPACE_NAME_ROLE = ITEM_USER_ROLE + 2  # KisAbstractResourceModel::Name
_WORKSPACE_ROW_HEIGHT = 30
_WORKSPACE_ROW_RADIUS = 6
_WORKSPACE_ROW_MARGIN = 2

# 视图 / 弹窗都是 Krita 用 C++ 持有的对象，PyQt 包装器可能随时被回收；
# 只把代理挂在 Python 包装器上会丢。用 C++ 指针做 key 常驻引用。
_workspace_delegates = {}

class _WorkspaceRowDelegate(QStyledItemDelegate):
    """工作区 / 窗口布局列表的行绘制：圆角选中 + 悬停状态层。"""

    def __init__(self, parent, colors):
        super().__init__(parent)
        self._colors = colors

    def set_theme(self, colors):
        self._colors = colors

    def paint(self, painter, option, index):
        colors = self._colors
        rect = option.rect
        selected = bool(option.state & STATE_FLAG.State_Selected)
        hovered = (
            not selected
            and bool(option.state & STATE_FLAG.State_MouseOver)
            and bool(option.state & STATE_FLAG.State_Enabled)
        )

        painter.save()
        painter.setRenderHint(ANTIALIASING, True)

        # 弹窗底色：与列表 viewport 一致，避免行与空白区域出现色差。
        painter.fillRect(rect, QColor(colors["SURFACE_CONTAINER_HIGH"]))

        if selected or hovered:
            painter.setPen(NO_PEN)
            if selected:
                painter.setBrush(QColor(colors["PRIMARY_CONTAINER"]))
            else:
                hover = QColor(colors["ON_SURFACE"])
                hover.setAlphaF(0.08)
                painter.setBrush(hover)
            row = QRectF(rect).adjusted(
                _WORKSPACE_ROW_MARGIN,
                _WORKSPACE_ROW_MARGIN,
                -_WORKSPACE_ROW_MARGIN,
                -_WORKSPACE_ROW_MARGIN,
            )
            painter.drawRoundedRect(row, _WORKSPACE_ROW_RADIUS, _WORKSPACE_ROW_RADIUS)

        name = index.data(_WORKSPACE_NAME_ROLE)
        if name:
            if selected:
                text_color = QColor(colors["ON_PRIMARY_CONTAINER"])
            elif option.state & STATE_FLAG.State_Enabled:
                text_color = QColor(colors["TEXT"])
            else:
                text_color = QColor(colors["TEXT_DISABLED"])

            painter.setPen(text_color)
            painter.setFont(option.font)
            text_rect = QRectF(rect).adjusted(8, 0, -8, 0)
            painter.drawText(
                text_rect,
                int(ALIGN_LEFT) | int(ALIGN_VCENTER),
                str(name),
            )

        painter.restore()

    def sizeHint(self, option, index):
        return QSize(-1, _WORKSPACE_ROW_HEIGHT)


def _workspace_popup_qss(colors):
    """工作区弹窗内容面板：沿用菜单的 M3 surface token。"""
    return f"""
        #dmsWorkspaceChooser {{
            background-color: {colors['SURFACE_CONTAINER_HIGH']};
            border: 1px solid {colors['BORDER']};
            border-radius: 12px;
        }}
        #dmsWorkspaceChooser QLabel {{
            color: {colors['TEXT']};
            background: transparent;
        }}
        #dmsWorkspaceChooser QListView {{
            background-color: {colors['SURFACE_CONTAINER_HIGH']};
            border: none;
            outline: none;
        }}
    """


def _apply_workspace_list(view, colors):
    """给单个资源列表设置 M3 底色 / 选中色，并换上行 delegate。"""
    palette = view.palette()
    desired = (
        (COLOR_ROLE.Base, colors["SURFACE_CONTAINER_HIGH"]),
        (COLOR_ROLE.Text, colors["TEXT"]),
        (COLOR_ROLE.Highlight, colors["PRIMARY_CONTAINER"]),
        (COLOR_ROLE.HighlightedText, colors["ON_PRIMARY_CONTAINER"]),
    )
    changed = False
    for role, value in desired:
        color = QColor(value)
        if palette.color(role) != color:
            palette.setColor(role, color)
            changed = True
    if changed:
        view.setPalette(palette)

    # KisWorkspaceDelegate 自己 fillRect，QSS 的 ::item 不生效；
    # 换成局部 delegate 才能得到圆角状态层。没有它时退回纯色行。
    key = _object_key(view)
    delegate = _workspace_delegates.get(key)
    current = view.itemDelegate()
    stale = (
        delegate is None
        or sip.isdeleted(delegate)
        or current is None
        or sip.isdeleted(current)
        or _object_key(current) != _object_key(delegate)
    )
    if stale:
        delegate = _WorkspaceRowDelegate(view, colors)
        _workspace_delegates[key] = delegate
        view.setItemDelegate(delegate)
        view.setMouseTracking(True)
        view.viewport().setMouseTracking(True)
    else:
        delegate.set_theme(colors)
        view.viewport().update()


def _style_workspace_chooser(frame, chooser, colors):
    """只处理工作区弹窗，不动其他 KisPopupButtonFrame。"""
    # Qt 自带的 Box frame 是方角；关掉它，让内容面板自己画圆角。顶层窗口
    # 必须透明背景，圆角外的区域才不会露出方角底色。
    if frame.frameStyle() != NO_FRAME:
        frame.setFrameStyle(NO_FRAME)
    if not frame.testAttribute(WA_TRANSLUCENT_BACKGROUND):
        frame.setAttribute(WA_TRANSLUCENT_BACKGROUND, True)

    # 通用 KisPopupButtonFrame QSS 会给整个 frame 画边框；工作区弹窗已经由
    # 子面板自己画，这里打标记让 QSS 跳过它。
    frame.setProperty("dmsWorkspacePopup", True)

    # QWidget 子类默认不画 QSS 背景，必须打开 WA_StyledBackground。
    # 面板直接铺满弹窗，圆角就在窗口边缘；列表等内容仍按原来的 9px 边距。
    if not chooser.testAttribute(WA_STYLED_BACKGROUND):
        chooser.setAttribute(WA_STYLED_BACKGROUND, True)
    _restyle(chooser, _workspace_popup_qss(colors))


def patch_workspace_chooser(qwin, colors):
    """把右上角「工作区」弹窗改成 Material You 圆角面板。

    只定位 ``KisWorkspaceChooser``（其父级恰好是 ``KisPopupButtonFrame``），
    给选择器本体打上唯一 objectName 并写局部样式；工作区名称、窗口布局、
    新建 / 保存按钮和选择行为都不改。
    """
    for key in [k for k, d in _workspace_delegates.items() if sip.isdeleted(d)]:
        _workspace_delegates.pop(key, None)

    for chooser in qwin.findChildren(QWidget):
        if not chooser.inherits("KisWorkspaceChooser"):
            continue
        frame = chooser.parentWidget()
        if frame is None or frame.objectName() != "KisPopupButtonFrame":
            continue

        if chooser.objectName() != "dmsWorkspaceChooser":
            chooser.setObjectName("dmsWorkspaceChooser")

        _style_workspace_chooser(frame, chooser, colors)

        for view in chooser.findChildren(QListView):
            if view.inherits("KisResourceItemListView"):
                _apply_workspace_list(view, colors)
