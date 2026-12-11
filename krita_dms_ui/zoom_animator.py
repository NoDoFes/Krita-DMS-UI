"""缩放浮层与状态栏缩放数字的 M3 化。

Krita 的浮动缩放提示是 ``KisFloatingMessage``（无边框顶层 QWidget），
状态栏右下角是 ``KoZoomInput``。两者都用普通 QLabel 显示文本，没有
``textChanged`` 信号，所以这里用事件过滤器监听 ``UpdateRequest``，在
Krita 改写文本后做一段短缓动。

只处理带 ``%`` 的文本，旋转浮层、其它提示不会被误伤。
"""

import re

from .qt_compat import (
    ANTIALIASING,
    HIDE_EVENT,
    PAINT_EVENT,
    POLISH_EVENT,
    SHOW_EVENT,
    UPDATE_REQUEST_EVENT,
    QColor,
    QLabel,
    QObject,
    QPainter,
    QPainterPath,
    QPen,
    QRectF,
    QRegion,
    QTimer,
    REGION_ELLIPSE,
    RESIZE_EVENT,
    WA_NO_SYSTEM_BACKGROUND,
    WA_TRANSLUCENT_BACKGROUND,
    sip,
)

_ZOOM_TEXT = re.compile(
    r"^(?P<prefix>.*?)(?P<number>-?\d[\d.,]*)(?P<suffix>\s*%.*)$"
)


def _class_name(widget):
    try:
        return widget.metaObject().className()
    except (AttributeError, RuntimeError):
        return ""


def _is_hud(widget):
    return "KisFloatingMessage" in _class_name(widget)


def _is_zoom_input(widget):
    return "KoZoomInput" in _class_name(widget)


def _parse_zoom_text(text):
    """拆出 ``前缀 / 数值 / 小数位 / 分隔符 / 后缀``；不含 % 返回 None。"""
    match = _ZOOM_TEXT.match(text)
    if match is None:
        return None

    raw = match.group("number")
    decimal = "."
    if "," in raw and "." in raw:
        # 1,234.5：逗号是千位分隔
        raw = raw.replace(",", "")
    elif "," in raw:
        tail = raw.rsplit(",", 1)[1]
        if len(tail) == 3:
            # 1,000：按千位分隔处理
            raw = raw.replace(",", "")
        else:
            raw = raw.replace(",", ".")
            decimal = ","

    try:
        value = float(raw)
    except ValueError:
        return None

    if "." in raw:
        decimals = len(raw.split(".", 1)[1])
    else:
        decimals = 0

    return {
        "prefix": match.group("prefix"),
        "value": value,
        "decimals": decimals,
        "decimal": decimal,
        "suffix": match.group("suffix"),
    }


def _format_zoom(parsed, value):
    # 只用纯数字，不套 QLocale 的千位分隔符（4000.0，而不是 4,000.0）
    number = f"{value:.{parsed['decimals']}f}"
    if parsed["decimal"] == ",":
        number = number.replace(".", ",")
    return f"{parsed['prefix']}{number}{parsed['suffix']}"


class ZoomLabelAnimator(QObject):
    """让一个 QLabel 里的百分比数字从旧值缓动到新值。"""

    DURATION_MS = 180
    INTERVAL_MS = 16

    def __init__(self, label):
        super().__init__(label)
        self.label = label
        self._timer = QTimer(self)
        self._timer.setInterval(self.INTERVAL_MS)
        self._timer.timeout.connect(self._tick)

        text = label.text()
        parsed = _parse_zoom_text(text)
        # 统一用插件自己的数字格式：Krita 的 QLocale 会输出 4,000.0，
        # 这里始终按纯数字 4000.0 显示，避免动画结束又写回逗号。
        initial_text = (
            _format_zoom(parsed, parsed["value"]) if parsed is not None else text
        )
        self._last_text = initial_text
        self._last_written = initial_text
        self._last_value = parsed["value"] if parsed is not None else None
        self._start = None
        self._target = None
        self._target_text = initial_text
        self._target_parsed = None
        self._elapsed = 0
        self._setting = False

        if initial_text != text:
            label.setText(initial_text)
        label.installEventFilter(self)

    def eventFilter(self, obj, event):
        try:
            event_type = event.type()
            # QLabel 没有 textChanged；setText 后通常只触发 Paint，
            # 部分平台还会发 UpdateRequest，两者都用来发现新文本。
            if event_type in (UPDATE_REQUEST_EVENT, PAINT_EVENT):
                self._sync()
            elif event_type == HIDE_EVENT and self._target is not None:
                # 隐藏时直接落到目标值，避免用户再看到半截动画
                self._finish()
        except RuntimeError:
            pass
        return False

    def _sync(self):
        if self._setting:
            return

        try:
            text = self.label.text()
        except RuntimeError:
            return

        # 自己 setText 触发的 UpdateRequest，不当作新的目标
        if text == self._last_written:
            return

        parsed = _parse_zoom_text(text)
        if parsed is None:
            self._timer.stop()
            self._start = self._target = None
            self._last_text = text
            self._last_written = text
            self._last_value = None
            return

        target_text = _format_zoom(parsed, parsed["value"])

        if self._last_value is None:
            self._last_text = target_text
            self._last_written = target_text
            self._last_value = parsed["value"]
            if target_text != text:
                self._write(target_text, parsed["value"])
            return

        if abs(parsed["value"] - self._last_value) < 0.05:
            # 只是小数位/格式变化，不启动动画
            self._target_text = target_text
            self._finish(parsed)
            return

        self._start = self._last_value
        self._target = parsed["value"]
        self._target_text = target_text
        self._target_parsed = parsed
        self._elapsed = 0
        # 当前这一帧先画旧值，避免 Krita 先闪一下目标值再倒回来
        self._write(_format_zoom(parsed, self._start), self._start)
        if not self._timer.isActive():
            self._timer.start()

    def _tick(self):
        if self._start is None or self._target is None:
            self._timer.stop()
            return
        self._elapsed += self.INTERVAL_MS
        progress = min(1.0, self._elapsed / self.DURATION_MS)
        # ease-out cubic：起步快、收尾稳
        eased = 1.0 - (1.0 - progress) ** 3
        value = self._start + (self._target - self._start) * eased
        self._write(_format_zoom(self._target_parsed, value), value)

        if progress >= 1.0:
            self._finish()

    def _write(self, text, value):
        self._setting = True
        try:
            self.label.setText(text)
        except RuntimeError:
            self._timer.stop()
            return
        finally:
            self._setting = False
        self._last_text = text
        self._last_written = text
        self._last_value = value

    def _finish(self, parsed=None):
        if parsed is None:
            parsed = _parse_zoom_text(self._target_text)
        self._timer.stop()
        if parsed is not None:
            self._write(self._target_text, parsed["value"])
        self._start = self._target = None


class _HudPainter(QObject):
    """在浮层自己的 Paint 里画 M3 圆角底。

    只靠 QSS + WA_TranslucentBackground 时，部分平台（尤其是无合成器的
    X11）不会绘制顶层控件的样式背景；这里直接画，保证圆角一定生效。
    """

    RADIUS = 12

    def __init__(self, widget, colors_provider):
        super().__init__(widget)
        self.widget = widget
        self._colors_provider = colors_provider
        widget.installEventFilter(self)
        self._apply_mask()

    def eventFilter(self, obj, event):
        if event.type() == PAINT_EVENT:
            self._paint()
        elif event.type() == RESIZE_EVENT:
            self._apply_mask()
        return False

    def _apply_mask(self):
        """透明窗口不可用时，用窗口 mask 兜底切出圆角。"""
        size = self.widget.size()
        width, height = size.width(), size.height()
        radius = min(self.RADIUS, width // 2, height // 2)
        if radius <= 0:
            return

        region = QRegion(0, radius, width, height - 2 * radius)
        region += QRegion(radius, 0, width - 2 * radius, height)
        for x, y in (
            (0, 0),
            (width - 2 * radius, 0),
            (0, height - 2 * radius),
            (width - 2 * radius, height - 2 * radius),
        ):
            region += QRegion(
                x, y, 2 * radius, 2 * radius, REGION_ELLIPSE
            )
        self.widget.setMask(region)

    def _paint(self):
        colors = self._colors_provider() or {}
        surface = QColor(colors.get("SURFACE_CONTAINER_HIGH", "#303030"))
        border = QColor(colors.get("OUTLINE_VARIANT", "#4a4a4a"))

        painter = QPainter(self.widget)
        if not painter.isActive():
            return
        painter.setRenderHint(ANTIALIASING)
        rect = QRectF(self.widget.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, self.RADIUS, self.RADIUS)
        painter.fillPath(path, surface)
        painter.setPen(QPen(border, 1))
        painter.drawPath(path)
        painter.end()


class ZoomUiFilter(QObject):
    """给缩放浮层加圆角，并给两处缩放数字挂动画。"""

    def __init__(self, app, colors_provider):
        super().__init__(app)
        self.app = app
        self._colors_provider = colors_provider
        self._animators = {}
        self._painters = {}

    def install(self):
        self.app.installEventFilter(self)
        for widget in self.app.allWidgets():
            self._inspect(widget)

    def refresh(self):
        """调色板变化后重刷浮层配色。"""
        for widget in self.app.allWidgets():
            if _is_hud(widget):
                self._style_hud(widget)

    def eventFilter(self, obj, event):
        try:
            event_type = event.type()
            if event_type == POLISH_EVENT:
                self._inspect(obj)
            elif event_type == SHOW_EVENT:
                self._inspect(obj)
        except RuntimeError:
            pass
        return False

    def _inspect(self, widget):
        if _is_hud(widget):
            self._style_hud(widget)
            self._attach_labels(widget)
        elif _is_zoom_input(widget):
            self._attach_labels(widget)

    def _colors(self):
        if self._colors_provider is None:
            return {}
        try:
            return self._colors_provider() or {}
        except RuntimeError:
            return {}

    def _style_hud(self, widget):
        colors = self._colors()
        text = colors.get("ON_SURFACE", "#ffffff")

        widget.setObjectName("dmsZoomHud")
        widget.setAttribute(WA_TRANSLUCENT_BACKGROUND, True)
        widget.setAttribute(WA_NO_SYSTEM_BACKGROUND, True)
        widget.setAutoFillBackground(False)

        qss = (
            "#dmsZoomHud QLabel {"
            " background: transparent;"
            " border: none;"
            f" color: {text};"
            "}"
        )
        if widget.styleSheet() != qss:
            widget.setStyleSheet(qss)

        key = id(widget)
        painter = self._painters.get(key)
        if painter is None or sip.isdeleted(painter.widget):
            painter = _HudPainter(widget, self._colors)
            self._painters[key] = painter
        painter._apply_mask()

        for label in widget.findChildren(QLabel):
            label.setStyleSheet("background: transparent; border: none;")

    def _attach_labels(self, widget):
        for label in widget.findChildren(QLabel):
            key = id(label)
            animator = self._animators.get(key)
            if animator is not None:
                try:
                    if not sip.isdeleted(animator.label):
                        continue
                except RuntimeError:
                    pass
                self._animators.pop(key, None)
            self._animators[key] = ZoomLabelAnimator(label)
