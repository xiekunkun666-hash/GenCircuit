from functools import lru_cache
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainterPath

from . import schematic_graphics, silk
from .paint_geometry import area_rect, stroke_area, trace_path
from .paint_primitives import SELECT_BLUE, path, pen, point_handles


def schematic_graphic_path(item):
    kind, points = item['type'], item['points']
    outline = QPainterPath()
    if kind in ('image', 'rect'):
        bounds = area_rect(schematic_graphics.frame(item))
        radius = min(item.get('corner_radius', 0), bounds.width() / 2, bounds.height() / 2)
        if radius:
            outline.addRoundedRect(bounds, radius, radius)
        else:
            outline.addRect(bounds)
    elif kind == 'ellipse':
        outline.addEllipse(area_rect(schematic_graphics.limits(points)))
    elif kind == 'circle':
        radius = math.dist(*points)
        outline.addEllipse(QPointF(*points[0]), radius, radius)
    elif kind == 'arc':
        (center_x, center_y), radius, start, sweep = schematic_graphics.arc_geometry(points)
        bounds = QRectF(center_x - radius, center_y - radius, radius * 2, radius * 2)
        outline.arcMoveTo(bounds, start)
        outline.arcTo(bounds, start, sweep)
    elif kind == 'bezier':
        outline.moveTo(*points[0])
        for index in range(1, len(points), 3):
            outline.cubicTo(*(QPointF(*at) for at in points[index:index + 3]))
    else:
        return trace_path(points)
    return outline


@lru_cache(maxsize=256)
def caption_metrics(content, family, size, line_spacing, bold, italic, underline):
    silk.ensure_gui()
    font = QFont(family)
    font.setPixelSize(max(1, round(size * 10)))
    font.setBold(bold)
    font.setItalic(italic)
    font.setUnderline(underline)
    metrics = QFontMetricsF(font)
    lines = content.split('\n')
    advances = [metrics.horizontalAdvance(line) for line in lines]
    step = metrics.height() * line_spacing
    height = metrics.height() + (len(lines) - 1) * step
    baseline = metrics.ascent() - height / 2
    rows = [(line, -advance / 2, baseline + index * step) for index, (line, advance) in enumerate(zip(lines, advances))]
    width = max((max(advance, metrics.boundingRect(line).width()) for line, advance in zip(lines, advances)), default=0)
    return font, rows, (width + size * 2) / 10, height / 10


def graphic_caption(item):
    caption = item.get('caption') or {}
    if not caption.get('text', '').strip():
        return None
    return caption_metrics(*(caption[key] for key in ('text', 'font', 'size', 'line_spacing', 'bold', 'italic', 'underline')))


def graphic_area(item, tolerance=0, *, interior=False):
    outline = schematic_graphic_path(item)
    if item['type'] == 'image':
        return outline
    band = stroke_area(outline, item['width'] + 2 * tolerance)
    if item['fill'] or (interior and item['type'] in schematic_graphics.CLOSED):
        band = band.united(outline)
    if (caption := graphic_caption(item)) is not None:
        _, _, width, height = caption
        center = outline.boundingRect().center()
        area = QPainterPath()
        area.addRect(QRectF(center.x() - width / 2, center.y() - height / 2, width, height))
        band = band.united(area)
    return band


def graphic_handles(item):
    if item['type'] == 'circle':
        center_x, center_y = item['points'][0]
        radius = math.dist(*item['points'])
        return ((center_x, center_y - radius), (center_x + radius, center_y), (center_x, center_y + radius), (center_x - radius, center_y))
    if item['type'] not in ('image', 'rect', 'ellipse'):
        return item['points']
    left, top, right, bottom = schematic_graphics.frame(item)
    return ((left, top), (right, top), (right, bottom), (left, bottom))


def draw_sheet_graphic(painter, item, pixel, chosen=False, controls=False, ghost=False):
    kind = item['type']
    outline = schematic_graphic_path(item)
    if kind == 'image':
        if ghost:
            painter.save()
            painter.setOpacity(0.63)
        painter.drawImage(outline.boundingRect(), schematic_graphics.image_data(item['data']))
        if ghost:
            painter.restore()
        if chosen or ghost:
            painter.strokePath(outline, pen(SELECT_BLUE, pixel, dashed=True))
    else:
        if item['fill']:
            painter.fillPath(outline, QColor(item['fill']))
        brush = pen(SELECT_BLUE if chosen or ghost else item['color'], max(pixel, item['width']), dashed=ghost)
        if not ghost and item['style'] in ('dash', 'dot'):
            brush.setStyle(Qt.PenStyle.DashLine if item['style'] == 'dash' else Qt.PenStyle.DotLine)
        painter.strokePath(outline, brush)
        if (caption := graphic_caption(item)) is not None:
            font, rows, _, _ = caption
            painter.save()
            painter.translate(outline.boundingRect().center())
            painter.scale(0.1, 0.1)
            painter.setFont(font)
            painter.setPen(QColor(item['caption']['color']))
            for value, left, baseline in rows:
                painter.drawText(QPointF(left, baseline), value)
            painter.restore()
    if controls:
        if kind == 'bezier':
            for index in range(0, len(item['points']) - 1, 3):
                first, handle_a, handle_b, end = item['points'][index:index + 4]
                path(painter, (first, handle_a), SELECT_BLUE, pixel, dashed=True)
                path(painter, (end, handle_b), SELECT_BLUE, pixel, dashed=True)
        point_handles(painter, graphic_handles(item), pixel)
