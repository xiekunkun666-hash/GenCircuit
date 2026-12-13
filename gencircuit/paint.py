from functools import lru_cache
import math

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPainterPathStroker, QPen, QPolygonF, QTextLayout, QTextOption, QTransform

from . import board, bus, fabrication, library, measurement, network_marks, profile, references, schematic, schematic_graphics, schematic_masks, schematic_table, silk, wire_markers
from .geometry import transform
from .library import BUILTIN

BACKGROUND = '#090c13'
BOARD_BACKGROUND = '#151b27'
SHEET = '#fffefa'
WIRE = '#275ba8'
BUS = '#23447d'
INK = library.SYMBOL_INK
SHEET_TEXT = '#26457b'
SELECT_BLUE = '#1873f1'
TEXT = '#e5edf7'
MUTED = '#9bb0c7'
ACCENT = '#a2ccff'
EDGE = '#ca91fc'
KEEPOUT = '#e1a96c'
BLOCKED = '#ff8793'
ROUTING_COLORS = ('#73ceff', '#598aff')


def pen(color, width, dashed=False):
    return QPen(QColor(color), width, Qt.PenStyle.DashLine if dashed else Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)


def line(painter, first, second, color, width):
    painter.setPen(pen(color, width))
    painter.drawLine(QPointF(*first), QPointF(*second))


def path(painter, points, color, width, dashed=False):
    if len(points) < 2:
        return
    painter.setPen(pen(color, width, dashed))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPolyline(QPolygonF([QPointF(*point) for point in points]))


def box(painter, limits, fill=None, border=None, width=1.0):
    left, top, right, bottom = limits
    painter.setBrush(QColor(fill) if fill else Qt.BrushStyle.NoBrush)
    painter.setPen(pen(border, width) if border else Qt.PenStyle.NoPen)
    painter.drawRect(QRectF(left, top, right - left, bottom - top))


def circle(painter, at, radius, fill, border=None, width=1.0):
    painter.setBrush(QColor(fill) if fill else Qt.BrushStyle.NoBrush)
    painter.setPen(pen(border, width) if border else Qt.PenStyle.NoPen)
    painter.drawEllipse(QPointF(*at), radius, radius)


def drawing_font(size, bold):
    font = QFont('Segoe UI')
    font.setPixelSize(max(1, int(size * 10)))
    font.setBold(bold)
    return font


@lru_cache(maxsize=1024)
def text_width(value, size, bold=False):
    return QFontMetricsF(drawing_font(size, bold)).horizontalAdvance(value) / 10


def text(painter, at, value, size, color=TEXT, bold=False, alignment=None, x_direction=1):
    painter.save()
    painter.translate(*at)
    painter.scale(0.1 * x_direction, 0.1)
    painter.setFont(drawing_font(size, bold))
    painter.setPen(QColor(color))
    length = painter.fontMetrics().horizontalAdvance(value)
    offset = -length / 2 if alignment == 'center' else (-length if alignment == 'right' else 0)
    painter.drawText(QPointF(offset, 0), value)
    painter.restore()
    return length / 10


def draw_grid(painter, view):
    scale = view['scale']
    origin_x, origin_y = view['origin']
    step = view['grid']
    while step * scale < 6:
        step *= 5
    interval = step * scale
    first_x = math.ceil(-origin_x / interval)
    first_y = math.ceil(-origin_y / interval)
    last_x = math.floor((view['width'] - origin_x) / interval)
    last_y = math.floor((view['height'] - origin_y) / interval)
    if view['mode'] == 'schematic':
        minor, major = [], []
        for index in range(first_x, last_x + 1):
            at = round(origin_x + index * interval)
            (major if index % 5 == 0 else minor).append(QLineF(at, 0, at, view['height']))
        for index in range(first_y, last_y + 1):
            at = round(origin_y + index * interval)
            (major if index % 5 == 0 else minor).append(QLineF(0, at, view['width'], at))
        for lines, color in ((minor, '#f3f1eb'), (major, '#e7e4db')):
            painter.setPen(pen(color, 1))
            if lines:
                painter.drawLines(lines)
        return
    dots, major = [], []
    for grid_x in range(first_x, last_x + 1):
        screen_x = round(origin_x + grid_x * interval)
        for grid_y in range(first_y, last_y + 1):
            entry = QPointF(screen_x, round(origin_y + grid_y * interval))
            (major if grid_x % 5 == grid_y % 5 == 0 else dots).append(entry)
    painter.setPen(pen('#3c4455', 1.1))
    painter.drawPoints(QPolygonF(dots))
    painter.setPen(pen('#626e85', 1.6))
    painter.drawPoints(QPolygonF(major))


def draw_graphic(painter, graphic, color, pixel, highlighted=False):
    stroke = max(graphic['width'], pixel * (2 if highlighted else 1))
    color = color if highlighted else graphic.get('color', color)
    if any(key in graphic for key in library.GRAPHIC_STYLE) or graphic['type'] in library.PATH_GRAPHICS:
        draw_sheet_graphic(painter, {**schematic_graphics.DEFAULTS, **graphic, 'points': library.graphic_points(graphic),
                                     'color': color, 'width': stroke}, pixel)
        return
    if graphic['type'] == 'circle':
        circle(painter, graphic['center'], graphic['radius'], None, color, stroke)
    elif graphic['type'] == 'rect':
        box(painter, profile.edge_bounds(graphic['start'], graphic['end']), border=color, width=stroke)
    else:
        line(painter, graphic['start'], graphic['end'], color, stroke)


def draw_custom_pin(painter, pin, color, pixel):
    stroke = max(1.25, pixel)
    line(painter, pin.end, pin.at, color, stroke)
    circle(painter, pin.at, 2.7, SHEET, color, stroke)
    if pixel < 2.3:
        painter.save()
        painter.translate(*pin.at)
        painter.rotate(pin.rotation)
        sign = -1 if pin.rotation >= 180 else 1
        if sign < 0:
            painter.rotate(180)
        text(painter, (pin.length * sign / 2, -3), pin.number, min(8, pin.length / 2), color, alignment='center')
        if pin.name != pin.number:
            text(painter, ((pin.length + 4) * sign, 3), pin.name, 8.5, SHEET_TEXT,
                 alignment=None if sign > 0 else 'right')
        painter.restore()


def pad_path(at, pad):
    path = QPainterPath()
    if pad.outline:
        path.addPolygon(QPolygonF([QPointF(*point) for point in pad.core_points(at)]))
        path.closeSubpath()
        return path
    width, height = pad.size
    rect = QRectF(-width / 2, -height / 2, width, height)
    if pad.shape == 'circle':
        path.addEllipse(rect)
    elif pad.radius:
        path.addRoundedRect(rect, pad.radius, pad.radius, Qt.SizeMode.AbsoluteSize)
    else:
        path.addRect(rect)
    return QTransform().translate(*at).rotate(pad.rotation).map(path)


def draw_pad_outline(painter, overlay, pixel):
    points, extension, closed, center, active = overlay
    shade = QColor(ACCENT)
    shade.setAlpha(55 if closed else 36)
    polygon = QPolygonF([QPointF(*at) for at in (*points, *extension)])
    if len(polygon) >= 3:
        painter.setBrush(shade)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawPolygon(polygon)
    path(painter, [*points, points[0]] if closed else points, ACCENT, 1.6 * pixel)
    if extension:
        path(painter, [points[-1], *extension, points[0]], '#9ecbff', 1.4 * pixel, dashed=True)
    if center:
        circle(painter, center, 3 * pixel, BACKGROUND, '#d2e7ff', pixel)
    for index, at in enumerate(points):
        radius = (4.7 if active == index else 3.4) * pixel
        box(painter, (at[0] - radius, at[1] - radius, at[0] + radius, at[1] + radius),
            fill='#edf6ff' if active == index or (not closed and index == 0) else '#12365f', border=ACCENT, width=1.2 * pixel)


def draw_pad(painter, at, pad, pixel, chosen=False, show_number=True, x_direction=1, ghost=False):
    color = '#5189cb' if ghost else '#e6b861' if pad.drill else board.layer_color(pad.side)
    border = ACCENT if chosen else ('#f7d490' if pad.drill else color)
    stroke = pixel * (2 if chosen else 0.65)
    if pad.testpoint and (opening := fabrication.pad_opening(pad, 'mask')) is not None and min(opening.size) > min(pad.size):
        painter.fillPath(pad_path(at, opening), QColor('#4c6c9d'))
    painter.setPen(pen(border, stroke))
    painter.setBrush(QColor(color))
    painter.drawPath(pad_path(at, pad))
    if pad.drill:
        first, last = pad.drill_points(at)
        bore = '#1a3354' if ghost else '#111722'
        if first == last:
            circle(painter, at, pad.drill / 2, bore)
        else:
            line(painter, first, last, bore, pad.drill)
    size = min(pad.size)
    if show_number and pad.testpoint and size / pixel > 14:
        height = min(0.55, size / 2)
        offset = size / 2 + height if pad.drill else height * 0.33
        text(painter, (at[0], at[1] + offset), pad.number, height, TEXT, True, 'center', x_direction)
    elif show_number and size / pixel > 17:
        text(painter, (at[0], at[1] + min(0.17, size / 8)), pad.number, min(0.52, size / 3),
             TEXT if pad.drill else '#331b23', True, 'center', x_direction)


def symbol_labels(part, at, symbol):
    left, top, right, bottom = symbol.body
    half_y = max(abs(top), abs(bottom)) if part['rotation'] % 180 == 0 else max(abs(left), abs(right))
    if symbol.drawing == 'testpoint':
        label_at = transform((17, 34), at, part['rotation'])
        yield label_at, references.display(part), 12, True, 'center'
        if part['value'] not in ('', symbol.value):
            yield (label_at[0], label_at[1] + 13), part['value'], 10.5, False, 'center'
        return
    yield (at[0], at[1] - half_y - (16 if symbol.drawing == 'led' else 9)), references.display(part), 12, True, 'center'
    yield (at[0], at[1] + half_y + 17), part['value'], 10.5, False, 'center'


def symbol_label_bounds(part, symbol):
    for (at_x, at_y), value, size, bold, alignment in symbol_labels(part, part['at'], symbol):
        width = text_width(value, size, bold)
        left = at_x - width / 2 if alignment == 'center' else at_x
        yield QRectF(left, at_y - size, width, size * 1.28)


def draw_symbol(painter, part, at, pixel, selected=False, ghost=False, symbol=None, shield_style=None):
    symbol = BUILTIN.symbols[part['symbol']] if symbol is None else symbol
    kind = symbol.drawing
    rotation = part['rotation']
    stroke = max(1.25, pixel)
    color = SELECT_BLUE if selected or ghost else INK
    painter.save()
    painter.translate(*at)
    painter.rotate(rotation)
    left, top, right, bottom = symbol.body
    if selected:
        box(painter, (left - 5, top - 5, right + 5, bottom + 5), '#dfedff', SELECT_BLUE, pixel)
    for graphic in symbol.graphics:
        draw_graphic(painter, graphic, color, pixel, selected)
    if kind in ('resistor', 'header2', 'header3', 'ne555'):
        box(painter, symbol.body, '#fff5e6', color, stroke)
    if kind == 'capacitor':
        line(painter, (left, top), (left, bottom), color, stroke * 1.3)
        line(painter, (right, top), (right, bottom), color, stroke * 1.3)
    if kind in ('led', 'diode'):
        painter.setPen(pen(color, stroke))
        painter.setBrush(QColor('#fff5e6'))
        painter.drawPolygon(QPolygonF([QPointF(left, top), QPointF(right, 0), QPointF(left, bottom)]))
        line(painter, (right, top), (right, bottom), color, stroke)
        if kind == 'led':
            for shift in (-7, 3):
                tip = (shift + 10, -23)
                path(painter, [(shift, -13), tip, (tip[0], tip[1] + 5)], color, stroke)
                line(painter, tip, (tip[0] - 5, tip[1]), color, stroke)
    if kind == 'testpoint':
        path(painter, [(0, 20), (5, 11), (11, -6), (17, -4), (11, 13), (5, 13)], color, stroke)
        tail = QPainterPath(QPointF(16, -5))
        tail.cubicTo(21, -14, 26, -10, 26, -3)
        tail.cubicTo(26, 3, 32, 5, 37, 0)
        painter.strokePath(tail, pen(color, stroke))
    if not all(part.get(key, True) for key in schematic_masks.PART_FIELDS):
        options = shield_style or schematic_masks.SHIELD_STYLE
        style = {'cross': Qt.BrushStyle.DiagCrossPattern, 'diagonal': Qt.BrushStyle.BDiagPattern,
                 'solid': Qt.BrushStyle.SolidPattern}[options['pattern']]
        tint = QColor(options['color'])
        tint.setAlpha(68 if options['pattern'] == 'solid' else 160)
        brush = QBrush(tint, style)
        brush.setTransform(QTransform.fromScale(max(1, pixel), max(1, pixel)))
        painter.fillRect(area_rect(symbol.body), brush)
    for pin in symbol.pins:
        if symbol.custom:
            draw_custom_pin(painter, pin, color, pixel)
            continue
        pin_x, pin_y = pin.at
        inside = schematic_masks.pin_end(symbol, pin)
        if kind != 'testpoint':
            line(painter, inside, pin.at, color, stroke)
        circle(painter, pin.at, 2.7, SHEET, color, stroke)
        if kind.startswith('header'):
            circle(painter, (10, pin_y), 2.6, color)
            if pixel < 2:
                text(painter, (-6, pin_y + 3), pin.name, 8, SHEET_TEXT)
        elif kind == 'ne555' and pixel < 2:
            text(painter, (inside[0] + (5 if pin_x < 0 else -5), pin_y + 3), pin.name, 9, SHEET_TEXT,
                 alignment=None if pin_x < 0 else 'right')
    painter.restore()
    if pixel < 2.8:
        for position, value, size, bold, alignment in symbol_labels(part, at, symbol):
            text(painter, position, value, size, SHEET_TEXT, bold, alignment)


def annotation_limits(item):
    size = item['size']
    return 0, -size, text_width(item['text'], size), size * 0.28


def area_rect(limits):
    left, top, right, bottom = limits
    return QRectF(left, top, right - left, bottom - top)


def stroke_area(outline, width):
    stroker = QPainterPathStroker()
    stroker.setWidth(width)
    stroker.setCapStyle(Qt.PenCapStyle.RoundCap)
    stroker.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return stroker.createStroke(outline)


def trace_path(points):
    outline = QPainterPath()
    if points:
        outline.moveTo(*points[0])
        for at in points[1:]:
            outline.lineTo(*at)
    return outline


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


def connector_limits(mark):
    width = max(36, text_width(mark['name'], 11, True) + 24)
    return 0, -10, 10 + width, 10


def rotated_corners(limits, at, rotation):
    left, top, right, bottom = limits
    return [transform((x_coord, y_coord), at, rotation) for x_coord in (left, right) for y_coord in (top, bottom)]


def short_area(item, padding=0):
    area = QPainterPath()
    area.setFillRule(Qt.FillRule.WindingFill)
    left, top, right, bottom = wire_markers.SHORT_BODY
    span = wire_markers.SHORT_HALF_SPAN
    area.addRect(area_rect((left - padding, top - padding, right + padding, bottom + padding)))
    area.addRect(area_rect((-span - padding, -2 - padding, span + padding, 2 + padding)))
    return QTransform().translate(*item['at']).rotate(item['rotation']).map(area)


def draw_short(painter, item, pixel, chosen=False, ghost=False):
    span = wire_markers.SHORT_HALF_SPAN
    left, top, right, bottom = wire_markers.SHORT_BODY
    color = SELECT_BLUE if chosen or ghost else WIRE
    painter.save()
    painter.translate(*item['at'])
    painter.rotate(item['rotation'])
    line(painter, (-span, 0), (span, 0), color, max(1.65, pixel * 1.4))
    painter.setPen(pen(color, max(1.15, pixel)))
    painter.setBrush(QColor('#dbeafe' if chosen or ghost else WIRE))
    painter.drawPolygon(QPolygonF([QPointF(left, 0), QPointF(0, top), QPointF(right, 0), QPointF(0, bottom)]))
    if chosen or ghost:
        for terminal in (-span, span):
            circle(painter, (terminal, 0), max(2, pixel * 1.65), '#ffffff', color, max(1, pixel))
    painter.restore()


def net_marker_name(kind, mark):
    if kind == 'power' and mark['style'] in ('gnd', 'agnd', 'pe') and mark['name'] == network_marks.POWER_STYLES[mark['style']][1]:
        return ''
    return mark['name']


def net_marker_label_at(kind, mark, at):
    if kind == 'diffmarker':
        offset = (23, -20)
    else:
        supply = mark['style'] in ('vcc', '5v')
        if mark['rotation'] in (90, 270):
            direction = 1 if (mark['rotation'] == 90) == supply else -1
            reach = (16 if supply else 25) + 6 + text_width(mark['name'], 11.5, True) / 2
            return at[0] + direction * reach, at[1] + 4
        offset = (0, -22 if supply else 30)
    at_x, at_y = transform(offset, at, mark['rotation'])
    return at_x, at_y + (11 if mark['rotation'] == 180 else 0)


def net_marker_area(kind, mark, at, padding=0):
    limits = (-2, -20, 41, 2) if kind == 'diffmarker' else (-12, -20, 12, 2) if mark['style'] in ('vcc', '5v') else (-12, -2, 12, 27)
    left, top, right, bottom = limits
    area = QPainterPath()
    area.setFillRule(Qt.FillRule.WindingFill)
    area.addRect(area_rect((left - padding, top - padding, right + padding, bottom + padding)))
    area = QTransform().translate(*at).rotate(mark['rotation']).map(area)
    if name := net_marker_name(kind, mark):
        at_x, at_y = net_marker_label_at(kind, mark, at)
        extent = text_width(name, 11.5, True) / 2 + padding + 2
        area.addRect(area_rect((at_x - extent, at_y - 9 - padding, at_x + extent, at_y + 8 + padding)))
    return area


def draw_net_marker(painter, kind, mark, at, pixel, chosen=False):
    color = SELECT_BLUE if chosen else INK if kind == 'diffmarker' else WIRE
    stroke = max(1.5, pixel * 1.25)
    painter.save()
    painter.translate(*at)
    painter.rotate(mark['rotation'])
    if kind == 'diffmarker':
        path(painter, [(0, 0), (11, -10), (17, -10), (23, -6), (29, -6), (34, -10), (39, -10)], color, stroke)
        path(painter, [(11, -14), (17, -14), (23, -18), (29, -18), (34, -14), (39, -14)], color, stroke)
    else:
        style = mark['style']
        if style in ('vcc', '5v'):
            line(painter, (0, 0), (0, -16), color, stroke)
            line(painter, (-12, -16), (12, -16), color, stroke)
        elif style == 'agnd':
            path(painter, [(0, 0), (0, 11)], color, stroke)
            path(painter, [(-11, 11), (11, 11), (0, 24), (-11, 11)], color, stroke)
        else:
            line(painter, (0, 0), (0, 13), color, stroke)
            for depth, width in ((13, 9), (17, 6), (21, 3)):
                line(painter, (-width, depth), (width, depth), color, stroke)
            if style == 'pe':
                circle(painter, (0, 13), 12, None, color, stroke)
    if chosen:
        circle(painter, (0, 0), max(2.2, pixel * 1.5), '#ffffff', color, max(1, pixel))
    painter.restore()
    if pixel < 3 and (name := net_marker_name(kind, mark)):
        text(painter, net_marker_label_at(kind, mark, at), name, 11.5, color, True, 'center')


def mask_outline(item):
    outline = QPainterPath()
    outline.addRect(area_rect(schematic_graphics.limits(schematic_masks.drawn_points(item))))
    return outline


def mask_badge(item, pixel):
    area = mask_outline(item).boundingRect()
    inset = min(5 * pixel, area.width() / 8, area.height() / 8)
    width = min(86 * pixel, area.width() - 2 * inset)
    height = min(21 * pixel, area.height() - 2 * inset)
    return QRectF(area.left() + inset, area.top() + inset, width, height) if width >= 13 * pixel and height >= 12 * pixel else QRectF()


def mask_handles(item):
    return schematic_masks.body_corners(schematic_graphics.limits(item['points']), (0, 0))


def draw_mask(painter, item, pixel, chosen=False, controls=False, ghost=False):
    outline = mask_outline(item)
    color = SELECT_BLUE if chosen or ghost else item['color']
    if item['fill'] or not item['enabled']:
        tint = QColor(item['fill'] or '#f2f6fc')
        tint.setAlpha(74 if ghost else 169 if item['enabled'] else 245)
        painter.fillPath(outline, tint)
    stroke = pen(color, max(item['width'], pixel * 1.2), ghost or not item['enabled'] or item['style'] == 'dash')
    if item['style'] == 'dot' and not ghost and item['enabled']:
        stroke.setStyle(Qt.PenStyle.DotLine)
    painter.strokePath(outline, stroke)
    badge = mask_badge(item, pixel)
    if not badge.isEmpty():
        accent = QColor('#eaf2ff' if item['enabled'] else '#f8faff')
        painter.setPen(pen(color, 0.8 * pixel))
        painter.setBrush(accent)
        painter.drawRoundedRect(badge, 3 * pixel, 3 * pixel)
        center_x, center_y = badge.left() + 7 * pixel, badge.center().y()
        arrow = ((-3, 1.7), (0, -1.7), (3, 1.7)) if item['enabled'] else ((-3, -1.7), (0, 1.7), (3, -1.7))
        path(painter, [(center_x + dx * pixel, center_y + dy * pixel) for dx, dy in arrow], color, 1.2 * pixel)
        if badge.width() > 62 * pixel and badge.height() >= 15 * pixel:
            caption = '屏蔽区域' if item['enabled'] else '已收起'
            text(painter, (center_x + 9 * pixel, center_y + 3.4 * pixel), caption, 10.5 * pixel, color, True)
    if controls and item['enabled']:
        for at in mask_handles(item):
            circle(painter, at, 3.1 * pixel, '#ffffff', color, 1.3 * pixel)


def schematic_bounds(sheet, catalog=BUILTIN, pages=None):
    pins, wires, marks = schematic.sheet_geometry(sheet, catalog, pages)
    positions = list(pins.values())
    positions.extend(at for path in wires.values() for at in path)
    for part in sheet['parts']:
        symbol = catalog.symbols[part['symbol']]
        positions.extend(rotated_corners(symbol.body, part['at'], part['rotation']))
        if part['symbol'] == schematic.PROBE_SYMBOL:
            for rect in symbol_label_bounds(part, symbol):
                positions.extend(((rect.left(), rect.top()), (rect.right(), rect.bottom())))
    for kind, mark, at in marks:
        if kind in ('connector', 'port'):
            positions.extend(rotated_corners(connector_limits(mark), at, mark['rotation']))
        elif kind != 'power':
            positions.extend((at, (at[0] + text_width(mark['name'], 11.5, True) + 6, at[1] - 23)))
    for kind in ('power', 'diffmarker'):
        for item in sheet[schematic.ANCHOR_COLLECTIONS[kind]]:
            area = net_marker_area(kind, item, schematic.anchor_at(pins, item['anchor'])).boundingRect()
            positions.extend(((area.left(), area.top()), (area.right(), area.bottom())))
    for item in sheet['texts']:
        positions.extend(rotated_corners(annotation_limits(item), item['at'], item['rotation']))
    for item in sheet['buses']:
        positions.extend(item['points'])
        start_x, start_y = item['points'][0]
        positions.append((start_x + text_width(item['name'], 13, True), start_y - 22))
    for item in sheet['blocks']:
        limits, _ = schematic.block_geometry(pages[item['child']])
        positions.extend(rotated_corners(limits, item['at'], 0))
    for item in sheet['graphics']:
        area = graphic_area(item).boundingRect()
        positions.extend(((area.left(), area.top()), (area.right(), area.bottom())))
    for item in sheet['tables']:
        bounds = schematic_table.bounds(item)
        positions.extend((bounds[:2], bounds[2:]))
    for item in sheet['mask_regions']:
        positions.extend(schematic_masks.drawn_points(item))
    for item in sheet['shorts']:
        area = short_area(item).boundingRect()
        positions.extend(((area.left(), area.top()), (area.right(), area.bottom())))
    if not positions:
        return -140, -80, 140, 80
    x_values, y_values = zip(*positions)
    return min(x_values) - 40, min(y_values) - 36, max(x_values) + 40, max(y_values) + 40


def draw_connector(painter, at, mark, pixel, selected, port=False):
    _, top, right, bottom = connector_limits(mark)
    input_tip = mark['direction'] in ('input', 'bidirectional')
    output_tip = mark['direction'] in ('output', 'bidirectional')
    start_side, end_side = 18 if input_tip else 10, right - 8 if output_tip else right
    points = [(start_side, top), (end_side, top)]
    if output_tip:
        points.append((right, 0))
    points.extend(((end_side, bottom), (start_side, bottom)))
    if input_tip:
        points.append((10, 0))
    painter.save()
    painter.translate(*at)
    painter.rotate(mark['rotation'])
    color = SELECT_BLUE if selected else SHEET_TEXT
    line(painter, (0, 0), (10, 0), color, max(pixel, 1.15))
    circle(painter, (0, 0), max(1.8, pixel * 1.15), color)
    painter.setPen(pen(color, max(pixel, 1.15)))
    painter.setBrush(QColor('#dbeaff' if selected else '#fffefa' if port else '#eef5ff'))
    painter.drawPolygon(QPolygonF([QPointF(*point) for point in points]))
    if port:
        line(painter, (start_side + 3, top + 4), (start_side + 3, bottom - 4), color, max(pixel, 1))
    painter.translate((10 + right) / 2, 0)
    if mark['rotation'] >= 180:
        painter.rotate(180)
    if pixel < 3:
        text(painter, (0, 4), mark['name'], 11, color, True, 'center')
    painter.restore()


def draw_annotation(painter, at, item, pixel, selected):
    painter.save()
    painter.translate(*at)
    painter.rotate(item['rotation'])
    if selected:
        box(painter, annotation_limits(item), '#eff6ff', SELECT_BLUE, pixel)
    text(painter, (0, 0), item['text'], item['size'], SELECT_BLUE if selected else '#293546')
    painter.restore()


def draw_no_connect(painter, at, pixel, selected):
    mark_x, mark_y = at
    radius, stroke = max(4.6, pixel * 3.4), max(1.3, pixel * 1.35)
    color = SELECT_BLUE if selected else '#394b86'
    line(painter, (mark_x - radius, mark_y - radius), (mark_x + radius, mark_y + radius), color, stroke)
    line(painter, (mark_x - radius, mark_y + radius), (mark_x + radius, mark_y - radius), color, stroke)


def draw_bus(painter, item, pixel, selected, ghost=False):
    color = SELECT_BLUE if selected else BUS
    path(painter, item['points'], color, max(3.6, pixel * 2.4), dashed=ghost)
    if item['points'] and pixel < 3:
        start_x, start_y = item['points'][0]
        text(painter, (start_x, start_y - 7), item['name'], 13, color, True)


def draw_bus_entry(painter, entry, name, pixel, selected):
    color = SELECT_BLUE if selected else BUS
    line(painter, entry['at'], entry['anchor'], color, max(1.9, pixel * 1.5))
    mark_x, mark_y = entry['anchor']
    width = max(3, pixel * 2)
    box(painter, (mark_x - width / 2, mark_y - width / 2, mark_x + width / 2, mark_y + width / 2), SHEET, color, max(0.9, pixel))
    if pixel < 2.8:
        text(painter, (mark_x + 5, mark_y - 5 if mark_y < entry['at'][1] else mark_y + 11), name, 10, color)


def draw_block(painter, item, child, pixel, selected):
    bounds, pins = schematic.block_geometry(child)
    _, _, width, _ = bounds
    stroke = max(1.25, pixel)
    color = SELECT_BLUE if selected else SHEET_TEXT
    painter.save()
    painter.translate(*item['at'])
    box(painter, bounds, '#f7faff', color, stroke)
    box(painter, (0, 0, width, 22), '#dfedff' if selected else '#eaf2ff', color, stroke)
    if pixel < 3:
        painter.save()
        painter.setClipRect(QRectF(5, 1, width - 10, 20))
        heading = QFontMetricsF(drawing_font(12, True)).elidedText(child['name'], Qt.TextElideMode.ElideRight, round((width - 12) * 10))
        text(painter, (width / 2, 15), heading, 12, color, True, 'center')
        painter.restore()
    for port, outer, inner in pins:
        line(painter, outer, inner, color, stroke)
        circle(painter, outer, max(2.2, pixel * 1.4), SHEET, color, stroke)
        if pixel < 3:
            output = port['direction'] == 'output'
            name = QFontMetricsF(drawing_font(11, False)).elidedText(port['name'], Qt.TextElideMode.ElideRight, round((width - 16) * 10))
            text(painter, (inner[0] - 6 if output else inner[0] + 6, inner[1] + 4), name, 11, color,
                 alignment='right' if output else None)
    painter.restore()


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


def draw_schematic(painter, sheet, pixel, junctions, scene=None, catalog=BUILTIN, pages=None):
    scene = scene or {}
    preview = scene.get('drag', {})
    selection = scene.get('selections', ())
    primary = scene.get('selection')
    pins = schematic.pin_positions(sheet, preview, catalog, pages)
    net = scene.get('highlighted_net')
    membership = scene.get('net_membership', {})
    member_names = {item['id']: bus.members(item['name']) for item in sheet['buses']}
    for item in sorted(sheet['graphics'], key=lambda item: item['type'] != 'image'):
        target = ('graphic', item['id'])
        draw_sheet_graphic(painter, scene.get('graphic_drag', {}).get(item['id'], item), pixel,
                           target in selection, controls=primary == target)
    table_id, cells, editing = scene.get('table_cells', (None, (), None))
    for original in sheet['tables']:
        target = ('table', original['id'])
        item = scene.get('table_drag', {}).get(original['id'], original)
        draw_table(painter, item, pixel, selected=target in selection, handles=primary == target,
                   cells=cells if table_id == item['id'] else (), editing=editing if table_id == item['id'] else None)
    for item in sheet['buses']:
        draw_bus(painter, item, pixel, ('bus', item['id']) in selection)
    for wire in sheet['wires']:
        chosen = ('wire', wire['id']) in selection or (net and membership['wire'].get(wire['id']) == net)
        path(painter, schematic.wire_points(pins, wire), SELECT_BLUE if chosen else WIRE, max(1.65, pixel * 1.4) * (1.7 if chosen else 1))
    for item in sheet['shorts']:
        chosen = ('short', item['id']) in selection or (net and membership['short'].get(item['id']) == net)
        draw_short(painter, item, pixel, chosen)
    if not preview:
        for at in junctions:
            circle(painter, at, max(2.8, pixel * 1.8), WIRE)
    for item in sheet['blocks']:
        origin = preview.get(('block', item['id']), item['at'])
        draw_block(painter, {**item, 'at': origin}, pages[item['child']], pixel, ('block', item['id']) in selection)
    for part in sheet['parts']:
        draw_symbol(painter, part, preview.get(part['ref'], part['at']), pixel, ('part', part['ref']) in selection,
                    symbol=catalog.symbols[part['symbol']], shield_style=scene.get('shield_style'))
    for label in sheet['labels']:
        at = schematic.anchor_at(pins, label['anchor'])
        chosen = ('label', label['id']) in selection or (net and membership['label'].get(label['id']) == net)
        draw_label(painter, at, label['name'], pixel, chosen)
    for kind in ('connector', 'port'):
        for mark in sheet[schematic.MARK_COLLECTIONS[kind]]:
            at = schematic.anchor_at(pins, mark['anchor'])
            if kind == 'port':
                at = (scene.get('port_drag') or {}).get(mark['id'], at)
            chosen = (kind, mark['id']) in selection or (net and membership[kind].get(mark['id']) == net)
            draw_connector(painter, at, mark, pixel, chosen, port=kind == 'port')
    for kind in ('power', 'diffmarker'):
        for item in sheet[schematic.ANCHOR_COLLECTIONS[kind]]:
            at = schematic.anchor_at(pins, item['anchor'])
            at = scene.get('marker_drag', {}).get((kind, item['id']), at)
            chosen = (kind, item['id']) in selection or (net and membership[kind].get(item['id']) == net)
            draw_net_marker(painter, kind, item, at, pixel, chosen)
    for entry in sheet['bus_entries']:
        chosen = ('busentry', entry['id']) in selection or (net and membership['busentry'].get(entry['id']) == net)
        draw_bus_entry(painter, entry, member_names[entry['bus']][entry['member']], pixel, chosen)
    for item in sheet['texts']:
        draw_annotation(painter, scene.get('text_drag', {}).get(item['id'], item['at']), item, pixel, ('text', item['id']) in selection)
    for item in sheet['no_connects']:
        identity = f'{item["ref"]}.{item["pin"]}'
        draw_no_connect(painter, pins[(item['ref'], item['pin'])], pixel, ('noconnect', identity) in selection)
    for original in sheet['mask_regions']:
        target = 'mask', original['id']
        item = scene.get('mask_drag', {}).get(original['id'], original)
        draw_mask(painter, item, pixel, target in selection, primary == target)
    if ghost_mask := scene.get('mask_ghost'):
        draw_mask(painter, ghost_mask, pixel, ghost=True)
    for pin in scene.get('net_pins', ()):
        if (at := pins.get(tuple(pin))) is not None:
            circle(painter, at, max(4.5, pixel * 3.5), None, SELECT_BLUE, max(1.25, pixel))
    if scene.get('ghost') is not None:
        ghost = scene['ghost']
        draw_symbol(painter, ghost, ghost['at'], pixel, ghost=True, symbol=catalog.symbols[ghost['symbol']])
    if scene.get('label') is not None:
        draw_label(painter, scene['label'][0], scene['label'][1], pixel, True)
    if scene.get('connector_ghost') is not None:
        at, mark = scene['connector_ghost']
        draw_connector(painter, at, mark, pixel, True)
    if scene.get('port_ghost') is not None:
        at, mark = scene['port_ghost']
        draw_connector(painter, at, mark, pixel, True, port=True)
    if (ghost := scene.get('block_ghost')) is not None:
        draw_block(painter, ghost, ghost.get('page') or pages[ghost['child']], pixel, True)
    if (ghost := scene.get('bus_ghost')) is not None:
        draw_bus(painter, ghost, pixel, True, ghost=True)
    for entry, name in scene.get('entry_ghosts', ()):
        draw_bus_entry(painter, entry, name, pixel, True)
    for entry, name, points in scene.get('fanout_ghosts', ()):
        draw_bus_entry(painter, entry, name, pixel, True)
        path(painter, points, SELECT_BLUE, max(1.6, pixel * 1.4), dashed=True)
    if (annotation := scene.get('annotation_ghost')) is not None:
        draw_annotation(painter, annotation['at'], annotation, pixel, True)
    if scene.get('nc_ghost') is not None:
        draw_no_connect(painter, scene['nc_ghost'], pixel, True)
    if (ghost := scene.get('short_ghost')) is not None:
        draw_short(painter, ghost, pixel, ghost=True)
    if (ghost := scene.get('net_marker_ghost')) is not None:
        kind, item, at = ghost
        draw_net_marker(painter, kind, item, at, pixel, True)
    if (junction := scene.get('junction_ghost')) is not None:
        at, snapped = junction
        at_x, at_y = at
        span = 9 * pixel
        color = SELECT_BLUE if snapped else '#8495ae'
        line(painter, (at_x - span, at_y), (at_x + span, at_y), color, pixel)
        line(painter, (at_x, at_y - span), (at_x, at_y + span), color, pixel)
        circle(painter, at, max(2.8, 2.7 * pixel), color if snapped else None, color, pixel)
    if (ghost := scene.get('graphic_ghost')) is not None:
        draw_sheet_graphic(painter, ghost, pixel, ghost=True)
    if (ghost := scene.get('table_ghost')) is not None:
        draw_table(painter, ghost, pixel, ghost=True)
    if (origin := scene.get('table_origin')) is not None:
        point_handles(painter, [origin], pixel)
    if (points := scene.get('graphic_guide')):
        path(painter, points, SELECT_BLUE, pixel, dashed=True)
        point_handles(painter, points, pixel)
    path(painter, scene.get('draft', ()), SELECT_BLUE, max(1.5, pixel * 1.6), dashed=True)


def draw_label(painter, at, name, pixel, selected):
    color = SELECT_BLUE if selected else SHEET_TEXT
    at_x, at_y = at
    circle(painter, at, max(2.5, pixel * 1.8), color)
    if pixel < 2.8:
        line(painter, at, (at_x, at_y - 9), color, max(pixel, 1))
        width = text(painter, (at_x + 3, at_y - 11), name, 11.5, color, True)
        line(painter, (at_x, at_y - 7), (at_x + width + 6, at_y - 7), color, max(pixel, 1))


def profile_path(outline):
    contour = QPainterPath()
    kind = outline['type']
    if kind == 'rect':
        left, top, right, bottom = outline['bounds']
        contour.addRect(QRectF(left, top, right - left, bottom - top))
    elif kind == 'circle':
        contour.addEllipse(QPointF(*outline['center']), outline['radius'], outline['radius'])
    else:
        contour.addPolygon(QPolygonF([QPointF(*at) for at in outline['points']]))
        if len(outline['points']) >= 3:
            contour.closeSubpath()
    return contour


def board_profiles(scene):
    pcb = scene['doc']['pcb']
    drag_target, drag_shape = scene['shape_drag'] or (None, None)
    outlines = [(('outline', 'Edge.Cuts'), pcb['outline'])]
    outlines.extend((('cutout', cutout['id']), cutout['shape']) for cutout in pcb['cutouts'])
    return [(target, drag_shape if target == drag_target else outline) for target, outline in outlines]


def pour_paths(zones, fills):
    paths = {}
    for zone in zones:
        islands = fills[zone['id']]
        if not islands:
            continue
        layer = zone['layer']
        if layer not in paths:
            paths[layer] = QPainterPath()
            paths[layer].setFillRule(Qt.FillRule.WindingFill)
        outline = paths[layer]
        for island in islands:
            for index, ring in enumerate((island.polygon.exterior, *island.polygon.interiors)):
                points = ring.coords if ring.is_ccw == (index == 0) else reversed(ring.coords)
                outline.addPolygon(QPolygonF([QPointF(*at) for at in points]))
                outline.closeSubpath()
    return paths


def point_handles(painter, points, pixel):
    for point_x, point_y in points:
        radius = pixel * 3.8
        box(painter, (point_x - radius, point_y - radius, point_x + radius, point_y + radius), BACKGROUND, ACCENT, pixel * 1.2)


def handles(painter, outline, pixel):
    if outline['type'] == 'polygon':
        point_handles(painter, outline['points'], pixel)


def draw_silk(painter, scene, pixel):
    lines, texts = scene['silk']
    shapes = scene['doc']['pcb']['silk_shapes']
    selection, current = scene['selections'], scene['drawing_layer']
    for layer in sorted(board.SILK_LAYERS, key=lambda key: key == current):
        if not scene['layers'][layer]:
            continue
        _, color = board.SILK_LAYERS[layer]
        for item in lines:
            if item['layer'] == layer:
                chosen = ('silkline', item['id']) in selection
                path(painter, item['points'], ACCENT if chosen else color, max(item['width'], pixel))
                if scene['selection'] == ('silkline', item['id']):
                    point_handles(painter, item['points'], pixel)
        for item in shapes:
            if item['layer'] == layer:
                chosen = ('silkshape', item['id']) in selection
                painter.strokePath(profile_path(item['shape']), pen(ACCENT if chosen else color, max(item['width'], pixel)))
        for item, outline in texts:
            if item['layer'] == layer:
                chosen = ('silktext', item['id']) in selection
                painter.fillPath(outline, QColor(ACCENT if chosen else color))
                if chosen:
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.setPen(pen(ACCENT, pixel, dashed=True))
                    painter.drawRect(outline.boundingRect().adjusted(-pixel * 2, -pixel * 2, pixel * 2, pixel * 2))
    if scene['silk_ghost'] is not None:
        painter.fillPath(scene['silk_ghost'], QColor(ACCENT))
    if scene['shape_tool'] == 'silkline':
        path(painter, scene['draft'], ACCENT, max(scene['silk_width'], pixel), dashed=True)
        if len(scene['draft']) == 1:
            circle(painter, scene['draft'][0], pixel * 2.5, ACCENT)


def draw_routing(painter, overlay, pixel, vias):
    plan, blocked = overlay['plan'], overlay['blocked']
    color = BLOCKED if blocked else ROUTING_COLORS[0]
    if overlay.get('guide'):
        path(painter, overlay['guide'], '#86bdff', pixel * 1.6, dashed=True)
    if overlay['tuning']:
        path(painter, overlay['anchors'], BLOCKED if blocked else '#64738a', pixel * 1.15, dashed=True)
    if plan:
        if not blocked:
            removed = set(plan.removed_vias)
            for track in plan.removed_sections:
                path(painter, track['points'], '#ff9c88', max(pixel * 2.2, track['width'] + pixel), dashed=True)
            for via in vias:
                if via['id'] in removed:
                    circle(painter, via['at'], max(via['diameter'] / 2, pixel * 3) + pixel * 1.5, None, '#ff9c88', pixel * 1.6)
        nets = list(dict.fromkeys(track['net'] for track in plan.tracks))
        for track in plan.tracks:
            tint = BLOCKED if blocked else ROUTING_COLORS[nets.index(track['net']) % len(ROUTING_COLORS)]
            width = max(track['width'], pixel * 1.6)
            path(painter, track['points'], '#263b59', width + pixel * 2.2)
            path(painter, track['points'], tint, width, dashed=blocked)
        for via in plan.vias:
            circle(painter, via['at'], max(via['diameter'] / 2, pixel * 3.5), '#192941', color, pixel * 1.4)
            circle(painter, via['at'], max(via['drill'] / 2, pixel * 1.4), color)
    for track in overlay['reachable']:
        width = max(track['width'], pixel * 1.6)
        path(painter, track['points'], '#263b59', width + pixel * 2.2)
        path(painter, track['points'], ROUTING_COLORS[0], width)
    if overlay['stop'] is not None:
        circle(painter, overlay['stop'], pixel * 4.2, '#192941', BLOCKED, pixel * 1.4)
    for at in overlay['anchors']:
        circle(painter, at, pixel * 4.3, None, color, pixel * 1.35)


def draw_pcb(painter, scene, pixel, outlines):
    route = scene.get('routing')
    replacements = {item.get('id') for item in route['plan'].tracks} if route and route['plan'] and not route['blocked'] else set()
    pcb = scene['doc']['pcb']
    show, selection, primary = scene['layers'], scene['selections'], scene['selection']
    copper = scene['copper']
    catalog = scene['catalog']
    x_direction = scene['x_direction']
    pads = board.pad_targets(pcb, catalog, scene['drag'], scene.get('pad_drag'))
    floating = scene.get('floating', ())
    net = scene['highlighted_net']
    if show['Edge.Cuts']:
        for target, outline in outlines:
            chosen = target in selection
            painter.strokePath(profile_path(outline), pen(ACCENT if chosen else EDGE, pixel * (2 if chosen else 1.45)))
            if primary == target:
                handles(painter, outline, pixel)
        if pcb['outline']['type'] == 'rect':
            left, top, _, _ = profile.bounds(pcb['outline'])
            line(painter, (left - 6 * pixel, top), (left + 13 * pixel, top), EDGE, pixel)
            line(painter, (left, top - 6 * pixel), (left, top + 13 * pixel), EDGE, pixel)
    active = scene['active_layer']
    drag_target, drag_shape = scene['shape_drag'] or (None, None)
    for layer in sorted(copper, key=lambda layer: layer == active):
        if not show[layer]:
            continue
        if show['Pours']:
            color = QColor(board.layer_color(layer))
            color.setAlpha(96 if layer == active else 40)
            if layer in scene['fill_paths']:
                painter.fillPath(scene['fill_paths'][layer], color)
            for zone in pcb['pours']:
                if zone['layer'] != layer:
                    continue
                target = ('pour', zone['id'])
                chosen = target in selection
                highlighted = net and net == zone['net']
                if chosen or highlighted or not scene['filled_ids'][zone['id']]:
                    outline = drag_shape if drag_target == target else zone['shape']
                    painter.strokePath(profile_path(outline), pen(ACCENT if chosen or highlighted else board.layer_color(layer), pixel * 1.3, dashed=True))
                    if primary == target and not zone.get('locked', False):
                        handles(painter, outline, pixel)
        for track in pcb['tracks']:
            if track['layer'] == layer and track['id'] not in replacements:
                chosen = ('track', track['id']) in selection
                if chosen or (net and net == track['net']):
                    path(painter, track['points'], TEXT if chosen else ACCENT, max(pixel * 3, track['width'] + pixel * 3))
                color = QColor(board.layer_color(layer))
                if layer != active and not chosen:
                    color.setAlpha(190)
                path(painter, track['points'], color, max(pixel * 1.25, track['width']))
    if show['Keepouts']:
        for region in pcb['keepouts']:
            if region['layers'] != 'all' and not any(show[layer] for layer in region['layers']):
                continue
            target = ('keepout', region['id'])
            chosen = target in selection
            outline = drag_shape if drag_target == target else region['shape']
            mask = profile_path(outline)
            tint = QColor(KEEPOUT)
            tint.setAlpha(82 if chosen else 48)
            painter.fillPath(mask, QBrush(tint, Qt.BrushStyle.BDiagPattern))
            painter.strokePath(mask, pen(ACCENT if chosen else KEEPOUT, pixel * (1.75 if chosen else 1.35), dashed=True))
            if primary == target:
                handles(painter, outline, pixel)
    if show['Rats']:
        for first, second in scene['airwires']:
            if any(len(endpoint) == 2 and endpoint[0] in floating for endpoint in (first, second)):
                continue
            highlighted = net and pads[first][2] == net
            path(painter, [pads[first][0], pads[second][0]], ACCENT if highlighted else '#879fe3', pixel * (2 if highlighted else 1.15), dashed=True)
    for place in pcb['placements']:
        identity = place['ref']
        if identity in floating:
            continue
        if identity in scene['drag']:
            place = {**place, 'at': scene['drag'][identity]}
        chosen = ('placement', identity) in selection
        footprint = catalog.footprints[place['footprint']]
        layer = board.component_layer(place, 'SilkS')
        body_on = show['Bodies'] and show[board.component_layer(place)]
        graphic_on = footprint.graphics and show[layer]
        if graphic_on:
            painter.save()
            painter.translate(*place['at'])
            painter.rotate(place['rotation'])
            if place['side'] == 'bottom':
                painter.scale(-1, 1)
            for graphic in footprint.graphics:
                draw_graphic(painter, graphic, ACCENT if chosen else board.SILK_LAYERS[layer][1], pixel, chosen)
            painter.restore()
        if body_on:
            left, top, right, bottom = board.body_bounds(place, footprint)
            if not graphic_on:
                box(painter, (left, top, right, bottom), border=ACCENT if chosen else '#8195ae', width=max(0.09, pixel))
            if pixel < 0.25:
                center_x = (left + right) / 2
                size = max(0.8, pixel * 11)
                text(painter, (center_x, top - size * 0.5), references.display(place), size, ACCENT if chosen else TEXT, True, 'center', x_direction)
                text(painter, (center_x, bottom + size * 1.4), place.get('value', ''), size * 0.8, MUTED, alignment='center', x_direction=x_direction)
    if show['Pads']:
        for endpoint, (at, pad, pad_net) in pads.items():
            identity = endpoint[0]
            kind = 'placement' if len(endpoint) == 2 else 'pad'
            if kind == 'placement' and identity in floating:
                continue
            pad = board.visible_pad(pad, copper, show, active)
            if pad is None:
                continue
            chosen = (kind, identity) in selection or (net and pad_net == net)
            draw_pad(painter, at, pad, pixel, chosen, x_direction=x_direction)
        for via in pcb['vias']:
            span = board.via_layers(via, copper)
            if not any(show[layer] for layer in span):
                continue
            chosen = ('via', via['id']) in selection or (net and net == via['net'])
            at = scene['via_drag'].get(via['id'], via['at'])
            color = '#d3aefc' if span == copper else board.layer_color(active if active in span else span[0])
            circle(painter, at, via['diameter'] / 2, color, ACCENT if chosen else None, pixel)
            circle(painter, at, via['drill'] / 2, '#111722')
    if scene['outline'] is not None:
        outline = scene['outline']
        tool = scene['shape_tool']
        color = {'pour': board.layer_color(active), 'keepout': KEEPOUT, 'silkshape': ACCENT}.get(tool, EDGE)
        width = max(scene['silk_width'], pixel) if tool == 'silkshape' else pixel * 1.6
        painter.strokePath(profile_path(outline), pen(color, width, dashed=True))
        if outline['type'] == 'polygon':
            for at in outline['points']:
                circle(painter, at, pixel * 2.5, color)
    draw_silk(painter, scene, pixel)
    if draft_pad := scene.get('pad_ghost'):
        painter.save()
        painter.setOpacity(0.7)
        pad = library.make_pad(draft_pad)
        draw_pad(painter, pad.at, pad, pixel, True, x_direction=x_direction, ghost=True)
        painter.restore()
    if overlay := scene.get('routing'):
        draw_routing(painter, overlay, pixel, pcb['vias'])
    if overlay := scene.get('pad_outline'):
        draw_pad_outline(painter, overlay, pixel)


def draw_paste(painter, preview, pixel, x_direction, copper, active):
    fragment, offset, catalog, pages, keys = preview
    painter.save()
    painter.translate(*offset)
    painter.setOpacity(0.62)
    if fragment['view'] == 'schematic':
        draw_schematic(painter, fragment['root'], pixel, (), {'selections': keys}, catalog, pages)
    else:
        for kind, items in fragment['objects'].items():
            for item in items:
                if kind == 'placement':
                    draw_placement_ghost(painter, item, catalog, pixel, x_direction, copper, active)
                elif kind == 'pad':
                    pad = library.make_pad(item).at_layer(active, copper)
                    draw_pad(painter, item['at'], pad, pixel, True, x_direction=x_direction, ghost=True)
                elif 'shape' in item:
                    width = max(item['width'], pixel) if kind == 'silkshape' else pixel * 1.6
                    painter.strokePath(profile_path(item['shape']), pen(ACCENT, width, dashed=True))
                elif kind == 'silktext':
                    painter.fillPath(silk.text_path(item), QColor(ACCENT))
                elif 'points' in item:
                    path(painter, item['points'], ACCENT, max(pixel * 1.25, item['width']), dashed=True)
                else:
                    circle(painter, item['at'], item['diameter'] / 2, None, ACCENT, pixel)
    painter.restore()


def draw_placement_ghost(painter, item, catalog, pixel, x_direction, copper, active):
    outline = board.footprint_bounds(item, catalog, copper)
    shade = QColor(ACCENT)
    shade.setAlpha(40)
    area = area_rect(outline)
    painter.fillRect(area, shade)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(pen(ACCENT, pixel * 1.4, dashed=True))
    painter.drawRect(area)
    footprint = catalog.footprints[item['footprint']]
    for at, pad in board.placed_pads(item, footprint):
        draw_pad(painter, at, pad.at_layer(active, copper), pixel, True, False, x_direction=x_direction, ghost=True)
    if area.width() > pixel * 21:
        text(painter, (area.center().x(), area.top() - 4 * pixel), item['ref'], pixel * 12,
             '#a9d5ff', True, 'center', x_direction)


def draw_array_overlay(painter, overlay, pixel, color):
    pivot, guide, center, radius = overlay
    if center is not None:
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(pen(color, pixel, dashed=True))
        painter.drawEllipse(QPointF(*center), radius, radius)
        circle(painter, center, pixel * 3.4, None, color, pixel)
    if guide is not None:
        elbow = guide[0], pivot[1]
        path(painter, [pivot, elbow, guide], color, pixel, dashed=True)
        circle(painter, guide, pixel * 4, None, color, pixel)
    circle(painter, pivot, pixel * 4, None, color, pixel * 1.3)


def draw_region_overlay(painter, overlay, pixel):
    limits, rejected = overlay
    color = '#ff9da9' if rejected else '#80b9ff'
    shade = QColor(color)
    shade.setAlpha(27)
    painter.setBrush(shade)
    painter.setPen(pen(color, pixel, dashed=True))
    painter.drawRect(area_rect(limits))
    left, top, right, bottom = limits
    radius = min(pixel * 6, (right - left) / 3, (bottom - top) / 3)
    for at_x, sign_x in ((left, 1), (right, -1)):
        for at_y, sign_y in ((top, 1), (bottom, -1)):
            path(painter, [(at_x + sign_x * radius, at_y), (at_x, at_y), (at_x, at_y + sign_y * radius)], color, pixel * 2)


def measurement_badge(painter, at, label, scene, main=False):
    font = QFont('Segoe UI')
    font.setPixelSize(13 if main else 11)
    font.setWeight(QFont.Weight.DemiBold)
    painter.setFont(font)
    size = painter.fontMetrics().horizontalAdvance(label) + (18 if main else 12)
    height = 25 if main else 19
    if not (-5 <= at[0] <= scene['width'] + 5 and -5 <= at[1] <= scene['height'] + 5):
        return
    left = max(4, min(at[0] - size / 2, scene['width'] - size - 4))
    top = max(4, min(at[1] - height / 2, scene['height'] - height - 4))
    rect = QRectF(left, top, size, height)
    painter.setPen(pen('#73b9ff' if main else '#36577e', 1))
    painter.setBrush(QColor('#14315a' if main else '#13253d'))
    painter.drawRoundedRect(rect, 5, 5)
    painter.setPen(QColor('#f3f9ff' if main else '#b6daff'))
    painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)


def draw_measurements(painter, scene, data):
    origin_x, origin_y = scene['origin']
    scale = scene['scale']

    def screen(at):
        return origin_x + at[0] * scale * scene['x_direction'], origin_y + at[1] * scale

    def ruler(start, end, readings, main):
        first, last = screen(start), screen(end)
        corner = last[0], first[1]
        angled = abs(first[0] - last[0]) >= 7 and abs(first[1] - last[1]) >= 7
        if main and angled:
            path(painter, [first, corner, last], '#69a7fa', 1, dashed=True)
        line(painter, first, last, '#081424', 4)
        line(painter, first, last, '#99cbff' if main else '#6a9ad4', 1.8 if main else 1.2)
        for at in (first, last):
            circle(painter, at, 4 if main else 3.2, '#15325c', '#b4dbff', 1.4)
        if main and angled and abs(first[0] - last[0]) >= 90:
            measurement_badge(painter, ((first[0] + last[0]) / 2, first[1] - 15), 'ΔX ' + readings['dx'], scene)
        if main and angled and abs(first[1] - last[1]) >= 54:
            offset = 43 if last[0] >= first[0] else -43
            measurement_badge(painter, (last[0] + offset, (first[1] + last[1]) / 2), 'ΔY ' + readings['dy'], scene)
        label = readings['distance']
        if main and data['show_angle'] and readings['angle'] != '—':
            label += '  ·  ' + readings['angle']
        if main and data['conversion']:
            label += '  /  ' + data['conversion']
        middle = (first[0] + last[0]) / 2, (first[1] + last[1]) / 2
        measurement_badge(painter, (middle[0], middle[1] - (0 if angled else 19)), label, scene, main)

    for start, end in data['history']:
        ruler(start, end, measurement.display(measurement.report(start, end, data['unit'])), False)
    points, hover = data['points'], data['hover']
    if len(points) == 2:
        ruler(*points, data['display'], True)
    elif points and hover is not None:
        ruler(points[0], hover, data['display'], True)
    else:
        for at in (*points, *((hover,) if hover is not None else ())):
            circle(painter, screen(at), 5.5, None, '#9acbff', 1.6)


def draw(painter, scene):
    width, height = scene['width'], scene['height']
    origin_x, origin_y = scene['origin']
    scale = scene['scale']
    scale_x = scale * scene['x_direction']
    mode = scene['mode']
    painter.fillRect(QRectF(0, 0, width + 1, height + 1), QColor(BACKGROUND if mode == 'pcb' else SHEET))
    outlines = board_profiles(scene) if mode == 'pcb' else []
    if mode == 'pcb' and scene['layers']['Edge.Cuts']:
        silhouette = QPainterPath()
        silhouette.setFillRule(Qt.FillRule.OddEvenFill)
        for _, outline in outlines:
            silhouette.addPath(profile_path(outline))
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(origin_x, origin_y)
        painter.scale(scale_x, scale)
        painter.fillPath(silhouette, QColor(BOARD_BACKGROUND))
        painter.restore()
    if scene['show_grid']:
        draw_grid(painter, scene)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.translate(origin_x, origin_y)
    painter.scale(scale_x, scale)
    pixel = 1 / scale
    if mode == 'schematic':
        draw_schematic(painter, scene['sheet'], pixel, scene['junctions'], scene, scene['catalog'], scene['pages'])
        if (focus := scene.get('table_mask')) is not None:
            mask = QPainterPath()
            mask.setFillRule(Qt.FillRule.OddEvenFill)
            mask.addRect(QRectF(-origin_x * pixel, -origin_y * pixel, width * pixel, height * pixel).united(area_rect(focus)))
            mask.addRect(area_rect(focus))
            painter.fillPath(mask, QColor('#541c2333'))
    else:
        draw_pcb(painter, scene, pixel, outlines)
    if (region_overlay := scene.get('region_overlay')) is not None:
        draw_region_overlay(painter, region_overlay, pixel)
    if (preview := scene.get('paste_preview')) is not None:
        draw_paste(painter, preview, pixel, scene['x_direction'], scene['copper'], scene['active_layer'])
    if (array_overlay := scene.get('array_overlay')) is not None:
        draw_array_overlay(painter, array_overlay, pixel, SELECT_BLUE if mode == 'schematic' else ACCENT)
    if (moving := scene.get('moving')) is not None:
        areas, offset = moving
        painter.save()
        painter.translate(*offset)
        for area in areas:
            painter.strokePath(area, pen(SELECT_BLUE if mode == 'schematic' else ACCENT, pixel, dashed=True))
        painter.restore()
    if (selection_path := scene.get('select_path')) is not None:
        points, closed = selection_path
        color = SELECT_BLUE if mode == 'schematic' else ACCENT
        if closed and len(points) >= 3:
            shade = QColor(color)
            shade.setAlpha(30)
            outline = trace_path(points)
            outline.closeSubpath()
            painter.fillPath(outline, shade)
            painter.strokePath(outline, pen(color, pixel, dashed=True))
        else:
            path(painter, points, color, pixel, dashed=True)
        point_handles(painter, points[:-1], pixel)
    if (marquee := scene.get('marquee')) is not None:
        bounds, crossing = marquee
        color = QColor(SELECT_BLUE if mode == 'schematic' else ACCENT)
        shade = QColor(color)
        shade.setAlpha(22 if crossing else 38)
        outline = area_rect(bounds)
        painter.fillRect(outline, shade)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(pen(color, pixel, dashed=crossing))
        painter.drawRect(outline)
    if scene['target'] is not None:
        circle(painter, scene['target'], pixel * 6, None, SELECT_BLUE if mode == 'schematic' else ACCENT, pixel * 1.2)
    painter.restore()
    if data := scene.get('measurements'):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        draw_measurements(painter, scene, data)
    if (point := scene.get('jump_point')) and 0 <= point[0] <= width and 0 <= point[1] <= height:
        x_coord, y_coord = point
        path(painter, [(0, y_coord), (width, y_coord)], '#626196e7', 1, dashed=True)
        path(painter, [(x_coord, 0), (x_coord, height)], '#626196e7', 1, dashed=True)
        circle(painter, point, 11, None, '#b8dbff', 3.5)
        circle(painter, point, 11, None, '#256fdf', 1.5)
        for start, end in ((4, 18), (-18, -4)):
            path(painter, [(x_coord + start, y_coord), (x_coord + end, y_coord)], '#256fdf', 2)
            path(painter, [(x_coord, y_coord + start), (x_coord, y_coord + end)], '#256fdf', 2)
