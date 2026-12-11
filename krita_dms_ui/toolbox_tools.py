"""左侧工具箱（Toolbox docker）的布局辅助。

Krita 的 Toolbox 是 docker，不是可配置的 toolbar：``KoToolBox`` 会把
``KoToolManager`` 里的所有工具无条件加进布局。分组展示由
``toolkit_docker`` 接管；这里只负责按图标单元格换算工具栏宽度，让分组栏
保持紧凑，同时保留用户拖动分隔条的能力。
"""

import re

from .qt_compat import (
    HORIZONTAL,
    QDockWidget,
    QObject,
    QToolButton,
    QWidget,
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


def find_toolbox_docker(toolbox):
    """找到包着工具栏的 QDockWidget。"""
    if toolbox is None:
        return None
    parent = toolbox.parentWidget()
    while parent is not None:
        if isinstance(parent, QDockWidget):
            return parent
        parent = parent.parentWidget()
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
    """维持左侧工具栏的宽度；分组展示交给 ``toolkit_docker``。"""

    def __init__(self, qwin):
        super().__init__(qwin)
        self.qwin = qwin
        self._toolbox = None
        self._width = 0

    def set_layout(self, width=0):
        """设置工具栏宽度；宽度按图标单元格自动换算列数。"""
        self._width = max(0, int(width or 0))
        self._ensure_toolbox()
        self._apply_layout()

    def _ensure_toolbox(self):
        toolbox = find_toolbox(self.qwin)
        if toolbox is None:
            return None
        if toolbox is not self._toolbox:
            self._toolbox = toolbox
            self._apply_layout()
        return toolbox

    def _apply_layout(self):
        if self._toolbox is None or self._width <= 0:
            return
        docker = find_toolbox_docker(self._toolbox)
        if docker is None:
            return
        # 至少留一列；KoToolBoxLayout 会按实际宽度 / 单元格宽度算列数。
        actual = next(
            (b.iconSize().width() for b in _tool_buttons(self._toolbox)), 0
        )
        cell = max(1, (actual or 22) + 10)
        width = max(self._width, cell + 8)
        if docker.minimumWidth() != cell + 8:
            docker.setMinimumWidth(cell + 8)
        # 用 QMainWindow.resizeDocks 才会真正改变停靠宽度，同时保留
        # 用户手动拖动分隔条的能力。
        if docker.isFloating():
            docker.resize(width, docker.height())
        else:
            self.qwin.resizeDocks([docker], [width], HORIZONTAL)
        self._toolbox.setMinimumWidth(cell)
        layout = self._toolbox.layout()
        if layout is not None:
            layout.invalidate()
        self._toolbox.update()
