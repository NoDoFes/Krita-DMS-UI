# DMS Modern UI for Krita

[English](README.md) | 简体中文

用于配合 dank material shell + niri 环境下动态配色的一套 krita UI 插件。

主要作用是修改 krita 的 UI 样式：圆角、现代化、鼠标悬停高亮等。

拥有读取主题色彩的功能，配合 dank shell（mutagen）主题风味最佳。

## 为什么叫 DMS UI

项目名里的 **DMS** 指 **DankMaterialShell**，因这个插件全程是在 **niri + DankMaterialShell** 的桌面环境下开发和调整的，目标不是重做 Krita，而是尝试把 Krita 的界面、色彩和交互融入现代 Linux 桌面，让它在日常绘画工作流里不再像一个突兀的旧式应用。

## 起因

起初在 linux 上使用 krita 作画，发现 UI 在笔记本 + niri + dms 的环境下个人不是很满意。虽然有 Dank Shell 的主题可以让 krita 动态读取电脑壁纸主题色彩，但色彩上统一了，UI 却没有现代化、扁平化。于是基于一种 harmony 的动机，开始对 krita 的 UI 界面进行魔改。

我找到了 Style Sheet Loader、Krita-MorandiUI 和 Krita UI Redesign，却发现都不是特别满意：

- Style Sheet Loader 中可以读取样式，但是在每次启动 krita 都会造成一定延迟，观感不好。
- Krita UI Redesign 似乎无法在 krita 6.x 上运行。
- Krita-MorandiUI 中的配色无法实现 niri + dms 的动态读色。

遂便有了此项目 krita-DMS-UI；我使用了 Deepseek V4.1 Flash 和 MiniMax M4 帮我完成这些。

> 本人作画环境：Laptop、CachyOS + niri + dms、Krita 6.x、Wacom数位板。

当前版本：**1.14.2**

## 示例

主界面：

![主界面](krita_dms_ui/assets/examples/main.png)

菜单：

![菜单](krita_dms_ui/assets/examples/menu.png)

## 功能

- 全面现代化UI，菜单栏、工具栏、菜单、标签页、面板、输入框、滚动条统一圆角。
- 跟随 matugen / DankMaterialShell，动态配色支持，当然你需要选择matugen主题。
- 热重载配色，不用重启 Krita。
- 在上方添加了DMS UI工具箱，可以细调左侧工具栏，将其分组拆分，完全自定义不再臃肿。
- 动态化缩放的浮动提示。

## 功能清单

每条一句话的完整功能列表见 [UI_STYLE_GUIDE.md](UI_STYLE_GUIDE.md)。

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

点击菜单栏最右侧的 **DMS UI** 会直接打开单页设置窗口，界面和工具栏设置集中在一起：

- **界面**：显示 / 隐藏顶部菜单；隐藏菜单栏快捷键提示；开关菜单 / 下拉列表动画；开启「兼容模式」可停用依赖 Krita 私有控件类的补丁，同时保留全局 QSS 和调色板。
- **工具栏**：调整分组栏宽度；开关 DMS ToolKit；分组编辑器支持新建、删除、上移 / 下移分组，增删组内工具、指定默认工具，并以任意工具为底子创建分组。左侧栏单击使用默认工具，双击打开该组的纯图标紧凑工具选择窗口；选择工具会更新当前窗口的分组图标，但不会保存为新的默认值，保存的分组调整统一在设置页完成。分组栏会随 docker 的竖排/横排位置自动改变列数和行数；双击空白处可浮动 / 停靠。

窗口底部的「恢复默认值」会同时恢复界面和工具栏的默认值；点「确定」后统一写入 `kritarc` 并应用到所有窗口，点「取消」不保存。

换壁纸后颜色会自动刷新，不需要手动重载。

## 已知问题

- 主要是在 Krita 6.x / Linux 上试的，Krita 5 没充分测试。
- 非 KDE 桌面如果菜单出现黑角、丢阴影或动画残影，请开启「兼容模式」。
- 不要和 Krita-MorandiUI、Style Sheet Loader 等 UI 插件同时开。
- 有些 Krita 自己画的控件改不到，只能单独补（比如调整透明度和笔刷大小的箭头，用的是自己做的 SVG）。
- 热重载后颜色和 QSS 会立刻变，但部分 KDE 图标可能要重启 Krita。

## 来源与许可

- 本项目：[Krita-DMS-UI](https://github.com/NoDoFes/Krita-DMS-UI)
- 基于：[Krita-MorandiUI](https://github.com/LanRhyme/Krita-MorandiUI)
- MorandiUI 基于 2020 年的 **Krita UI Redesign**
  - 原作者：Kapyia、Pedro Reis
  - Copyright (C) 2020
  - GNU General Public License v3

- 工具箱分组与双击展开子工具的交互参考了 [scottpetrovic/krita-toolbox](https://github.com/scottpetrovic/krita-toolbox)，其上游是 [tubaca/ToolKit](https://github.com/tubaca/ToolKit)。

本项目也按 **GPL-3.0** 分发，见 [LICENSE](LICENSE)。本项目的实现离不开上面的项目作者，对他们实际感谢。