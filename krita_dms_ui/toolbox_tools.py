"""左侧工具箱（Toolbox docker）的工具显隐。

Krita 的 Toolbox 是 docker，不是可配置的 toolbar：``KoToolBox`` 会把
``KoToolManager`` 里的所有工具无条件加进布局，右键菜单只提供图标尺寸。
这里按 ``KoToolBoxButton`` 的 objectName（就是工具 id）隐藏按钮，用户选择
存进 kritarc 的 ``DMS_UI`` 分组。

Krita 在切换工具 / 图层时会调用 ``setButtonsVisible()`` 把按钮重新
``setVisible(True)``，所以不能只 hide 一次。控制器在按钮上装事件过滤器，
拦截 Show 事件，并在工具箱 LayoutRequest 时重新套用隐藏状态。

隐藏后 ``Section.visibleButtonCount()`` 变为 0，Krita 自己的
``KoToolBoxLayout`` 会把空 section 移出视野，并跳过它的分隔线，因此插件
不需要额外处理空分组或残留分隔线。
"""

import re

from .qt_compat import (
    CHILD_ADDED_EVENT,
    LAYOUT_REQUEST_EVENT,
    SHOW_EVENT,
    QObject,
    QTimer,
    QToolButton,
    QWidget,
    sip,
)

TOOLBOX_CLASS = "KoToolBox"
TOOL_BUTTON_CLASS = "KoToolBoxButton"


def _class_name(widget):
    try:
        return widget.metaObject().className()
    except (AttributeError, RuntimeError):
        return ""


def _is_tool_button(widget):
    return isinstance(widget, QToolButton) and _class_name(widget) == TOOL_BUTTON_CLASS


def find_toolbox(qwin):
    """找到窗口里的 KoToolBox 控件。"""
    for widget in qwin.findChildren(QWidget):
        if _class_name(widget) == TOOLBOX_CLASS:
            return widget
    return None


def _tool_buttons(toolbox):
    """按工具箱视觉顺序返回全部工具按钮（已按工具 id 去重）。"""
    seen = set()

    layout = toolbox.layout()
    if layout is not None:
        for index in range(layout.count()):
            item = layout.itemAt(index)
            section = item.widget() if item is not None else None
            section_layout = section.layout() if section is not None else None
            if section_layout is None:
                continue
            for button_index in range(section_layout.count()):
                child = section_layout.itemAt(button_index)
                button = child.widget() if child is not None else None
                if _is_tool_button(button) and button.objectName() not in seen:
                    seen.add(button.objectName())
                    yield button

    # 兜底：布局结构变化时仍能拿到按钮
    for button in toolbox.findChildren(QToolButton):
        if _is_tool_button(button) and button.objectName() not in seen:
            seen.add(button.objectName())
            yield button


def iter_tool_buttons(toolbox):
    """供菜单使用的公开迭代器。"""
    if toolbox is None:
        return iter(())
    return _tool_buttons(toolbox)


_TRAILING_PAREN = re.compile(r"\s*\([^)]*\)\s*$")


def tool_label(button):
    """按钮的短显示名：去掉 toolTip 里的说明和快捷键括号。

    Krita 的 Toolbox 按钮 toolTip 往往是「名称: 说明 (快捷键)」，
    直接拿来当勾选文字会太长，把两列布局撑出可视区。完整内容仍保留
    在对话框的 tooltip 里。
    """
    text = (button.toolTip() or "").split("\n", 1)[0]
    text = text.replace("&", "").strip()
    text = re.split(r"[:：]", text, 1)[0].strip()
    text = _TRAILING_PAREN.sub("", text).strip()
    return text or button.objectName()


class ToolboxToolController(QObject):
    """在单个窗口里维持工具箱按钮的显隐。"""

    def __init__(self, qwin):
        super().__init__(qwin)
        self.qwin = qwin
        self._toolbox = None
        self._hidden = set()
        # 记录确实由我们隐藏的按钮：Krita 自己也会因图层类型隐藏工具，
        # 取消勾选时不能把那些按钮也一起 show 出来。
        self._suppressed = set()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self._enforce)

    # ---- 对外 ----------------------------------------------------------

    def set_hidden(self, tool_ids):
        self._hidden = set(tool_ids)
        self._enforce()

    # ---- 过滤 Krita 的重新显示 ------------------------------------------

    def eventFilter(self, obj, event):
        try:
            event_type = event.type()
            if obj is self._toolbox:
                if event_type == CHILD_ADDED_EVENT:
                    child = event.child()
                    if _is_tool_button(child):
                        child.installEventFilter(self)
                        self._schedule()
                elif event_type == LAYOUT_REQUEST_EVENT:
                    self._schedule()
            elif event_type == SHOW_EVENT and _is_tool_button(obj):
                if obj.objectName() in self._hidden:
                    self._schedule()
        except RuntimeError:
            # 控件 / 窗口正在销毁
            pass
        return False

    def _schedule(self):
        if not self._timer.isActive():
            self._timer.start()

    # ---- 内部 ----------------------------------------------------------

    def _ensure_toolbox(self):
        toolbox = find_toolbox(self.qwin)
        if toolbox is None:
            return None

        if toolbox is not self._toolbox:
            self._toolbox = toolbox
            toolbox.installEventFilter(self)
            for button in _tool_buttons(toolbox):
                button.installEventFilter(self)

        return toolbox

    def _enforce(self):
        toolbox = self._ensure_toolbox()
        if toolbox is None:
            return

        changed = False
        for button in _tool_buttons(toolbox):
            # 动态加入的工具可能绕过 ChildAdded（例如直接挂到 Section），
            # 每次强制时补装一次；Qt 会自动去掉重复的同一个过滤器。
            button.installEventFilter(self)
            tool_id = button.objectName()
            if tool_id in self._hidden:
                if not button.isHidden():
                    button.setVisible(False)
                    changed = True
                    # 只有真正由我们隐藏的按钮才记入，避免取消勾选时
                    # 把 Krita 因当前图层类型隐藏的工具也 show 出来。
                    self._suppressed.add(tool_id)
            elif tool_id in self._suppressed:
                if button.isHidden():
                    button.setVisible(True)
                    changed = True
                self._suppressed.discard(tool_id)

        if changed:
            layout = toolbox.layout()
            if layout is not None:
                layout.invalidate()
            toolbox.update()
