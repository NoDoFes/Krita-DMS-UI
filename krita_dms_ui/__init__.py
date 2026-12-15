"""DMS Modern UI 插件入口。

只做三件事：
1. 装配全局过滤器与菜单动画
2. 把调色板（matugen 注入）应用到全局 QSS / QPalette
3. 调度窗口级补丁（欢迎页、菜单文本、菜单显隐）

具体样式在 ``styles.py``，主题状态在 ``theme_state.py``，主题路径在
``theme_paths.py``，平台能力在 ``platform_profile.py``，窗口补丁在 ``hacks/``，
补丁调度在 ``patch_registry.py``，设置菜单与持久化在 ``settings_ui.py``，
设置窗口在 ``settings_dialog.py``，菜单动画在 ``menu_animation.py``，
缩放浮层/数字动画在 ``zoom_animator.py``。
"""

__version__ = "1.14.1"

from krita import Extension, Krita

from .brush_editor_ui import BrushEditorUiFilter
from .hacks import (
    MenuFilter,
    ensure_indicator_style,
    inherit_app_palette,
    patch_angle_spinbox,
    patch_dock_titles,
    patch_layer_editor,
    patch_menus,
    patch_node_tooltips,
    patch_popups,
    patch_preset_views,
    patch_welcome_page,
    patch_widget_chooser_popups,
    patch_workspace_chooser,
)
from .icons import prepare_icons
from .menu_animation import MenuAnimator
from .patch_registry import PatchRegistry
from .platform_profile import PlatformProfile
from .qt_compat import QApplication, QTimer, sip
from .settings_ui import (
    DEFAULT_TOOLBOX_WIDTH,
    SETTING_COMPAT_MODE,
    SETTING_MENU_ANIMATION,
    SETTING_TOOLBOX_WIDTH,
    SETTING_TOOLKIT_ENABLED,
    apply_menu_text_settings,
    apply_menu_visibility_settings,
    read_bool_setting,
    read_int_setting,
    setup_ui_settings,
)
from .styles import build_qss
from .theme_state import ThemeState
from .theme_watcher import ThemeWatcher
from .toolbox_tools import ToolboxToolController, find_toolbox
from .toolkit_docker import ToolKitController
from .zoom_animator import ZoomUiFilter


class DMSModernUIExtension(Extension):
    def __init__(self, parent):
        super().__init__(parent)
        self.app = QApplication.instance()
        self.menu_filter = None
        self.menu_animator = None
        self.zoom_filter = None
        self.brush_editor_filter = None
        self.theme_watcher = None
        # 平台能力检测：菜单 chrome / 淡出是否安全，由这里统一回答。
        self.platform = PlatformProfile()
        # 兼容模式关闭 Krita 私有控件补丁，但保留 QSS 和调色板。
        self.safe_mode = read_bool_setting(SETTING_COMPAT_MODE, default=False)
        self.patches = PatchRegistry(self.safe_mode)
        self._register_patches()
        # 调色板既是主题输入又是插件输出，状态统一交给 ThemeState 保存。
        self.theme_state = ThemeState(self.app)
        # 每个窗口一个工具箱显隐控制器
        self._toolbox_controllers = []
        # 每个窗口一个 DMS ToolKit 分组工具栏控制器
        self._toolkit_controllers = []
        # 调色板变化后稍等一下再重载，避开菜单 / 对话框正在关闭的时机
        self._refresh_timer = QTimer()
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.setInterval(120)
        self._refresh_timer.timeout.connect(self._resync_if_source_changed)

    def setup(self):
        pass

    def start(self):
        self._install_menu_filter()
        self._install_menu_animator()
        self._install_zoom_filter()
        self._install_brush_editor_filter()

        # 启动时只注入一次全局 QSS（很快，避免拖慢启动）
        self.apply_global_theme()

        # matugen 可能在运行中重新注入调色板，重新对齐选中态。
        # 必须在装 watcher 之前连好：watcher 可能在启动时就纠正一次
        # 「文件比进程新」的调色板。
        if self.app is not None:
            self.app.paletteChanged.connect(self._on_app_palette_changed)

        self._install_theme_watcher()

        # 欢迎页 / 菜单文本等窗口级操作延迟 1 秒
        QTimer.singleShot(1000, self.apply_heavy_hacks)

        # 新窗口创建后重新套用窗口级补丁
        Krita.instance().notifier().windowCreated.connect(self.apply_heavy_hacks)

    # ---- 装配 ----------------------------------------------------------

    def _register_patches(self):
        """补丁注册表：tier 0 纯 Qt，tier 1 依赖 Krita 私有控件。"""
        patches = self.patches
        patches.register("ui_settings", 0, setup_ui_settings)
        patches.register("menu_text", 0, apply_menu_text_settings)
        patches.register("menu_visibility", 0, apply_menu_visibility_settings)
        patches.register("menu_animator", 0, self._apply_menu_animator_setting)
        patches.register("toolbox_settings", 0, self.apply_toolbox_settings)
        patches.register("toolkit", 0, self.apply_toolkit_mode)

        patches.register("menus", 1, patch_menus)
        patches.register("popups", 1, patch_popups)
        patches.register("widget_chooser", 1, patch_widget_chooser_popups)
        patches.register("node_tooltips", 1, patch_node_tooltips)
        patches.register("welcome", 1, patch_welcome_page)
        patches.register("presets", 1, patch_preset_views)
        patches.register("workspace", 1, patch_workspace_chooser)
        patches.register("angle_spinbox", 1, patch_angle_spinbox)
        patches.register("dock_titles", 1, patch_dock_titles)
        patches.register("layers", 1, patch_layer_editor)

    def _install_menu_filter(self):
        if self.menu_filter is not None or self.app is None:
            return
        self.menu_filter = MenuFilter(
            self.app, self.theme_colors, self.platform, self.safe_mode
        )
        self.app.installEventFilter(self.menu_filter)

    def _install_menu_animator(self):
        if self.menu_animator is not None or self.app is None:
            return
        self.menu_animator = MenuAnimator(self.app, self.platform)
        self._apply_menu_animator_setting()
        self.menu_animator.install()

    def _apply_menu_animator_setting(self, *_):
        if self.menu_animator is None:
            return
        enabled = read_bool_setting(SETTING_MENU_ANIMATION, default=True)
        self.menu_animator.set_enabled(enabled and not self.safe_mode)

    def _install_zoom_filter(self):
        if self.zoom_filter is not None or self.app is None:
            return
        self.zoom_filter = ZoomUiFilter(self.app, self.theme_colors)
        self.zoom_filter.install()

    def _install_brush_editor_filter(self):
        if self.brush_editor_filter is not None or self.app is None:
            return
        self.brush_editor_filter = BrushEditorUiFilter(
            self.app, self.theme_colors
        )
        self.brush_editor_filter.install()

    def _install_theme_watcher(self):
        """监听 .colors 变化，换壁纸后不再需要重启 Krita。"""
        if self.theme_watcher is not None or self.app is None:
            return
        self.theme_watcher = ThemeWatcher(self.app)

    # ---- 工具箱 --------------------------------------------------------

    def _toolbox_controller(self, qwin):
        """取窗口对应的控制器；窗口关闭后顺带清理失效引用。"""
        live = []
        found = None
        for controller in self._toolbox_controllers:
            if sip.isdeleted(controller):
                continue
            live.append(controller)
            if controller.qwin is qwin:
                found = controller
        self._toolbox_controllers = live

        if found is None:
            found = ToolboxToolController(qwin)
            self._toolbox_controllers.append(found)
        return found

    def _toolkit_controller(self, qwin):
        live = []
        found = None
        for controller in self._toolkit_controllers:
            if sip.isdeleted(controller):
                continue
            live.append(controller)
            if controller.qwin is qwin:
                found = controller
        self._toolkit_controllers = live
        if found is None:
            found = ToolKitController(qwin)
            self._toolkit_controllers.append(found)
        return found

    def apply_toolkit_mode(self, qwin=None):
        if qwin is not None:
            windows = [qwin]
        else:
            windows = [window.qwindow() for window in Krita.instance().windows()]
        enabled = read_bool_setting(SETTING_TOOLKIT_ENABLED, default=True)
        for window in windows:
            self._toolkit_controller(window).apply(enabled)

    def reload_toolkit(self, qwin=None):
        if qwin is not None:
            windows = [qwin]
        else:
            windows = [window.qwindow() for window in Krita.instance().windows()]
        enabled = read_bool_setting(SETTING_TOOLKIT_ENABLED, default=True)
        for window in windows:
            controller = self._toolkit_controller(window)
            if enabled:
                if controller.custom is None:
                    controller.apply(True)
                else:
                    controller.reload()
            else:
                controller.apply(False)

    def apply_toolbox_settings(self, qwin=None):
        """把 kritarc 里保存的工具栏宽度同步到一个或所有窗口。"""
        if qwin is not None:
            windows = [qwin]
        else:
            windows = [window.qwindow() for window in Krita.instance().windows()]

        width = read_int_setting(SETTING_TOOLBOX_WIDTH, DEFAULT_TOOLBOX_WIDTH)

        for window in windows:
            toolbox = find_toolbox(window)
            if toolbox is not None:
                controller = self._toolbox_controller(window)
                controller.set_layout(width)

    # ---- 主题 ----------------------------------------------------------

    def theme_colors(self):
        """当前调色板对应的语义色（委托给 ``ThemeState``）。"""
        return self.theme_state.colors()

    def apply_global_theme(self):
        """只调一次 setStyleSheet，瞬间生效。"""
        colors = self.theme_colors()
        if colors is None:
            return

        # 先装好自绘指示器，再上 QSS：QSS 一变就会触发全局 repolish
        ensure_indicator_style(colors, self.app)
        qss = build_qss(colors, prepare_icons(colors))

        # 只有样式表真的变了才写入。
        # Krita 在配置对话框点「确定」后会用同一个 .colors 重放调色板，
        # 触发 refresh_theme；而 Qt 的 QApplication::setStyleSheet()
        # 会无条件对 styleRulesCache 里的所有控件做一次 repolish，
        # 此时对话框控件刚销毁、菜单刚重建，缓存里可能留下悬空指针，
        # 导致段错误。内容相同就跳过，既避免崩溃也少一次全量 repolish。
        if self.app.styleSheet() != qss:
            # 直接在已有样式表上 setStyleSheet 会走 QStyleSheetStyle::repolish(qApp)，
            # 遍历全局 styleRulesCache。切换 Krita 主题时缓存里可能有正在销毁
            # 的菜单 / 对话框控件，会在 Qt 内部踩到悬空指针直接段错误。
            # 先清空再设置，走 setStyle 的重建路径，避开全局 repolish。
            self.app.setStyleSheet("")
            ensure_indicator_style(colors, self.app)
            self.app.setStyleSheet(qss)

        self.sync_palette(colors)

    def sync_palette(self, colors):
        """把选中态同步到 QPalette（委托给 ``ThemeState``）。"""
        self.theme_state.sync_palette(colors)

    def _on_app_palette_changed(self, _palette):
        """外部（matugen / Krita）重新注入调色板后，异步对齐一次。"""
        if not self.theme_state.syncing:
            self._refresh_timer.start()

    def _resync_if_source_changed(self):
        """调色板任何一项被外部改写就重载；自己写入的值不会触发。"""
        if self.app is None:
            return

        # 切换主题时菜单还在关闭、对话框可能正在销毁，等它们处理完再重载，
        # 避免在全量 polish 时碰到半销毁的控件。
        if self.app.activePopupWidget() is not None or self.app.activeModalWidget() is not None:
            self._refresh_timer.start()
            return

        if self.theme_state.has_external_change():
            self.refresh_theme()

    def apply_compatibility_mode(self):
        """设置页保存后重新读取兼容模式，并刷新已注册补丁的开关。"""
        self.safe_mode = read_bool_setting(SETTING_COMPAT_MODE, default=False)
        self.patches.set_safe_mode(self.safe_mode)
        if self.menu_filter is not None:
            self.menu_filter.set_safe_mode(self.safe_mode)
        self._apply_menu_animator_setting()
        self.apply_heavy_hacks()

    def refresh_theme(self):
        """重载主题：QSS、调色板、已打开窗口的补丁一次刷新。"""
        self.apply_global_theme()
        self.apply_heavy_hacks()

    def apply_heavy_hacks(self, *_):
        """窗口级操作：带防重复检查，可被定时器和信号重复调用。"""
        colors = self.theme_colors()
        if colors is None:
            return

        # 跟随 DMS 的动效设置（reduceMotion / 时长 / 曲线）
        if self.menu_animator is not None:
            self.menu_animator.refresh_motion()
        self.patches.run("menu_animator")

        # Krita 可能在插件启动之后才套用自己的调色板，这里补一次，
        # 保证选中态文字色不会退回 matugen 的原始 HighlightedText。
        self.sync_palette(colors)

        # 样式菜单会换掉代理样式，顺便确认勾选控件仍由我们自绘
        ensure_indicator_style(colors, self.app)

        # 缩放浮层按当前调色板重刷圆角/底色
        if self.zoom_filter is not None:
            self.zoom_filter.refresh()

        # 笔刷编辑器左侧列表的锁图标对齐/主题刷新
        if self.brush_editor_filter is not None:
            self.brush_editor_filter.refresh()

        # 「窗口」菜单等构造期创建的菜单可能错过了 Polish，补一遍圆角窗口属性
        self.patches.run("menus", self.app, self.platform)
        self.patches.run("popups", self.app)
        self.patches.run("widget_chooser", self.app, colors)

        for win in Krita.instance().windows():
            # 注册表会逐项兜底；窗口本身可能已经销毁，qwindow() 也要放在
            # 这里保护，不能因为一个失效窗口丢掉后面所有窗口的补丁。
            try:
                qwin = win.qwindow()
                self.patches.run("ui_settings", win, self)
                self.patches.run("node_tooltips", qwin)
                self.patches.run("welcome", qwin, colors)
                self.patches.run("presets", qwin, colors)
                self.patches.run("workspace", qwin, colors)
                self.patches.run("angle_spinbox", qwin)
                self.patches.run("dock_titles", qwin)
                self.patches.run("layers", qwin, colors)
                self.patches.run("menu_text", qwin)
                self.patches.run("menu_visibility", qwin)
                self.patches.run("toolbox_settings", qwin)
                self.patches.run("toolkit", qwin)
            except Exception as error:  # noqa: BLE001 - 补丁失败不应影响 Krita
                print(f"[DMS UI] 窗口补丁失败：{error}")

        # 主题热切换时，已打开的配置对话框也要同步（关掉再开也能命中 Show 钩子）
        for widget in self.app.topLevelWidgets():
            if widget.isVisible():
                inherit_app_palette(widget, self.app)

    def createActions(self, window):
        # 只在这里挂载 DMS UI 菜单，不触发全局重绘
        setup_ui_settings(window, self)


instance = Krita.instance()
extension = DMSModernUIExtension(instance)
instance.addExtension(extension)
extension.start()
