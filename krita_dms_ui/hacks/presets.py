"""笔刷 / 图案 / 渐变资源网格的悬浮与选中样式。"""



from ..qt_compat import (
    ANTIALIASING,
    COLOR_ROLE,
    NO_PEN,
    STATE_FLAG,
    QColor,
    QListView,
    QPainterPath,
    QRectF,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QWidget,
    sip,
)
from .common import _object_key

# 笔刷预设的 delegate 是 Krita 自绘的：它直接 ``fillRect(palette.window())``，
# 再在当前色上盖缩略图。QSS 的 ``::item`` 只能改列表背景，改不到缩略图
# 周围的悬停层，所以这里包一层只作用于预设列表的代理。

_PRESET_VIEW_NAME = "ResourceItemview"
_PRESET_ITEM_RADIUS = 8
_PRESET_ITEM_MARGIN = 2
# 这些资源选择器都用同一个 KisResourceItemListView；只接管这三类 chooser
# 内的网格，避免影响颜色、图层样式等其他资源列表。
_RESOURCE_GRID_CHOOSERS = (
    "KisPresetChooser",
    "KisPatternChooser",
    "KisGradientChooser",
)
_preset_delegates = {}


class _PresetItemDelegate(QStyledItemDelegate):
    """预设网格的 M3 悬停 / 选中层，缩略图仍交给 Krita 原代理。"""

    def __init__(self, parent, base, colors):
        super().__init__(parent)
        self._base = base
        self._colors = colors

    def set_theme(self, colors):
        self._colors = colors

    def paint(self, painter, option, index):
        colors = self._colors
        rect = QRectF(option.rect)
        panel = rect.adjusted(
            _PRESET_ITEM_MARGIN,
            _PRESET_ITEM_MARGIN,
            -_PRESET_ITEM_MARGIN,
            -_PRESET_ITEM_MARGIN,
        )
        selected = bool(option.state & STATE_FLAG.State_Selected)
        hovered = (
            not selected
            and bool(option.state & STATE_FLAG.State_MouseOver)
            and bool(option.state & STATE_FLAG.State_Enabled)
        )

        painter.save()
        painter.setRenderHint(ANTIALIASING, True)

        path = QPainterPath()
        path.addRoundedRect(
            panel, _PRESET_ITEM_RADIUS, _PRESET_ITEM_RADIUS
        )

        if hovered:
            painter.setPen(NO_PEN)
            hover = QColor(colors["ON_SURFACE"])
            hover.setAlphaF(0.08)
            painter.setBrush(hover)
            painter.drawPath(path)

        # 选中态交还给 Krita 原代理：它用 palette.highlight() 做
        # HardLight 叠色并画 4px 边框。这里把 Highlight 换成主题强调色，
        # 而不是用偏暗的 primary-container 自己铺底，避免整块发黑。
        delegated = QStyleOptionViewItem(option)
        transparent = QColor(0, 0, 0, 0)
        delegated.palette.setColor(COLOR_ROLE.Window, transparent)
        delegated.palette.setColor(COLOR_ROLE.Base, transparent)
        if selected:
            delegated.palette.setColor(
                COLOR_ROLE.Highlight, QColor(colors["PRIMARY"])
            )
            delegated.palette.setColor(
                COLOR_ROLE.HighlightedText, QColor(colors["ON_PRIMARY"])
            )
        else:
            delegated.palette.setColor(COLOR_ROLE.Highlight, transparent)
            delegated.palette.setColor(COLOR_ROLE.HighlightedText, transparent)

        painter.save()
        painter.setClipPath(path)
        try:
            self._base.paint(painter, delegated, index)
        except RuntimeError:
            super().paint(painter, delegated, index)
        finally:
            painter.restore()
            painter.restore()

    def sizeHint(self, option, index):
        try:
            return self._base.sizeHint(option, index)
        except RuntimeError:
            return super().sizeHint(option, index)


def _apply_preset_view(view, colors):
    key = _object_key(view)
    current = view.itemDelegate()
    if isinstance(current, _PresetItemDelegate):
        current.set_theme(colors)
        view.viewport().update()
        return

    if current is None or sip.isdeleted(current):
        return

    delegate = _PresetItemDelegate(view, current, colors)
    _preset_delegates[key] = delegate
    view.setItemDelegate(delegate)
    view.setMouseTracking(True)
    view.viewport().setMouseTracking(True)


def _is_resource_grid_chooser(widget):
    try:
        return any(widget.inherits(name) for name in _RESOURCE_GRID_CHOOSERS)
    except (AttributeError, RuntimeError):
        return False


def patch_preset_views(qwin, colors):
    """给预设、图案、渐变选择器的资源网格加 M3 悬停 / 选中层。"""
    for key in [k for k, d in _preset_delegates.items() if sip.isdeleted(d)]:
        _preset_delegates.pop(key, None)

    for chooser in qwin.findChildren(QWidget):
        if not _is_resource_grid_chooser(chooser):
            continue
        for view in chooser.findChildren(QListView):
            if not view.inherits("KisResourceItemListView"):
                continue
            if view.objectName() != _PRESET_VIEW_NAME:
                continue
            _apply_preset_view(view, colors)
