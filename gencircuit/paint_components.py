from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QPainterPath, QPolygonF, QTransform

from . import board, fabrication, library, profile, references, schematic_graphics, schematic_masks
from .geometry import transform
from .library import BUILTIN
from .paint_geometry import area_rect, pad_path
from .paint_primitives import ACCENT, BACKGROUND, INK, SELECT_BLUE, SHEET, SHEET_TEXT, TEXT, box, circle, line, path, pen, text, text_width
from .paint_sheet_graphics import draw_sheet_graphic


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
