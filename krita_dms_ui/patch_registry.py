"""补丁注册表：给每个窗口补丁一个名字和兼容层级。

兼容模式（Tier 1 及以上的私有控件补丁）可以在设置里关闭；单个补丁
抛错也只记录在自己的条目里，不影响同窗口后面的补丁。
"""


class PatchRegistry:
    def __init__(self, safe_mode=False):
        self._safe_mode = bool(safe_mode)
        self._patches = {}
        self._failures = {}

    @property
    def safe_mode(self):
        return self._safe_mode

    def set_safe_mode(self, safe_mode):
        self._safe_mode = bool(safe_mode)

    @property
    def failures(self):
        """最近一次失败信息；键是补丁名。"""
        return dict(self._failures)

    def register(self, name, tier, func):
        """注册补丁。tier 0 是纯 Qt 补丁，tier 1 是 Krita 私有控件补丁。"""
        if name in self._patches:
            raise ValueError(f"duplicate patch: {name}")
        self._patches[name] = (int(tier), func)

    def clear_failure(self, name):
        self._failures.pop(name, None)

    def run(self, name, *args, **kwargs):
        """执行一个补丁；兼容模式下跳过 tier > 0 的条目。"""
        try:
            tier, func = self._patches[name]
        except KeyError as error:
            raise KeyError(f"unknown patch: {name}") from error

        if self._safe_mode and tier > 0:
            return None

        try:
            result = func(*args, **kwargs)
        except Exception as error:  # noqa: BLE001 - 单个补丁不能拖垮 Krita
            self._failures[name] = str(error)
            print(f"[DMS UI] {name} 补丁失败：{error}")
            return None

        self._failures.pop(name, None)
        return result
