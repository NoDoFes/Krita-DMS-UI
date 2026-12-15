"""工具栏滑块选择弹窗：KisWidgetChooser 的 M3 圆角面板。

不透明度和大小左侧的小箭头会打开 Krita 原生的 ``KisWidgetChooser``
弹窗：一个没有父窗口的 ``QFrame``（``Qt::Popup``），里面按行列出可选
笔刷参数。它不属于 ``KisPopupButtonFrame`` 系列，所以单独识别并补上
圆角外壳、内容边距和行内按钮的悬停态；参数、配置和点击行为都不改。
"""

from ..qt_compat import (
    ANTIALIASING,
    LAYOUT_REQUEST_EVENT,
    NO_FRAME,
    PAINT_EVENT,
    POLISH_EVENT,
    POPUP_WINDOW,
    RESIZE_EVENT,
    SHOW_EVENT,
    WA_STYLED_BACKGROUND,
    WA_TRANSLUCENT_BACKGROUND,
    QApplication,
    QColor,
    QFrame,
    QLabel,
    QPainter,
    QPen,
    QRectF,
    QToolButton,
    QWidget,
)
from .common import _restyle
from .tooltips import _apply_popup_mask

_WIDGET_CHOOSER_POPUP_NAME = "dmsWidgetChooserPopup"
_WIDGET_CHOOSER_PROPERTY = "dmsWidgetChooserPopup"
_WIDGET_CHOOSER_RADIUS = 12
_WIDGET_CHOOSER_MARGIN = 6
_WIDGET_CHOOSER_SPACING = 4

_ANGLE_CLASSES = ("KisAngleSelector",)
_SPIN_CLASSES = (
    "KisDoubleSliderSpinBox",
    "KisMultipliersDoubleSliderSpinBox",
    "KisSliderSpinBox",
)


def _widget_chooser_popup_qss(colors):
    """弹窗内部：普通标签、滑块和右侧 ``+`` 按钮跟随主题 token。"""
    return f"""
        QFrame#{_WIDGET_CHOOSER_POPUP_NAME} {{
            background-color: {colors['SURFACE_CONTAINER_HIGH']};
            border: 1px solid {colors['BORDER']};
            border-radius: {_WIDGET_CHOOSER_RADIUS}px;
        }}
        QFrame#{_WIDGET_CHOOSER_POPUP_NAME} > QLabel {{
            background: transparent;
            color: {colors['TEXT']};
            padding: 0px 4px;
        }}
        QFrame#{_WIDGET_CHOOSER_POPUP_NAME} > QToolButton {{
            background-color: transparent;
            color: {colors['TEXT']};
            border: none;
            border-radius: 6px;
            padding: 4px;
            min-width: 24px;
            min-height: 24px;
        }}
        QFrame#{_WIDGET_CHOOSER_POPUP_NAME} > QToolButton:hover {{
            background-color: {colors['HOVER_BG']};
        }}
        QFrame#{_WIDGET_CHOOSER_POPUP_NAME} > QToolButton:pressed,
        QFrame#{_WIDGET_CHOOSER_POPUP_NAME} > QToolButton:checked {{
            background-color: {colors['PRIMARY_CONTAINER']};
            color: {colors['ON_PRIMARY_CONTAINER']};
        }}
        QFrame#{_WIDGET_CHOOSER_POPUP_NAME} > QToolButton:disabled {{
            background-color: transparent;
            color: {colors['TEXT_DISABLED']};
        }}
    """


def _class_name(widget):
    try:
        return widget.metaObject().className()
    except (AttributeError, RuntimeError):
        return ""


def _is_widget_chooser_popup(widget):
    """识别 KisWidgetChooser 的顶层弹窗，不误伤其它 QFrame 弹窗。"""
    if not isinstance(widget, QFrame):
        return False
    if widget.property(_WIDGET_CHOOSER_PROPERTY):
        return True
    if widget.parentWidget() is not None:
        return False
    try:
        if widget.windowType() != POPUP_WINDOW:
            return False
    except (AttributeError, RuntimeError, TypeError):
        return False
    if widget.objectName() == "KisPopupButtonFrame":
        return False

    has_angle = False
    has_spin = False
    for child in widget.findChildren(QWidget):
        name = _class_name(child).split("::")[-1]
        if name in _ANGLE_CLASSES or name in _SPIN_CLASSES:
            if name in _ANGLE_CLASSES:
                has_angle = True
            else:
                has_spin = True
        elif child.inherits("KisAngleSelector"):
            has_angle = True
        elif any(child.inherits(cls) for cls in _SPIN_CLASSES):
            has_spin = True
        if has_angle and has_spin:
            return True
    return False


def _ensure_widget_chooser_layout(frame):
    """给原生无间距网格补上 M3 内边距和行距。"""
    layout = frame.layout()
    if layout is None:
        return
    margins = layout.contentsMargins()
    if (
        margins.left() != _WIDGET_CHOOSER_MARGIN
        or margins.top() != _WIDGET_CHOOSER_MARGIN
        or margins.right() != _WIDGET_CHOOSER_MARGIN
        or margins.bottom() != _WIDGET_CHOOSER_MARGIN
    ):
        layout.setContentsMargins(
            _WIDGET_CHOOSER_MARGIN,
            _WIDGET_CHOOSER_MARGIN,
            _WIDGET_CHOOSER_MARGIN,
            _WIDGET_CHOOSER_MARGIN,
        )
    if hasattr(layout, "spacing") and layout.spacing() != _WIDGET_CHOOSER_SPACING:
        layout.setSpacing(_WIDGET_CHOOSER_SPACING)


def _style_widget_chooser_popup(frame, colors):
    if not frame.property(_WIDGET_CHOOSER_PROPERTY):
        frame.setProperty(_WIDGET_CHOOSER_PROPERTY, True)
    if frame.objectName() != _WIDGET_CHOOSER_POPUP_NAME:
        frame.setObjectName(_WIDGET_CHOOSER_POPUP_NAME)
    if frame.frameStyle() != NO_FRAME:
        frame.setFrameStyle(NO_FRAME)
    if not frame.testAttribute(WA_TRANSLUCENT_BACKGROUND):
        frame.setAttribute(WA_TRANSLUCENT_BACKGROUND, True)
    if not frame.testAttribute(WA_STYLED_BACKGROUND):
        frame.setAttribute(WA_STYLED_BACKGROUND, True)
    frame.setAutoFillBackground(False)

    _ensure_widget_chooser_layout(frame)
    _restyle(frame, _widget_chooser_popup_qss(colors))
    _apply_popup_mask(frame, _WIDGET_CHOOSER_RADIUS)


def _fit_widget_chooser_geometry(frame):
    """按加过内边距的布局重算尺寸，并把弹窗夹在屏幕可用区域内。"""
    if frame.layout() is None:
        return
    frame.adjustSize()

    app = QApplication.instance()
    if app is None:
        return
    geo = frame.geometry()
    screen = None
    try:
        screen = frame.screen()
    except (AttributeError, RuntimeError):
        screen = None
    if screen is None:
        try:
            screen = app.screenAt(geo.center())
        except (AttributeError, RuntimeError):
            screen = None
    if screen is None:
        screen = app.primaryScreen()
    if screen is None:
        return

    avail = screen.availableGeometry()
    dx = 0
    dy = 0
    if geo.right() > avail.right():
        dx = avail.right() - geo.right()
    if geo.left() + dx < avail.left():
        dx = avail.left() - geo.left()
    if geo.bottom() > avail.bottom():
        dy = avail.bottom() - geo.bottom()
    if geo.top() + dy < avail.top():
        dy = avail.top() - geo.top()
    if dx or dy:
        frame.move(geo.x() + dx, geo.y() + dy)


def _paint_widget_chooser_popup(frame, colors):
    """透明顶层窗在部分平台不画 QSS 背景，直接补一层 M3 圆角面板。"""
    if colors is None:
        return False
    painter = QPainter(frame)
    if not painter.isActive():
        return False
    painter.setRenderHint(ANTIALIASING, True)
    rect = QRectF(frame.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
    radius = float(_WIDGET_CHOOSER_RADIUS)
    painter.setPen(QPen(QColor(colors["BORDER"]), 1.0))
    painter.setBrush(QColor(colors["SURFACE_CONTAINER_HIGH"]))
    painter.drawRoundedRect(rect, radius, radius)
    painter.end()
    return True


def handle_widget_chooser_event(frame, event, colors_provider=None):
    """MenuFilter 的调用入口：只接管这个弹窗的样式和绘制。"""
    etype = event.type()
    colors = None
    if colors_provider is not None:
        colors = colors_provider()

    if etype == PAINT_EVENT:
        return _paint_widget_chooser_popup(frame, colors)

    if etype in (POLISH_EVENT, SHOW_EVENT):
        if colors is not None:
            _style_widget_chooser_popup(frame, colors)
        if etype == SHOW_EVENT:
            _fit_widget_chooser_geometry(frame)
        return False

    if etype == RESIZE_EVENT:
        _apply_popup_mask(frame, _WIDGET_CHOOSER_RADIUS)
        return False

    if etype == LAYOUT_REQUEST_EVENT:
        _ensure_widget_chooser_layout(frame)
        _apply_popup_mask(frame, _WIDGET_CHOOSER_RADIUS)
        return False

    return False


def patch_widget_chooser_popups(app=None, colors=None):
    """补一遍已存在（通常还隐藏着）的 chooser 弹窗，提前准备好布局。"""
    app = app or QApplication.instance()
    if app is None or colors is None:
        return
    for widget in app.allWidgets():
        if not _is_widget_chooser_popup(widget):
            continue
        _style_widget_chooser_popup(widget, colors)
        _fit_widget_chooser_geometry(widget)
