"""DMS UI 设置窗口。

把原来散在 ``DMS UI`` 菜单里的开关收进一个独立窗口：左侧分类，
右侧页面，底部「恢复默认值 / 取消 / 确定」，与 Krita 自己的配置
对话框保持同样的信息层级。
"""

from krita import Krita

from .qt_compat import (
    DOCK_FLOATABLE,
    NO_FRAME,
    SCROLLBAR_AS_NEEDED,
    SIZE_POLICY_IGNORED,
    SIZE_POLICY_PREFERRED,
    WA_DELETE_ON_CLOSE,
    QCheckBox,
    QComboBox,
    QDialog,
    QDockWidget,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QIcon,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSize,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .hacks import patch_dock_titles
from .settings_ui import (
    DEFAULT_TOOLBOX_WIDTH,
    MENU_NAMES,
    SETTING_HIDE_SHORTCUTS,
    SETTING_MENU_ANIMATION,
    SETTING_TOOLBOX_ICON_SIZE,
    SETTING_TOOLBOX_PRESET_APPLIED,
    SETTING_TOOLBOX_WIDTH,
    TOOLBOX_ICON_SIZES,
    apply_menu_text_settings,
    apply_menu_visibility_settings,
    read_bool_setting,
    read_hidden_tools,
    read_int_setting,
    read_krita_icon_size,
    write_bool_setting,
    write_hidden_tools,
    write_int_setting,
)
from .toolbox_tools import (
    BASIC_SKETCH_PRESET_NAME,
    basic_sketch_hidden,
    find_toolbox,
    iter_tool_buttons,
    tool_label,
)

TOOL_ID_PROPERTY = "dms_tool_id"


def _themed_icon(name, fallback=None):
    icon = QIcon.fromTheme(name)
    if icon.isNull() and fallback:
        icon = QIcon.fromTheme(fallback)
    return icon


class DMSSettingsDialog(QDialog):
    """DMS UI 的设置窗口。"""

    def __init__(self, qwin, extension, page=1):
        super().__init__(qwin)
        self.qwin = qwin
        self.extension = extension
        self._tool_boxes = []
        self._tool_buttons = []
        self._menu_boxes = {}
        self._dock_boxes = {}
        self._columns = 2
        self._initial_page = max(0, min(page, 2))

        self.setObjectName("dmsSettingsDialog")
        self.setWindowTitle("DMS UI 设置")
        self.setAttribute(WA_DELETE_ON_CLOSE, True)
        self.resize(880, 640)
        self.setMinimumSize(720, 520)

        self._build()

    # ---- 布局 ----------------------------------------------------------

    def _build(self):
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_general_page())
        self.stack.addWidget(self._build_toolbox_page())
        self.stack.addWidget(self._build_dock_page())
        content_layout.addWidget(self.stack, 1)

        footer = QWidget()
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(28, 10, 28, 16)
        footer_layout.addLayout(self._build_footer())
        content_layout.addWidget(footer)

        outer.addWidget(self._build_sidebar())
        outer.addWidget(content, 1)
        self.nav.setCurrentRow(self._initial_page)

    def _build_sidebar(self):
        sidebar = QFrame()
        sidebar.setObjectName("dmsSettingsSidebar")
        sidebar.setFixedWidth(200)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(12, 16, 12, 12)
        layout.setSpacing(10)

        brand = QLabel("DMS UI")
        brand.setObjectName("dmsSettingsBrand")
        layout.addWidget(brand)

        self.nav = QListWidget()
        self.nav.setObjectName("dmsSettingsNav")
        self.nav.setIconSize(QSize(18, 18))
        self.nav.setSpacing(2)
        self.nav.setUniformItemSizes(True)
        self.nav.addItem(
            QListWidgetItem(
                _themed_icon("preferences-system", "settings-configure"), "常规"
            )
        )
        self.nav.addItem(
            QListWidgetItem(
                _themed_icon("tools-wizard", "applications-graphics"), "工具栏"
            )
        )
        self.nav.addItem(
            QListWidgetItem(
                _themed_icon("preferences-system-windows", "window-new"), "面板"
            )
        )
        self.nav.currentRowChanged.connect(self._on_nav_changed)
        layout.addWidget(self.nav, 1)
        return sidebar

    def _build_general_page(self):
        page = QWidget()
        page.setObjectName("dmsSettingsPage")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(28, 24, 28, 20)
        layout.setSpacing(16)

        layout.addWidget(self._page_title("常规"))
        layout.addWidget(
            self._page_hint(
                "控制顶部菜单栏和菜单弹出行为；点击「确定」后生效。"
            )
        )
        layout.addWidget(self._build_menu_card())
        layout.addWidget(self._build_behavior_card())
        layout.addStretch(1)
        return self._wrap_page(page)

    def _build_toolbox_page(self):
        page = QWidget()
        page.setObjectName("dmsSettingsPage")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(28, 24, 28, 20)
        layout.setSpacing(16)

        layout.addWidget(self._page_title("工具栏"))
        layout.addWidget(
            self._page_hint(
                "调整左侧 Toolbox 的宽度、列数和图标大小，"
                "并选择需要保留的工具。"
            )
        )
        layout.addWidget(self._build_toolbox_card(), 1)
        return self._wrap_page(page)

    def _build_dock_page(self):
        page = QWidget()
        page.setObjectName("dmsSettingsPage")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(28, 24, 28, 20)
        layout.setSpacing(16)

        layout.addWidget(self._page_title("面板"))
        layout.addWidget(
            self._page_hint(
                "勾选后浮动，取消后停靠；也可以直接双击面板标签页切换。"
                "停靠时会隐藏重复的标题栏。"
            )
        )
        layout.addWidget(self._build_dock_card())
        layout.addStretch(1)
        return self._wrap_page(page)

    def _wrap_page(self, page):
        scroll = QScrollArea()
        scroll.setObjectName("dmsSettingsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(NO_FRAME)
        scroll.setHorizontalScrollBarPolicy(SCROLLBAR_AS_NEEDED)
        scroll.setWidget(page)
        return scroll

    def _build_menu_card(self):
        card = QFrame()
        card.setObjectName("dmsSettingsCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 16)
        layout.setSpacing(8)

        layout.addWidget(self._group_title("顶部菜单"))
        layout.addWidget(
            self._page_hint("取消勾选后，该菜单会从顶部菜单栏隐藏。")
        )

        grid = QGridLayout()
        grid.setContentsMargins(0, 4, 0, 0)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(6)

        for index, menu_name in enumerate(MENU_NAMES):
            box = QCheckBox(menu_name)
            box.setChecked(read_bool_setting(f"show_{menu_name}", default=True))
            self._menu_boxes[menu_name] = box
            grid.addWidget(box, index // 3, index % 3)

        layout.addLayout(grid)
        return card

    def _build_behavior_card(self):
        card = QFrame()
        card.setObjectName("dmsSettingsCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 16)
        layout.setSpacing(8)

        layout.addWidget(self._group_title("菜单行为"))

        self._shortcut_box = QCheckBox("隐藏菜单栏快捷键提示")
        self._shortcut_box.setToolTip("只影响顶部菜单文字，不改快捷键本身。")
        self._shortcut_box.setChecked(
            read_bool_setting(SETTING_HIDE_SHORTCUTS, default=True)
        )
        layout.addWidget(self._shortcut_box)

        self._animation_box = QCheckBox("菜单弹出动画")
        self._animation_box.setToolTip(
            "跟随 DankMaterialShell 的动效设置；DMS 开启减少动态效果时自动关闭。"
        )
        self._animation_box.setChecked(
            read_bool_setting(SETTING_MENU_ANIMATION, default=True)
        )
        layout.addWidget(self._animation_box)

        return card

    def _build_dock_card(self):
        card = QFrame()
        card.setObjectName("dmsSettingsCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 16)
        layout.setSpacing(8)

        grid = QGridLayout()
        grid.setContentsMargins(0, 4, 0, 0)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(4)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)

        docks = [
            dock
            for dock in self.qwin.findChildren(QDockWidget)
            if dock.windowTitle().strip()
            and dock.features() & DOCK_FLOATABLE
        ]
        docks.sort(key=lambda d: d.windowTitle().replace("&", "").casefold())

        for index, dock in enumerate(docks):
            title = dock.windowTitle().replace("&", "").strip()
            box = QCheckBox(title)
            box.setChecked(dock.isFloating())
            box.setToolTip("勾选后浮动，取消后停靠。")
            self._dock_boxes[dock] = box
            grid.addWidget(box, index // 2, index % 2)

        if not docks:
            empty = QLabel("未找到可浮动的面板。")
            empty.setObjectName("dmsSettingsPageHint")
            layout.addWidget(empty)
        else:
            layout.addLayout(grid)
        return card

    def _build_toolbox_size_row(self, layout):
        row = QHBoxLayout()
        row.setSpacing(8)

        row.addWidget(QLabel("宽度"))
        self._width_spin = QSpinBox()
        self._width_spin.setRange(48, 240)
        self._width_spin.setSingleStep(8)
        self._width_spin.setSuffix(" px")
        self._width_spin.setValue(
            read_int_setting(SETTING_TOOLBOX_WIDTH, DEFAULT_TOOLBOX_WIDTH)
        )
        self._width_spin.setToolTip("按图标单元格自动换算列数，最少一列。")
        row.addWidget(self._width_spin)

        row.addSpacing(12)
        row.addWidget(QLabel("图标"))
        self._icon_combo = QComboBox()
        for size in TOOLBOX_ICON_SIZES:
            self._icon_combo.addItem(f"{size} px", size)
        icon_size = read_int_setting(
            SETTING_TOOLBOX_ICON_SIZE, read_krita_icon_size()
        )
        index = self._icon_combo.findData(icon_size)
        self._icon_combo.setCurrentIndex(max(0, index))
        self._icon_combo.setToolTip(
            "使用 Krita 自带的有效尺寸；应用后会立即触发重排。"
        )
        row.addWidget(self._icon_combo)
        row.addStretch(1)

        layout.addLayout(row)

    def _apply_basic_preset(self):
        hidden = basic_sketch_hidden(self._tool_buttons)
        for box in self._tool_boxes:
            box.setChecked(box.property(TOOL_ID_PROPERTY) not in hidden)

    def _build_toolbox_card(self):
        card = QFrame()
        card.setObjectName("dmsSettingsCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 14, 16, 16)
        card_layout.setSpacing(10)

        card_layout.addWidget(self._group_title("工具栏布局"))
        card_layout.addWidget(
            self._page_hint(
                "调整宽度或直接输入像素值：宽度越大列数越多，最窄一列。"
                "图标大小应用后会立即重排工具栏；取消勾选工具即可隐藏。"
            )
        )
        self._build_toolbox_size_row(card_layout)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addStretch(1)

        show_all = QPushButton("全部显示")
        show_all.setObjectName("dmsShowAllTools")
        show_all.setAutoDefault(False)
        show_all.clicked.connect(lambda: self._set_all_tools(True))
        top.addWidget(show_all)

        hide_all = QPushButton("全部隐藏")
        hide_all.setObjectName("dmsHideAllTools")
        hide_all.setAutoDefault(False)
        hide_all.clicked.connect(lambda: self._set_all_tools(False))
        top.addWidget(hide_all)

        preset = QPushButton("DMS UI默认预设工具栏")
        preset.setObjectName("dmsToolboxPreset")
        preset.setAutoDefault(False)
        preset.setToolTip(
            f"恢复「{BASIC_SKETCH_PRESET_NAME}」，只保留常用的草稿与线稿工具。"
        )
        preset.clicked.connect(self._apply_basic_preset)
        top.addWidget(preset)

        card_layout.addLayout(top)

        self._tool_scroll = QScrollArea()
        self._tool_scroll.setObjectName("dmsToolScroll")
        self._tool_scroll.setWidgetResizable(True)
        self._tool_scroll.setFrameShape(NO_FRAME)
        self._tool_scroll.setHorizontalScrollBarPolicy(SCROLLBAR_AS_NEEDED)

        container = QWidget()
        container.setObjectName("dmsToolContainer")
        tool_layout = QVBoxLayout(container)
        tool_layout.setContentsMargins(4, 4, 4, 4)
        tool_layout.setSpacing(2)

        self._tool_grid = QGridLayout()
        self._tool_grid.setContentsMargins(0, 0, 0, 0)
        self._tool_grid.setHorizontalSpacing(20)
        self._tool_grid.setVerticalSpacing(2)
        self._tool_grid.setColumnStretch(0, 1)
        self._tool_grid.setColumnStretch(1, 1)

        hidden = read_hidden_tools()
        toolbox = find_toolbox(self.qwin)
        buttons = list(iter_tool_buttons(toolbox)) if toolbox is not None else []
        self._tool_buttons = buttons

        if buttons:
            for button in buttons:
                tool_id = button.objectName()
                box = QCheckBox(tool_label(button))
                box.setProperty(TOOL_ID_PROPERTY, tool_id)
                box.setIcon(button.icon())
                box.setIconSize(QSize(18, 18))
                # 允许在两列里收缩；完整名称仍可在 tooltip 里看到。
                box.setSizePolicy(SIZE_POLICY_IGNORED, SIZE_POLICY_PREFERRED)
                box.setMinimumWidth(0)
                box.setChecked(tool_id not in hidden)
                box.setToolTip(button.toolTip() or tool_id)
                box.toggled.connect(self._update_tool_count)
                self._tool_boxes.append(box)
        else:
            empty = QLabel(
                "未找到工具箱。请确认左侧 Toolbox 已打开，或重启 Krita 后再试。"
            )
            empty.setObjectName("dmsSettingsPageHint")
            tool_layout.addWidget(empty)

        self._relayout_tools(self._tool_boxes)
        tool_layout.addLayout(self._tool_grid)
        tool_layout.addStretch(1)
        self._tool_scroll.setWidget(container)
        card_layout.addWidget(self._tool_scroll, 1)

        self._tool_count = QLabel()
        self._tool_count.setObjectName("dmsSettingsPageHint")
        card_layout.addWidget(self._tool_count)

        self._update_tool_count()
        return card

    def _build_footer(self):
        row = QHBoxLayout()
        row.setSpacing(8)

        reset = QPushButton("恢复默认值")
        reset.setObjectName("dmsSettingsReset")
        reset.setAutoDefault(False)
        reset.clicked.connect(self._reset_current_page)
        row.addWidget(reset)
        row.addStretch(1)

        cancel = QPushButton("取消")
        cancel.setObjectName("dmsSettingsCancel")
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)

        ok = QPushButton("确定")
        ok.setObjectName("dmsSettingsOk")
        ok.setDefault(True)
        ok.setAutoDefault(True)
        ok.clicked.connect(self.accept)
        row.addWidget(ok)

        return row

    # ---- 小部件工厂 ----------------------------------------------------

    @staticmethod
    def _page_title(text):
        label = QLabel(text)
        label.setObjectName("dmsSettingsPageTitle")
        return label

    @staticmethod
    def _page_hint(text):
        label = QLabel(text)
        label.setObjectName("dmsSettingsPageHint")
        label.setWordWrap(True)
        return label

    @staticmethod
    def _group_title(text):
        label = QLabel(text)
        label.setObjectName("dmsSettingsGroupTitle")
        return label

    # ---- 交互 ----------------------------------------------------------

    def _on_nav_changed(self, row):
        if hasattr(self, "stack") and 0 <= row < self.stack.count():
            self.stack.setCurrentIndex(row)

    def _relayout_tools(self, boxes):
        """按当前筛选结果和窗口宽度重排，避免隐藏项留下空位。"""
        while self._tool_grid.count():
            self._tool_grid.takeAt(0)
        for column in range(2):
            self._tool_grid.setColumnStretch(
                column, 1 if column < self._columns else 0
            )
        for index, box in enumerate(boxes):
            self._tool_grid.addWidget(
                box, index // self._columns, index % self._columns
            )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not hasattr(self, "_tool_scroll"):
            return
        width = self._tool_scroll.viewport().width()
        columns = 1 if width and width < 520 else 2
        if columns != self._columns:
            self._columns = columns
            self._relayout_tools(self._tool_boxes)

    def _set_all_tools(self, checked):
        for box in self._tool_boxes:
            if not box.isHidden():
                box.setChecked(checked)

    def _update_tool_count(self, *_):
        total = len(self._tool_boxes)
        shown = sum(1 for box in self._tool_boxes if box.isChecked())
        self._tool_count.setText(f"{total} 个工具 · 已勾选 {shown} 个")

    def _reset_current_page(self):
        row = self.stack.currentIndex()
        if row == 0:
            for box in self._menu_boxes.values():
                box.setChecked(True)
            self._shortcut_box.setChecked(True)
            self._animation_box.setChecked(True)
        elif row == 1:
            self._width_spin.setValue(DEFAULT_TOOLBOX_WIDTH)
            index = self._icon_combo.findData(read_krita_icon_size())
            self._icon_combo.setCurrentIndex(max(0, index))
            self._apply_basic_preset()
        else:
            for box in self._dock_boxes.values():
                box.setChecked(False)

    # ---- 保存 ----------------------------------------------------------

    def accept(self):
        hidden = {
            box.property(TOOL_ID_PROPERTY)
            for box in self._tool_boxes
            if not box.isChecked()
        }
        # 工具箱没加载出来时不要写空集合，否则会把用户已保存的隐藏项清掉。
        if self._tool_boxes:
            write_hidden_tools(hidden)
            # 用户已经手动调整过，后续启动不要再套默认预设。
            write_bool_setting(SETTING_TOOLBOX_PRESET_APPLIED, True)
        write_int_setting(SETTING_TOOLBOX_WIDTH, self._width_spin.value())
        write_int_setting(
            SETTING_TOOLBOX_ICON_SIZE, self._icon_combo.currentData()
        )

        for dock, box in self._dock_boxes.items():
            dock.setFloating(box.isChecked())
        if self._dock_boxes:
            patch_dock_titles(self.qwin)

        for menu_name, box in self._menu_boxes.items():
            write_bool_setting(f"show_{menu_name}", box.isChecked())
        write_bool_setting(SETTING_HIDE_SHORTCUTS, self._shortcut_box.isChecked())
        write_bool_setting(SETTING_MENU_ANIMATION, self._animation_box.isChecked())

        for window in Krita.instance().windows():
            qwin = window.qwindow()
            apply_menu_visibility_settings(qwin)
            apply_menu_text_settings(qwin)

        self.extension.apply_toolbox_settings()

        animator = getattr(self.extension, "menu_animator", None)
        if animator is not None:
            animator.set_enabled(self._animation_box.isChecked())

        super().accept()
