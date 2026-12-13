"""跨模块共享的可变状态。

图层引导线颜色由 ``ensure_indicator_style()`` 写入，覆盖层绘制时读取；
单独放一个模块，避免拆包后 ``from ... import 变量`` 绑定旧值。
"""

branch_color = None
