# DMS UI 功能清单

一行一个功能，每条 20 字以内。只改界面与交互，不改绘画逻辑。

## 全局外观

- 菜单栏圆角与悬停高亮
- 工具栏圆角与选中态
- 菜单圆角、去原生黑边
- 提示气泡圆角化
- 输入框与下拉框圆角
- 数字框箭头随主题
- 滚动条统一窄样式
- 复选框单选自绘
- 面板与标签页扁平化
- 分隔线统一细描边

## 菜单与主题

- 顶部菜单可逐项隐藏
- 快捷键提示可隐藏
- 菜单弹出淡入动画
- 下拉与提示淡入
- 动效跟随 DMS 设置
- 换壁纸自动刷新配色
- 配色从系统调色板读取
- 图标颜色随主题渲染

## 面板与资源

- 图层整行悬停与选中
- 图层树引导线加粗
- 眼睛列跟随选中
- 隐藏图层选择列
- 图层重命名框对齐
- 混合模式弹窗分类
- 图层缩略图悬浮卡
- 笔刷锁图标居中
- 预设/图案/渐变网格
- 资源提示去掉白框
- 配置窗口 M3 化
- 欢迎页卡片化
- 工作区弹窗圆角
- 停靠标题自动隐藏
- 双击标签浮动/停靠
- 快捷键表格紧凑
- 笔刷编辑器紧凑列表

## 缩放

- 缩放浮层圆角化
- 缩放数字缓动计数
- 缩放数字无千分位

## DMS ToolKit

- 工具按用途分组
- 单击启用默认工具
- 双击展开组内工具
- 圆点标记子工具
- 分组栏自动重排
- 双击空白浮动/停靠
- 新建与删除分组
- 组内增删与排序
- 指定分组默认工具
- 以工具为底建组
- 可恢复原生工具箱
- 分组栏宽度可调

## 设置

- 单页集中设置
- 兼容模式关闭私有补丁
- 恢复默认值
- 确定后统一生效

## 仍由 Krita 控制

- 画布与绘画行为
- 工具、快捷键与动作
- 图层与资源数据
- 文件读写与配置
- 菜单动作与排列

## 实现入口

- 样式：[`styles.py`](krita_dms_ui/styles.py:16)
- 主题状态：[`theme_state.py`](krita_dms_ui/theme_state.py:16)
- 平台能力：[`platform_profile.py`](krita_dms_ui/platform_profile.py:1)
- 主题路径：[`theme_paths.py`](krita_dms_ui/theme_paths.py:1)
- 补丁注册：[`patch_registry.py`](krita_dms_ui/patch_registry.py:1)
- Krita 补丁：[`hacks/`](krita_dms_ui/hacks/__init__.py:1)
- 工具栏：[`toolkit_docker.py`](krita_dms_ui/toolkit_docker.py:1)
- 设置：[`settings_dialog.py`](krita_dms_ui/settings_dialog.py:1)
- 主题热载：[`theme_watcher.py`](krita_dms_ui/theme_watcher.py:1)
