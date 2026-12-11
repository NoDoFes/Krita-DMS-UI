"""笔刷编辑器左侧选项列表的 M3 化。

Krita 用 ``KisCategorizedListView`` 显示「笔尖 / 混合模式 / 不透明度」
等选项。原生代理把分类标题画成灰色横条，锁图标则作为右对齐的
decoration 交给 QStyle 绘制，没有垂直居中。这里替换成自己的代理：
分类标题左对齐，选项行使用 M3 圆角选中态，锁图标固定在右侧并与
文字垂直居中。选择 / 勾选逻辑仍交给原来的 view。
"""

from .qt_compat import (
    ALIGN_LEFT,
    ALIGN_VCENTER,
    ANTIALIASING,
    IS_QT6,
    NO_BRUSH,
    NO_PEN,
    POLISH_EVENT,
    QColor,
    QFont,
    QFontMetrics,
    QIcon,
    QObject,
    QPainter,
    QPainterPath,
    QPen,
    QRect,
    QRectF,
    QSize,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    Qt,
    ROUND_CAP,
    SHOW_EVENT,
    STATE_FLAG,
    sip,
)

# KisCategorizedListModel 的角色值（Qt.UserRole + 1 ... + 6）
_HEADER_ROLE = (Qt.ItemDataRole.UserRole if IS_QT6 else Qt.UserRole) + 1
_EXPAND_ROLE = _HEADER_ROLE + 1
_LOCKED_ROLE = _HEADER_ROLE + 3
_LOCKABLE_ROLE = _HEADER_ROLE + 4
_CHECK_ROLE = (
    Qt.ItemDataRole.CheckStateRole if IS_QT6 else Qt.CheckStateRole
)
_CHECKED = Qt.CheckState.Checked if IS_QT6 else Qt.Checked
_ELIDE_RIGHT = Qt.TextElideMode.ElideRight if IS_QT6 else Qt.ElideRight


def _class_name(widget):
    try:
        return widget.metaObject().className()
    except (AttributeError, RuntimeError):
        return ""


def _is_brush_view(widget):
    """只处理笔刷编辑器左侧的分类列表，避免影响其它 QListView。"""
    if "KisCategorizedListView" not in _class_name(widget):
        return False

    parent = widget.parentWidget()
    while parent is not None:
        if (
            parent.objectName() == "KisPaintOpPresetsWidget"
            or "KisPaintOpSettingsWidget" in _class_name(parent)
        ):
            return True
        parent = parent.parentWidget()
    return False


def _color(colors, key, fallback):
    color = QColor(colors.get(key, fallback))
    return color if color.isValid() else QColor(fallback)


def _check_value(value):
    """PyQt5 返回 int，PyQt6 可能返回 CheckState 枚举，统一成 int。"""
    return getattr(value, "value", value)


class DMSBrushOptionDelegate(QStyledItemDelegate):
    """分类标题 + 选项行 + 右对齐锁图标。"""

    ROW_HEIGHT = 30
    RADIUS = 8

    def __init__(self, view, colors_provider):
        super().__init__(view)
        self.view = view
        self._colors_provider = colors_provider

    def _colors(self):
        try:
            return self._colors_provider() or {}
        except RuntimeError:
            return {}

    def sizeHint(self, option, index):
        base = super().sizeHint(option, index)
        return QSize(max(base.width() + 6, 150), self.ROW_HEIGHT)

    def paint(self, painter, option, index):
        painter.save()
        try:
            painter.setRenderHint(ANTIALIASING)
            colors = self._colors()
            rect = option.rect.adjusted(2, 1, -2, -1)
            if index.data(_HEADER_ROLE):
                self._paint_header(painter, option, index, rect, colors)
            else:
                self._paint_row(painter, option, index, rect, colors)
        finally:
            painter.restore()

    def _paint_header(self, painter, option, index, rect, colors):
        background = _color(colors, "SURFACE_CONTAINER", "#282828")
        text_color = _color(colors, "ON_SURFACE_VARIANT", "#c0c0c0")
        painter.setPen(NO_PEN)
        painter.setBrush(background)
        painter.drawRoundedRect(QRectF(rect), self.RADIUS, self.RADIUS)

        # 左侧展开箭头
        expanded = bool(index.data(_EXPAND_ROLE))
        cx = rect.left() + 12
        cy = rect.center().y()
        chevron = QPainterPath()
        if expanded:
            chevron.moveTo(cx - 4, cy - 2)
            chevron.lineTo(cx, cy + 2)
            chevron.lineTo(cx + 4, cy - 2)
        else:
            chevron.moveTo(cx - 2, cy - 4)
            chevron.lineTo(cx + 2, cy)
            chevron.lineTo(cx - 2, cy + 4)
        chevron.closeSubpath()
        painter.setPen(NO_PEN)
        painter.setBrush(text_color)
        painter.drawPath(chevron)

        font = QFont(option.font)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(text_color)
        text_rect = rect.adjusted(24, 0, -8, 0)
        text = QFontMetrics(font).elidedText(
            str(index.data() or ""), _ELIDE_RIGHT, text_rect.width()
        )
        painter.drawText(text_rect, ALIGN_LEFT | ALIGN_VCENTER, text)

    def _paint_row(self, painter, option, index, rect, colors):
        selected = bool(option.state & STATE_FLAG.State_Selected)
        hovered = bool(option.state & STATE_FLAG.State_MouseOver)

        if selected:
            background = _color(colors, "PRIMARY_CONTAINER", "#3b4763")
            text_color = _color(colors, "ON_PRIMARY_CONTAINER", "#ffffff")
        elif hovered:
            background = _color(colors, "SURFACE_CONTAINER_HIGH", "#303030")
            text_color = _color(colors, "TEXT", "#ffffff")
        else:
            background = None
            text_color = _color(colors, "TEXT", "#ffffff")

        if background is not None:
            painter.setPen(NO_PEN)
            painter.setBrush(background)
            painter.drawRoundedRect(QRectF(rect), self.RADIUS, self.RADIUS)

        text_left = rect.left() + 10
        check_state = index.data(_CHECK_ROLE)
        if check_state is not None:
            checked = _check_value(check_state) == _check_value(_CHECKED)
            self._draw_checkbox(painter, rect, checked, colors)
            text_left += 24

        lockable = bool(index.data(_LOCKABLE_ROLE))
        text_right = rect.right() - (26 if lockable else 10)
        text_rect = QRect(
            text_left,
            rect.top(),
            max(0, text_right - text_left),
            rect.height(),
        )
        font = QFont(option.font)
        painter.setFont(font)
        painter.setPen(text_color)
        text = QFontMetrics(font).elidedText(
            str(index.data() or ""), _ELIDE_RIGHT, text_rect.width()
        )
        painter.drawText(text_rect, ALIGN_LEFT | ALIGN_VCENTER, text)

        if lockable:
            self._paint_lock(painter, index, rect, colors)

    @staticmethod
    def _draw_checkbox(painter, rect, checked, colors):
        box = QRectF(
            rect.left() + 8, rect.center().y() - 8, 16, 16
        )
        if checked:
            fill = _color(colors, "PRIMARY", "#7c9cff")
            painter.setPen(NO_PEN)
            painter.setBrush(fill)
            painter.drawRoundedRect(box, 4.0, 4.0)

            mark = _color(colors, "ON_PRIMARY", "#ffffff")
            pen = QPen(mark, 2.0)
            pen.setCapStyle(ROUND_CAP)
            painter.setPen(pen)
            path = QPainterPath()
            path.moveTo(box.left() + 4.0, box.top() + 8.2)
            path.lineTo(box.left() + 7.0, box.top() + 11.0)
            path.lineTo(box.left() + 12.0, box.top() + 5.4)
            painter.drawPath(path)
        else:
            outline = _color(colors, "OUTLINE", "#888888")
            painter.setPen(QPen(outline, 1.4))
            painter.setBrush(NO_BRUSH)
            painter.drawRoundedRect(
                box.adjusted(0.7, 0.7, -0.7, -0.7), 3.4, 3.4
            )

    def _paint_lock(self, painter, index, rect, colors):
        locked = bool(index.data(_LOCKED_ROLE))
        icon_rect = QRect(
            rect.right() - 20, rect.center().y() - 8, 16, 16
        )
        icon = QIcon.fromTheme(
            "layer-locked" if locked else "layer-unlocked"
        )
        if not icon.isNull():
            painter.save()
            painter.setOpacity(1.0 if locked else 0.45)
            icon.paint(painter, icon_rect)
            painter.restore()
            return

        color = _color(
            colors,
            "PRIMARY" if locked else "OUTLINE",
            "#7c9cff" if locked else "#888888",
        )
        painter.save()
        painter.setOpacity(1.0 if locked else 0.45)
        self._draw_lock(painter, icon_rect, color, locked)
        painter.restore()

    @staticmethod
    def _draw_lock(painter, rect, color, locked):
        """主题没有 layer-locked 图标时的自绘后备。"""
        pen = QPen(color, 1.4)
        pen.setCapStyle(ROUND_CAP)
        painter.setPen(pen)
        painter.setBrush(NO_BRUSH)
        shackle = QRectF(
            rect.left() + 4.5, rect.top() + 2.5, 7.0, 9.0
        )
        painter.drawArc(shackle, 0, 180 * 16)

        body = QRectF(
            rect.left() + 3.0, rect.top() + 7.0, 10.0, 7.0
        )
        painter.setBrush(color if locked else NO_BRUSH)
        painter.drawRoundedRect(body, 2.0, 2.0)


class BrushEditorUiFilter(QObject):
    """在笔刷编辑器的分类列表上安装 M3 代理。"""

    def __init__(self, app, colors_provider):
        super().__init__(app)
        self.app = app
        self._colors_provider = colors_provider
        self._delegates = {}

    def install(self):
        self.app.installEventFilter(self)
        self.refresh()

    def refresh(self):
        for widget in self.app.allWidgets():
            if _is_brush_view(widget):
                self._setup(widget)
                try:
                    widget.viewport().update()
                except RuntimeError:
                    pass

    def eventFilter(self, obj, event):
        try:
            if event.type() in (POLISH_EVENT, SHOW_EVENT):
                if _is_brush_view(obj):
                    self._setup(obj)
        except RuntimeError:
            pass
        return False

    def _setup(self, view):
        key = id(view)
        delegate = self._delegates.get(key)
        if delegate is not None:
            try:
                if not sip.isdeleted(delegate.view):
                    if view.itemDelegate() is not delegate:
                        view.setItemDelegate(delegate)
                    return
            except RuntimeError:
                pass
            self._delegates.pop(key, None)

        delegate = DMSBrushOptionDelegate(view, self._colors_provider)
        view.setItemDelegate(delegate)
        view.setMouseTracking(True)
        view.viewport().setMouseTracking(True)
        self._delegates[key] = delegate
