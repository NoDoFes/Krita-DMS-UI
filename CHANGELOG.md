# 更新记录

## v1.0.3 - 2026-12-11
- 图层混合模式选择弹窗采用 M3 样式，统一中性悬停态并保留当前项选中强调色。
- 补充 UI 样式地图，说明插件覆盖与 Krita / Qt 原生行为的边界。

## v1.0.2 - 2026-12-09

- 工作区选择面板采用 Material You 圆角样式
- 顶部菜单栏弹出菜单及子菜单打开和关闭时不再渐入渐出，其他动画保持不变

## v1.0.1 - 2026-12-09

- 统一 NodeView 图层组层级引导线与勾选框的 M3 视觉样式

## v1.0 - 2026-11-13

- 版本号更新为 1.0
- README 统一标点与 Markdown 格式
- Manual 重写，去掉示例图片，内容更精简

## v0.1.2 - 2026-11-12

- 修复切换到非 Dank Shell 主题时崩溃
- 修复图层改名编辑器和原图层名错位 / 重影
- 热重载只处理用户目录的 matugen 配色，内置主题交给 Krita

安装：解压后把 `krita_dms_ui/` 和 `krita_dms_ui.desktop` 放到 Krita 的 `pykrita/` 目录，重启 Krita。

## v0.1.1 - 2026-11-12

- README / manual 增加两张界面示例图
- 示例图放进插件 `assets/examples/`，Manual 离线也能显示

## v0.1.0 - 2026-11-12

第一个整理过的版本。

- 全局 Material You 圆角、状态层、自绘勾选控件
- 跟随 Krita / matugen / DMS 调色板，支持深色 / 浅色
- 监听 `.colors` 热重载，换壁纸后不用重启
- 菜单、子菜单、右键菜单、ComboBox、tooltip 淡入淡出
- 菜单栏左对齐、SpinBox 箭头 SVG、欢迎页整理
- 补充来源说明和 GPL-3.0 许可证，插件管理器内置 manual.html

安装：解压后把 `krita_dms_ui/` 和 `krita_dms_ui.desktop` 放到 Krita 的 `pykrita/` 目录，重启 Krita。

已知问题见 README。
