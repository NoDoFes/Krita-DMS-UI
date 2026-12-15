"""菜单与停靠面板：去黑边、标题隐藏、双击标签浮动与全局事件过滤器。"""



from ..platform_profile import get_platform_profile
from ..qt_compat import (
    ANTIALIASING,
    COLOR_ROLE,
    FRAMELESS_WINDOW_HINT,
    LAYOUT_REQUEST_EVENT,
    MOUSE_BUTTON_DBLCLICK_EVENT,
    NO_BRUSH,
    NO_DROP_SHADOW_WINDOW_HINT,
    NO_FRAME,
    NO_PEN,
    PAINT_EVENT,
    POLISH_EVENT,
    RESIZE_EVENT,
    SCROLLBAR_ALWAYS_OFF,
    SHOW_EVENT,
    WA_STYLED_BACKGROUND,
    WA_TRANSLUCENT_BACKGROUND,
    QApplication,
    QCheckBox,
    QColor,
    QDialog,
    QDockWidget,
    QHeaderView,
    QLabel,
    QListView,
    QMenu,
    QObject,
    QPainter,
    QPainterPath,
    QPen,
    QRadioButton,
    QRectF,
    QTabBar,
    QTextDocument,
    QWidget,
)
from .common import _restyle, inherit_app_palette
from .composite import (
    _COMPOSITE_MAX_VISIBLE_ITEMS,
    _COMPOSITE_POPUP_NAME,
    _composite_popup_qss,
    _composite_view_qss,
    _ensure_composite_delegate,
    _set_regular_font,
)
from .layers import _hide_layer_selection_column
from .node_tooltip import (
    _NODE_TOOLTIP_CLASS,
    _NODE_TOOLTIP_CONTENT,
    _NODE_TOOLTIP_PAINTING,
    _NODE_TOOLTIP_RADIUS,
    _NODE_TOOLTIP_STYLE_KEY,
    _style_node_tooltip_document,
)
from .presets import (
    _PRESET_VIEW_NAME,
    _apply_preset_view,
    _is_resource_grid_chooser,
)
from .widget_chooser import (
    _is_widget_chooser_popup,
    handle_widget_chooser_event,
)
from .tooltips import (
    _ITEM_TOOLTIP_PAINTING,
    _ITEM_TOOLTIP_RADIUS,
    _POPUP_FRAME_RADIUS,
    _apply_popup_mask,
    _is_item_tooltip,
    _is_qtip_label,
    _style_item_tooltip,
    _style_popup_frame,
    _style_qtip_label,
)

_MENU_CHROME_PROPERTY = "dms_polished"


def _apply_menu_chrome(menu, profile=None):
    """去掉 QMenu 原生窗口的方框：半透明背景 + 无边框 + 无系统阴影。

    ``WA_TranslucentBackground`` 必须在原生窗口创建前设置。先设 window
    flags 有时会顺手把窗口建出来，属性再设就晚了，所以顺序不能反。

    macOS 的菜单栏是原生绘制的，Windows 没有 DWM 合成时透明窗口会露出
    黑角；这两种情况直接保持原生菜单，不做 chrome。
    """
    profile = profile or get_platform_profile()
    if not profile.supports_menu_chrome:
        return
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


def patch_menus(app=None, profile=None):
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
        _apply_menu_chrome(widget, profile)


class MenuFilter(QObject):
    """全局事件过滤器：菜单、混合模式弹窗、NodeToolTip 与配置对话框的 M3 修补。

    只处理低频的 Polish / Show 事件；混合模式弹窗通过宿主类名限定范围，
    不影响笔刷预设列表等复用分类视图的界面。``NodeToolTip`` 按类名接管
    paint，才能画出圆角面板并重排右侧键值文字。
    """

    def __init__(
        self, app=None, colors_provider=None, profile=None, safe_mode=False
    ):
        super().__init__(app)
        self.app = app
        self.colors_provider = colors_provider
        self.profile = profile or get_platform_profile()
        self.safe_mode = bool(safe_mode)
        self._palette_key = None
        self._window_text = None

    def set_safe_mode(self, safe_mode):
        """兼容模式下停用依赖 Krita 私有类名的分支，保留 QSS / 调色板。"""
        self.safe_mode = bool(safe_mode)

    def eventFilter(self, obj, event):
        etype = event.type()
        private = not self.safe_mode

        if (
            private
            and etype in (LAYOUT_REQUEST_EVENT, RESIZE_EVENT, SHOW_EVENT)
            and obj.inherits("NodeView")
        ):
            # Krita 的 NodeView 会把 header 隐藏，header 自身收不到重新显示
            # 选中列后的布局事件；配置变化最终会触发 NodeView 的
            # LayoutRequest，在那里再隐藏一次。
            _hide_layer_selection_column(obj)
            return False

        if (
            private
            and etype in (LAYOUT_REQUEST_EVENT, RESIZE_EVENT, SHOW_EVENT)
            and isinstance(obj, QHeaderView)
        ):
            parent = obj.parentWidget()
            if parent is not None and parent.inherits("NodeView"):
                _hide_layer_selection_column(parent)
            return False

        if etype == MOUSE_BUTTON_DBLCLICK_EVENT and isinstance(obj, QTabBar):
            if toggle_dock_from_tab(obj, event):
                return True

        if private and etype == SHOW_EVENT and isinstance(obj, QDockWidget):
            patch_dock_titles(obj.window())
            return False

        if (
            private
            and etype in (POLISH_EVENT, SHOW_EVENT, PAINT_EVENT)
            and _is_item_tooltip(obj)
        ):
            if etype in (POLISH_EVENT, SHOW_EVENT):
                _style_item_tooltip(obj)
                return False
            return self._paint_item_tooltip(obj)

        if (
            private
            and etype in (POLISH_EVENT, SHOW_EVENT)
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
            private
            and etype in (POLISH_EVENT, SHOW_EVENT)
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

        if private and etype in (
            POLISH_EVENT,
            SHOW_EVENT,
            RESIZE_EVENT,
            PAINT_EVENT,
            LAYOUT_REQUEST_EVENT,
        ) and _is_widget_chooser_popup(obj):
            return handle_widget_chooser_event(obj, event, self.colors_provider)

        if (
            private
            and etype == PAINT_EVENT
            and obj.objectName() == "KisPopupButtonFrame"
        ):
            return self._paint_popup_frame(obj)

        if (
            private
            and etype == RESIZE_EVENT
            and obj.objectName() == "KisPopupButtonFrame"
        ):
            if not obj.property("dmsWorkspacePopup"):
                _apply_popup_mask(obj)
            return False

        if (
            private
            and etype in (POLISH_EVENT, SHOW_EVENT)
            and obj.objectName() == "KisPopupButtonFrame"
        ):
            _style_popup_frame(obj)
            return False

        if (
            private
            and etype in (POLISH_EVENT, SHOW_EVENT, PAINT_EVENT)
            and obj.metaObject().className() == _NODE_TOOLTIP_CLASS
        ):
            if etype in (POLISH_EVENT, SHOW_EVENT):
                if not obj.testAttribute(WA_TRANSLUCENT_BACKGROUND):
                    obj.setAttribute(WA_TRANSLUCENT_BACKGROUND, True)
                return False
            return self._paint_node_tooltip(obj)

        if private and etype in (POLISH_EVENT, SHOW_EVENT):
            if obj.metaObject().className() == "QComboBoxPrivateContainer":
                self._style_composite_popup(obj)

        if etype == SHOW_EVENT:
            if isinstance(obj, QDialog):
                inherit_app_palette(obj, self.app)
            return False

        if etype != POLISH_EVENT or not isinstance(obj, QMenu):
            return False

        self._restore_embedded_text(obj)
        if private:
            _apply_menu_chrome(obj, self.profile)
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
