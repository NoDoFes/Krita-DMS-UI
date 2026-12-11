"""DMS UI 设置窗口。

把原来散在 ``DMS UI`` 菜单里的开关收进一个独立窗口：左侧分类，
右侧页面，底部「恢复默认值 / 取消 / 确定」，与 Krita 自己的配置
对话框保持同样的信息层级。
"""

from krita import Krita

from .hacks import patch_dock_titles
from .qt_compat import (
    DOCK_FLOATABLE,
    NO_FRAME,
    SCROLLBAR_AS_NEEDED,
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
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSize,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
    Qt,
)
from .settings_ui import (
    DEFAULT_TOOLBOX_WIDTH,
    MENU_NAMES,
    SETTING_HIDE_SHORTCUTS,
    SETTING_MENU_ANIMATION,
    SETTING_TOOLBOX_WIDTH,
    SETTING_TOOLKIT_ENABLED,
    apply_menu_text_settings,
    apply_menu_visibility_settings,
    read_bool_setting,
    read_int_setting,
    write_bool_setting,
    write_int_setting,
)
from .toolbox_tools import find_toolbox, iter_tool_buttons, tool_label
from .toolkit_docker import (
    default_groups,
    load_groups,
    new_group_id,
    normalize_groups,
    save_groups,
)

_USER_ROLE = Qt.ItemDataRole.UserRole if hasattr(Qt, "ItemDataRole") else Qt.UserRole
_ACCEPTED = (
    QDialog.DialogCode.Accepted
    if hasattr(QDialog, "DialogCode")
    else QDialog.Accepted
)
_YES_BUTTON = (
    QMessageBox.StandardButton.Yes
    if hasattr(QMessageBox, "StandardButton")
    else QMessageBox.Yes
)


def _themed_icon(name, fallback=None):
    icon = QIcon.fromTheme(name)
    if icon.isNull() and fallback:
        icon = QIcon.fromTheme(fallback)
    return icon


class NewGroupDialog(QDialog):
    """新建分组：可以建空白组，也可以以某个工具为底子建组。"""

    def __init__(self, buttons, parent=None):
        super().__init__(parent)
        self.group_name = "新分组"
        self.base_tool = ""
        self._buttons = buttons

        self.setObjectName("dmsNewGroupDialog")
        self.setWindowTitle("新建分组")
        self.setModal(True)
        self.resize(440, 220)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)

        title = QLabel("新建分组")
        title.setObjectName("dmsSettingsGroupTitle")
        layout.addWidget(title)

        hint = QLabel("新分组会出现在左侧工具栏。选择底子工具后，该工具会从原分组移入新组。")
        hint.setObjectName("dmsSettingsPageHint")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        form = QGridLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(10)
        form.setColumnStretch(1, 1)

        form.addWidget(QLabel("组名"), 0, 0)
        self._name_edit = QLineEdit("新分组")
        self._name_edit.setPlaceholderText("例如：上色")
        form.addWidget(self._name_edit, 0, 1)

        form.addWidget(QLabel("底子工具"), 1, 0)
        self._base_combo = QComboBox()
        self._base_combo.setIconSize(QSize(18, 18))
        self._base_combo.addItem("（空白组）", "")
        for button in buttons:
            self._base_combo.addItem(
                button.icon(), tool_label(button), button.objectName()
            )
        form.addWidget(self._base_combo, 1, 1)
        layout.addLayout(form)

        layout.addStretch(1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        cancel = QPushButton("取消")
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        footer.addWidget(cancel)
        create = QPushButton("创建")
        create.setDefault(True)
        create.clicked.connect(self.accept)
        footer.addWidget(create)
        layout.addLayout(footer)

        self._base_combo.currentIndexChanged.connect(self._on_base_changed)

    def _on_base_changed(self, _index):
        tool_id = self._base_combo.currentData()
        current = self._name_edit.text().strip()
        if not tool_id or current not in ("", "新分组"):
            return
        label = self._base_combo.currentText()
        self._name_edit.setText(f"{label}组")

    def accept(self):
        self.group_name = self._name_edit.text().strip() or "新分组"
        self.base_tool = str(self._base_combo.currentData() or "")
        super().accept()


class DMSSettingsDialog(QDialog):
    """DMS UI 的设置窗口。"""

    def __init__(self, qwin, extension, page=1):
        super().__init__(qwin)
        self.qwin = qwin
        self.extension = extension
        self._tool_buttons = []
        self._button_by_id = {}
        self._groups = []
        self._current_group_id = None
        self._loading_group = False
        self._menu_boxes = {}
        self._dock_boxes = {}
        self._initial_page = max(0, min(page, 2))

        self.setObjectName("dmsSettingsDialog")
        self.setWindowTitle("DMS UI 设置")
        self.setAttribute(WA_DELETE_ON_CLOSE, True)
        self.resize(960, 760)
        self.setMinimumSize(780, 600)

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
                "左侧栏只显示每个分组的代表图标：单击使用默认工具，"
                "双击在工具栏右侧打开工具选择窗口。"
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
        self._width_spin.setRange(40, 200)
        self._width_spin.setSingleStep(8)
        self._width_spin.setSuffix(" px")
        self._width_spin.setValue(
            read_int_setting(SETTING_TOOLBOX_WIDTH, DEFAULT_TOOLBOX_WIDTH)
        )
        self._width_spin.setToolTip("分组栏的单列宽度；默认 56 px 更紧凑。")
        row.addWidget(self._width_spin)

        row.addStretch(1)

        layout.addLayout(row)

    def _build_toolbox_card(self):
        card = QFrame()
        card.setObjectName("dmsSettingsCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 14, 16, 16)
        card_layout.setSpacing(10)

        card_layout.addWidget(self._group_title("工具栏布局"))
        card_layout.addWidget(
            self._page_hint(
                "按用途管理全部分组；选择左侧分组后，在右侧增删工具、指定默认工具。"
            )
        )
        self._build_toolbox_size_row(card_layout)

        self._toolkit_box = QCheckBox("使用 DMS ToolKit 分组工具栏")
        self._toolkit_box.setChecked(
            read_bool_setting(SETTING_TOOLKIT_ENABLED, default=True)
        )
        self._toolkit_box.setToolTip(
            "开启后左栏显示 DMS 分组工具栏；关闭则恢复 Krita 原生 Toolbox。"
        )
        card_layout.addWidget(self._toolkit_box)

        toolbox = find_toolbox(self.qwin)
        self._tool_buttons = (
            list(iter_tool_buttons(toolbox)) if toolbox is not None else []
        )
        self._button_by_id = {
            button.objectName(): button for button in self._tool_buttons
        }

        if self._tool_buttons:
            self._groups = load_groups(self._tool_buttons)
            card_layout.addWidget(self._build_group_editor(), 1)
        else:
            self._groups = []
            empty = QLabel(
                "未找到工具箱。请确认左侧 Toolbox 已打开，或重启 Krita 后再试。"
            )
            empty.setObjectName("dmsSettingsPageHint")
            card_layout.addWidget(empty)
            card_layout.addStretch(1)
        return card

    def _build_group_editor(self):
        editor = QWidget()
        editor.setObjectName("dmsGroupEditor")
        row = QHBoxLayout(editor)
        row.setContentsMargins(0, 2, 0, 0)
        row.setSpacing(12)

        # ---- 左侧：分组列表 ----
        left = QFrame()
        left.setObjectName("dmsGroupColumn")
        left.setFixedWidth(230)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(10, 10, 10, 10)
        left_layout.setSpacing(8)

        left_layout.addWidget(self._group_title("分组"))

        self._group_list = QListWidget()
        self._group_list.setObjectName("dmsGroupList")
        self._group_list.setIconSize(QSize(20, 20))
        self._group_list.setMinimumHeight(190)
        self._group_list.currentItemChanged.connect(self._on_group_selected)
        left_layout.addWidget(self._group_list, 1)

        group_actions = QHBoxLayout()
        group_actions.setSpacing(6)
        self._new_group_button = QPushButton("新建")
        self._new_group_button.setAutoDefault(False)
        self._new_group_button.clicked.connect(self._create_group)
        group_actions.addWidget(self._new_group_button)

        self._delete_group_button = QPushButton("删除")
        self._delete_group_button.setAutoDefault(False)
        self._delete_group_button.clicked.connect(self._delete_group)
        group_actions.addWidget(self._delete_group_button)
        left_layout.addLayout(group_actions)

        order_actions = QHBoxLayout()
        order_actions.setSpacing(6)
        self._up_group_button = QPushButton("上移")
        self._up_group_button.setAutoDefault(False)
        self._up_group_button.clicked.connect(lambda: self._move_group(-1))
        order_actions.addWidget(self._up_group_button)

        self._down_group_button = QPushButton("下移")
        self._down_group_button.setAutoDefault(False)
        self._down_group_button.clicked.connect(lambda: self._move_group(1))
        order_actions.addWidget(self._down_group_button)
        left_layout.addLayout(order_actions)

        row.addWidget(left, 0)

        # ---- 右侧：当前分组详情 ----
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(8)

        detail = QGridLayout()
        detail.setHorizontalSpacing(10)
        detail.setVerticalSpacing(8)
        detail.setColumnStretch(1, 1)

        detail.addWidget(QLabel("组名"), 0, 0)
        self._group_name = QLineEdit()
        self._group_name.setPlaceholderText("分组名称")
        self._group_name.textEdited.connect(self._on_group_name_edited)
        detail.addWidget(self._group_name, 0, 1)

        detail.addWidget(QLabel("默认工具"), 1, 0)
        self._default_combo = QComboBox()
        self._default_combo.setIconSize(QSize(18, 18))
        self._default_combo.currentIndexChanged.connect(
            self._on_default_changed
        )
        detail.addWidget(self._default_combo, 1, 1)
        right_layout.addLayout(detail)

        right_layout.addWidget(
            self._page_hint(
                "默认工具决定左侧栏的代表图标；双击组内工具可直接设为默认。"
            )
        )

        lists = QHBoxLayout()
        lists.setSpacing(10)

        current_box = QVBoxLayout()
        current_box.setSpacing(6)
        current_box.addWidget(self._group_title("组内工具"))
        self._group_tools = QListWidget()
        self._group_tools.setObjectName("dmsGroupToolList")
        self._group_tools.setIconSize(QSize(18, 18))
        self._group_tools.setMinimumHeight(160)
        self._group_tools.itemDoubleClicked.connect(
            lambda _item: self._move_selected_out()
        )
        self._group_tools.itemSelectionChanged.connect(
            self._update_move_buttons
        )
        current_box.addWidget(self._group_tools, 1)

        self._remove_tool_button = QPushButton("移出组")
        self._remove_tool_button.setAutoDefault(False)
        self._remove_tool_button.setToolTip(
            "把选中的工具移到「其他」分组，它仍会保留在左侧工具栏。"
        )
        self._remove_tool_button.clicked.connect(self._move_selected_out)
        current_box.addWidget(self._remove_tool_button)
        lists.addLayout(current_box, 1)

        pool_box = QVBoxLayout()
        pool_box.setSpacing(6)
        pool_box.addWidget(self._group_title("其他工具"))
        self._pool_tools = QListWidget()
        self._pool_tools.setObjectName("dmsGroupToolPool")
        self._pool_tools.setIconSize(QSize(18, 18))
        self._pool_tools.setMinimumHeight(160)
        self._pool_tools.itemDoubleClicked.connect(
            lambda _item: self._move_selected_in()
        )
        self._pool_tools.itemSelectionChanged.connect(
            self._update_move_buttons
        )
        pool_box.addWidget(self._pool_tools, 1)

        self._add_tool_button = QPushButton("加入组")
        self._add_tool_button.setAutoDefault(False)
        self._add_tool_button.setToolTip(
            "把选中的工具移入当前分组；它原本所在的分组会同步更新。"
        )
        self._add_tool_button.clicked.connect(self._move_selected_in)
        pool_box.addWidget(self._add_tool_button)
        lists.addLayout(pool_box, 1)

        right_layout.addLayout(lists, 1)
        right_layout.addWidget(
            self._page_hint(
                "每个工具只属于一个分组；空分组保存时移除，未归组工具自动放入「其他」。"
            )
        )

        row.addWidget(right, 1)

        self._refresh_group_list()
        return editor

    # ---- 分组编辑 ------------------------------------------------------

    def _current_group(self):
        gid = self._current_group_id
        return next((group for group in self._groups if group["id"] == gid), None)

    def _group_icon(self, group):
        button = self._button_by_id.get(group.get("default"))
        return button.icon() if button is not None else QIcon()

    @staticmethod
    def _group_text(group):
        name = group.get("name") or "未命名组"
        return f"{name}  ·  {len(group.get('tools', []))}"

    def _refresh_group_list(self, select_id=None):
        target = select_id or self._current_group_id
        ids = {group["id"] for group in self._groups}
        if target not in ids:
            target = self._groups[0]["id"] if self._groups else None

        self._group_list.blockSignals(True)
        self._group_list.clear()
        for group in self._groups:
            item = QListWidgetItem(self._group_icon(group), self._group_text(group))
            item.setData(_USER_ROLE, group["id"])
            item.setToolTip(
                f"{group.get('name') or '未命名组'} · {len(group.get('tools', []))} 个工具"
            )
            self._group_list.addItem(item)
            if group["id"] == target:
                self._group_list.setCurrentItem(item)
        if self._group_list.currentItem() is None and self._group_list.count():
            self._group_list.setCurrentRow(0)
            target = self._group_list.currentItem().data(_USER_ROLE)
        self._group_list.blockSignals(False)

        self._current_group_id = target
        self._refresh_group_detail()
        self._update_move_buttons()

    def _refresh_group_detail(self):
        group = self._current_group()
        self._loading_group = True
        try:
            self._group_name.setEnabled(group is not None)
            self._default_combo.setEnabled(group is not None)
            self._group_tools.clear()
            self._pool_tools.clear()
            self._default_combo.clear()

            if group is None:
                self._group_name.setText("")
                return

            self._group_name.setText(group.get("name") or "未命名组")
            for tool_id in group.get("tools", []):
                button = self._button_by_id.get(tool_id)
                self._default_combo.addItem(
                    button.icon() if button is not None else QIcon(),
                    tool_label(button) if button is not None else tool_id,
                    tool_id,
                )
            index = self._default_combo.findData(group.get("default"))
            if index >= 0:
                self._default_combo.setCurrentIndex(index)

            assigned = set(group.get("tools", []))
            for tool_id in group.get("tools", []):
                self._group_tools.addItem(self._tool_item(tool_id))
            for button in self._tool_buttons:
                tool_id = button.objectName()
                if tool_id not in assigned:
                    self._pool_tools.addItem(self._tool_item(tool_id))
        finally:
            self._loading_group = False
        self._update_move_buttons()

    def _tool_item(self, tool_id):
        button = self._button_by_id.get(tool_id)
        icon = button.icon() if button is not None else QIcon()
        text = tool_label(button) if button is not None else tool_id
        item = QListWidgetItem(icon, text)
        item.setData(_USER_ROLE, tool_id)
        if button is not None:
            item.setToolTip(button.toolTip() or text)
        return item

    def _update_current_item(self):
        item = self._group_list.currentItem()
        group = self._current_group()
        if item is None or group is None:
            return
        item.setText(self._group_text(group))
        item.setIcon(self._group_icon(group))
        item.setToolTip(
            f"{group.get('name') or '未命名组'} · {len(group.get('tools', []))} 个工具"
        )

    def _update_move_buttons(self, *_):
        group = self._current_group()
        row = self._group_list.currentRow()
        self._add_tool_button.setEnabled(
            group is not None and self._pool_tools.currentItem() is not None
        )
        self._remove_tool_button.setEnabled(
            group is not None
            and group.get("id") != "other"
            and self._group_tools.currentItem() is not None
        )
        self._delete_group_button.setEnabled(
            group is not None and len(self._groups) > 1
        )
        self._up_group_button.setEnabled(row > 0)
        self._down_group_button.setEnabled(
            0 <= row < len(self._groups) - 1
        )

    def _on_group_selected(self, current, _previous):
        if current is None:
            return
        self._current_group_id = current.data(_USER_ROLE)
        self._refresh_group_detail()

    def _on_group_name_edited(self, text):
        group = self._current_group()
        if group is None:
            return
        group["name"] = text.strip() or "未命名组"
        self._update_current_item()

    def _on_default_changed(self, index):
        if self._loading_group:
            return
        group = self._current_group()
        if group is None or index < 0:
            return
        tool_id = self._default_combo.itemData(index)
        if tool_id:
            group["default"] = str(tool_id)
            self._update_current_item()

    def _detach_tool(self, tool_id):
        for group in self._groups:
            if tool_id in group.get("tools", []):
                group["tools"].remove(tool_id)
                if group.get("default") == tool_id:
                    group["default"] = (
                        group["tools"][0] if group["tools"] else ""
                    )

    def _assign_tool(self, tool_id, target):
        if target is None:
            return
        if target.get("id") == self._current_group_id and tool_id in target.get(
            "tools", []
        ):
            return
        self._detach_tool(tool_id)
        if tool_id not in target["tools"]:
            target["tools"].append(tool_id)
        if not target.get("default"):
            target["default"] = tool_id

    def _fallback_group(self, exclude_id):
        for group in self._groups:
            if group["id"] != exclude_id and group["id"] == "other":
                return group
        for group in self._groups:
            if group["id"] != exclude_id:
                return group
        group = {
            "id": new_group_id(self._groups),
            "name": "其他",
            "default": "",
            "tools": [],
        }
        self._groups.append(group)
        return group

    def _move_selected_in(self):
        item = self._pool_tools.currentItem()
        group = self._current_group()
        if item is None or group is None:
            return
        self._assign_tool(str(item.data(_USER_ROLE)), group)
        self._refresh_group_list(self._current_group_id)

    def _move_selected_out(self):
        item = self._group_tools.currentItem()
        group = self._current_group()
        if item is None or group is None or group.get("id") == "other":
            return
        target = self._fallback_group(group["id"])
        self._assign_tool(str(item.data(_USER_ROLE)), target)
        self._refresh_group_list(self._current_group_id)

    def _create_group(self):
        dialog = NewGroupDialog(self._tool_buttons, self)
        if dialog.exec() != _ACCEPTED:
            return
        group = {
            "id": new_group_id(self._groups),
            "name": dialog.group_name,
            "default": "",
            "tools": [],
        }
        if dialog.base_tool:
            self._detach_tool(dialog.base_tool)
            group["tools"].append(dialog.base_tool)
            group["default"] = dialog.base_tool
        self._groups.append(group)
        self._refresh_group_list(group["id"])

    def _delete_group(self):
        group = self._current_group()
        if group is None:
            return
        if len(self._groups) <= 1:
            QMessageBox.information(
                self, "删除分组", "至少需要保留一个分组。"
            )
            return
        target = self._fallback_group(group["id"])
        count = len(group.get("tools", []))
        answer = QMessageBox.question(
            self,
            "删除分组",
            f"确定删除「{group.get('name') or '未命名组'}」吗？\n"
            f"组内 {count} 个工具会移动到「{target.get('name') or '其他'}」分组。",
        )
        if answer != _YES_BUTTON:
            return
        for tool_id in group.get("tools", []):
            if tool_id not in target["tools"]:
                target["tools"].append(tool_id)
        if not target.get("default") and target["tools"]:
            target["default"] = target["tools"][0]
        self._groups.remove(group)
        self._refresh_group_list(target["id"])

    def _move_group(self, delta):
        row = self._group_list.currentRow()
        destination = row + delta
        if row < 0 or not (0 <= destination < len(self._groups)):
            return
        group = self._groups.pop(row)
        self._groups.insert(destination, group)
        self._refresh_group_list(group["id"])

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

    # ---- 交互 ----------------------------------------------------------

    def _on_nav_changed(self, row):
        if hasattr(self, "stack") and 0 <= row < self.stack.count():
            self.stack.setCurrentIndex(row)

    def _reset_current_page(self):
        row = self.stack.currentIndex()
        if row == 0:
            for box in self._menu_boxes.values():
                box.setChecked(True)
            self._shortcut_box.setChecked(True)
            self._animation_box.setChecked(True)
        elif row == 1:
            self._width_spin.setValue(DEFAULT_TOOLBOX_WIDTH)
            self._toolkit_box.setChecked(True)
            if self._tool_buttons:
                self._groups = default_groups(self._tool_buttons)
                self._current_group_id = None
                self._refresh_group_list()
        else:
            for box in self._dock_boxes.values():
                box.setChecked(False)

    # ---- 保存 ----------------------------------------------------------

    def accept(self):
        write_int_setting(SETTING_TOOLBOX_WIDTH, self._width_spin.value())
        write_bool_setting(SETTING_TOOLKIT_ENABLED, self._toolkit_box.isChecked())

        if self._tool_buttons and self._groups:
            groups = normalize_groups(self._groups, self._tool_buttons)
            save_groups(groups)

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
        reload_toolkit = getattr(self.extension, "reload_toolkit", None)
        if reload_toolkit is not None:
            reload_toolkit()

        animator = getattr(self.extension, "menu_animator", None)
        if animator is not None:
            animator.set_enabled(self._animation_box.isChecked())

        super().accept()
