"""勾选 / 单选指示器：QProxyStyle 自绘 M3 图形。"""



from ..qt_compat import (
    ANTIALIASING,
    NO_BRUSH,
    NO_PEN,
    PIXEL_METRIC,
    PRIMITIVE_ELEMENT,
    ROUND_CAP,
    ROUND_JOIN,
    STATE_FLAG,
    QApplication,
    QColor,
    QPainterPath,
    QPen,
    QPointF,
    QProxyStyle,
    QRectF,
    QStyleOptionButton,
    QWidget,
    sip,
)
from ..styles import get_indicator_colors
from . import state

# ---------------------------------------------------------------------------
# 勾选控件：M3 指示器自绘
# ---------------------------------------------------------------------------

# M3 尺寸是按触屏 dp 定的，桌面绘图软件按像素收紧：18px 视觉尺寸、
# 2px 描边、约 3px 圆角，行高基本不变。
_CHECK_SIZE = 18
_ITEM_CHECK_SIZE = 14
_BORDER = 2.0
_RADIUS_RATIO = 0.18

_SIZE_METRICS = (
    PIXEL_METRIC.PM_IndicatorWidth,
    PIXEL_METRIC.PM_IndicatorHeight,
    PIXEL_METRIC.PM_ExclusiveIndicatorWidth,
    PIXEL_METRIC.PM_ExclusiveIndicatorHeight,
)

# 已安装的样式对象。Qt 换样式时会删除旧对象，用 sip.isdeleted 判断存活，
# 避免重复包裹（带样式表时 app.style() 返回的是内部 QStyleSheetStyle 包装，
# 不能靠 isinstance 判断）。
_installed_style = None


def _centered_square(rect, size):
    """在 rect 里取居中的正方形，避免指示器被拉成长方形。"""
    side = float(min(size, rect.width(), rect.height()))
    return QRectF(
        rect.x() + (rect.width() - side) / 2.0,
        rect.y() + (rect.height() - side) / 2.0,
        side,
        side,
    )


class IndicatorStyle(QProxyStyle):
    """用 QPainter 画 M3 的 checkbox / radio 指示器。

    - checkbox：圆角方形；选中 = primary 填充 + on-primary 勾号，
      部分选中 = 横杠，未选中 = outline 描边 + 8% primary 悬停层
    - radio：圆形；选中 = primary 圆环 + 圆点，未选中 = outline 圆环
    - 项视图勾选（图层 / 列表）复用同一套画法，尺寸小一号

    只覆写 ``pixelMetric`` 与 ``drawPrimitive``，未命中的图元原样交给底层
    样式。颜色由 ``ensure_indicator_style()`` 注入，主题切换只更新颜色，
    不重建样式对象。
    """

    CHECK_SIZE = _CHECK_SIZE
    ITEM_CHECK_SIZE = _ITEM_CHECK_SIZE

    def __init__(self, base, colors):
        super().__init__(base)
        self._colors = get_indicator_colors(colors)

    def set_theme(self, colors):
        self._colors = get_indicator_colors(colors)

    # ---- 尺寸 ----------------------------------------------------------

    def pixelMetric(self, metric, option=None, widget=None):
        if metric in _SIZE_METRICS:
            return self.CHECK_SIZE
        return super().pixelMetric(metric, option, widget)

    # ---- 绘制 ----------------------------------------------------------

    def drawPrimitive(self, element, option, painter, widget=None):
        if element == PRIMITIVE_ELEMENT.PE_IndicatorCheckBox:
            self._draw_check(painter, option, self.CHECK_SIZE)
            return
        if element == PRIMITIVE_ELEMENT.PE_IndicatorItemViewItemCheck:
            self._draw_check(painter, option, self.ITEM_CHECK_SIZE)
            return
        if element == PRIMITIVE_ELEMENT.PE_IndicatorRadioButton:
            self._draw_radio(painter, option)
            return
        super().drawPrimitive(element, option, painter, widget)

    def _draw_check(self, painter, option, size):
        colors = self._colors
        state = option.state
        enabled = bool(state & STATE_FLAG.State_Enabled)
        checked = bool(state & STATE_FLAG.State_On)
        partial = bool(state & STATE_FLAG.State_NoChange)
        hovered = enabled and bool(state & STATE_FLAG.State_MouseOver)

        box = _centered_square(option.rect, size)
        border = min(_BORDER, size / 4.0)
        radius = max(2.0, size * _RADIUS_RATIO)

        if checked or partial:
            fill = colors["primary"] if enabled else colors["disabled_fill"]
            edge = fill
            mark = colors["on_primary"] if enabled else colors["disabled_mark"]
        else:
            fill = colors["hover"] if hovered else None
            edge = colors["outline"] if enabled else colors["disabled_outline"]
            mark = None

        painter.save()
        painter.setRenderHint(ANTIALIASING, True)

        if fill is not None:
            painter.setPen(NO_PEN)
            painter.setBrush(fill)
            painter.drawRoundedRect(box, radius, radius)

        painter.setPen(QPen(edge, border))
        painter.setBrush(NO_BRUSH)
        inner = box.adjusted(border / 2, border / 2, -border / 2, -border / 2)
        inner_radius = max(1.0, radius - border / 2)
        painter.drawRoundedRect(inner, inner_radius, inner_radius)

        if mark is not None:
            pen = QPen(mark, max(1.6, size * 0.12))
            pen.setCapStyle(ROUND_CAP)
            pen.setJoinStyle(ROUND_JOIN)
            painter.setPen(pen)
            if checked:
                path = QPainterPath()
                path.moveTo(box.left() + box.width() * 0.26, box.top() + box.height() * 0.53)
                path.lineTo(box.left() + box.width() * 0.43, box.top() + box.height() * 0.70)
                path.lineTo(box.left() + box.width() * 0.75, box.top() + box.height() * 0.33)
                painter.drawPath(path)
            else:
                middle = box.center().y()
                painter.drawLine(
                    QPointF(box.left() + box.width() * 0.28, middle),
                    QPointF(box.left() + box.width() * 0.72, middle),
                )

        painter.restore()

    def _draw_radio(self, painter, option):
        colors = self._colors
        state = option.state
        enabled = bool(state & STATE_FLAG.State_Enabled)
        checked = bool(state & STATE_FLAG.State_On)
        hovered = enabled and bool(state & STATE_FLAG.State_MouseOver)

        box = _centered_square(option.rect, self.CHECK_SIZE)
        border = min(_BORDER, box.width() / 4.0)
        inner = box.adjusted(border / 2, border / 2, -border / 2, -border / 2)

        if checked:
            edge = colors["primary"] if enabled else colors["disabled_outline"]
            fill = None
            dot = edge
        else:
            edge = colors["outline"] if enabled else colors["disabled_outline"]
            fill = colors["hover"] if hovered else None
            dot = None

        painter.save()
        painter.setRenderHint(ANTIALIASING, True)

        if fill is not None:
            painter.setPen(NO_PEN)
            painter.setBrush(fill)
            painter.drawEllipse(inner)

        painter.setPen(QPen(edge, border))
        painter.setBrush(NO_BRUSH)
        painter.drawEllipse(inner)

        if dot is not None:
            radius = inner.width() * 0.24  # 直径约为圆环内径的一半（M3 比例）
            painter.setPen(NO_PEN)
            painter.setBrush(dot)
            painter.drawEllipse(inner.center(), radius, radius)

        painter.restore()


class NodeViewIndicatorStyle(IndicatorStyle):
    """给 NodeView 行内勾选框补上「可用」状态，其余行为与基类一致。

    Krita 的 ``NodeDelegate`` 用 ``PE_IndicatorCheckBox`` 自绘图层行，但它
    新建的 ``QStyleOptionButton`` 只写了 ``State_On`` / ``State_Off``，
    没有 ``State_Enabled``，基类于是按禁用色绘制，勾选态几乎看不见。
    同时这次 ``drawPrimitive`` 没有传 widget，QSS 的
    ``NodeView::indicator`` 规则也匹配不到，纯 QSS 无法修复。

    只在「画笔设备是 NodeView 的 viewport，且 view 可用」时补上
    ``State_Enabled``；普通 QCheckBox 与其他视图的勾选框仍原样走基类。
    """

    def drawPrimitive(self, element, option, painter, widget=None):
        if (
            element == PRIMITIVE_ELEMENT.PE_IndicatorCheckBox
            and self._is_nodeview_row_check(painter, widget)
        ):
            option = QStyleOptionButton(option)
            option.state = option.state | STATE_FLAG.State_Enabled
        super().drawPrimitive(element, option, painter, widget)

    @staticmethod
    def _is_nodeview_row_check(painter, widget):
        if widget is not None:
            return False
        device = painter.device()
        if not isinstance(device, QWidget) or not device.isEnabled():
            return False
        view = device.parentWidget()
        if view is None or not view.inherits("NodeView"):
            return False
        return view.viewport() is device

def ensure_indicator_style(colors, app=None):
    """确保自绘指示器已生效（幂等）。

    Krita 的样式菜单会调用 ``QApplication.setStyle()``，把我们包在
    ``QStyleSheetStyle`` 里的代理样式一起换掉，所以每次应用主题 / 窗口
    补丁时都检查一次：旧对象已被 Qt 销毁就重新包裹当前样式，否则只更新
    颜色。
    """
    global _installed_style

    app = app or QApplication.instance()
    if app is None or colors is None:
        return False

    state.branch_color = QColor(colors["OUTLINE"])

    if _installed_style is not None and not sip.isdeleted(_installed_style):
        _installed_style.set_theme(colors)
        return False

    _installed_style = NodeViewIndicatorStyle(app.style(), colors)
    app.setStyle(_installed_style)
    return True
