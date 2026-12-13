"""图层面板：名称编辑器、可见性选择列、缩进引导线与角度输入框。"""


from krita import Krita

from ..qt_compat import (
    ANTIALIASING,
    HEADER_STRETCH,
    NO_FOCUS,
    PAINT_EVENT,
    RESIZE_EVENT,
    RIGHT_TO_LEFT,
    ROUND_CAP,
    ROUND_JOIN,
    STATE_FLAG,
    WA_NO_SYSTEM_BACKGROUND,
    WA_TRANSPARENT_FOR_MOUSE,
    QDoubleSpinBox,
    QObject,
    QPainter,
    QPen,
    QPoint,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QWidget,
    sip,
)
from . import state
from .common import _object_key, _qround


def _layer_editor_padding():
    """图层名编辑器左侧要空出的宽度（缩略图 + 装饰区 + 文字边距）。"""
    try:
        size = int(Krita.instance().readSetting("", "layerThumbnailSize", "20"))
    except (TypeError, ValueError, AttributeError):
        # 读不到设置时用和默认值一致的 20；原来这里退回 30，
        # 会让编辑器比实际缩略图多缩进一截，文字对不齐。
        size = 20
    return max(20, size + 25)


_node_visibility_delegates = {}


class _NodeVisibilitySelectionDelegate(QStyledItemDelegate):
    """让眼睛列跟随名称列的选中状态绘制。

    Krita 的 ``KisNodeModel::flags()`` 只给名称列 ``ItemIsSelectable``，
    所以 ``SelectRows`` 实际只会选中名称单元格，眼睛列的
    ``State_Selected`` 永远是 false。这里只给眼睛列补上这个状态，
    再交给原来的 ``NodeDelegate`` 绘制，眼睛的点击逻辑不变。
    """

    def __init__(self, parent, base):
        super().__init__(parent)
        self._base = base

    def paint(self, painter, option, index):
        view = self.parent()
        selected = False
        if view is not None and index.column() == 1:
            selection = view.selectionModel()
            if selection is not None:
                name_index = index.sibling(index.row(), 0)
                selected = selection.isSelected(name_index)

        if selected:
            selected_option = QStyleOptionViewItem(option)
            selected_option.state |= STATE_FLAG.State_Selected
            self._base.paint(painter, selected_option, index)
        else:
            self._base.paint(painter, option, index)

    def sizeHint(self, option, index):
        return self._base.sizeHint(option, index)

    def editorEvent(self, event, model, option, index):
        return self._base.editorEvent(event, model, option, index)


def _install_node_visibility_selection_delegate(view):
    """给 NodeView 的眼睛列包一层 delegate，避免重复安装。"""
    key = _object_key(view)
    delegate = _node_visibility_delegates.get(key)
    if delegate is not None and sip.isdeleted(delegate):
        _node_visibility_delegates.pop(key, None)
        delegate = None

    current = view.itemDelegateForColumn(1)
    if delegate is None:
        base = view.itemDelegate()
        if base is None or sip.isdeleted(base):
            return
        delegate = _NodeVisibilitySelectionDelegate(view, base)
        _node_visibility_delegates[key] = delegate

    if current is not delegate:
        view.setItemDelegateForColumn(1, delegate)


def _hide_layer_selection_column(view):
    """隐藏图层选择复选框列，但不修改 Krita 的 useLayerSelectionCheckbox。

    NodeView 在配置开启时会按选中列宽度计算名称列，并在配置变化时重新
    显示该列；所以这里同时把名称列设为 Stretch，隐藏后不会留下右侧空白。
    """
    header = view.header()
    if header is None:
        return

    if not header.property("dmsLayerSelectionSignal"):
        header.setProperty("dmsLayerSelectionSignal", True)
        # Krita 的 header 是隐藏的，收不到 Show/LayoutRequest；配置变化后
        # updateSelectedCheckboxColumn() 会调用 resizeSection()，借此再隐藏。
        header.sectionResized.connect(
            lambda *_args: _hide_layer_selection_column(view)
        )

    try:
        if not header.isSectionHidden(2):
            header.hideSection(2)
        if header.sectionResizeMode(0) != HEADER_STRETCH:
            header.setSectionResizeMode(0, HEADER_STRETCH)
    except (AttributeError, RuntimeError):
        # NodeView / header 正在销毁时忽略。
        pass


def patch_layer_editor(qwin, colors):
    """让图层重命名编辑器和原图层名对齐，并装上引导线覆盖层。

    Krita 的 NodeDelegate 会把编辑器铺满整个名称列（含缩略图），
    默认 QLineEdit 从最左边开始写字，于是和缩略图右侧的图层名错位；
    我们的全局 QSS 又让编辑器背景半透明，原文字会透出来变成“两层”。
    这里只给 NodeView 的 viewport 设一条局部样式：不透明背景 +
    左侧 padding，编辑器就盖住原文字并对齐到原图层名的位置。
    同一个循环里确保每个 NodeView 都有引导线覆盖层。
    """
    padding = _layer_editor_padding()
    qss = f"""
        QLineEdit {{
            background-color: {colors['SURFACE_CONTAINER_HIGH']};
            color: {colors['TEXT']};
            border: 1px solid {colors['PRIMARY']};
            border-radius: 4px;
            padding: 2px 4px 2px {padding}px;
            selection-background-color: {colors['SELECT_BG']};
            selection-color: {colors['HIGHLIGHT_TEXT']};
        }}
    """
    for view in qwin.findChildren(QWidget):
        if not view.inherits("NodeView"):
            continue
        if view.styleSheet() != qss:
            view.setStyleSheet(qss)
        _ensure_branch_overlay(view)
        _hide_layer_selection_column(view)
        _install_node_visibility_selection_delegate(view)


def patch_angle_spinbox(qwin):
    """给画布角度框打上 objectName，让 QSS 的 ID 选择器收紧 padding。

    状态栏里的 ``KisAngleSelectorSpinBox`` 最小高度由 Krita 自己计算
    （约 24px），而且它会在 hover / focus 时重写这个控件的 widget
    stylesheet，普通类型选择器会被覆盖。ID 选择器的优先级更高，
    可以在所有状态下生效，避免数字被上下裁掉。
    """
    for spin in qwin.findChildren(QDoubleSpinBox):
        if spin.objectName() == "dmsAngleSpin":
            continue
        if spin.metaObject().className() != "KisAngleSelectorSpinBox":
            continue
        spin.setObjectName("dmsAngleSpin")
        # 重新套一次自身的 widget stylesheet：qobject 的 objectName 变化
        # 不会自动让应用级 QSS 按新 ID 重新匹配，重置样式表可以强制刷新。
        sheet = spin.styleSheet()
        spin.setStyleSheet(sheet if sheet else "QDoubleSpinBox{}")

# ---------------------------------------------------------------------------
# 图层树缩进引导线：透明覆盖层
# ---------------------------------------------------------------------------
#
# Krita 的 ``NodeDelegate::drawBranches`` 直接用 1px 画笔在 QPainter 上画
# 引导线，不走 ``PE_IndicatorBranch``，QSS 也没有可用的 branch 规则；而
# ``PE_PanelItemViewItem`` 会被 QStyleSheetStyle 吞掉，QProxyStyle 在真实
# 主题下拿不到“branch 之后”的落笔点。所以这里用一个鼠标穿透的透明子控件
# 盖在 viewport 上，在 viewport 每次重绘后再补一遍 2px 的 M3 ``OUTLINE``
# 线。缩进、展开箭头、选中/悬浮和勾选交互都不经过这个控件。

# 图层树缩进引导线：2px、M3 outline。几何常量对应
# KisNodeViewColorScheme::iconSize() == 16（横臂 / 竖臂各 8px）。
_BRANCH_WIDTH = 2.0
_BRANCH_ICON_SIZE = 16


def _paint_branch_guides(view, index, rect, painter):
    """按 ``NodeDelegate::drawBranches`` 的几何画一层加粗引导线。

    调用方负责设置画笔；这里只落笔，不碰箭头、缩略图或文字。
    """
    if index.column() != 0:
        return
    if view.layoutDirection() == RIGHT_TO_LEFT:
        return

    parent = index.parent()
    if not parent.isValid():
        return

    indent = view.indentation()
    if indent <= 0:
        return

    ancestors = []
    current = parent
    while current.isValid():
        ancestors.append(current)
        current = current.parent()

    # branch 矩形不能越过 viewport 左边缘（正常情况恒成立）
    if rect.left() - indent * len(ancestors) < 0:
        return

    branch_right = rect.left() - 1
    base_x = branch_right + _qround(-indent * 0.5)
    base_y = rect.top() + _qround(rect.height() * 0.5) + _BRANCH_ICON_SIZE // 4
    arm = min(indent, _BRANCH_ICON_SIZE) // 2
    tip_y = base_y - _BRANCH_ICON_SIZE // 2

    # 当前行的「L」形连接线
    painter.drawLine(base_x, base_y, base_x + arm, base_y)
    painter.drawLine(base_x, base_y, base_x, tip_y)

    # 祖先的竖线：仅当该祖先后面还有兄弟时才延续
    model = index.model()
    for level in range(1, len(ancestors)):
        child = ancestors[level - 1]
        if model.rowCount(ancestors[level]) > child.row() + 1:
            x = base_x - indent * level
            painter.drawLine(x, base_y, x, tip_y)


class _BranchOverlayFilter(QObject):
    """viewport 重绘后再刷新覆盖层，保证滚动 / 悬浮 / 展开时线不残留。"""

    def __init__(self, overlay):
        super().__init__(overlay)
        self._overlay = overlay

    def eventFilter(self, obj, event):
        if sip.isdeleted(self._overlay):
            return False
        etype = event.type()
        if etype in (PAINT_EVENT, RESIZE_EVENT):
            # QWidget::scroll() 会连同子控件一起滚动，覆盖层必须每帧
            # 重新钉回 viewport 原点，否则会跟着内容上下跑。
            self._overlay.setGeometry(0, 0, obj.width(), obj.height())
            self._overlay.update()
        return False


class _BranchOverlay(QWidget):
    """NodeView viewport 上的透明引导线层（鼠标穿透、无焦点）。"""

    OBJECT_NAME = "dmsBranchOverlay"

    def __init__(self, view):
        super().__init__(view.viewport())
        self._view = view
        self.setObjectName(self.OBJECT_NAME)
        self.setAttribute(WA_TRANSPARENT_FOR_MOUSE, True)
        self.setAttribute(WA_NO_SYSTEM_BACKGROUND, True)
        self.setAutoFillBackground(False)
        self.setFocusPolicy(NO_FOCUS)
        self.setGeometry(view.viewport().rect())
        self._filter = _BranchOverlayFilter(self)
        view.viewport().installEventFilter(self._filter)
        self.show()
        self.lower()

    def paintEvent(self, _event):
        color = state.branch_color
        view = self._view
        if color is None or view is None or sip.isdeleted(view):
            return

        painter = QPainter(self)
        painter.setRenderHint(ANTIALIASING, True)
        pen = QPen(color, _BRANCH_WIDTH)
        pen.setCapStyle(ROUND_CAP)
        pen.setJoinStyle(ROUND_JOIN)
        painter.setPen(pen)

        name_x = view.columnViewportPosition(0) + max(1, view.columnWidth(0) // 2)
        y = 0
        height = self.height()
        while y < height:
            index = view.indexAt(QPoint(name_x, y))
            if not index.isValid():
                break
            rect = view.visualRect(index)
            if rect.height() <= 0:
                break
            _paint_branch_guides(view, index, rect, painter)
            next_y = rect.bottom() + 1
            if next_y <= y:
                break
            y = next_y

        painter.end()


def _ensure_branch_overlay(view):
    """每个 NodeView 只装一个覆盖层；主题刷新时顺便请求重绘。"""
    overlay = getattr(view, "_dms_branch_overlay", None)
    if overlay is None or sip.isdeleted(overlay):
        overlay = _BranchOverlay(view)
        view._dms_branch_overlay = overlay
    else:
        overlay.update()
    return overlay
