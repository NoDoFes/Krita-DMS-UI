"""资源提示与弹窗外壳：KoItemToolTip、QTipLabel、KisPopupButtonFrame。"""



from ..qt_compat import (
    NO_FRAME,
    REGION_ELLIPSE,
    WA_NO_SYSTEM_BACKGROUND,
    WA_TRANSLUCENT_BACKGROUND,
    QApplication,
    QMenu,
    QRegion,
    QWidget,
)

# 悬停解释窗口有两种：Krita 资源网格的 KoItemToolTip（自带 1px 白框），
# 和 Qt 全局的 QTipLabel。两者都是顶层窗口，必须在显示前打开透明背景，
# 圆角才不会被原生方角底色盖住。

_ITEM_TOOLTIP_CLASS = "KoItemToolTip"
_ITEM_TOOLTIP_RADIUS = 10
_ITEM_TOOLTIP_STYLE = "dms_item_tooltip_style"
_ITEM_TOOLTIP_PAINTING = "dms_item_tooltip_painting"


def _is_item_tooltip(widget):
    try:
        return widget.inherits(_ITEM_TOOLTIP_CLASS)
    except (AttributeError, RuntimeError):
        return False


def _is_qtip_label(widget):
    try:
        return widget.inherits("QTipLabel")
    except (AttributeError, RuntimeError):
        return False


def _style_item_tooltip(tooltip):
    if tooltip.property(_ITEM_TOOLTIP_STYLE):
        return
    tooltip.setProperty(_ITEM_TOOLTIP_STYLE, True)
    tooltip.setAttribute(WA_TRANSLUCENT_BACKGROUND, True)
    tooltip.setAttribute(WA_NO_SYSTEM_BACKGROUND, True)
    tooltip.setAutoFillBackground(False)


def _style_qtip_label(label):
    if label.property(_ITEM_TOOLTIP_STYLE):
        return
    label.setProperty(_ITEM_TOOLTIP_STYLE, True)
    label.setAttribute(WA_TRANSLUCENT_BACKGROUND, True)
    label.setAttribute(WA_NO_SYSTEM_BACKGROUND, True)
    label.setAutoFillBackground(False)


_POPUP_FRAME_RADIUS = 12


def _apply_popup_mask(frame, radius=_POPUP_FRAME_RADIUS):
    """圆角 window mask，保证子控件也不会盖住弹窗四角。"""
    size = frame.size()
    width, height = size.width(), size.height()
    radius = min(radius, width // 2, height // 2)
    if radius <= 0:
        return

    region = QRegion(0, radius, width, height - 2 * radius)
    region += QRegion(radius, 0, width - 2 * radius, height)
    for x, y in (
        (0, 0),
        (width - 2 * radius, 0),
        (0, height - 2 * radius),
        (width - 2 * radius, height - 2 * radius),
    ):
        region += QRegion(
            x, y, 2 * radius, 2 * radius, REGION_ELLIPSE
        )
    frame.setMask(region)


def _style_popup_frame(frame):
    """去掉 KisPopupButtonFrame 的 1px 原生方框，交给全局 M3 QSS。"""
    for child in frame.findChildren(QWidget):
        if child.inherits("KisWorkspaceChooser"):
            return

    if frame.frameStyle() != NO_FRAME:
        frame.setFrameStyle(NO_FRAME)
    if not frame.testAttribute(WA_TRANSLUCENT_BACKGROUND):
        frame.setAttribute(WA_TRANSLUCENT_BACKGROUND, True)
    frame.setAutoFillBackground(False)

    # 含 QMenu 的 frame 以前直接跳过，导致显示设置等弹窗仍保留原生方框；
    # 菜单内容自己会铺满 frame，不需要再加 1px 边距。
    menu = frame.findChild(QMenu)
    if menu is None:
        # NoFrame 后子控件会铺满整个 frame；留 1px 让 QSS 描边可见，再用
        # mask 把四角裁圆，避免内容画出直角。
        layout = frame.layout()
        if layout is not None:
            margins = layout.contentsMargins()
            if margins.left() < 1 or margins.top() < 1:
                layout.setContentsMargins(
                    max(1, margins.left()),
                    max(1, margins.top()),
                    max(1, margins.right()),
                    max(1, margins.bottom()),
                )

    _apply_popup_mask(frame)


def patch_popups(app=None):
    """补一遍已存在的悬停提示和 KisPopupButtonFrame。"""
    app = app or QApplication.instance()
    if app is None:
        return
    for widget in app.allWidgets():
        if _is_item_tooltip(widget):
            _style_item_tooltip(widget)
        elif _is_qtip_label(widget):
            _style_qtip_label(widget)
        elif widget.objectName() == "KisPopupButtonFrame":
            _style_popup_frame(widget)
