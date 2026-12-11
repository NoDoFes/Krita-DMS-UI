"""笔刷编辑器左侧选项列表的轻量视觉补丁。

Krita 的 ``KisCategorizedItemDelegate`` 会把锁图标画在行右侧，但只设置
``AlignRight``，没有垂直居中，图标贴着行底、看起来像超出了行。这里只
包一层代理：保留原生绘制、行高、复选框和点击逻辑，画完后把右侧锁图标
区域清掉，再按行中心重新画一次。

分类标题和右侧传感器列表不经过这里。
"""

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

_HEADER_ROLE = ITEM_USER_ROLE + 1
_LOCKED_ROLE = ITEM_USER_ROLE + 3
_LOCKABLE_ROLE = ITEM_USER_ROLE + 4
_SELECTED = STATE_FLAG.State_Selected
_HOVER = STATE_FLAG.State_MouseOver


def _class_name(widget):
    try:
        return widget.metaObject().className()
    except (AttributeError, RuntimeError):
        return ""


def _is_brush_view(widget):
    # 这个类目前只用于笔刷编辑器的选项列表；不再依赖父控件 objectName，
    # 避免 Krita 版本/布局变化后漏掉圆角外框和锁图标修补。
    return "KisCategorizedListView" in _class_name(widget)


class LockAlignDelegate(QStyledItemDelegate):
    """原生代理的薄包装，只重画右侧锁图标。"""

    ICON_SIZE = 16

    def __init__(self, view, base, colors_provider):
        super().__init__(view)
        self._base = base
        self._colors_provider = colors_provider

    def paint(self, painter, option, index):
        self._base.paint(painter, option, index)
        if index.data(_HEADER_ROLE) or not index.data(_LOCKABLE_ROLE):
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
        return self._base.sizeHint(option, index)

    # 不要转发 editorEvent：它是 QAbstractItemDelegate 的 protected 方法，
    # PyQt/SIP 不允许在 C++ 创建的 delegate 上调用。Krita 的
    # KisCategorizedItemDelegate 本身没有重写它，继承 QStyledItemDelegate
    # 的默认实现即可保留复选框点击。


class BrushEditorUiFilter(QObject):
    """给左侧列表打 QSS 标记，并安装锁图标对齐代理。"""

    def __init__(self, app, colors_provider):
        super().__init__(app)
        self.app = app
        self._colors_provider = colors_provider
        self._delegates = {}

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

            if not isinstance(widget.itemDelegate(), LockAlignDelegate):
                base = widget.itemDelegate()
                if base is not None:
                    delegate = LockAlignDelegate(
                        widget, base, self._colors_provider
                    )
                    widget.setItemDelegate(delegate)
                    self._delegates[id(widget)] = delegate
            if viewport is not None:
                viewport.update()
        except RuntimeError:
            pass
