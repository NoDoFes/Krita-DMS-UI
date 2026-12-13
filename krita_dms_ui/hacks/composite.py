"""混合模式下拉弹窗：分类标题、行高与选中样式。"""



from ..delegate_chain import alive as _alive
from ..delegate_chain import delegate_chain as _delegate_chain
from ..qt_compat import (
    ALIGN_LEFT,
    ALIGN_VCENTER,
    ANTIALIASING,
    ITEM_USER_ROLE,
    NO_BRUSH,
    NO_PEN,
    STATE_FLAG,
    QColor,
    QFontMetrics,
    QPainterPath,
    QPen,
    QRectF,
    QSize,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    sip,
)
from .common import _object_key

_COMPOSITE_HEADER_ROLE = int(getattr(ITEM_USER_ROLE, "value", ITEM_USER_ROLE)) + 1
_COMPOSITE_EXPANDED_ROLE = _COMPOSITE_HEADER_ROLE + 1
_COMPOSITE_POPUP_NAME = "dmsCompositePopup"
_COMPOSITE_ROW_RADIUS = 6
_COMPOSITE_ROW_MARGIN = 2
_COMPOSITE_MAX_VISIBLE_ITEMS = 14
_COMPOSITE_HEADER_HEIGHT = 28
_composite_delegates = {}


def _composite_popup_qss(colors):
    """混合模式弹窗外壳：圆角 surface，保留 Qt 自己的弹出行为。"""
    return f"""
        #{_COMPOSITE_POPUP_NAME} {{
            background-color: {colors['SURFACE_CONTAINER_HIGH']};
            border: 1px solid {colors['BORDER']};
            border-radius: 12px;
        }}
    """


def _composite_view_qss(colors):
    """混合模式列表：统一所有 ComboBox 宿主的行高与交互色。"""
    return f"""
        QAbstractItemView {{
            background-color: transparent;
            border: none;
            outline: none;
            padding: 4px;
            selection-background-color: {colors['PRIMARY_CONTAINER']};
            selection-color: {colors['ON_PRIMARY_CONTAINER']};
            color: {colors['TEXT']};
        }}
        QAbstractItemView::item {{
            background-color: transparent;
            border-radius: {_COMPOSITE_ROW_RADIUS}px;
            padding: 4px 8px;
            margin: 1px 2px;
            color: {colors['TEXT']};
        }}
        QAbstractItemView::item:hover:!selected,
        QAbstractItemView::item:selected:hover {{
            background-color: {colors['ACTIVE_BG']};
            color: {colors['TEXT']};
        }}
        QAbstractItemView::item:selected {{
            background-color: {colors['PRIMARY_CONTAINER']};
            color: {colors['ON_PRIMARY_CONTAINER']};
        }}
        QAbstractItemView::item:disabled {{
            color: {colors['TEXT_DISABLED']};
            background-color: transparent;
        }}
    """


class _CompositeCategoryDelegate(QStyledItemDelegate):
    """只重绘混合模式分类标题，普通选项仍由 Krita 的 delegate 绘制。"""

    def __init__(self, parent, base_delegate, colors_provider):
        super().__init__(parent)
        self._base_delegate = base_delegate
        self._colors_provider = colors_provider

    def paint(self, painter, option, index):
        if not bool(index.data(_COMPOSITE_HEADER_ROLE)):
            normal_option = QStyleOptionViewItem(option)
            font = normal_option.font
            font.setBold(False)
            normal_option.font = font
            normal_option.fontMetrics = QFontMetrics(font)
            if (
                normal_option.state & STATE_FLAG.State_MouseOver
                and normal_option.state & STATE_FLAG.State_Enabled
            ):
                # Hover 使用中性状态层，即使该行也是当前选中项。
                normal_option.state &= ~STATE_FLAG.State_Selected

            base = self._base_delegate
            if base is not None and not sip.isdeleted(base):
                base.paint(painter, normal_option, index)
            else:
                super().paint(painter, normal_option, index)
            return

        colors = self._colors_provider()
        if colors is None:
            super().paint(painter, option, index)
            return

        rect = option.rect
        selected = bool(option.state & STATE_FLAG.State_Selected)
        hovered = (
            bool(option.state & STATE_FLAG.State_MouseOver)
            and bool(option.state & STATE_FLAG.State_Enabled)
        )
        enabled = bool(option.state & STATE_FLAG.State_Enabled)

        painter.save()
        painter.setRenderHint(ANTIALIASING, True)
        painter.fillRect(rect, QColor(colors["SURFACE_CONTAINER_HIGH"]))

        if selected or hovered:
            painter.setPen(NO_PEN)
            fill = (
                QColor(colors["ACTIVE_BG"])
                if hovered
                else QColor(colors["PRIMARY_CONTAINER"])
            )
            painter.setBrush(fill)
            row = QRectF(rect).adjusted(
                _COMPOSITE_ROW_MARGIN,
                _COMPOSITE_ROW_MARGIN,
                -_COMPOSITE_ROW_MARGIN,
                -_COMPOSITE_ROW_MARGIN,
            )
            painter.drawRoundedRect(
                row, _COMPOSITE_ROW_RADIUS, _COMPOSITE_ROW_RADIUS
            )

        if hovered:
            text_color = QColor(colors["TEXT"])
        elif selected:
            text_color = QColor(colors["ON_PRIMARY_CONTAINER"])
        elif enabled:
            text_color = QColor(colors["ON_SURFACE_VARIANT"])
        else:
            text_color = QColor(colors["TEXT_DISABLED"])

        painter.setPen(text_color)
        font = option.font
        font.setBold(False)
        painter.setFont(font)
        text_rect = QRectF(rect).adjusted(22, 0, -8, 0)
        painter.drawText(
            text_rect,
            int(ALIGN_LEFT) | int(ALIGN_VCENTER),
            str(index.data() or ""),
        )

        center_x = rect.left() + 12
        center_y = rect.center().y()
        arrow = QPainterPath()
        if bool(index.data(_COMPOSITE_EXPANDED_ROLE)):
            arrow.moveTo(center_x - 4, center_y - 2)
            arrow.lineTo(center_x, center_y + 2)
            arrow.lineTo(center_x + 4, center_y - 2)
        else:
            arrow.moveTo(center_x - 2, center_y - 4)
            arrow.lineTo(center_x + 2, center_y)
            arrow.lineTo(center_x - 2, center_y + 4)
        painter.setPen(QPen(text_color, 1.6))
        painter.setBrush(NO_BRUSH)
        painter.drawPath(arrow)
        painter.restore()

    def sizeHint(self, option, index):
        if bool(index.data(_COMPOSITE_HEADER_ROLE)):
            return QSize(-1, _COMPOSITE_HEADER_HEIGHT)
        base = self._base_delegate
        if base is not None and not sip.isdeleted(base):
            return base.sizeHint(option, index)
        return super().sizeHint(option, index)


def _ensure_composite_delegate(view, colors_provider):
    """给混合模式弹窗的 view 装分类标题绘制层（幂等、链感知）。

    包装层之间没有统一所有权协议：笔刷编辑器的 ``LockAlignDelegate`` 也会包
    同一个 view。早期实现在每次 POLISH/SHOW 时无条件再包一层，并把旧包装层
    ``deleteLater()``——而它可能仍是别人包装层的底层 delegate，绘制时就会
    访问已删除的 C++ 对象。现在：

    - 链上已经有 ``_CompositeCategoryDelegate`` 就只更新缓存，直接返回；
    - 从不主动删除任何包装层，全部交给 view 的父子关系回收。
    """
    key = _object_key(view)
    current = view.itemDelegate()
    if not _alive(current):
        return

    for item in _delegate_chain(current):
        if isinstance(item, _CompositeCategoryDelegate):
            _composite_delegates[key] = item
            return

    delegate = _CompositeCategoryDelegate(view, current, colors_provider)
    _composite_delegates[key] = delegate
    view.setItemDelegate(delegate)
    view.setMouseTracking(True)
    viewport = view.viewport()
    if viewport is not None:
        viewport.setMouseTracking(True)
    if not view.property("dms_composite_delegate_cleanup"):
        view.setProperty("dms_composite_delegate_cleanup", True)
        view.destroyed.connect(
            lambda _=None, object_key=key: _composite_delegates.pop(
                object_key, None
            )
        )


def _set_regular_font(widget):
    font = widget.font()
    font.setBold(False)
    if font != widget.font():
        widget.setFont(font)
