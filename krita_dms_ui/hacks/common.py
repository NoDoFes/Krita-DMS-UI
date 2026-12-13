"""共享的小工具：调色板同步、控件 key、样式写入与 qRound。"""



from ..qt_compat import (
    COLOR_ROLE,
    HLINE,
    SCROLLBAR_ALWAYS_OFF,
    QApplication,
    QFrame,
    QListView,
    QTabBar,
    QWidget,
    sip,
)


def inherit_app_palette(widget, app=None):
    """把当前应用调色板套到 KPageDialog（配置对话框）上。

    Krita 的画布窗口会用 ``.colors`` 重新构建一份调色板，并可能通过
    ``setPalette()`` 快照到父窗口。QDialog 默认从父窗口继承调色板，
    于是会拿到 matugen 原始的 ``HighlightedText``（深蓝），而 QSS 画的
    选中背景仍是 ``primary-container``，对比度约 1:1。

    QSS 无法覆盖 KDE delegate 的文字色，所以在对话框显示时显式套用
    ``qApp.palette()``。侧栏 ``KPageListView`` 可能在对话框构造时就已经
    解析过调色板，单靠父级传播不一定能刷新，所以对它单独补一次。
    只在颜色真的漂移时调用 ``setPalette``，避免重复 polish。
    """
    if not widget.inherits("KPageDialog"):
        return False

    app = app or QApplication.instance()
    if app is None:
        return False

    palette = app.palette()
    key = palette.cacheKey()
    theme_changed = widget.property("dms_app_palette_key") != key
    if theme_changed:
        widget.setProperty("dms_app_palette_key", key)

    changed = False
    for target in (widget, *widget.findChildren(QListView)):
        if theme_changed or _selection_drifted(target, palette):
            target.setPalette(palette)
            changed = True

    # KPageListView 的固定宽度是按原生 padding 算的，QSS 再给列表加横向
    # padding 就会挤出横向滚动条。这里直接关掉，避免不同 Krita 版本下
    # 固定宽度公式细微差异导致侧栏可以左右滑。
    for view in widget.findChildren(QListView):
        if _is_page_list(view):
            view.setHorizontalScrollBarPolicy(SCROLLBAR_ALWAYS_OFF)

    # KPageView 是 QGridLayout：左列导航、右列页面，默认间距为 0，页面
    # 内容会贴着侧栏（显得非常挤）。留出一点 M3 的呼吸空间。
    for page_view in widget.findChildren(QWidget):
        if not page_view.inherits("KPageView"):
            continue
        layout = page_view.layout()
        if layout is not None and hasattr(layout, "setHorizontalSpacing"):
            layout.setHorizontalSpacing(16)

    # Breeze 会在 QTabBar 底部画一条 base 线，QSS 的 drawBase 属性不一定
    # 压得住运行时设置的 style，显示时再显式关一次。
    for tabbar in widget.findChildren(QTabBar):
        if tabbar.drawBase():
            tabbar.setDrawBase(False)

    # KPageView 在标题栏和页面之间放了一条 1px 的 Sunken HLine。QSS 的
    # border: none 不是所有 Breeze 版本都吃得掉，显示时直接隐藏最稳。
    for frame in widget.findChildren(QFrame):
        parent = frame.parentWidget()
        if (
            parent is not None
            and parent.inherits("KPageView")
            and frame.frameShape() == HLINE
        ):
            frame.hide()

    return changed


def _is_page_list(view):
    """判断 QListView 是否是 KPageDialog 左侧的页面导航栏。

    ``KPageListView`` 在 KDE 的私有命名空间里，不同 Qt/KF 版本的
    ``className()`` 可能带 ``KDEPrivate::`` 前缀，用后缀匹配更稳。
    """
    class_name = view.metaObject().className().split("::")[-1]
    if class_name == "KPageListView":
        return True
    parent = view.parentWidget()
    return parent is not None and parent.inherits("KPageView")


def _selection_drifted(widget, palette):
    """选中态两个角色是否与应用调色板不一致。"""
    current = widget.palette()
    return (
        current.color(COLOR_ROLE.Highlight) != palette.color(COLOR_ROLE.Highlight)
        or current.color(COLOR_ROLE.HighlightedText)
        != palette.color(COLOR_ROLE.HighlightedText)
    )

def _restyle(widget, qss):
    """只在样式真正变化时写入，避免反复 polish 整个欢迎页。

    比较控件当前样式表，而不是记在 property 里：Krita 的
    ``slotUpdateThemeColors()`` 会用自己的混合色覆盖 ``newFileLink`` 等
    控件的样式，直接对比才能在下一次补丁时重新夺回控制权。
    """
    if widget.styleSheet() == qss:
        return
    widget.setStyleSheet(qss)

def _object_key(obj):
    """C++ 对象地址，用作跨 PyQt 包装器实例的稳定 key。"""
    return int(sip.unwrapinstance(obj))

def _qround(value):
    """Qt 的 qRound：0.5 向远离 0 的方向取整（Python round 是银行家舍入）。"""
    return int(value + 0.5) if value >= 0 else int(value - 0.5)
