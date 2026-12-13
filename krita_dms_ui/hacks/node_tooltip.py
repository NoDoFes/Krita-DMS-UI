"""NodeToolTip：圆角面板与两列键值排版。"""



from ..qt_compat import (
    ALIGN_LEFT,
    BLOCK_UNDER_CURSOR,
    BORDER_STYLE,
    END_OF_BLOCK,
    FONT_SPACING,
    KEEP_ANCHOR,
    LINE_HEIGHT_PROPORTIONAL,
    TEXT_LENGTH_TYPE,
    WA_TRANSLUCENT_BACKGROUND,
    QBrush,
    QColor,
    QFont,
    QFontMetricsF,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
    QTextLength,
    QTextTable,
    QTextTableCellFormat,
    QWidget,
)

_NODE_TOOLTIP_CLASS = "NodeToolTip"
_NODE_TOOLTIP_STYLE_KEY = "dms_node_tooltip_style_key"
_NODE_TOOLTIP_PAINTING = "dms_node_tooltip_painting"
_NODE_TOOLTIP_CONTENT = "dms_node_tooltip_content"
_NODE_TOOLTIP_RADIUS = 12
_NODE_TOOLTIP_ROW_PADDING = 3.0
_NODE_TOOLTIP_LABEL_GAP = 10.0
_NODE_TOOLTIP_LINE_HEIGHT = 120
_NODE_TOOLTIP_LABEL_COLON = (":", "：")


def _node_tooltip_style_key(colors):
    """主题签名：换主题后重排一次，颜色全部来自语义 token。"""
    return (
        colors["TEXT"],
        colors["ON_SURFACE_VARIANT"],
        colors["OUTLINE_VARIANT"],
        colors["SURFACE_CONTAINER_HIGH"],
        colors["BORDER"],
    )


def _node_tooltip_tables(frame):
    for child in frame.childFrames():
        if isinstance(child, QTextTable):
            yield child
        yield from _node_tooltip_tables(child)


def _node_tooltip_cell_text(cell):
    return cell.firstCursorPosition().block().text()


def _node_tooltip_split_label(text):
    """把 Krita 的 “标签:” 拆成正文与冒号，冒号参与列宽计算。"""
    label = text.rstrip()
    if label.endswith(_NODE_TOOLTIP_LABEL_COLON):
        body, colon = label[:-1].rstrip(), label[-1]
        # 中文标签用全角冒号，和两侧文字的重心更一致
        if colon == ":" and any("\u4e00" <= char <= "\u9fff" for char in body):
            colon = "："
        return body, colon
    return label, ""


def _node_tooltip_metadata_tables(tables):
    metadata = [
        table
        for table in tables
        if table.columns() == 2 and table.rows() > 2
    ]
    if not metadata:
        return None, None

    table = max(metadata, key=lambda candidate: candidate.rows())
    start = table.firstPosition()
    outer = None
    for candidate in tables:
        if candidate.columns() != 2 or candidate.rows() != 1:
            continue
        cell = candidate.cellAt(0, 1)
        first = cell.firstCursorPosition().position()
        last = cell.lastCursorPosition().position()
        if first <= start <= last:
            outer = candidate
            break
    return table, outer


def _node_tooltip_reset_cell(cell, block_format):
    cursor = cell.firstCursorPosition()
    cursor.movePosition(END_OF_BLOCK, KEEP_ANCHOR)
    cursor.removeSelectedText()
    cursor.setBlockFormat(block_format)
    return cursor


def _node_tooltip_block_format(alignment):
    block_format = QTextBlockFormat()
    block_format.setAlignment(alignment)
    block_format.setLeftMargin(0.0)
    block_format.setRightMargin(0.0)
    block_format.setTopMargin(0.0)
    block_format.setBottomMargin(0.0)
    block_format.setLineHeight(
        _NODE_TOOLTIP_LINE_HEIGHT,
        LINE_HEIGHT_PROPORTIONAL,
    )
    return block_format


def _node_tooltip_pad_cell(cell, top=0.0, bottom=0.0, left=0.0, right=0.0):
    # PyQt 把 QTextTableCell.format() 暴露成 QTextCharFormat，读不到 padding，
    # 所以这里直接构造 QTextTableCellFormat 写入；Krita 本身不设置单元格格式。
    cell_format = QTextTableCellFormat()
    cell_format.setTopPadding(top)
    cell_format.setBottomPadding(bottom)
    cell_format.setLeftPadding(left)
    cell_format.setRightPadding(right)
    cell.setFormat(cell_format)
    return cell_format


def _style_node_tooltip_document(document, colors):
    """把 Krita 生成的预览文档重排成 M3 键值列表。"""
    key = _node_tooltip_style_key(colors)
    if document.property(_NODE_TOOLTIP_STYLE_KEY) == key:
        return

    text_color = QColor(colors["TEXT"])
    label_color = QColor(colors["ON_SURFACE_VARIANT"])
    # 预览卡片比普通 tooltip 大，正文收在 10pt，标题保持原字号形成层级。
    font = QFont(document.defaultFont())
    if font.pointSizeF() > 10.0:
        font.setPointSizeF(10.0)
    metrics = QFontMetricsF(font)

    tables = list(_node_tooltip_tables(document.rootFrame()))
    table, outer = _node_tooltip_metadata_tables(tables)

    # 先用当前布局量出右单元格可用宽度，再动格式；
    # 表格原本按内容收缩，这里借文档宽度把它铺到右栏。
    available = 0.0
    base_width = 0.0
    image_height = 0.0
    thumbnail = None
    if table is not None:
        document.size()
        rect = document.documentLayout().frameBoundingRect(table)
        base_width = rect.width()
        text_width = document.textWidth()
        if text_width > 0:
            available = text_width - rect.left() - 2.0
        for candidate in tables:
            if candidate.columns() == 1 and candidate.rows() == 1:
                thumbnail = candidate
                image_height = document.documentLayout().frameBoundingRect(
                    candidate
                ).height()
                break
    available = max(available, base_width)

    # 标题：Krita 用 <h3 align="center">，改成左对齐的弱标题
    title = document.firstBlock()
    if title.isValid() and title.text():
        cursor = QTextCursor(title)
        cursor.select(BLOCK_UNDER_CURSOR)
        block_format = cursor.blockFormat()
        block_format.setAlignment(ALIGN_LEFT)
        block_format.setTopMargin(0.0)
        block_format.setBottomMargin(10.0)
        cursor.setBlockFormat(block_format)
        title_format = QTextCharFormat()
        title_format.setFontWeight(600)
        title_format.setForeground(text_color)
        cursor.mergeCharFormat(title_format)

    # 缩略图外框：保留 Krita 的 1px 描边，换成 outline-variant
    for candidate in tables:
        if candidate.columns() != 1 or candidate.rows() != 1:
            continue
        frame_format = candidate.format()
        frame_format.setBorder(1.0)
        frame_format.setBorderBrush(QBrush(QColor(colors["OUTLINE_VARIANT"])))
        frame_format.setBorderStyle(BORDER_STYLE.BorderStyle_Solid)
        candidate.setFormat(frame_format)

    if table is None:
        document.setProperty(_NODE_TOOLTIP_STYLE_KEY, key)
        return

    labels = []
    values = []
    max_label = 0.0
    max_value = 0.0
    for row in range(table.rows()):
        label, colon = _node_tooltip_split_label(
            _node_tooltip_cell_text(table.cellAt(row, 0))
        )
        value = _node_tooltip_cell_text(table.cellAt(row, 1))
        labels.append((label, colon))
        values.append(value)
        max_label = max(max_label, metrics.horizontalAdvance(label + colon))
        max_value = max(max_value, metrics.horizontalAdvance(value))

    label_width = max_label + 2.0
    if available <= 0.0:
        available = label_width + _NODE_TOOLTIP_LABEL_GAP + max_value + 24.0
    if label_width + 24.0 > available:
        label_width = max(40.0, available - 24.0)
    value_width = min(
        max_value + 2.0 + _NODE_TOOLTIP_LABEL_GAP,
        max(24.0, available - label_width),
    )

    table_format = table.format()
    table_format.setColumnWidthConstraints(
        [
            QTextLength(TEXT_LENGTH_TYPE.FixedLength, label_width),
            QTextLength(TEXT_LENGTH_TYPE.FixedLength, value_width),
        ]
    )
    table_format.setCellPadding(0.0)
    table_format.setCellSpacing(0.0)
    table_format.setBorder(0.0)
    table.setFormat(table_format)

    label_char = QTextCharFormat()
    label_char.setFont(font)
    label_char.setForeground(label_color)
    label_char.setFontLetterSpacingType(FONT_SPACING.AbsoluteSpacing)

    value_char = QTextCharFormat()
    value_char.setFont(font)
    value_char.setForeground(text_color)

    for row, (label, colon) in enumerate(labels):
        label_cell = table.cellAt(row, 0)
        _node_tooltip_pad_cell(label_cell, _NODE_TOOLTIP_ROW_PADDING, _NODE_TOOLTIP_ROW_PADDING)
        cursor = _node_tooltip_reset_cell(
            label_cell, _node_tooltip_block_format(ALIGN_LEFT)
        )

        # 中文短标签在字符之间补字距，让冒号对齐到同一列；
        # 最后一个字符不加字距，冒号才会贴着文字。拉丁标签不拆字距。
        distribute = any("\u4e00" <= char <= "\u9fff" for char in label)
        gaps = max(1, len(label) - 1)
        extra = max(0.0, label_width - 2.0 - metrics.horizontalAdvance(label + colon))
        spacing = extra / gaps if distribute else 0.0
        for index, char in enumerate(label):
            char_format = QTextCharFormat(label_char)
            if distribute and index < len(label) - 1:
                char_format.setFontLetterSpacing(spacing)
            cursor.insertText(char, char_format)
        if colon:
            cursor.insertText(colon, label_char)

        value_cell = table.cellAt(row, 1)
        value = values[row] if row < len(values) else ""
        _node_tooltip_pad_cell(
            value_cell,
            _NODE_TOOLTIP_ROW_PADDING,
            _NODE_TOOLTIP_ROW_PADDING,
            _NODE_TOOLTIP_LABEL_GAP,
        )
        value_cursor = _node_tooltip_reset_cell(
            value_cell, _node_tooltip_block_format(ALIGN_LEFT)
        )
        value_cursor.insertText(value, value_char)

    # 属性区压紧后相对缩略图垂直居中
    if thumbnail is None or outer is None or image_height <= 0.0:
        document.setProperty(_NODE_TOOLTIP_STYLE_KEY, key)
        return
    document.size()  # 强制重新布局，读取新高度
    table_height = document.documentLayout().frameBoundingRect(table).height()
    offset = max(0.0, (image_height - table_height) / 2.0)
    if offset <= 0.0:
        document.setProperty(_NODE_TOOLTIP_STYLE_KEY, key)
        return
    cell = outer.cellAt(0, 1)
    cell_format = QTextTableCellFormat()
    cell_format.setTopPadding(offset)
    cell.setFormat(cell_format)
    document.setProperty(_NODE_TOOLTIP_STYLE_KEY, key)


def patch_node_tooltips(qwin):
    """在 NodeToolTip 原生窗口创建前打开透明背景，圆角才不会有方角垫片。"""
    for widget in qwin.findChildren(QWidget):
        if widget.metaObject().className() != _NODE_TOOLTIP_CLASS:
            continue
        if not widget.testAttribute(WA_TRANSLUCENT_BACKGROUND):
            widget.setAttribute(WA_TRANSLUCENT_BACKGROUND, True)
