# DMS Modern UI for Krita

用于配合 dank material shell + niri 环境下动态配色的一套 krita UI 插件。

主要作用是修改 krita 的 UI 样式：圆角、现代化、鼠标悬停高亮等。

拥有读取主题色彩的功能，配合 dank shell（mutagen）主题风味最佳。

## 为什么叫 DMS UI

项目名里的 **DMS** 指 **DankMaterialShell**。这个插件全程是在 **niri + DankMaterialShell** 的桌面环境下开发和调整的，目标不是重做 Krita，而是尝试把 Krita 的界面、色彩和交互融入现代 Linux 桌面，让它在日常绘画工作流里不再像一个突兀的旧式应用。

## 起因

起初在 linux 上使用 krita 作画，发现 UI 在笔记本 + niri + dms 的环境下个人不是很满意。虽然有 Dank Shell 的主题可以让 krita 动态读取电脑壁纸主题色彩，但色彩上统一了，UI 却没有现代化、扁平化。于是基于一种 harmony 的动机，开始对 krita 的 UI 界面进行魔改。

我找到了 Style Sheet Loader、Krita-MorandiUI 和 Krita UI Redesign，却发现都不是特别满意：

- Style Sheet Loader 中可以读取样式，但是在每次启动 krita 都会造成一定延迟，观感不好。
- Krita UI Redesign 似乎无法在 krita 6.x 上运行。
- Krita-MorandiUI 中的配色无法实现 niri + dms 的动态读色。

遂便有了此项目 krita-DMS-UI；我使用了大肥鱼 deepseek 帮我完成这些。

> 本人作画环境：Laptop、CachyOS + niri + dms、Krita 6.x、数位板作画习惯。

当前版本：**1.12.8**

> **分类工具栏**：首次启用后，左侧 Toolbar 会切换成 DMS ToolKit 分组栏——每个分组只显示一个代表图标，单击使用默认工具，双击在右侧打开现代工具选择窗口。在窗口里选择工具后，当前窗口的分组图标会立即切换成该工具；这个变化不会写入设置，打开新画布时仍按设置中的默认工具显示。分组栏会跟随 docker 位置自动竖排或横排：左右窄栏为单列，顶部/底部横栏按空间铺成多行多列。双击 DMS ToolKit 的空白处可在浮动 / 停靠之间切换；浮动后拖动窗口边缘改变宽高，分组栏会自动重排。全部工具按用途归入 9 个分组，不再隐藏任何工具；保存的分组、默认工具和组内工具只能在 **DMS UI → 设置 → 工具栏** 里增删调整。

## 项目关系

```text
Krita UI Redesign（2020，Kapyia & Pedro Reis）
        ↓
Krita-MorandiUI（LanRhyme）
        ↓
Krita-DMS-UI / DMS Modern UI（本项目）
```

本项目很大程度上参照了 [Krita-MorandiUI](https://github.com/LanRhyme/Krita-MorandiUI)；配色另外接的是 DankMaterialShell / matugen 的动态调色板（这是配色来源，不是上游项目）。三个 UI 项目都按 GPL-3.0 分发。

## 示例

主界面：

![主界面](krita_dms_ui/assets/examples/main.png)

菜单：

![菜单](krita_dms_ui/assets/examples/menu.png)

## 功能

- 从 Krita 的 `QPalette` 取色，跟随 matugen / DankMaterialShell，深色浅色都适配。
- 菜单栏、工具栏、菜单、标签页、面板、输入框、滚动条统一圆角。
- M3 状态层，勾选控件用 `QProxyStyle` 自绘。
- 菜单、子菜单、ComboBox、tooltip 淡入淡出，时长跟随 DMS。
- 换壁纸后监听 `.colors` 热重载配色，不用重启 Krita。
- 欢迎页整理，SpinBox 箭头换成 SVG 图标。
- 菜单栏右侧的 `DMS UI`：点击一次直接打开独立设置窗口，左侧导航分为**常规 / 工具栏 / 面板**三页，分别管理菜单、工具栏分组和面板浮动。
- Krita 原生「配置 Krita」窗口也纳入 M3：左侧导航不再横向滚动，去掉标题分隔线和标签栏底线，次级分组框改为圆角描边。
- 鼠标缩放的浮动提示改为 M3 圆角浮层；浮层和状态栏右下角的缩放数字会随滚轮缓动计数，四位数按纯数字显示（`4000.0`，不带千位逗号）。
- 笔刷预设、图案和渐变网格的悬停 / 选中改为 M3 圆角状态层；选中态保留 Krita 原代理的强调色叠色和边框，不再变成黑块。资源悬停解释窗口、全局 tooltip 和 `KisPopupButtonFrame` 弹窗统一为圆角面板，不再出现直角白框。
- 笔刷编辑器的左侧选项列表与右侧压感传感器列表统一为紧凑行高，外层使用 10px 圆角容器；分类标题、行高和复选框仍由 Krita 原生代理绘制，插件只补外框圆角与锁图标对齐；两个列表都关闭横向滚动条，长选项文字可直接完整显示。
- 工具栏页提供分组编辑器：可以新建 / 删除分组、上移 / 下移、给分组增删工具、指定默认工具，也可以以任意工具为底子新建分组；所有改动在点「确定」后写入 `kritarc`。
- **DMS ToolKit 分组工具栏**：默认按「变换 / 矢量与文本 / 绘制 / 填充与颜色 / 形状 / 选区 / 智能选区 / 参考与辅助 / 导航」分类，每组只显示一个默认工具图标；单击激活默认工具，双击在图标右侧打开纯图标紧凑选择窗口。选择组内工具后，当前窗口的分组图标会立即切换成该工具，但不会改写 `kritarc` 中的默认工具；打开新画布时仍按设置页保存的默认图标显示。默认工具和分组顺序只在设置页调整。分组栏会按 docker 当前宽高自动重排：左右窄栏保持单列，顶部/底部横栏向左铺开并自动分列，宽大的浮动面板也会使用多列网格。双击 DMS ToolKit 空白处可浮动 / 停靠；浮动后调整窗口宽高即可在横排和竖列之间切换。工具栏对所有画布使用同一套保存布局，不再使用「基础草稿与线稿」预设，也不再隐藏工具。
- 所有可浮动面板的重复标题栏在停靠时隐藏；浮动时改用 DMS 现代标题栏（圆角 surface 底、标题、停靠和关闭按钮），标题栏可拖动、双击可停靠，停靠/浮动也可在设置页「面板」列表或双击标签页切换。

## UI 样式地图

各界面哪些由 DMS UI 覆盖、哪些保留 Krita/Qt 原生绘制与行为，见 [UI_STYLE_GUIDE.md](UI_STYLE_GUIDE.md)。

## 安装

把 `krita_dms_ui/` 和 `krita_dms_ui.desktop` 放进 Krita 的 `pykrita/` 目录：

| 平台 | 路径 |
| :--- | :--- |
| Linux | `~/.local/share/krita/pykrita/` |
| Windows | `%APPDATA%\krita\pykrita\` |
| macOS | `~/Library/Application Support/Krita/pykrita/` |

Linux 从源码安装可以直接软链接：

```bash
git clone https://github.com/NoDoFes/Krita-DMS-UI.git
cd Krita-DMS-UI
mkdir -p ~/.local/share/krita/pykrita
ln -sfn "$PWD/krita_dms_ui" ~/.local/share/krita/pykrita/krita_dms_ui
ln -sfn "$PWD/krita_dms_ui.desktop" ~/.local/share/krita/pykrita/krita_dms_ui.desktop
```

然后打开 **设置 → 配置 Krita → Python 插件管理器**，勾选 **DMS Modern UI**，重启 Krita。

## 使用

点击菜单栏最右侧的 **DMS UI** 会直接打开设置窗口，默认进入**工具栏**页：

- **常规**：显示 / 隐藏顶部菜单；隐藏菜单栏快捷键提示；开关菜单 / 下拉列表动画。
- **工具栏**：调整分组栏宽度；开关 DMS ToolKit；分组编辑器支持新建、删除、上移 / 下移分组，增删组内工具、指定默认工具，并以任意工具为底子创建分组。左侧栏单击使用默认工具，双击打开该组的纯图标紧凑工具选择窗口；选择工具会更新当前窗口的分组图标，但不会保存为新的默认值，保存的分组调整统一在设置页完成。分组栏会随 docker 的竖排/横排位置自动改变列数和行数。
- **面板**：勾选让 docker 浮动，取消则停靠；也可以直接双击面板标签页切换。

窗口底部的「恢复默认值」只重置当前页；点「确定」后统一写入 `kritarc` 并应用到所有窗口，点「取消」不保存。

换壁纸后颜色会自动刷新，不需要手动重载。

## 已知问题

- 主要是在 Krita 6.x / Linux 上试的，Krita 5 没充分测试。
- 不要和 Krita-MorandiUI、Style Sheet Loader 等 UI 插件同时开。
- 有些 Krita 自己画的控件改不到，只能单独补（比如调整透明度和笔刷大小的箭头，用的是自己做的 SVG）。
- 热重载后颜色和 QSS 会立刻变，但部分 KDE 图标可能要重启 Krita。
- 菜单淡出是把菜单最后一帧盖在主窗口上做的，超出主窗口的部分会被裁掉。
- 勾选控件是 `QProxyStyle` 自绘的，切 Krita 样式后可能出现问题，还没完全验证。

## 来源与许可

- 本项目：[Krita-DMS-UI](https://github.com/NoDoFes/Krita-DMS-UI)
- 基于：[Krita-MorandiUI](https://github.com/LanRhyme/Krita-MorandiUI)
- MorandiUI 基于 2020 年的 **Krita UI Redesign**
  - 原作者：Kapyia、Pedro Reis
  - Copyright (C) 2020
  - GNU General Public License v3

本项目也按 **GPL-3.0** 分发，见 [LICENSE](LICENSE)。本项目的实现离不开上面的项目作者，对他们实际感谢。

### ToolKit / krita-toolbox 许可说明

工具箱分组与双击展开子工具的交互参考了 [scottpetrovic/krita-toolbox](https://github.com/scottpetrovic/krita-toolbox)，其上游是 [tubaca/ToolKit](https://github.com/tubaca/ToolKit)。

`krita-toolbox` 以 **GNU General Public License v3** 发布，与本项目的 GPL-3.0 许可证兼容。若后续直接复用或修改其源代码，本项目将：

- 保留原作者的版权声明、许可证文本和来源链接；
- 在修改过的文件中标注修改说明与日期；
- 继续以 **GPL-3.0** 分发整体作品，并提供对应源码；
- 不增加任何额外限制。

当前 DMS UI 仅参考其「分组 + 默认工具 + 子工具入口」的交互设计，尚未复制其源代码。若未来引入其代码，将同步更新本节和 [LICENSE](LICENSE)。
