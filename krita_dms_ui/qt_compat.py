"""Qt 绑定兼容层。

Krita 6 使用 PyQt6（作用域枚举，如 ``QEvent.Type.Polish``），
Krita 5 使用 PyQt5（类属性枚举，如 ``QEvent.Polish``）。

新增代码统一从这里导入 Qt 类和枚举常量，避免再出现
PyQt5 下访问 ``QEvent.Type`` 之类的 AttributeError。
"""

import sys


def _detect_qt_binding():
    """选择 Krita 已经加载的绑定，而不是盲猜 PyQt6。

    ``krita`` 在插件模块之前导入，进程里正确的 Qt 绑定此时已经在
    ``sys.modules``。如果先尝试另一个版本，Krita 5 + PyQt6 共存环境
    会混用两套绑定并崩溃。
    """
    loaded5 = "PyQt5.QtCore" in sys.modules
    loaded6 = "PyQt6.QtCore" in sys.modules
    if loaded5 and not loaded6:
        return "PyQt5"
    if loaded6 and not loaded5:
        return "PyQt6"
    if loaded6:
        # 两个都被别的插件加载时优先 Krita 6 的 PyQt6。
        return "PyQt6"
    if loaded5:
        return "PyQt5"

    # 某些启动顺序下只加载了顶层包；退回按顶层包名判断。
    if "PyQt5" in sys.modules and "PyQt6" not in sys.modules:
        return "PyQt5"
    if "PyQt6" in sys.modules:
        return "PyQt6"
    if "PyQt5" in sys.modules:
        return "PyQt5"

    try:
        import PyQt6  # noqa: F401
    except ImportError:
        return "PyQt5"
    return "PyQt6"


_QT_BINDING = _detect_qt_binding()

if _QT_BINDING == "PyQt6":
    from PyQt6.QtCore import (
        QEasingCurve,
        QEvent,
        QFileSystemWatcher,
        QMetaObject,
        QMimeData,
        QObject,
        QPoint,
        QPointF,
        QPropertyAnimation,
        QRect,
        QRectF,
        QSize,
        QStandardPaths,
        Qt,
        QTimer,
        QUrl,
    )
    from PyQt6.QtGui import (
        QBrush,
        QColor,
        QContextMenuEvent,
        QDesktopServices,
        QDrag,
        QFont,
        QFontMetrics,
        QFontMetricsF,
        QIcon,
        QPainter,
        QPainterPath,
        QPalette,
        QPen,
        QPixmap,
        QRegion,
        QTextBlockFormat,
        QTextCharFormat,
        QTextCursor,
        QTextDocument,
        QTextFrameFormat,
        QTextLength,
        QTextTable,
        QTextTableCellFormat,
    )
    from PyQt6.QtWidgets import (
        QApplication,
        QCheckBox,
        QComboBox,
        QDialog,
        QDockWidget,
        QDoubleSpinBox,
        QFrame,
        QGraphicsDropShadowEffect,
        QGraphicsOpacityEffect,
        QGridLayout,
        QHBoxLayout,
        QHeaderView,
        QInputDialog,
        QLabel,
        QLineEdit,
        QListView,
        QListWidget,
        QListWidgetItem,
        QMenu,
        QMenuBar,
        QMessageBox,
        QProxyStyle,
        QPushButton,
        QRadioButton,
        QScrollArea,
        QSizePolicy,
        QSpinBox,
        QStackedWidget,
        QStyle,
        QStyledItemDelegate,
        QStyleOptionButton,
        QStyleOptionViewItem,
        QTabBar,
        QToolButton,
        QVBoxLayout,
        QWidget,
    )

    IS_QT6 = True
else:
    from PyQt5.QtCore import (
        QEasingCurve,
        QEvent,
        QFileSystemWatcher,
        QMetaObject,
        QMimeData,
        QObject,
        QPoint,
        QPointF,
        QPropertyAnimation,
        QRect,
        QRectF,
        QSize,
        QStandardPaths,
        Qt,
        QTimer,
        QUrl,
    )
    from PyQt5.QtGui import (
        QBrush,
        QColor,
        QContextMenuEvent,
        QDesktopServices,
        QDrag,
        QFont,
        QFontMetrics,
        QFontMetricsF,
        QIcon,
        QPainter,
        QPainterPath,
        QPalette,
        QPen,
        QPixmap,
        QRegion,
        QTextBlockFormat,
        QTextCharFormat,
        QTextCursor,
        QTextDocument,
        QTextFrameFormat,
        QTextLength,
        QTextTable,
        QTextTableCellFormat,
    )
    from PyQt5.QtWidgets import (
        QApplication,
        QCheckBox,
        QComboBox,
        QDialog,
        QDockWidget,
        QDoubleSpinBox,
        QFrame,
        QGraphicsDropShadowEffect,
        QGraphicsOpacityEffect,
        QGridLayout,
        QHBoxLayout,
        QHeaderView,
        QInputDialog,
        QLabel,
        QLineEdit,
        QListView,
        QListWidget,
        QListWidgetItem,
        QMenu,
        QMenuBar,
        QMessageBox,
        QProxyStyle,
        QPushButton,
        QRadioButton,
        QScrollArea,
        QSizePolicy,
        QSpinBox,
        QStackedWidget,
        QStyle,
        QStyledItemDelegate,
        QStyleOptionButton,
        QStyleOptionViewItem,
        QTabBar,
        QToolButton,
        QVBoxLayout,
        QWidget,
    )

    IS_QT6 = False


# ---- 枚举兼容 ----------------------------------------------------------
# PyQt6 的枚举是嵌套的（QPalette.ColorRole.Highlight），
# PyQt5 直接挂在类上（QPalette.Highlight）。
COLOR_ROLE = QPalette.ColorRole if IS_QT6 else QPalette
COLOR_GROUP = QPalette.ColorGroup if IS_QT6 else QPalette
DIRECT_CONNECTION = (
    Qt.ConnectionType.DirectConnection if IS_QT6 else Qt.DirectConnection
)
STANDARD_PATH = QStandardPaths.StandardLocation if IS_QT6 else QStandardPaths
HORIZONTAL = Qt.Orientation.Horizontal if IS_QT6 else Qt.Horizontal
DROP_ACTION_MOVE = Qt.DropAction.MoveAction if IS_QT6 else Qt.MoveAction
DOCK_FLOATABLE = (
    QDockWidget.DockWidgetFeature.DockWidgetFloatable
    if IS_QT6
    else QDockWidget.DockWidgetFloatable
)
CONTEXT_MENU_MOUSE = (
    QContextMenuEvent.Reason.Mouse if IS_QT6 else QContextMenuEvent.Mouse
)

POLISH_EVENT = QEvent.Type.Polish if IS_QT6 else QEvent.Polish
MOUSE_BUTTON_DBLCLICK_EVENT = (
    QEvent.Type.MouseButtonDblClick
    if IS_QT6
    else QEvent.MouseButtonDblClick
)
SHOW_EVENT = QEvent.Type.Show if IS_QT6 else QEvent.Show
HIDE_EVENT = QEvent.Type.Hide if IS_QT6 else QEvent.Hide
PAINT_EVENT = QEvent.Type.Paint if IS_QT6 else QEvent.Paint
UPDATE_REQUEST_EVENT = (
    QEvent.Type.UpdateRequest if IS_QT6 else QEvent.UpdateRequest
)
RESIZE_EVENT = QEvent.Type.Resize if IS_QT6 else QEvent.Resize
CHILD_ADDED_EVENT = QEvent.Type.ChildAdded if IS_QT6 else QEvent.ChildAdded
LAYOUT_REQUEST_EVENT = (
    QEvent.Type.LayoutRequest if IS_QT6 else QEvent.LayoutRequest
)

WA_TRANSLUCENT_BACKGROUND = (
    Qt.WidgetAttribute.WA_TranslucentBackground
    if IS_QT6
    else Qt.WA_TranslucentBackground
)
WA_NO_SYSTEM_BACKGROUND = (
    Qt.WidgetAttribute.WA_NoSystemBackground
    if IS_QT6
    else Qt.WA_NoSystemBackground
)
WA_STYLED_BACKGROUND = (
    Qt.WidgetAttribute.WA_StyledBackground
    if IS_QT6
    else Qt.WA_StyledBackground
)
WA_TRANSPARENT_FOR_MOUSE = (
    Qt.WidgetAttribute.WA_TransparentForMouseEvents
    if IS_QT6
    else Qt.WA_TransparentForMouseEvents
)
WA_DELETE_ON_CLOSE = (
    Qt.WidgetAttribute.WA_DeleteOnClose
    if IS_QT6
    else Qt.WA_DeleteOnClose
)

FRAMELESS_WINDOW_HINT = (
    Qt.WindowType.FramelessWindowHint if IS_QT6 else Qt.FramelessWindowHint
)
NO_DROP_SHADOW_WINDOW_HINT = (
    Qt.WindowType.NoDropShadowWindowHint if IS_QT6 else Qt.NoDropShadowWindowHint
)

EASING_BEZIER = QEasingCurve.Type.BezierSpline if IS_QT6 else QEasingCurve.BezierSpline

TOOLTIP_WINDOW = Qt.WindowType.ToolTip if IS_QT6 else Qt.ToolTip
POPUP_WINDOW = Qt.WindowType.Popup if IS_QT6 else Qt.Popup

SCROLLBAR_ALWAYS_OFF = (
    Qt.ScrollBarPolicy.ScrollBarAlwaysOff if IS_QT6 else Qt.ScrollBarAlwaysOff
)
SCROLLBAR_AS_NEEDED = (
    Qt.ScrollBarPolicy.ScrollBarAsNeeded if IS_QT6 else Qt.ScrollBarAsNeeded
)

# ---- QStyle：自绘 indicator 用到的枚举 ----
PIXEL_METRIC = QStyle.PixelMetric if IS_QT6 else QStyle
PRIMITIVE_ELEMENT = QStyle.PrimitiveElement if IS_QT6 else QStyle
STATE_FLAG = QStyle.StateFlag if IS_QT6 else QStyle
ITEM_USER_ROLE = Qt.ItemDataRole.UserRole if IS_QT6 else Qt.UserRole
DISPLAY_ROLE = Qt.ItemDataRole.DisplayRole if IS_QT6 else Qt.DisplayRole
DECORATION_ROLE = Qt.ItemDataRole.DecorationRole if IS_QT6 else Qt.DecorationRole
ELIDE_MIDDLE = Qt.TextElideMode.ElideMiddle if IS_QT6 else Qt.ElideMiddle
HEADER_STRETCH = (
    QHeaderView.ResizeMode.Stretch if IS_QT6 else QHeaderView.Stretch
)
NO_FRAME = QFrame.Shape.NoFrame if IS_QT6 else QFrame.NoFrame
HLINE = QFrame.Shape.HLine if IS_QT6 else QFrame.HLine
REGION_ELLIPSE = QRegion.RegionType.Ellipse if IS_QT6 else QRegion.Ellipse
ALIGN_LEFT = Qt.AlignmentFlag.AlignLeft if IS_QT6 else Qt.AlignLeft
ALIGN_RIGHT = Qt.AlignmentFlag.AlignRight if IS_QT6 else Qt.AlignRight
ALIGN_HCENTER = Qt.AlignmentFlag.AlignHCenter if IS_QT6 else Qt.AlignHCenter
ALIGN_VCENTER = Qt.AlignmentFlag.AlignVCenter if IS_QT6 else Qt.AlignVCenter
ALIGN_TOP = Qt.AlignmentFlag.AlignTop if IS_QT6 else Qt.AlignTop

# ---- QTextDocument：NodeToolTip 预览卡片排版 ----
TEXT_LENGTH_TYPE = QTextLength.Type if IS_QT6 else QTextLength
BORDER_STYLE = QTextFrameFormat.BorderStyle if IS_QT6 else QTextFrameFormat
LINE_HEIGHT_PROPORTIONAL = (
    QTextBlockFormat.LineHeightTypes.ProportionalHeight.value
    if IS_QT6
    else QTextBlockFormat.ProportionalHeight
)
FONT_SPACING = QFont.SpacingType if IS_QT6 else QFont
BLOCK_UNDER_CURSOR = (
    QTextCursor.SelectionType.BlockUnderCursor
    if IS_QT6
    else QTextCursor.BlockUnderCursor
)
END_OF_BLOCK = (
    QTextCursor.MoveOperation.EndOfBlock if IS_QT6 else QTextCursor.EndOfBlock
)
KEEP_ANCHOR = (
    QTextCursor.MoveMode.KeepAnchor if IS_QT6 else QTextCursor.KeepAnchor
)

ANTIALIASING = QPainter.RenderHint.Antialiasing if IS_QT6 else QPainter.Antialiasing
SMOOTH_PIXMAP = (
    QPainter.RenderHint.SmoothPixmapTransform
    if IS_QT6
    else QPainter.SmoothPixmapTransform
)
NO_PEN = Qt.PenStyle.NoPen if IS_QT6 else Qt.NoPen
NO_BRUSH = Qt.BrushStyle.NoBrush if IS_QT6 else Qt.NoBrush
ROUND_CAP = Qt.PenCapStyle.RoundCap if IS_QT6 else Qt.RoundCap
ROUND_JOIN = Qt.PenJoinStyle.RoundJoin if IS_QT6 else Qt.RoundJoin

POINTING_HAND = (
    Qt.CursorShape.PointingHandCursor if IS_QT6 else Qt.PointingHandCursor
)
STRONG_FOCUS = Qt.FocusPolicy.StrongFocus if IS_QT6 else Qt.StrongFocus
NO_FOCUS = Qt.FocusPolicy.NoFocus if IS_QT6 else Qt.NoFocus
RIGHT_TO_LEFT = Qt.LayoutDirection.RightToLeft if IS_QT6 else Qt.RightToLeft
TEXT_BESIDE_ICON = (
    Qt.ToolButtonStyle.ToolButtonTextBesideIcon
    if IS_QT6
    else Qt.ToolButtonTextBesideIcon
)
TEXT_UNDER_ICON = (
    Qt.ToolButtonStyle.ToolButtonTextUnderIcon
    if IS_QT6
    else Qt.ToolButtonTextUnderIcon
)
SIZE_POLICY = QSizePolicy.Policy if IS_QT6 else QSizePolicy
SIZE_POLICY_IGNORED = SIZE_POLICY.Ignored
SIZE_POLICY_PREFERRED = SIZE_POLICY.Preferred

# ---- sip：判断 C++ 对象是否已被 Qt 销毁（样式被 Krita 换掉时用） ----
if IS_QT6:
    from PyQt6 import sip
else:
    from PyQt5 import sip
