"""笔刷编辑器左侧选项列表的轻量视觉补丁。

Krita 的 ``KisCategorizedItemDelegate`` 会把锁图标画在行右侧，但只设置
``AlignRight``，没有垂直居中，图标贴着行底、看起来像超出了行。这里包
一层代理：整行仍由原生代理绘制，行高、文字、复选框、分类标题和点击
逻辑都不变；画完后只把右侧锁图标区域清掉，再按行中心重新画一次。

右侧传感器列表不经过这里。
"""

from .delegate_chain import CHAIN_LIMIT
from .delegate_chain import alive as _alive
from .delegate_chain import chain_has as _chain_has
from .qt_compat import (
    ANTIALIASING,
    ITEM_USER_ROLE,
    NO_BRUSH,
    POLISH_EVENT,
    SHOW_EVENT,
    STATE_FLAG,
    QColor,
    QIcon,
    QObject,
    QPen,
    QRect,
    QRectF,
    QStyledItemDelegate,
)

_LOCKED_ROLE = ITEM_USER_ROLE + 3
_LOCKABLE_ROLE = ITEM_USER_ROLE + 4
_SELECTED = STATE_FLAG.State_Selected
_HOVER = STATE_FLAG.State_MouseOver

# 混合模式弹窗同样复用 KisCategorizedListView，但那里的 delegate 由
# hacks.py 的 _CompositeCategoryDelegate 负责。两个补丁不能同时包同一个
# view 的 delegate：每次 POLISH/SHOW 都会互相再包一层，并 deleteLater
# 掉对方的底层 delegate，绘制时就会访问已删除的 C++ 对象。
_COMPOSITE_HOST = "KisCompositeOpComboBox"
_COMPOSITE_POPUP = "QComboBoxPrivateContainer"


def _class_name(widget):
    try:
        return widget.metaObject().className()
    except (AttributeError, RuntimeError):
        return ""


def _inside_composite_popup(widget):
    """view 是否挂在混合模式下拉弹窗里（那条链路归 hacks.py 管）。"""
    current = widget
    depth = 0
    while _alive(current) and depth < CHAIN_LIMIT * 4:
        name = _class_name(current)
        if _COMPOSITE_HOST in name or _COMPOSITE_POPUP in name:
            return True
        current = current.parentWidget()
        depth += 1
    return False


def _is_brush_view(widget):
    # 这个类目前用于笔刷编辑器的选项列表；不再依赖父控件 objectName，
    # 避免 Krita 版本/布局变化后漏掉圆角外框和锁图标修补。但混合模式弹窗
    # 也复用同一个类，必须排除，否则会和 composite delegate 抢同一个 view。
    if "KisCategorizedListView" not in _class_name(widget):
        return False
    return not _inside_composite_popup(widget)


class LockAlignDelegate(QStyledItemDelegate):
    """原生代理的薄包装，只重画右侧锁图标。"""

    ICON_SIZE = 16

    def __init__(self, view, base, colors_provider):
        super().__init__(view)
        self._base = base
        self._colors_provider = colors_provider

    def paint(self, painter, option, index):
        base = self._base
        if _alive(base):
            base.paint(painter, option, index)
        else:
            # 底层 delegate 已被 Qt 销毁（view 换过 delegate）。退回原生绘制，
            # 避免在 paint 里抛 RuntimeError 把整个视图刷崩。
            super().paint(painter, option, index)
        if not index.data(_LOCKABLE_ROLE):
            return
        try:
            self._paint_lock(painter, option, index)
        except Exception:
            # 绘制补丁不能影响 Krita 自己的绘制/交互
            pass

    def _paint_lock(self, painter, option, index):
        colors = self._colors_provider() or {}
        rect = option.rect
        size = self.ICON_SIZE
        if rect.width() < size + 20 or rect.height() < size:
            return

        area = QRect(
            rect.right() - size - 6,
            rect.top() + 1,
            size + 5,
            max(0, rect.height() - 2),
        )
        if option.state & _SELECTED:
            background = option.palette.highlight().color()
        elif option.state & _HOVER:
            background = QColor(colors.get("HOVER_BG", "#3a3a3a"))
        else:
            background = QColor(colors.get("BG", "#202020"))
        painter.fillRect(area, background)

        target = QRect(
            rect.right() - size - 4,
            rect.center().y() - size // 2,
            size,
            size,
        )
        locked = bool(index.data(_LOCKED_ROLE))

        painter.save()
        painter.setOpacity(1.0 if locked else 0.45)
        icon = QIcon.fromTheme("layer-locked" if locked else "layer-unlocked")
        if not icon.isNull():
            painter.drawPixmap(target, icon.pixmap(size, size))
        else:
            self._draw_lock(painter, target, locked, colors)
        painter.restore()

    def _draw_lock(self, painter, rect, locked, colors):
        color = QColor(
            colors.get("PRIMARY" if locked else "TEXT", "#ffffff")
        )
        painter.setRenderHint(ANTIALIASING)
        painter.setPen(QPen(color, 1.4))
        painter.setBrush(NO_BRUSH)
        body = QRectF(rect.x() + 3, rect.y() + 7, 10, 7)
        painter.drawRoundedRect(body, 2, 2)
        shackle = QRectF(rect.x() + 4.5, rect.y() + 3.5, 7, 8)
        painter.drawArc(shackle, 0, 180 * 16)

    def sizeHint(self, option, index):
        base = self._base
        if _alive(base):
            return base.sizeHint(option, index)
        return super().sizeHint(option, index)

    # 不要转发 editorEvent：它是 QAbstractItemDelegate 的 protected 方法，
    # PyQt/SIP 不允许在 C++ 创建的 delegate 上调用。Krita 的
    # KisCategorizedItemDelegate 本身没有重写它，继承 QStyledItemDelegate
    # 的默认实现即可保留复选框点击。
    # 其余方法（helpEvent / updateEditorGeometry / eventFilter）同样走默认实现：
    # 包装层只负责重画锁图标，不接管交互。


class BrushEditorUiFilter(QObject):
    """给左侧列表打 QSS 标记，并安装锁图标对齐代理。"""

    def __init__(self, app, colors_provider):
        super().__init__(app)
        self.app = app
        self._colors_provider = colors_provider

    def install(self):
        self.app.installEventFilter(self)
        self._scan()

    def refresh(self):
        self._scan()

    def eventFilter(self, obj, event):
        try:
            if event.type() in (POLISH_EVENT, SHOW_EVENT):
                self._inspect(obj)
        except RuntimeError:
            pass
        return False

    def _scan(self):
        for widget in self.app.allWidgets():
            self._inspect(widget)

    def _inspect(self, widget):
        if not _is_brush_view(widget):
            return
        try:
            if not widget.property("dmsBrushList"):
                widget.setProperty("dmsBrushList", True)
                widget.style().unpolish(widget)
                widget.style().polish(widget)

            widget.setMouseTracking(True)
            viewport = widget.viewport()
            if viewport is not None:
                viewport.setMouseTracking(True)

            # 包装链里已经有 LockAlignDelegate 就不要再包一层：POLISH/SHOW
            # 每次都会进来，无条件包裹会让链条无限增长，并且和别的补丁互相
            # 套娃。delegate 本身挂在 view 上（super().__init__(view)），
            # view 销毁时一起回收，不需要额外持有引用。
            current = widget.itemDelegate()
            if _alive(current) and not _chain_has(current, LockAlignDelegate):
                widget.setItemDelegate(
                    LockAlignDelegate(widget, current, self._colors_provider)
                )
            if viewport is not None:
                viewport.update()
        except RuntimeError:
            pass
