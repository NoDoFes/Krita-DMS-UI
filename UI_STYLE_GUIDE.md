# UI 样式地图

这份地图区分 **DMS UI 覆盖的外观** 与 **仍由 Krita/Qt 原生控制的内容和行为**，方便定位后续修改点。它不是“所有控件都已重绘”的承诺：Krita 自绘的控件通常只能局部修补。

## 按区域查找

| 区域 | DMS UI 样式 | 仍由 Krita/Qt 原生控制 |
| --- | --- | --- |
| 菜单栏、工具栏、菜单、提示气泡、Dock/标签页、按钮 | 全局 M3 QSS：语义色、圆角、悬停/选中状态层；菜单使用独立的 surface 和菜单项间距。见 [`MODERN_QSS`](krita_dms_ui/styles.py:16)。 | 菜单动作、快捷键、排列和打开/关闭行为。 |
| DMS UI 设置窗口 | 独立 `QDialog`：左侧 `QListWidget` 分类、右侧 `QStackedWidget` 页面、卡片式分组、分组编辑器与底部操作按钮；沿用全局 QSS 的语义色与圆角。见 [`settings_dialog.py`](krita_dms_ui/settings_dialog.py:1) 与 [`styles.py`](krita_dms_ui/styles.py:327)。 | 设置项内容、`kritarc` 持久化和应用时机由插件自己的 `settings_ui.py` 控制；Krita 仍负责顶部菜单、Toolbox 和动画的实际行为。 |
| 图层缩略图悬浮预览（`NodeToolTip`） | 由 `MenuFilter` 按类名定向接管 paint：自绘 surface-high 圆角面板与 outline，标题左对齐，右侧键值两栏重排（标签按字距分摊、冒号与数值对齐、相对缩略图垂直居中）。见 [`patch_node_tooltips()`](krita_dms_ui/hacks.py:1410) 与 [`_style_node_tooltip_document()`](krita_dms_ui/hacks.py:1246)。 | 缩略图、图层属性内容和显示/隐藏时机仍由 Krita 的 `NodeToolTip` 生成；插件只改绘制与文字排版，且不套用普通 `QToolTip` 规则。 |
| 笔刷预设 / 图案 / 渐变网格、悬停解释与 `KisPopupButtonFrame` | 三类资源网格只对 `KisPresetChooser` / `KisPatternChooser` / `KisGradientChooser` 的 `ResourceItemview` 包一层代理，画 M3 圆角悬停层并裁出圆角；选中态把主题 `PRIMARY` 作为 `palette.highlight` 交回 Krita 原代理，保留其 `HardLight` 叠色和 4px 边框。资源网格的 `KoItemToolTip` 由 `MenuFilter` 接管 paint，画 10px 圆角面板并去掉原生白框；全局 `QToolTip` / `QTipLabel` 用 10px 圆角；`KisPopupButtonFrame` 去掉原生 Box 框，改为 12px 圆角 M3 面板。见 [`patch_preset_views()`](krita_dms_ui/hacks.py:769)、[`MenuFilter`](krita_dms_ui/hacks.py:1470) 与 [`styles.py`](krita_dms_ui/styles.py:71)。 | 预设缩略图、名称、标签、资源数据和选择逻辑；悬停提示内容、弹窗内容与弹出时机仍由 Krita / Qt 控制。工作区弹窗保留自己的专用面板样式，不套用通用 `KisPopupButtonFrame` 规则。 |
| 普通列表/树/配置页列表 | `QTreeView`、`QListView`、`QListWidget` 的通用背景、行圆角与选中/悬停颜色；配置对话框打开时继承应用调色板，左侧列表另有紧凑间距。见 [`styles.py`](krita_dms_ui/styles.py:114) 与 [`MenuFilter`](krita_dms_ui/hacks.py:1456)。 | 列表数据、排序、展开/折叠和大多数原生 delegate。图层 `NodeView` 的行角保持方角；活动图层的字重仍由 Krita 原生模型控制。 |
| Krita 原生配置窗口（`KPageDialog`） | 侧栏 `KPageListView` 去掉横向内边距并强制关闭横向滚动条；`KPageView` 左右列之间留 16px 间距；隐藏标题分隔线、关闭 `QTabBar` 的 Breeze 底线；`QGroupBox` 改为 10px 圆角描边，横向 padding 收紧以免撑大最小宽度。见 [`styles.py`](krita_dms_ui/styles.py:155) 与 [`inherit_app_palette()`](krita_dms_ui/hacks.py:106)。 | 页面注册、控件布局、配置项读写和 Krita 自己的设置页内容；插件只做 QSS 与运行时滚动条/间距修补，不改配置逻辑。 |
| 缩放浮层与缩放数字 | 用应用级事件过滤器识别 `KisFloatingMessage`，在 `Paint` 中直接绘制 12px 圆角 M3 浮层；浮层和 `KoZoomInput` 的百分比 `QLabel` 在文本变化后做 180ms ease-out 计数动画。数字统一用纯数字格式，四位数显示 `4000.0`，不保留 `QLocale` 的千位逗号。见 [`zoom_animator.py`](krita_dms_ui/zoom_animator.py:1)。 | 缩放值、滚轮/快捷键行为和浮层显示时机仍由 Krita 的 `KisZoomManager` / `KisFloatingMessage` / `KoZoomInput` 控制；插件只做视觉与数字缓动。 |
| 输入框与普通下拉框 | 全局控件 QSS 管理底色、边框、焦点和弹出列表；语义色由当前 `QPalette` 转成 token。见 [`styles.py`](krita_dms_ui/styles.py:207) 与 [`get_theme_colors()`](krita_dms_ui/styles.py:436)。 | 下拉选项、编辑逻辑及未单独修补的控件绘制。 |
| 混合模式弹窗（图层面板、工具栏、图层属性与图层样式） | 只对 `KisCompositeOpComboBox` 弹窗局部套 M3 面板、列表行与分类标题；悬停统一用中性 `ACTIVE_BG` + `TEXT`，未悬停的当前项才用 `PRIMARY_CONTAINER`。view、viewport 和绘制选项都会归一为常规字重；面板最多显示 14 项。入口见 [`MenuFilter`](krita_dms_ui/hacks.py:1456)，绘制见 [`_CompositeCategoryDelegate`](krita_dms_ui/hacks.py:998)。 | 模式名称、收藏勾选、警告图标、禁用状态、分类折叠和键盘/鼠标选择仍交给 Krita 的 model 与原 delegate；wrapper 只接管分类标题和字重。 |
| 图层样式效果列表 / 样式库列表 | 通过通用列表、下拉框和勾选控件规则获得 M3 外观；没有替换它们的模型或业务逻辑。 | 效果种类、样式数据、复选状态及对话框布局。 |
| 欢迎页 | 最近文件、社区链接和开始创作按钮使用局部 M3 行/卡片样式。见 [`patch_welcome_page()`](krita_dms_ui/hacks.py:273)。 | 链接文字、URL 和图标仍从 Krita 控件读取；整行按钮由插件创建并接管点击。原控件只隐藏保留，以便 Krita 更新图标和翻译。 |
| 工作区选择弹窗 | 局部 M3 圆角面板和列表状态层，避免影响其他 `KisPopupButtonFrame`。见 [`_style_workspace_chooser()`](krita_dms_ui/hacks.py:609)。 | 工作区名称、资源数据、按钮及选择/保存逻辑。 |
| 图层重命名 / 画布角度框 | 重命名框局部调整底色、描边和文字内边距，并给树分支加引导线覆盖层；角度框只收紧 padding，SpinBox 箭头由 SVG 按主题着色。见 [`patch_layer_editor()`](krita_dms_ui/hacks.py:891)、[`patch_angle_spinbox()`](krita_dms_ui/hacks.py:921)、[`styles.py`](krita_dms_ui/styles.py:272) 和 [`icons.py`](krita_dms_ui/icons.py:67)。 | 图层行内容、选择模型、角度值和编辑行为仍由 Krita 控制。 |
| 左侧工具栏（DMS ToolKit / Toolbox docker） | 每个分组只显示一个默认工具图标，右下角圆点徽标提示还有子工具；选中时徽标使用高对比外圈 + 主题强调色内圈，避免与圆角选中底色混在一起。单击使用默认工具，双击在右侧打开纯图标紧凑 M3 工具选择窗口。选择组内工具后，当前窗口的分组图标会立即切换成该工具；这个显示状态不写回设置，新画布仍使用设置页保存的默认图标。分组栏会按 docker 当前宽高自动重排：左右窄栏为单列，顶部 / 底部横栏向左铺开并自动分列，宽大的浮动面板使用多列网格。设置页提供分组编辑器：新建 / 删除 / 排序分组、增删工具、指定默认工具，以及以工具为底子建组。见 [`toolkit_docker.py`](krita_dms_ui/toolkit_docker.py:1) 与 [`settings_dialog.py`](krita_dms_ui/settings_dialog.py:1)。 | 工具动作和图标仍由 Krita 原生 `KoToolBox` 提供；插件只做分组、选择和展示，初始图标固定取设置中的默认工具，不跟随单个文档的工具显隐状态。关闭开关可恢复原生 Toolbox。 |
| 浮动 docker 标题栏 | 停靠时隐藏重复标题；浮动时切换为 [`DMSDockTitleBar`](krita_dms_ui/hacks.py:1475)：surface-container-high 底、圆角顶边、标题和停靠 / 关闭按钮。标题栏可拖动，双击停靠。见 [`patch_dock_titles()`](krita_dms_ui/hacks.py:1596)。 | 面板内容、停靠区域和浮动状态仍由 Krita 的 `QDockWidget` 管理；插件只替换浮动时的标题栏外观。 |
| 复选框、单选框 | `IndicatorStyle` 自绘 M3 指示器；文字与间距仍由全局 QSS 管理。见 [`IndicatorStyle`](krita_dms_ui/hacks.py:1763)。 | 勾选状态、信号和表单逻辑。 |
| 滚动条与弹出动画 | 滚动条使用全局 QSS；菜单、ComboBox 弹窗和普通 `QLabel` tooltip 的淡入由 [`MenuAnimator`](krita_dms_ui/menu_animation.py:296) 管理。 | 滚动内容和弹窗交互；动画受 DMS 动效设置约束。`NodeToolTip` 是 Krita 自绘的 `QFrame`，不走这条 tooltip 动画规则。 |

## 有意保留的原生区域

- 画布、绘画工具行为、面板内容和 Krita 的模型数据不由本插件重做。
- 图层面板的活动图层字重由 Krita 原生模型提供，用于区分当前活动层；混合模式弹窗的常规字重补丁不会覆盖它。
- 画笔预设等复用 `KisCategorizedListView` 的界面不会套用混合模式专用 delegate；专用补丁按宿主 `KisCompositeOpComboBox` 限定范围。
- 对于 Krita 自己绘制、QSS 无法触达的控件，只在有明确需求时做局部补丁；例如工作区列表和混合模式分类标题。

## 修改约定

1. 标准 Qt 控件优先改 [`MODERN_QSS`](krita_dms_ui/styles.py:16)，用 [`get_theme_colors()`](krita_dms_ui/styles.py:436) 提供的语义 token，不在 QSS 中写死颜色。
2. 只有 QSS 无法控制的 Krita 自绘部分才在 [`hacks.py`](krita_dms_ui/hacks.py:1) 增加局部补丁；按宿主控件或 object name 收窄范围，并保留原 delegate 负责的内容与交互。
3. 如果新增局部覆盖、或某区域刻意保留原生外观，请同步更新上表，写清楚“改了什么”和“仍由谁控制”。

### 字体与字重

- 混合模式弹窗在显示时显式归一 view 与 viewport 的字体；wrapper delegate 会复制 `QStyleOptionViewItem`、归一字重并更新 `fontMetrics` 后再调用 Krita 原 delegate。条目绘制使用 option 的字体，`QAbstractItemView::item { font-weight: ... }` 不能可靠覆盖它。
- 图层 `NodeView` 的活动图层字重是 Krita 原生状态提示，不属于混合模式弹窗的样式覆盖。
