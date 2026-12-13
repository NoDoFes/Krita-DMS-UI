"""主题状态：原始调色板、改写后的选中态与语义色缓存。

插件会把 ``QPalette.Highlight`` 改写成 ``primary-container``，让 Krita 的
delegate 选中文字与 QSS 背景一致。这样一来调色板既是输入又是输出：
``Highlight`` 不能再反推主色，必须单独保存 matugen 注入的原始值。

本模块把这份状态收进一个对象，避免扩展入口、QSS 和窗口补丁各自维护
一份缓存。``ThemeState`` 只负责读取 / 派生 / 写回调色板，不安装过滤器，
也不触发窗口级补丁。
"""

from .qt_compat import COLOR_GROUP, COLOR_ROLE, QColor
from .styles import get_theme_colors


class ThemeState:
    """应用级主题状态，随 ``QApplication`` 的调色板变化更新。

    - ``primary``：matugen 注入的原始主色，独立于被插件改写的 Highlight
    - ``colors``：调色板派生出的 M3 语义 token，绘制路径频繁读取
    - ``applied_signature``：最近一次写回后的调色板签名，用于识别外部重放
    """

    def __init__(self, app):
        self.app = app
        self._primary = None
        self._applied_highlight = None
        self._colors_cache = None
        self._colors_cache_key = None
        self._applied_signature = None
        self._syncing = False

    @property
    def syncing(self):
        """是否正在写回调色板；此时 ``paletteChanged`` 不应触发重载。"""
        return self._syncing

    def colors(self):
        """当前调色板对应的语义色：QSS 与窗口补丁共用同一份。

        ``Highlight`` 会被插件改写为 ``primary-container``，所以主色必须
        来自单独的缓存。只有当调色板被 matugen / Krita 重新注入时
        （``Highlight`` 不再等于我们上次写入的值），才更新缓存。
        """
        if self.app is None:
            return None

        palette = self.app.palette()
        raw_highlight = QColor(palette.color(COLOR_ROLE.Highlight))
        if self._applied_highlight is None or raw_highlight != self._applied_highlight:
            self._primary = raw_highlight

        # 绘制路径（delegate / tooltip / 缩放浮层）会频繁取色，
        # 调色板没变就直接复用上一次的结果。
        key = (self.signature(palette), self._primary.name())
        if self._colors_cache is None or self._colors_cache_key != key:
            self._colors_cache = get_theme_colors(
                palette, COLOR_ROLE, primary=self._primary
            )
            self._colors_cache_key = key
        return dict(self._colors_cache)

    def signature(self, palette=None):
        """当前调色板的完整签名。

        必须包含 ``Highlight`` / ``HighlightedText``：Krita 用同一个
        ``.colors`` 重放主题时，``Window`` / ``WindowText`` / 主色都不会变，
        只有这两个角色被写回 matugen 原值。旧签名漏掉它们，导致重放被
        误判成「没有变化」而跳过修复。
        """
        if palette is None:
            if self.app is None:
                return ()
            palette = self.app.palette()
        return (
            palette.color(COLOR_ROLE.Window).name(),
            palette.color(COLOR_ROLE.WindowText).name(),
            palette.color(COLOR_ROLE.Highlight).name(),
            palette.color(COLOR_ROLE.HighlightedText).name(),
        )

    def has_external_change(self):
        """调色板是否在我们上次写入之后被外部重新注入。"""
        return self.signature() != self._applied_signature

    def sync_palette(self, colors):
        """把选中态同步到 QPalette。

        QSS 只负责画选中背景，文字颜色由 Qt / KDE 的 delegate 自己从
        调色板读取（例如 KPageListViewDelegate）。所以 ``Highlight`` /
        ``HighlightedText`` 必须与 QSS 的 ``primary-container`` 配色一致，
        否则会出现深色文字压在深色背景上。

        两参数版 ``setColor`` 会同时写入 Active / Inactive / Disabled 三组，
        窗口失焦时也不会退回成另一套颜色。
        """
        if self.app is None:
            return

        pal = self.app.palette()
        changed = False

        desired = (
            (COLOR_ROLE.Highlight, colors["PRIMARY_CONTAINER"]),
            (COLOR_ROLE.HighlightedText, colors["ON_PRIMARY_CONTAINER"]),
        )
        groups = (
            COLOR_GROUP.Active,
            COLOR_GROUP.Inactive,
            COLOR_GROUP.Disabled,
        )
        for role, value in desired:
            color = QColor(value)
            if any(pal.color(group, role) != color for group in groups):
                pal.setColor(role, color)  # 两参数版：一次写入三组
                changed = True

        # 记录我们写入的 Highlight，供 colors() 区分是否被外部重置
        self._applied_highlight = QColor(colors["PRIMARY_CONTAINER"])

        # 只保留原生 Disabled 前景：Krita / KColorScheme 已按
        # [ColorEffects:Disabled] 算好（淡向背景 + 压暗），
        # 这里再覆盖会把它提亮，和原生禁用态不一致。

        # 只在真正漂移时 setPalette，避免每次窗口创建都触发全局 repolish
        if changed:
            self._syncing = True
            try:
                self.app.setPalette(pal)
            finally:
                self._syncing = False

        # 写入完成后再记录签名，且包含选中态两个角色
        self._applied_signature = self.signature()
