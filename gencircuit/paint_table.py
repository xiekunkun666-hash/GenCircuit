from PySide6.QtCore import QLineF, QPointF, Qt
from PySide6.QtGui import QColor, QTextLayout, QTextOption

from . import schematic_table
from .paint_geometry import area_rect
from .paint_primitives import SELECT_BLUE, box, circle, drawing_font, pen


def table_text(painter, area, value, style):
    area = area.adjusted(4, 2, -4, -2)
    font = drawing_font(style['size'], style['bold'])
    if style['font']:
        font.setFamily(style['font'])
    font.setItalic(style['italic'])
    font.setUnderline(style['underline'])
    layout = QTextLayout(value.replace('\n', '\u2028'), font)
    option = QTextOption()
    option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    option.setAlignment({'left': Qt.AlignmentFlag.AlignLeft, 'center': Qt.AlignmentFlag.AlignHCenter,
                         'right': Qt.AlignmentFlag.AlignRight}[style['horizontal']])
    layout.setTextOption(option)
    offset, height = 0, 0
    layout.beginLayout()
    while (row := layout.createLine()).isValid():
        row.setLineWidth(area.width() * 10)
        row.setPosition(QPointF(0, offset))
        height = offset + row.height()
        if height >= area.height() * 10:
            break
        offset += row.height() * style['line_spacing']
    layout.endLayout()
    extra = max(0, area.height() * 10 - height)
    rise = extra * {'top': 0, 'middle': 0.5, 'bottom': 1}[style['vertical']]
    painter.save()
    painter.setClipRect(area, Qt.ClipOperation.IntersectClip)
    painter.translate(area.topLeft())
    painter.scale(0.1, 0.1)
    painter.setPen(QColor(style['text_color']))
    layout.draw(painter, QPointF(0, rise))
    painter.restore()


def draw_table(painter, item, pixel, *, selected=False, handles=False, cells=(), editing=None, ghost=False):
    grid = schematic_table.Grid(item)
    keys = [[grid.owner((row, column)) for column in range(grid.columns)] for row in range(grid.rows)]
    styles = {key: grid.style(key) for key in {key for row in keys for key in row}}
    for key, style in styles.items():
        area = area_rect(grid.area(grid.span(key)))
        if style['fill']:
            painter.fillRect(area, QColor(style['fill']))
        if ghost or key in cells:
            painter.fillRect(area, QColor('#361873f1' if key in cells else '#161873f1'))

    lines = {}
    edge_fields = {'borders', 'border', 'line_width'}

    def segment(first, second, adjacent):
        if adjacent[0][0] == adjacent[1][0]:
            return
        candidates = []
        for key, side in adjacent:
            if key is None:
                continue
            overrides = grid.records.get(key, {}).get('style', {})
            style = styles[key]
            visible = side in style['borders']
            priority = 2 if 'borders' in overrides else int(bool(edge_fields & overrides.keys()))
            candidates.append((priority, visible, style['line_width'], style['border']))
        _, visible, width, color = max(candidates)
        if visible:
            lines.setdefault((SELECT_BLUE if ghost else color, max(pixel * 0.72, width) if ghost else width), []).append(
                QLineF(QPointF(*first), QPointF(*second)))

    left, top = item['at']
    xs, ys = [left + coord for coord in grid.x], [top + coord for coord in grid.y]
    for row in range(grid.rows):
        for column in range(grid.columns + 1):
            segment((xs[column], ys[row]), (xs[column], ys[row + 1]),
                    ((keys[row][column - 1] if column else None, 'right'),
                     (keys[row][column] if column < grid.columns else None, 'left')))
    for row in range(grid.rows + 1):
        for column in range(grid.columns):
            segment((xs[column], ys[row]), (xs[column + 1], ys[row]),
                    ((keys[row - 1][column] if row else None, 'bottom'),
                     (keys[row][column] if row < grid.rows else None, 'top')))
    for (color, width), segments in lines.items():
        painter.setPen(pen(color, width))
        painter.drawLines(segments)
    if pixel < 4:
        for key, record in grid.records.items():
            if key != editing and record['text']:
                table_text(painter, area_rect(grid.area(grid.span(key))), record['text'], styles[key])
    if selected or ghost:
        outline = schematic_table.bounds(item)
        box(painter, outline, border=SELECT_BLUE, width=pixel * (1.6 if selected else 1.1))
        if handles and not cells:
            for corner in ((outline[0], outline[1]), (outline[2], outline[1]), (outline[0], outline[3]), (outline[2], outline[3])):
                circle(painter, corner, pixel * 3.2, '#ffffff', SELECT_BLUE, pixel * 1.35)
    for key in cells:
        box(painter, grid.area(grid.span(key)), border=SELECT_BLUE, width=pixel * 1.4)
