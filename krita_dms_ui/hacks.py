"""对 Krita 自身硬编码样式的补丁。

包含五部分，互不依赖：
- ``patch_welcome_page``：欢迎页按钮 / 最近文件 / 社区链接
- ``MenuFilter``：去掉 QMenu 黑边、修复内嵌控件文字、统一混合模式选择弹窗，
  并让 KPageDialog 在显示时继承当前应用调色板
- ``inherit_app_palette``：把 QSS 用的同一份调色板套到配置对话框上
- ``IndicatorStyle`` / ``ensure_indicator_style``：用 QProxyStyle 自绘
  checkbox / radio 的 M3 指示器（QSS 画不出勾号与圆点）
- ``_BranchOverlay``：NodeView 的透明覆盖层，加粗图层树缩进引导线
  （Krita 用 1px 硬编码画笔直绘，QSS / QProxyStyle 都够不到）

本模块只消费 ``styles`` 产出的 token，不自己决定配色。
"""

import re
from html import unescape

from krita import Krita

from .delegate_chain import alive as _alive
from .delegate_chain import delegate_chain as _delegate_chain
from .qt_compat import (
    ALIGN_LEFT,
    ALIGN_VCENTER,
    ANTIALIASING,
    BLOCK_UNDER_CURSOR,
    BORDER_STYLE,
    COLOR_ROLE,
    END_OF_BLOCK,
    FONT_SPACING,
    FRAMELESS_WINDOW_HINT,
    HEADER_STRETCH,
    HLINE,
    ITEM_USER_ROLE,
    KEEP_ANCHOR,
    LAYOUT_REQUEST_EVENT,
    LINE_HEIGHT_PROPORTIONAL,
    MOUSE_BUTTON_DBLCLICK_EVENT,
    NO_BRUSH,
    NO_DROP_SHADOW_WINDOW_HINT,
    NO_FOCUS,
    NO_FRAME,
    NO_PEN,
    PAINT_EVENT,
    PIXEL_METRIC,
    POINTING_HAND,
    POLISH_EVENT,
    PRIMITIVE_ELEMENT,
    REGION_ELLIPSE,
    RESIZE_EVENT,
    RIGHT_TO_LEFT,
    ROUND_CAP,
    ROUND_JOIN,
    SCROLLBAR_ALWAYS_OFF,
    SHOW_EVENT,
    SIZE_POLICY,
    STATE_FLAG,
    STRONG_FOCUS,
    TEXT_BESIDE_ICON,
    TEXT_LENGTH_TYPE,
    WA_NO_SYSTEM_BACKGROUND,
    WA_STYLED_BACKGROUND,
    WA_TRANSLUCENT_BACKGROUND,
    WA_TRANSPARENT_FOR_MOUSE,
    QApplication,
    QBrush,
    QCheckBox,
    QColor,
    QDesktopServices,
    QDialog,
    QDockWidget,
    QDoubleSpinBox,
    QFont,
    QFontMetrics,
    QFontMetricsF,
    QFrame,
    QHeaderView,
    QLabel,
    QListView,
    QListWidget,
    QMenu,
    QObject,
    QPainter,
    QPainterPath,
    QPen,
    QPoint,
    QPointF,
    QProxyStyle,
    QRadioButton,
    QRectF,
    QRegion,
    QSize,
    QStyledItemDelegate,
    QStyleOptionButton,
    QStyleOptionViewItem,
    QTabBar,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
    QTextLength,
    QTextTable,
    QTextTableCellFormat,
    QToolButton,
    QUrl,
    QWidget,
    sip,
)
from .styles import get_indicator_colors


def inherit_app_palette(widget, app=None):
    """把当前应用调色板套到 KPageDialog（配置对话框）上。

    Krita 的画布窗口会用 ``.colors`` 重新构建一份调色板，并可能通过
    ``setPalette()`` 快照到父窗口。QDialog 默认从父窗口继承调色板，
    于是会拿到 matugen 原始的 ``HighlightedText``（深蓝），而 QSS 画的
    选中背景仍是 ``primary-container``，对比度约 1:1。

    QSS 无法覆盖 KDE delegate 的文字色，所以在对话框显示时显式套用
    ``qApp.palette()``。侧栏 ``KPageListView`` 可能在对话框构造时就已经
    解析过调色板，单靠父级传播不一定能刷新，所以对它单独补一次。
    只在颜色真的漂移时调用 ``setPalette``，避免重复 polish。
    """
    if not widget.inherits("KPageDialog"):
        return False

    app = app or QApplication.instance()
    if app is None:
        return False

    palette = app.palette()
    key = palette.cacheKey()
    theme_changed = widget.property("dms_app_palette_key") != key
    if theme_changed:
        widget.setProperty("dms_app_palette_key", key)

    changed = False
    for target in (widget, *widget.findChildren(QListView)):
        if theme_changed or _selection_drifted(target, palette):
            target.setPalette(palette)
            changed = True

    # KPageListView 的固定宽度是按原生 padding 算的，QSS 再给列表加横向
    # padding 就会挤出横向滚动条。这里直接关掉，避免不同 Krita 版本下
    # 固定宽度公式细微差异导致侧栏可以左右滑。
    for view in widget.findChildren(QListView):
        if _is_page_list(view):
            view.setHorizontalScrollBarPolicy(SCROLLBAR_ALWAYS_OFF)

    # KPageView 是 QGridLayout：左列导航、右列页面，默认间距为 0，页面
    # 内容会贴着侧栏（显得非常挤）。留出一点 M3 的呼吸空间。
    for page_view in widget.findChildren(QWidget):
        if not page_view.inherits("KPageView"):
            continue
        layout = page_view.layout()
        if layout is not None and hasattr(layout, "setHorizontalSpacing"):
            layout.setHorizontalSpacing(16)

    # Breeze 会在 QTabBar 底部画一条 base 线，QSS 的 drawBase 属性不一定
    # 压得住运行时设置的 style，显示时再显式关一次。
    for tabbar in widget.findChildren(QTabBar):
        if tabbar.drawBase():
            tabbar.setDrawBase(False)

    # KPageView 在标题栏和页面之间放了一条 1px 的 Sunken HLine。QSS 的
    # border: none 不是所有 Breeze 版本都吃得掉，显示时直接隐藏最稳。
    for frame in widget.findChildren(QFrame):
        parent = frame.parentWidget()
        if (
            parent is not None
            and parent.inherits("KPageView")
            and frame.frameShape() == HLINE
        ):
            frame.hide()

    return changed


def _is_page_list(view):
    """判断 QListView 是否是 KPageDialog 左侧的页面导航栏。

    ``KPageListView`` 在 KDE 的私有命名空间里，不同 Qt/KF 版本的
    ``className()`` 可能带 ``KDEPrivate::`` 前缀，用后缀匹配更稳。
    """
    class_name = view.metaObject().className().split("::")[-1]
    if class_name == "KPageListView":
        return True
    parent = view.parentWidget()
    return parent is not None and parent.inherits("KPageView")


def _selection_drifted(widget, palette):
    """选中态两个角色是否与应用调色板不一致。"""
    current = widget.palette()
    return (
        current.color(COLOR_ROLE.Highlight) != palette.color(COLOR_ROLE.Highlight)
        or current.color(COLOR_ROLE.HighlightedText)
        != palette.color(COLOR_ROLE.HighlightedText)
    )


_LINK_RE = re.compile(r'<a\b[^>]*href="([^"]*)"[^>]*>(.*?)</a>', re.DOTALL)
_TAG_RE = re.compile(r"<[^>]+>")

# 社区资源：图标按钮与链接标签成对出现（名字来自 KisWelcomePage.ui）
_WELCOME_ROWS = (
    ("userManualIcon", "manualLink"),
    ("supportKritaIcon", "supportKritaLink"),
    ("kdeIcon", "poweredByKDELink"),
    ("sourceCodeIcon", "sourceCodeLink"),
    ("gettingStartedIcon", "gettingStartedLink"),
    ("userCommunityIcon", "userCommunityLink"),
    ("kritaWebsiteIcon", "kritaWebsiteLink"),
)

# Krita 会往这些标题里写自己的混合色，这里统一换回 on-surface
_WELCOME_TITLES = (
    "startTitleLabel",
    "helpTitleLabel",
    "recentDocumentsLabel",
    "newsTitleLabel",
)


def _link_parts(html):
    """从 Krita 生成的 ``<a href=...>文字</a>`` 中取出地址和纯文字。"""
    html = html or ""
    match = _LINK_RE.search(html)
    if match is None:
        return "", _TAG_RE.sub("", html).strip()
    text = unescape(_TAG_RE.sub("", match.group(2))).strip()
    return match.group(1), text


def _row_layout(widget):
    """找到直接容纳 ``widget`` 的那个布局。

    社区资源每一行是 ``QHBoxLayout``：图标按钮和链接标签是两个 item，
    没有包裹用的 QWidget。从父控件的布局往下递归，找到真正持有它的那个。
    """
    parent = widget.parentWidget()
    if parent is None:
        return None

    def search(layout):
        if layout is None:
            return None
        if layout.indexOf(widget) >= 0:
            return layout
        for index in range(layout.count()):
            found = search(layout.itemAt(index).layout())
            if found is not None:
                return found
        return None

    return search(parent.layout())


def _open_welcome_link(button):
    """点击整行时用系统默认程序打开当前 href。"""
    url = button.property("dmsHref")
    if url:
        QDesktopServices.openUrl(QUrl(url))


def _restyle(widget, qss):
    """只在样式真正变化时写入，避免反复 polish 整个欢迎页。

    比较控件当前样式表，而不是记在 property 里：Krita 的
    ``slotUpdateThemeColors()`` 会用自己的混合色覆盖 ``newFileLink`` 等
    控件的样式，直接对比才能在下一次补丁时重新夺回控制权。
    """
    if widget.styleSheet() == qss:
        return
    widget.setStyleSheet(qss)


def patch_welcome_page(qwin, colors):
    """把 Krita 欢迎页改成统一的 M3 行式交互。

    - 社区资源：每行合成一个 ``QToolButton``（图标 + 文字），整行可点击，
      hover / 按下都有状态层，不再有下划线。原来的图标按钮和链接标签
      只隐藏、不销毁，Krita 更新文字或图标时不会崩。
    - 开始创作：两张 tonal 卡片，图标缩到 28px，去掉下划线。
    - ``devBuildLabel`` 保持 Krita 原样（“正在运行测试版本”的链接与下划线不动）。
    """
    row_qss = f"""
        QToolButton {{
            background-color: {colors['ITEM_BG']};
            color: {colors['TEXT']};
            border: none;
            border-radius: 8px;
            padding: 5px 14px 5px 8px;
        }}
        QToolButton:hover {{ background-color: {colors['ACTIVE_BG']}; }}
        QToolButton:pressed {{
            background-color: {colors['PRIMARY_CONTAINER']};
            color: {colors['ON_PRIMARY_CONTAINER']};
        }}
        QToolButton:focus {{ background-color: {colors['FOCUS_BG']}; }}
    """
    file_qss = f"""
        QToolButton {{
            background-color: {colors['SURFACE_CONTAINER_HIGH']};
            color: {colors['TEXT']};
            border: none;
            border-radius: 12px;
            padding: 10px 18px 10px 12px;
        }}
        QToolButton:hover {{ background-color: {colors['SURFACE_CONTAINER_HIGHEST']}; }}
        QToolButton:pressed {{
            background-color: {colors['PRIMARY_CONTAINER']};
            color: {colors['ON_PRIMARY_CONTAINER']};
        }}
        QToolButton:focus {{ background-color: {colors['FOCUS_BG']}; }}
    """

    for icon_name, label_name in _WELCOME_ROWS:
        icon = qwin.findChild(QWidget, icon_name)
        label = qwin.findChild(QLabel, label_name)
        if icon is None or label is None:
            continue

        href, text = _link_parts(label.text())
        button = qwin.findChild(QToolButton, "dmsRow_" + icon_name)

        if button is None:
            layout = _row_layout(icon)
            if layout is None:
                continue
            # 先记录可见性：接下来我们就把原控件藏起来了
            visible = not icon.isHidden() and not label.isHidden()
            button = QToolButton(qwin)
            button.setObjectName("dmsRow_" + icon_name)
            button.setToolButtonStyle(TEXT_BESIDE_ICON)
            button.setCursor(POINTING_HAND)
            button.setFocusPolicy(STRONG_FOCUS)
            button.setSizePolicy(SIZE_POLICY.Minimum, SIZE_POLICY.Fixed)
            button.setIconSize(QSize(24, 24))
            button.setVisible(visible)
            button.clicked.connect(lambda _=False, b=button: _open_welcome_link(b))
            layout.insertWidget(layout.indexOf(icon), button)
            # 不 removeWidget：hide 之后布局会自动跳过这两个 item，
            # 原控件继续留在对象树里，Krita 的 retranslate / 主题刷新
            # 还能安全地写它们的文字和图标。
            icon.hide()
            label.hide()

            # 额外持有 Python 引用，保证包装对象不会被提前回收。
            keep = getattr(qwin, "_dms_welcome_keep", None)
            if keep is None:
                keep = {}
                qwin._dms_welcome_keep = keep
            keep[icon_name] = (icon, label, button)

        button.setProperty("dmsHref", href)
        # 末尾的 ↗ 是“会在浏览器里打开”的固定提示，不依赖 hover
        button.setText(text.replace("&", "&&") + "  ↗")
        button.setToolTip(href)
        button.setAccessibleName(text)
        button.setIcon(icon.icon())
        _restyle(button, row_qss)

    for name, shortcut_name in (
        ("newFileLink", "newFileLinkShortcut"),
        ("openFileLink", "openFileShortcut"),
    ):
        button = qwin.findChild(QToolButton, name)
        if button is None:
            continue
        button.setIconSize(QSize(28, 28))
        font = button.font()
        font.setUnderline(False)
        button.setFont(font)
        _restyle(button, file_qss)

        # 快捷键提示保留下来，正好当作“可以打开本地文件”的线索
        shortcut = qwin.findChild(QLabel, shortcut_name)
        if shortcut is not None:
            _restyle(
                shortcut,
                f"color: {colors['ON_SURFACE_VARIANT']}; background: transparent;",
            )

    for name in _WELCOME_TITLES:
        title = qwin.findChild(QLabel, name)
        if title is not None:
            _restyle(title, f"color: {colors['TEXT']}; background: transparent;")

    clear_button = qwin.findChild(QWidget, "clearRecentFilesLink")
    if clear_button is not None:
        _restyle(
            clear_button,
            f"""
            QPushButton {{
                background: transparent;
                color: {colors['PRIMARY']};
                border: none;
                border-radius: 8px;
                padding: 4px 10px;
            }}
            QPushButton:hover {{ background-color: {colors['HOVER_BG']}; }}
            QPushButton:pressed {{
                background-color: {colors['PRIMARY_CONTAINER']};
                color: {colors['ON_PRIMARY_CONTAINER']};
            }}
            """,
        )

    news_options = qwin.findChild(QToolButton, "btnNewsOptions")
    if news_options is not None:
        _restyle(
            news_options,
            f"""
            QToolButton {{
                background: transparent;
                border: none;
                border-radius: 8px;
                padding: 4px;
            }}
            QToolButton:hover {{ background-color: {colors['HOVER_BG']}; }}
            QToolButton:pressed {{
                background-color: {colors['PRIMARY_CONTAINER']};
            }}
            """,
        )

    # 最近图像 / 最新资讯两块面板：统一成 M3 细描边
    for name in ("recentDocsStackedWidget", "newsFrame"):
        frame = qwin.findChild(QWidget, name)
        if frame is not None:
            _restyle(
                frame,
                f"#{name} {{ border: 1px solid {colors['OUTLINE_VARIANT']};"
                f" border-radius: 12px; background: transparent; }}",
            )

    recent_list = qwin.findChild(QListWidget, "recentDocumentsListView")
    if recent_list is not None:
        _restyle(
            recent_list,
            f"""
            QListWidget {{ background: transparent; border: none; }}
            QListWidget::item {{
                color: {colors['TEXT']};
                border-radius: 6px;
                padding: 2px;
            }}
            QListWidget::item:hover {{ background-color: {colors['HOVER_BG']}; }}
            QListWidget::item:selected {{
                background-color: {colors['PRIMARY_CONTAINER']};
                color: {colors['ON_PRIMARY_CONTAINER']};
            }}
            """,
        )


# ---------------------------------------------------------------------------
# 工作区切换面板：M3 圆角弹窗
# ---------------------------------------------------------------------------
#
# 右上角的工作区按钮是 ``KisPopupButton``，点击后显示一个
# ``KisPopupButtonFrame``（Qt::Popup）弹窗，里面装着 ``KisWorkspaceChooser``。
# 这个 frame 是私有类，所有 popup button 共用，所以不能写全局 QRule；
# 这里只处理「直接包着工作区选择器」的那一个 frame，并把样式挂在选择器上。
#
# 两个资源列表使用 Krita 自己的 ``KisWorkspaceDelegate``：它直接 fillRect
# 调色板的 Base / Highlight，QSS 的 ``::item`` 根本碰不到。这里换成只作用于
# 工作区弹窗的轻量 delegate，保留原来的行高、文字角色和选择逻辑，只把
# 选中 / 悬停画成 M3 圆角状态层。

_WORKSPACE_NAME_ROLE = ITEM_USER_ROLE + 2  # KisAbstractResourceModel::Name
_WORKSPACE_ROW_HEIGHT = 30
_WORKSPACE_ROW_RADIUS = 6
_WORKSPACE_ROW_MARGIN = 2

# 视图 / 弹窗都是 Krita 用 C++ 持有的对象，PyQt 包装器可能随时被回收；
# 只把代理挂在 Python 包装器上会丢。用 C++ 指针做 key 常驻引用。
_workspace_delegates = {}


def _object_key(obj):
    """C++ 对象地址，用作跨 PyQt 包装器实例的稳定 key。"""
    return int(sip.unwrapinstance(obj))


class _WorkspaceRowDelegate(QStyledItemDelegate):
    """工作区 / 窗口布局列表的行绘制：圆角选中 + 悬停状态层。"""

    def __init__(self, parent, colors):
        super().__init__(parent)
        self._colors = colors

    def set_theme(self, colors):
        self._colors = colors

    def paint(self, painter, option, index):
        colors = self._colors
        rect = option.rect
        selected = bool(option.state & STATE_FLAG.State_Selected)
        hovered = (
            not selected
            and bool(option.state & STATE_FLAG.State_MouseOver)
            and bool(option.state & STATE_FLAG.State_Enabled)
        )

        painter.save()
        painter.setRenderHint(ANTIALIASING, True)

        # 弹窗底色：与列表 viewport 一致，避免行与空白区域出现色差。
        painter.fillRect(rect, QColor(colors["SURFACE_CONTAINER_HIGH"]))

        if selected or hovered:
            painter.setPen(NO_PEN)
            if selected:
                painter.setBrush(QColor(colors["PRIMARY_CONTAINER"]))
            else:
                hover = QColor(colors["ON_SURFACE"])
                hover.setAlphaF(0.08)
                painter.setBrush(hover)
            row = QRectF(rect).adjusted(
                _WORKSPACE_ROW_MARGIN,
                _WORKSPACE_ROW_MARGIN,
                -_WORKSPACE_ROW_MARGIN,
                -_WORKSPACE_ROW_MARGIN,
            )
            painter.drawRoundedRect(row, _WORKSPACE_ROW_RADIUS, _WORKSPACE_ROW_RADIUS)

        name = index.data(_WORKSPACE_NAME_ROLE)
        if name:
            if selected:
                text_color = QColor(colors["ON_PRIMARY_CONTAINER"])
            elif option.state & STATE_FLAG.State_Enabled:
                text_color = QColor(colors["TEXT"])
            else:
                text_color = QColor(colors["TEXT_DISABLED"])

            painter.setPen(text_color)
            painter.setFont(option.font)
            text_rect = QRectF(rect).adjusted(8, 0, -8, 0)
            painter.drawText(
                text_rect,
                int(ALIGN_LEFT) | int(ALIGN_VCENTER),
                str(name),
            )

        painter.restore()

    def sizeHint(self, option, index):
        return QSize(-1, _WORKSPACE_ROW_HEIGHT)


def _workspace_popup_qss(colors):
    """工作区弹窗内容面板：沿用菜单的 M3 surface token。"""
    return f"""
        #dmsWorkspaceChooser {{
            background-color: {colors['SURFACE_CONTAINER_HIGH']};
            border: 1px solid {colors['BORDER']};
            border-radius: 12px;
        }}
        #dmsWorkspaceChooser QLabel {{
            color: {colors['TEXT']};
            background: transparent;
        }}
        #dmsWorkspaceChooser QListView {{
            background-color: {colors['SURFACE_CONTAINER_HIGH']};
            border: none;
            outline: none;
        }}
    """


def _apply_workspace_list(view, colors):
    """给单个资源列表设置 M3 底色 / 选中色，并换上行 delegate。"""
    palette = view.palette()
    desired = (
        (COLOR_ROLE.Base, colors["SURFACE_CONTAINER_HIGH"]),
        (COLOR_ROLE.Text, colors["TEXT"]),
        (COLOR_ROLE.Highlight, colors["PRIMARY_CONTAINER"]),
        (COLOR_ROLE.HighlightedText, colors["ON_PRIMARY_CONTAINER"]),
    )
    changed = False
    for role, value in desired:
        color = QColor(value)
        if palette.color(role) != color:
            palette.setColor(role, color)
            changed = True
    if changed:
        view.setPalette(palette)

    # KisWorkspaceDelegate 自己 fillRect，QSS 的 ::item 不生效；
    # 换成局部 delegate 才能得到圆角状态层。没有它时退回纯色行。
    key = _object_key(view)
    delegate = _workspace_delegates.get(key)
    current = view.itemDelegate()
    stale = (
        delegate is None
        or sip.isdeleted(delegate)
        or current is None
        or sip.isdeleted(current)
        or _object_key(current) != _object_key(delegate)
    )
    if stale:
        delegate = _WorkspaceRowDelegate(view, colors)
        _workspace_delegates[key] = delegate
        view.setItemDelegate(delegate)
        view.setMouseTracking(True)
        view.viewport().setMouseTracking(True)
    else:
        delegate.set_theme(colors)
        view.viewport().update()


def _style_workspace_chooser(frame, chooser, colors):
    """只处理工作区弹窗，不动其他 KisPopupButtonFrame。"""
    # Qt 自带的 Box frame 是方角；关掉它，让内容面板自己画圆角。顶层窗口
    # 必须透明背景，圆角外的区域才不会露出方角底色。
    if frame.frameStyle() != NO_FRAME:
        frame.setFrameStyle(NO_FRAME)
    if not frame.testAttribute(WA_TRANSLUCENT_BACKGROUND):
        frame.setAttribute(WA_TRANSLUCENT_BACKGROUND, True)

    # 通用 KisPopupButtonFrame QSS 会给整个 frame 画边框；工作区弹窗已经由
    # 子面板自己画，这里打标记让 QSS 跳过它。
    frame.setProperty("dmsWorkspacePopup", True)

    # QWidget 子类默认不画 QSS 背景，必须打开 WA_StyledBackground。
    # 面板直接铺满弹窗，圆角就在窗口边缘；列表等内容仍按原来的 9px 边距。
    if not chooser.testAttribute(WA_STYLED_BACKGROUND):
        chooser.setAttribute(WA_STYLED_BACKGROUND, True)
    _restyle(chooser, _workspace_popup_qss(colors))


def patch_workspace_chooser(qwin, colors):
    """把右上角「工作区」弹窗改成 Material You 圆角面板。

    只定位 ``KisWorkspaceChooser``（其父级恰好是 ``KisPopupButtonFrame``），
    给选择器本体打上唯一 objectName 并写局部样式；工作区名称、窗口布局、
    新建 / 保存按钮和选择行为都不改。
    """
    for key in [k for k, d in _workspace_delegates.items() if sip.isdeleted(d)]:
        _workspace_delegates.pop(key, None)

    for chooser in qwin.findChildren(QWidget):
        if not chooser.inherits("KisWorkspaceChooser"):
            continue
        frame = chooser.parentWidget()
        if frame is None or frame.objectName() != "KisPopupButtonFrame":
            continue

        if chooser.objectName() != "dmsWorkspaceChooser":
            chooser.setObjectName("dmsWorkspaceChooser")

        _style_workspace_chooser(frame, chooser, colors)

        for view in chooser.findChildren(QListView):
            if view.inherits("KisResourceItemListView"):
                _apply_workspace_list(view, colors)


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


_COMPOSITE_HEADER_ROLE = int(getattr(ITEM_USER_ROLE, "value", ITEM_USER_ROLE)) + 1
_COMPOSITE_EXPANDED_ROLE = _COMPOSITE_HEADER_ROLE + 1
_COMPOSITE_POPUP_NAME = "dmsCompositePopup"
_COMPOSITE_ROW_RADIUS = 6
_COMPOSITE_ROW_MARGIN = 2
_COMPOSITE_MAX_VISIBLE_ITEMS = 14
_COMPOSITE_HEADER_HEIGHT = 28
_MENU_CHROME_PROPERTY = "dms_polished"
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


_NODE_TOOLTIP_CLASS = "NodeToolTip"
_NODE_TOOLTIP_STYLE_KEY = "dms_node_tooltip_style_key"
_NODE_TOOLTIP_PAINTING = "dms_node_tooltip_painting"
_NODE_TOOLTIP_CONTENT = "dms_node_tooltip_content"
_NODE_TOOLTIP_RADIUS = 12
_NODE_TOOLTIP_ROW_PADDING = 3.0
_NODE_TOOLTIP_LABEL_GAP = 10.0
_NODE_TOOLTIP_LINE_HEIGHT = 120
_NODE_TOOLTIP_LABEL_COLON = (":", "：")


def _node_tooltip_style_key(colors):
    """主题签名：换主题后重排一次，颜色全部来自语义 token。"""
    return (
        colors["TEXT"],
        colors["ON_SURFACE_VARIANT"],
        colors["OUTLINE_VARIANT"],
        colors["SURFACE_CONTAINER_HIGH"],
        colors["BORDER"],
    )


def _node_tooltip_tables(frame):
    for child in frame.childFrames():
        if isinstance(child, QTextTable):
            yield child
        yield from _node_tooltip_tables(child)


def _node_tooltip_cell_text(cell):
    return cell.firstCursorPosition().block().text()


def _node_tooltip_split_label(text):
    """把 Krita 的 “标签:” 拆成正文与冒号，冒号参与列宽计算。"""
    label = text.rstrip()
    if label.endswith(_NODE_TOOLTIP_LABEL_COLON):
        body, colon = label[:-1].rstrip(), label[-1]
        # 中文标签用全角冒号，和两侧文字的重心更一致
        if colon == ":" and any("\u4e00" <= char <= "\u9fff" for char in body):
            colon = "："
        return body, colon
    return label, ""


def _node_tooltip_metadata_tables(tables):
    metadata = [
        table
        for table in tables
        if table.columns() == 2 and table.rows() > 2
    ]
    if not metadata:
        return None, None

    table = max(metadata, key=lambda candidate: candidate.rows())
    start = table.firstPosition()
    outer = None
    for candidate in tables:
        if candidate.columns() != 2 or candidate.rows() != 1:
            continue
        cell = candidate.cellAt(0, 1)
        first = cell.firstCursorPosition().position()
        last = cell.lastCursorPosition().position()
        if first <= start <= last:
            outer = candidate
            break
    return table, outer


def _node_tooltip_reset_cell(cell, block_format):
    cursor = cell.firstCursorPosition()
    cursor.movePosition(END_OF_BLOCK, KEEP_ANCHOR)
    cursor.removeSelectedText()
    cursor.setBlockFormat(block_format)
    return cursor


def _node_tooltip_block_format(alignment):
    block_format = QTextBlockFormat()
    block_format.setAlignment(alignment)
    block_format.setLeftMargin(0.0)
    block_format.setRightMargin(0.0)
    block_format.setTopMargin(0.0)
    block_format.setBottomMargin(0.0)
    block_format.setLineHeight(
        _NODE_TOOLTIP_LINE_HEIGHT,
        LINE_HEIGHT_PROPORTIONAL,
    )
    return block_format


def _node_tooltip_pad_cell(cell, top=0.0, bottom=0.0, left=0.0, right=0.0):
    # PyQt 把 QTextTableCell.format() 暴露成 QTextCharFormat，读不到 padding，
    # 所以这里直接构造 QTextTableCellFormat 写入；Krita 本身不设置单元格格式。
    cell_format = QTextTableCellFormat()
    cell_format.setTopPadding(top)
    cell_format.setBottomPadding(bottom)
    cell_format.setLeftPadding(left)
    cell_format.setRightPadding(right)
    cell.setFormat(cell_format)
    return cell_format


def _style_node_tooltip_document(document, colors):
    """把 Krita 生成的预览文档重排成 M3 键值列表。"""
    key = _node_tooltip_style_key(colors)
    if document.property(_NODE_TOOLTIP_STYLE_KEY) == key:
        return

    text_color = QColor(colors["TEXT"])
    label_color = QColor(colors["ON_SURFACE_VARIANT"])
    # 预览卡片比普通 tooltip 大，正文收在 10pt，标题保持原字号形成层级。
    font = QFont(document.defaultFont())
    if font.pointSizeF() > 10.0:
        font.setPointSizeF(10.0)
    metrics = QFontMetricsF(font)

    tables = list(_node_tooltip_tables(document.rootFrame()))
    table, outer = _node_tooltip_metadata_tables(tables)

    # 先用当前布局量出右单元格可用宽度，再动格式；
    # 表格原本按内容收缩，这里借文档宽度把它铺到右栏。
    available = 0.0
    base_width = 0.0
    image_height = 0.0
    thumbnail = None
    if table is not None:
        document.size()
        rect = document.documentLayout().frameBoundingRect(table)
        base_width = rect.width()
        text_width = document.textWidth()
        if text_width > 0:
            available = text_width - rect.left() - 2.0
        for candidate in tables:
            if candidate.columns() == 1 and candidate.rows() == 1:
                thumbnail = candidate
                image_height = document.documentLayout().frameBoundingRect(
                    candidate
                ).height()
                break
    available = max(available, base_width)

    # 标题：Krita 用 <h3 align="center">，改成左对齐的弱标题
    title = document.firstBlock()
    if title.isValid() and title.text():
        cursor = QTextCursor(title)
        cursor.select(BLOCK_UNDER_CURSOR)
        block_format = cursor.blockFormat()
        block_format.setAlignment(ALIGN_LEFT)
        block_format.setTopMargin(0.0)
        block_format.setBottomMargin(10.0)
        cursor.setBlockFormat(block_format)
        title_format = QTextCharFormat()
        title_format.setFontWeight(600)
        title_format.setForeground(text_color)
        cursor.mergeCharFormat(title_format)

    # 缩略图外框：保留 Krita 的 1px 描边，换成 outline-variant
    for candidate in tables:
        if candidate.columns() != 1 or candidate.rows() != 1:
            continue
        frame_format = candidate.format()
        frame_format.setBorder(1.0)
        frame_format.setBorderBrush(QBrush(QColor(colors["OUTLINE_VARIANT"])))
        frame_format.setBorderStyle(BORDER_STYLE.BorderStyle_Solid)
        candidate.setFormat(frame_format)

    if table is None:
        document.setProperty(_NODE_TOOLTIP_STYLE_KEY, key)
        return

    labels = []
    values = []
    max_label = 0.0
    max_value = 0.0
    for row in range(table.rows()):
        label, colon = _node_tooltip_split_label(
            _node_tooltip_cell_text(table.cellAt(row, 0))
        )
        value = _node_tooltip_cell_text(table.cellAt(row, 1))
        labels.append((label, colon))
        values.append(value)
        max_label = max(max_label, metrics.horizontalAdvance(label + colon))
        max_value = max(max_value, metrics.horizontalAdvance(value))

    label_width = max_label + 2.0
    if available <= 0.0:
        available = label_width + _NODE_TOOLTIP_LABEL_GAP + max_value + 24.0
    if label_width + 24.0 > available:
        label_width = max(40.0, available - 24.0)
    value_width = min(
        max_value + 2.0 + _NODE_TOOLTIP_LABEL_GAP,
        max(24.0, available - label_width),
    )

    table_format = table.format()
    table_format.setColumnWidthConstraints(
        [
            QTextLength(TEXT_LENGTH_TYPE.FixedLength, label_width),
            QTextLength(TEXT_LENGTH_TYPE.FixedLength, value_width),
        ]
    )
    table_format.setCellPadding(0.0)
    table_format.setCellSpacing(0.0)
    table_format.setBorder(0.0)
    table.setFormat(table_format)

    label_char = QTextCharFormat()
    label_char.setFont(font)
    label_char.setForeground(label_color)
    label_char.setFontLetterSpacingType(FONT_SPACING.AbsoluteSpacing)

    value_char = QTextCharFormat()
    value_char.setFont(font)
    value_char.setForeground(text_color)

    for row, (label, colon) in enumerate(labels):
        label_cell = table.cellAt(row, 0)
        _node_tooltip_pad_cell(label_cell, _NODE_TOOLTIP_ROW_PADDING, _NODE_TOOLTIP_ROW_PADDING)
        cursor = _node_tooltip_reset_cell(
            label_cell, _node_tooltip_block_format(ALIGN_LEFT)
        )

        # 中文短标签在字符之间补字距，让冒号对齐到同一列；
        # 最后一个字符不加字距，冒号才会贴着文字。拉丁标签不拆字距。
        distribute = any("\u4e00" <= char <= "\u9fff" for char in label)
        gaps = max(1, len(label) - 1)
        extra = max(0.0, label_width - 2.0 - metrics.horizontalAdvance(label + colon))
        spacing = extra / gaps if distribute else 0.0
        for index, char in enumerate(label):
            char_format = QTextCharFormat(label_char)
            if distribute and index < len(label) - 1:
                char_format.setFontLetterSpacing(spacing)
            cursor.insertText(char, char_format)
        if colon:
            cursor.insertText(colon, label_char)

        value_cell = table.cellAt(row, 1)
        value = values[row] if row < len(values) else ""
        _node_tooltip_pad_cell(
            value_cell,
            _NODE_TOOLTIP_ROW_PADDING,
            _NODE_TOOLTIP_ROW_PADDING,
            _NODE_TOOLTIP_LABEL_GAP,
        )
        value_cursor = _node_tooltip_reset_cell(
            value_cell, _node_tooltip_block_format(ALIGN_LEFT)
        )
        value_cursor.insertText(value, value_char)

    # 属性区压紧后相对缩略图垂直居中
    if thumbnail is None or outer is None or image_height <= 0.0:
        document.setProperty(_NODE_TOOLTIP_STYLE_KEY, key)
        return
    document.size()  # 强制重新布局，读取新高度
    table_height = document.documentLayout().frameBoundingRect(table).height()
    offset = max(0.0, (image_height - table_height) / 2.0)
    if offset <= 0.0:
        document.setProperty(_NODE_TOOLTIP_STYLE_KEY, key)
        return
    cell = outer.cellAt(0, 1)
    cell_format = QTextTableCellFormat()
    cell_format.setTopPadding(offset)
    cell.setFormat(cell_format)
    document.setProperty(_NODE_TOOLTIP_STYLE_KEY, key)


def patch_node_tooltips(qwin):
    """在 NodeToolTip 原生窗口创建前打开透明背景，圆角才不会有方角垫片。"""
    for widget in qwin.findChildren(QWidget):
        if widget.metaObject().className() != _NODE_TOOLTIP_CLASS:
            continue
        if not widget.testAttribute(WA_TRANSLUCENT_BACKGROUND):
            widget.setAttribute(WA_TRANSLUCENT_BACKGROUND, True)


def _apply_menu_chrome(menu):
    """去掉 QMenu 原生窗口的方框：半透明背景 + 无边框 + 无系统阴影。

    ``WA_TranslucentBackground`` 必须在原生窗口创建前设置。先设 window
    flags 有时会顺手把窗口建出来，属性再设就晚了，所以顺序不能反。
    """
    if menu.property(_MENU_CHROME_PROPERTY):
        return
    menu.setProperty(_MENU_CHROME_PROPERTY, True)
    menu.setAttribute(WA_TRANSLUCENT_BACKGROUND, True)
    # 原生窗口已经建过时，只设属性不会生效；先摘掉 Frameless 再装回去，
    # 让 Qt 在建下一次显示时用新的窗口属性重建 surface。
    if menu.windowHandle() is not None and not menu.isVisible():
        menu.setWindowFlags(menu.windowFlags() & ~FRAMELESS_WINDOW_HINT)
    menu.setWindowFlags(
        menu.windowFlags()
        | FRAMELESS_WINDOW_HINT
        | NO_DROP_SHADOW_WINDOW_HINT
    )


def _dock_title_hidden(dock):
    return bool(dock.property("dmsDockTitleHidden"))


def _restore_dock_title(dock):
    if not _dock_title_hidden(dock):
        return
    original = getattr(dock, "_dms_original_title_bar", None)
    dock.setTitleBarWidget(original)
    dock.setProperty("dmsDockTitleHidden", False)


def _hide_dock_title(dock):
    if _dock_title_hidden(dock):
        return
    dock.setProperty("dmsDockTitleHidden", True)
    dock._dms_original_title_bar = dock.titleBarWidget()
    dock.setTitleBarWidget(QWidget(dock))


def patch_dock_titles(qwin):
    """隐藏所有 docker 的重复标题栏，浮动时恢复。

    标题栏里的浮动/关闭按钮由 DMS UI 设置页接管，停靠时不再占用一行。
    """
    for dock in qwin.findChildren(QDockWidget):
        if not dock.windowTitle().strip():
            continue
        if not dock.property("dmsDockTitleConnected"):
            dock.setProperty("dmsDockTitleConnected", True)
            dock.topLevelChanged.connect(
                lambda floating, d=dock: (
                    _restore_dock_title(d) if floating else _hide_dock_title(d)
                )
            )
        if dock.isFloating():
            _restore_dock_title(dock)
        else:
            _hide_dock_title(dock)


def toggle_dock_from_tab(tabbar, event):
    """双击 docker 标签页时切换浮动/停靠。"""
    try:
        if hasattr(event, "position"):
            pos = event.position()
            if hasattr(pos, "toPoint"):
                pos = pos.toPoint()
        else:
            pos = event.pos()
        index = tabbar.tabAt(pos)
        if index < 0:
            return False
        title = tabbar.tabText(index).replace("&", "").strip()
        qwin = tabbar.window()
        docks = [
            (dock.windowTitle().replace("&", "").strip(), dock)
            for dock in qwin.findChildren(QDockWidget)
        ]
        # 先精确匹配：标签文字被截断成「图层…」时，前缀匹配会误伤
        # 「图层属性」之类的 docker，把别的面板切成浮动。
        target = None
        for name, dock in docks:
            if name and name == title:
                target = dock
                break
        if target is None:
            prefix = title.rstrip("…")
            matches = [dock for name, dock in docks if name.startswith(prefix)]
            # 前缀有歧义时宁可不动，误切换比不切换更糟。
            if len(matches) == 1:
                target = matches[0]
        if target is None:
            return False
        target.setFloating(not target.isFloating())
        patch_dock_titles(qwin)
        return True
    except RuntimeError:
        pass
    return False


def patch_menus(app=None):
    """补一遍已存在、但没等到 Polish 的菜单。

    Krita 的「窗口」菜单是构造期手动创建的 KActionMenu，可能在插件装好
    过滤器之前就完成 polish，之后不再收到 Polish 事件；只靠事件过滤器
    会漏掉它，菜单底部就会露出原生窗口的方角背景。
    """
    app = app or QApplication.instance()
    if app is None:
        return
    for widget in app.allWidgets():
        if not isinstance(widget, QMenu) or widget.isVisible():
            continue
        _apply_menu_chrome(widget)


class MenuFilter(QObject):
    """全局事件过滤器：菜单、混合模式弹窗、NodeToolTip 与配置对话框的 M3 修补。

    只处理低频的 Polish / Show 事件；混合模式弹窗通过宿主类名限定范围，
    不影响笔刷预设列表等复用分类视图的界面。``NodeToolTip`` 按类名接管
    paint，才能画出圆角面板并重排右侧键值文字。
    """

    def __init__(self, app=None, colors_provider=None):
        super().__init__(app)
        self.app = app
        self.colors_provider = colors_provider
        self._palette_key = None
        self._window_text = None

    def eventFilter(self, obj, event):
        etype = event.type()

        if etype in (LAYOUT_REQUEST_EVENT, RESIZE_EVENT, SHOW_EVENT) and obj.inherits(
            "NodeView"
        ):
            # Krita 的 NodeView 会把 header 隐藏，header 自身收不到重新显示
            # 选中列后的布局事件；配置变化最终会触发 NodeView 的
            # LayoutRequest，在那里再隐藏一次。
            _hide_layer_selection_column(obj)
            return False

        if etype in (LAYOUT_REQUEST_EVENT, RESIZE_EVENT, SHOW_EVENT) and isinstance(
            obj, QHeaderView
        ):
            parent = obj.parentWidget()
            if parent is not None and parent.inherits("NodeView"):
                _hide_layer_selection_column(parent)
            return False

        if etype == MOUSE_BUTTON_DBLCLICK_EVENT and isinstance(obj, QTabBar):
            if toggle_dock_from_tab(obj, event):
                return True

        if etype == SHOW_EVENT and isinstance(obj, QDockWidget):
            patch_dock_titles(obj.window())
            return False

        if etype in (POLISH_EVENT, SHOW_EVENT, PAINT_EVENT) and _is_item_tooltip(
            obj
        ):
            if etype in (POLISH_EVENT, SHOW_EVENT):
                _style_item_tooltip(obj)
                return False
            return self._paint_item_tooltip(obj)

        if (
            etype in (POLISH_EVENT, SHOW_EVENT)
            and isinstance(obj, QListView)
            and (
                obj.objectName() == "sensorsList"
                or obj.metaObject().className().split("::")[-1]
                == "KisCategorizedListView"
            )
        ):
            # 笔刷编辑器的左右列表都不需要横向滚动；配合紧凑行距，
            # 所有选项文字都能直接看到。
            obj.setHorizontalScrollBarPolicy(SCROLLBAR_ALWAYS_OFF)
            return False

        if (
            etype in (POLISH_EVENT, SHOW_EVENT)
            and isinstance(obj, QListView)
            and obj.objectName() == _PRESET_VIEW_NAME
        ):
            chooser = obj.parentWidget()
            while chooser is not None and not _is_resource_grid_chooser(chooser):
                chooser = chooser.parentWidget()
            if chooser is not None and self.colors_provider is not None:
                colors = self.colors_provider()
                if colors is not None:
                    _apply_preset_view(obj, colors)
            return False

        if etype in (POLISH_EVENT, SHOW_EVENT, PAINT_EVENT) and _is_qtip_label(
            obj
        ):
            if etype == PAINT_EVENT:
                return self._paint_qtip_label(obj)
            _style_qtip_label(obj)
            return False

        if etype == PAINT_EVENT and obj.objectName() == "KisPopupButtonFrame":
            return self._paint_popup_frame(obj)

        if etype == RESIZE_EVENT and obj.objectName() == "KisPopupButtonFrame":
            if not obj.property("dmsWorkspacePopup"):
                _apply_popup_mask(obj)
            return False

        if etype in (POLISH_EVENT, SHOW_EVENT) and (
            obj.objectName() == "KisPopupButtonFrame"
        ):
            _style_popup_frame(obj)
            return False

        if etype in (POLISH_EVENT, SHOW_EVENT, PAINT_EVENT) and (
            obj.metaObject().className() == _NODE_TOOLTIP_CLASS
        ):
            if etype in (POLISH_EVENT, SHOW_EVENT):
                if not obj.testAttribute(WA_TRANSLUCENT_BACKGROUND):
                    obj.setAttribute(WA_TRANSLUCENT_BACKGROUND, True)
                return False
            return self._paint_node_tooltip(obj)

        if etype in (POLISH_EVENT, SHOW_EVENT):
            if obj.metaObject().className() == "QComboBoxPrivateContainer":
                self._style_composite_popup(obj)

        if etype == SHOW_EVENT:
            if isinstance(obj, QDialog):
                inherit_app_palette(obj, self.app)
            return False

        if etype != POLISH_EVENT or not isinstance(obj, QMenu):
            return False

        self._restore_embedded_text(obj)
        _apply_menu_chrome(obj)
        return False

    def _paint_popup_frame(self, frame):
        """给透明顶层弹窗补上不透明 M3 面板。

        ``KisPopupButtonFrame`` 是原生顶层窗口；设置
        ``WA_TranslucentBackground`` 后，部分平台不会再绘制 QSS 背景。
        其子控件（例如 ``KisPatternChooser`` 顶部名称行）本身是透明的，
        于是会透出画布/标签栏。这里直接画圆角面板，子控件透明处仍有底色。
        """
        if frame.property("dmsWorkspacePopup"):
            return False
        if self.colors_provider is None:
            return False

        colors = self.colors_provider()
        if colors is None:
            return False

        painter = QPainter(frame)
        if not painter.isActive():
            return False
        painter.setRenderHint(ANTIALIASING, True)

        radius = float(_POPUP_FRAME_RADIUS)
        rect = QRectF(frame.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(QPen(QColor(colors["BORDER"]), 1.0))
        painter.setBrush(QColor(colors["SURFACE_CONTAINER_HIGH"]))
        painter.drawRoundedRect(rect, radius, radius)
        painter.end()
        return True

    def _paint_node_tooltip(self, tooltip):
        """NodeToolTip 是 Krita 自绘 QFrame：接管 paint 才能圆角、去黑框。"""
        if self.colors_provider is None:
            return False
        if tooltip.property(_NODE_TOOLTIP_PAINTING):
            return True

        document = tooltip.findChild(QTextDocument)
        if document is None:
            return False

        colors = self.colors_provider()
        if colors is None:
            return False

        tooltip.setProperty(_NODE_TOOLTIP_PAINTING, True)
        try:
            # 样式键只看颜色；Krita 复用同一个 QTextDocument 换内容时，
            # 键没变会跳过重排，新节点的信息就沿用上一个节点的列宽。
            fingerprint = f"{document.characterCount()}:{document.blockCount()}"
            if tooltip.property(_NODE_TOOLTIP_CONTENT) != fingerprint:
                tooltip.setProperty(_NODE_TOOLTIP_CONTENT, fingerprint)
                document.setProperty(_NODE_TOOLTIP_STYLE_KEY, None)
            _style_node_tooltip_document(document, colors)

            painter = QPainter(tooltip)
            if not painter.isActive():
                return False

            rect = QRectF(tooltip.rect())
            panel = rect.adjusted(0.5, 0.5, -0.5, -0.5)
            radius = float(_NODE_TOOLTIP_RADIUS)
            painter.setRenderHint(ANTIALIASING, True)

            painter.setPen(NO_PEN)
            painter.setBrush(QColor(colors["SURFACE_CONTAINER_HIGH"]))
            painter.drawRoundedRect(panel, radius, radius)

            content_path = QPainterPath()
            content_path.addRoundedRect(
                rect.adjusted(1.0, 1.0, -1.0, -1.0),
                radius - 1.0,
                radius - 1.0,
            )
            painter.save()
            painter.setClipPath(content_path)
            document.drawContents(painter, rect)
            painter.restore()

            painter.setPen(QPen(QColor(colors["BORDER"]), 1.0))
            painter.setBrush(NO_BRUSH)
            painter.drawRoundedRect(panel, radius, radius)
            painter.end()
            return True
        finally:
            tooltip.setProperty(_NODE_TOOLTIP_PAINTING, False)

    def _paint_item_tooltip(self, tooltip):
        """资源网格悬停提示：自绘圆角，取代 KoItemToolTip 的方角白框。"""
        if self.colors_provider is None:
            return False
        if tooltip.property(_ITEM_TOOLTIP_PAINTING):
            return True

        document = tooltip.findChild(QTextDocument)
        if document is None:
            return False

        colors = self.colors_provider()
        if colors is None:
            return False

        tooltip.setProperty(_ITEM_TOOLTIP_PAINTING, True)
        try:
            painter = QPainter(tooltip)
            if not painter.isActive():
                return False

            rect = QRectF(tooltip.rect())
            panel = rect.adjusted(0.5, 0.5, -0.5, -0.5)
            radius = float(_ITEM_TOOLTIP_RADIUS)
            painter.setRenderHint(ANTIALIASING, True)

            painter.setPen(NO_PEN)
            painter.setBrush(QColor(colors["SURFACE_CONTAINER_HIGH"]))
            painter.drawRoundedRect(panel, radius, radius)

            content_path = QPainterPath()
            content_path.addRoundedRect(
                rect.adjusted(1.0, 1.0, -1.0, -1.0),
                radius - 1.0,
                radius - 1.0,
            )
            painter.save()
            painter.setClipPath(content_path)
            document.drawContents(painter, rect)
            painter.restore()

            painter.setPen(QPen(QColor(colors["BORDER"]), 1.0))
            painter.setBrush(NO_BRUSH)
            painter.drawRoundedRect(panel, radius, radius)
            painter.end()
            return True
        finally:
            tooltip.setProperty(_ITEM_TOOLTIP_PAINTING, False)

    def _paint_qtip_label(self, label):
        """普通 QToolTip：透明窗口下自绘不透明圆角面板，QLabel 继续画文字。"""
        if self.colors_provider is None:
            return False

        colors = self.colors_provider()
        if colors is None:
            return False

        painter = QPainter(label)
        if not painter.isActive():
            return False

        rect = QRectF(label.rect())
        panel = rect.adjusted(0.5, 0.5, -0.5, -0.5)
        radius = float(_ITEM_TOOLTIP_RADIUS)
        painter.setRenderHint(ANTIALIASING, True)

        painter.setPen(NO_PEN)
        painter.setBrush(QColor(colors["SURFACE_CONTAINER_HIGHEST"]))
        painter.drawRoundedRect(panel, radius, radius)

        painter.setPen(QPen(QColor(colors["BORDER"]), 1.0))
        painter.setBrush(NO_BRUSH)
        painter.drawRoundedRect(panel, radius, radius)
        painter.end()
        return False

    def _style_composite_popup(self, popup):
        if self.colors_provider is None:
            return

        combo = popup.parentWidget()
        while combo is not None:
            # 图层样式变体未声明 Q_OBJECT；inherits 会命中这个带元对象的基类。
            if combo.inherits("KisCompositeOpComboBox"):
                break
            combo = combo.parentWidget()
        if combo is None:
            return

        colors = self.colors_provider()
        if colors is None:
            return

        if combo.maxVisibleItems() > _COMPOSITE_MAX_VISIBLE_ITEMS:
            combo.setMaxVisibleItems(_COMPOSITE_MAX_VISIBLE_ITEMS)

        if popup.objectName() != _COMPOSITE_POPUP_NAME:
            popup.setObjectName(_COMPOSITE_POPUP_NAME)
        if popup.frameStyle() != NO_FRAME:
            popup.setFrameStyle(NO_FRAME)
        if not popup.testAttribute(WA_TRANSLUCENT_BACKGROUND):
            popup.setAttribute(WA_TRANSLUCENT_BACKGROUND, True)
        if not popup.testAttribute(WA_STYLED_BACKGROUND):
            popup.setAttribute(WA_STYLED_BACKGROUND, True)
        _restyle(popup, _composite_popup_qss(colors))

        for view in popup.findChildren(QWidget):
            if not view.inherits("KisCategorizedListView"):
                continue
            _restyle(view, _composite_view_qss(colors))
            _ensure_composite_delegate(view, self.colors_provider)
            _set_regular_font(view)
            _set_regular_font(view.viewport())
            view.viewport().update()
            break

    # ---- 去黑边 --------------------------------------------------------

    # ---- 内嵌控件文字 --------------------------------------------------

    def _restore_embedded_text(self, menu):
        text_color = self._window_text_color()
        if text_color is None:
            return

        for action in menu.actions():
            if not hasattr(action, "defaultWidget"):
                continue
            widget = action.defaultWidget()
            if widget is None:
                continue
            for child in (widget, *widget.findChildren(QWidget)):
                if not isinstance(child, (QLabel, QCheckBox, QRadioButton)):
                    continue
                # 颜色没变就不重复 setStyleSheet（会触发重新 polish）
                if child.property("dms_menu_text_color") == text_color:
                    continue
                child.setProperty("dms_menu_text_color", text_color)
                child.setStyleSheet(
                    f"color: {text_color}; background: transparent;"
                )

    def _window_text_color(self):
        """缓存调色板文字色，避免每个菜单、每个 action 重复取色。"""
        app = self.app or QApplication.instance()
        if app is None:
            return None

        palette = app.palette()
        key = palette.cacheKey()
        if key != self._palette_key:
            self._palette_key = key
            self._window_text = palette.color(COLOR_ROLE.WindowText).name()
        return self._window_text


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

# 图层树缩进引导线：2px、M3 outline。几何常量对应
# KisNodeViewColorScheme::iconSize() == 16（横臂 / 竖臂各 8px）。
_BRANCH_WIDTH = 2.0
_BRANCH_ICON_SIZE = 16


def _qround(value):
    """Qt 的 qRound：0.5 向远离 0 的方向取整（Python round 是银行家舍入）。"""
    return int(value + 0.5) if value >= 0 else int(value - 0.5)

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

_branch_color = None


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
        color = _branch_color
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


def ensure_indicator_style(colors, app=None):
    """确保自绘指示器已生效（幂等）。

    Krita 的样式菜单会调用 ``QApplication.setStyle()``，把我们包在
    ``QStyleSheetStyle`` 里的代理样式一起换掉，所以每次应用主题 / 窗口
    补丁时都检查一次：旧对象已被 Qt 销毁就重新包裹当前样式，否则只更新
    颜色。
    """
    global _installed_style, _branch_color

    app = app or QApplication.instance()
    if app is None or colors is None:
        return False

    _branch_color = QColor(colors["OUTLINE"])

    if _installed_style is not None and not sip.isdeleted(_installed_style):
        _installed_style.set_theme(colors)
        return False

    _installed_style = NodeViewIndicatorStyle(app.style(), colors)
    app.setStyle(_installed_style)
    return True
