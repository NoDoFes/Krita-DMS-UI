"""欢迎页：社区链接、最近文件卡片与开始页布局。"""

import re
from html import unescape

from ..qt_compat import (
    ALIGN_HCENTER,
    ALIGN_VCENTER,
    ANTIALIASING,
    DECORATION_ROLE,
    DISPLAY_ROLE,
    ELIDE_MIDDLE,
    NO_BRUSH,
    NO_PEN,
    POINTING_HAND,
    SCROLLBAR_ALWAYS_OFF,
    SIZE_POLICY,
    SMOOTH_PIXMAP,
    STATE_FLAG,
    STRONG_FOCUS,
    TEXT_BESIDE_ICON,
    QColor,
    QDesktopServices,
    QFont,
    QFontMetrics,
    QLabel,
    QListView,
    QPainterPath,
    QPen,
    QRectF,
    QSize,
    QStyledItemDelegate,
    QToolButton,
    QUrl,
    QWidget,
    sip,
)
from .common import _object_key, _restyle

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


# 最近图像：缩略图 + 名称共用一块云母卡片，卡片只包住内容，不再向外溢出。
# Krita 自带的 ``RecentItemDelegate`` 只按图标实际尺寸算 item，窗口变宽时
# 图标不会跟着变大；这里直接接管绘制，卡片尺寸稳定，间距也由我们自己控制。
_RECENT_CARD_WIDTH = 200
_RECENT_ROW_MARGIN = 4
_RECENT_CARD_RADIUS = 14
_RECENT_TEXT_HEIGHT = 26
_RECENT_TEXT_PAD = 10
_recent_delegates = {}


class _RecentDocumentsDelegate(QStyledItemDelegate):
    """欢迎页「最近图像」卡片：缩略图与文件名都在同一块云母底上。"""

    def __init__(self, view, colors):
        super().__init__(view)
        self._colors = colors

    def set_theme(self, colors):
        self._colors = colors

    def sizeHint(self, option, index):
        return QSize(
            _RECENT_CARD_WIDTH + 2 * _RECENT_ROW_MARGIN,
            _RECENT_CARD_WIDTH
            + _RECENT_TEXT_HEIGHT
            + 2 * _RECENT_ROW_MARGIN,
        )

    def _thumbnail(self, index, size, painter):
        """按设备像素比取缩略图，HiDPI 下不糊。"""
        icon = index.data(DECORATION_ROLE)
        if icon is None:
            return None
        dpr = 1.0
        device = painter.device()
        if device is not None and hasattr(device, "devicePixelRatioF"):
            dpr = device.devicePixelRatioF()
        try:
            return icon.pixmap(
                QSize(round(size.width() * dpr), round(size.height() * dpr)),
                dpr,
            )
        except TypeError:
            # Qt5 的 QIcon.pixmap 没有 devicePixelRatio 重载
            return icon.pixmap(size)

    def paint(self, painter, option, index):
        colors = self._colors
        rect = QRectF(option.rect)
        selected = bool(option.state & STATE_FLAG.State_Selected)
        hovered = bool(option.state & STATE_FLAG.State_MouseOver) and not selected

        painter.save()
        painter.setRenderHint(ANTIALIASING, True)
        painter.setRenderHint(SMOOTH_PIXMAP, True)

        # 云母卡片只包住缩略图和名称，不再用整行 rect 画一层外溢的底。
        card = rect.adjusted(
            _RECENT_ROW_MARGIN,
            _RECENT_ROW_MARGIN,
            -_RECENT_ROW_MARGIN,
            -_RECENT_ROW_MARGIN,
        )
        if selected:
            card_color = QColor(colors["PRIMARY_CONTAINER"])
            text_color = QColor(colors["ON_PRIMARY_CONTAINER"])
        else:
            card_color = QColor(colors["SURFACE_CONTAINER_HIGH"])
            text_color = QColor(colors["TEXT"])

        painter.setPen(NO_PEN)
        painter.setBrush(card_color)
        painter.drawRoundedRect(
            card, _RECENT_CARD_RADIUS, _RECENT_CARD_RADIUS
        )

        image = QRectF(card.left(), card.top(), card.width(), _RECENT_CARD_WIDTH)

        # 缩略图：圆角裁切。原图不是正方形时居中裁切，避免被拉伸。
        clip = QPainterPath()
        clip.addRoundedRect(image, _RECENT_CARD_RADIUS, _RECENT_CARD_RADIUS)
        painter.save()
        painter.setClipPath(clip)
        painter.fillRect(image, QColor(colors["SURFACE_CONTAINER_HIGH"]))
        pixmap = self._thumbnail(index, image.size().toSize(), painter)
        if pixmap is not None and not pixmap.isNull():
            side = min(pixmap.width(), pixmap.height())
            source = QRectF(
                (pixmap.width() - side) / 2.0,
                (pixmap.height() - side) / 2.0,
                side,
                side,
            )
            painter.drawPixmap(image, pixmap, source)
        painter.restore()

        # 1px 细描边压住缩略图边缘，深色主题下不会和背景糊在一起。
        ring = QPen(QColor(colors["OUTLINE_VARIANT"]))
        ring.setWidthF(1.0)
        painter.setPen(ring)
        painter.setBrush(NO_BRUSH)
        painter.drawRoundedRect(
            image.adjusted(0.5, 0.5, -0.5, -0.5),
            _RECENT_CARD_RADIUS,
            _RECENT_CARD_RADIUS,
        )

        # 云母底本身也压在图片上（低透明度），让缩略图成为卡片的一部分，
        # 而不是一张贴在卡片上的独立图片。
        base_overlay = QColor(card_color)
        base_overlay.setAlphaF(0.06)
        painter.setPen(NO_PEN)
        painter.setBrush(base_overlay)
        painter.drawRoundedRect(
            card, _RECENT_CARD_RADIUS, _RECENT_CARD_RADIUS
        )

        # 悬停 / 选中的状态层同样覆盖整张卡片，和插件的列表 hover 一样泛白；
        # 名称在覆盖层之后绘制，不会被染灰。
        if hovered or selected:
            # QSS 的 HOVER_BG 是 rgba(...) 字符串，QColor 不能直接解析；
            # 这里用 on-surface 加 alpha，和插件列表 hover 的泛白一致。
            overlay = QColor(colors["TEXT"])
            overlay.setAlphaF(0.08 if hovered else 0.12)
            painter.setPen(NO_PEN)
            painter.setBrush(overlay)
            painter.drawRoundedRect(
                card, _RECENT_CARD_RADIUS, _RECENT_CARD_RADIUS
            )

        # 名称直接写在云母卡片里，不再单独画胶囊。
        font = QFont(option.font)
        font.setUnderline(False)
        metrics = QFontMetrics(font)
        text = str(index.data(DISPLAY_ROLE) or "")
        text_rect = QRectF(
            card.left() + _RECENT_TEXT_PAD,
            image.bottom(),
            max(1, card.width() - 2 * _RECENT_TEXT_PAD),
            card.height() - image.height(),
        )
        elided = metrics.elidedText(
            text, ELIDE_MIDDLE, max(1, int(text_rect.width()))
        )
        if elided:
            painter.setFont(font)
            painter.setPen(text_color)
            painter.drawText(
                text_rect,
                int(ALIGN_HCENTER) | int(ALIGN_VCENTER),
                elided,
            )

        painter.restore()


def _apply_recent_documents(view, colors):
    """给「最近图像」装入卡片代理，并清掉列表自己的行背景。"""
    for key in [k for k, d in _recent_delegates.items() if sip.isdeleted(d)]:
        _recent_delegates.pop(key, None)

    key = _object_key(view)
    delegate = _recent_delegates.get(key)
    current = view.itemDelegate()
    stale = (
        delegate is None
        or sip.isdeleted(delegate)
        or current is None
        or sip.isdeleted(current)
        or _object_key(current) != _object_key(delegate)
    )
    if stale:
        delegate = _RecentDocumentsDelegate(view, colors)
        _recent_delegates[key] = delegate
        view.setItemDelegate(delegate)
        view.setMouseTracking(True)
        view.viewport().setMouseTracking(True)
    else:
        delegate.set_theme(colors)
        view.viewport().update()

    # .ui 里给这个列表写死了下划线，Material 列表不需要它。
    font = view.font()
    if font.underline():
        font.setUnderline(False)
        view.setFont(font)

    _restyle(
        view,
        """
        #recentDocumentsListView {
            background: transparent;
            border: none;
            outline: none;
        }
        #recentDocumentsListView::item {
            background: transparent;
            border: none;
            padding: 0px;
            margin: 0px;
        }
        """,
    )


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

    # 最近图像 / 最新资讯两块面板：统一成 M3 细描边。
    # 外层只保留 1px 边框和圆角，不填充大块云母底；云母底在每张卡片内部。
    for name in ("recentDocsStackedWidget", "newsFrame"):
        frame = qwin.findChild(QWidget, name)
        if frame is None:
            continue
        _restyle(
            frame,
            f"#{name} {{ border: 1px solid {colors['OUTLINE_VARIANT']};"
            f" border-radius: 16px; background: transparent; }}",
        )
        layout = frame.layout()
        if name == "recentDocsStackedWidget" and layout is not None:
            layout.setContentsMargins(12, 12, 12, 12)
        if name == "newsFrame":
            # Krita 的 KisNewsPage.ui 原本就把新闻区的水平滚动条设为
            # ScrollBarAlwaysOff；这里显式再设一次，避免主题 QSS 生效后
            # 内容最小宽度变化又把横向滚动条带出来。
            for area in frame.findChildren(QWidget):
                if area.inherits("QScrollArea"):
                    area.setHorizontalScrollBarPolicy(SCROLLBAR_ALWAYS_OFF)
                    area.setWidgetResizable(True)

    recent_list = qwin.findChild(QListView, "recentDocumentsListView")
    if recent_list is not None:
        _apply_recent_documents(recent_list, colors)
