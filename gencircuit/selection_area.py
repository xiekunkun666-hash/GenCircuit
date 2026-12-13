from PySide6.QtCore import QPointF
from PySide6.QtGui import QPainterPath, QTransform

from . import board, fragments, library, paint, schematic, schematic_masks, schematic_table, silk
from .geometry import transform


def rect(limits, origin=None, rotation=0):
    outline = QPainterPath()
    outline.addRect(paint.area_rect(limits))
    if origin is not None:
        outline = QTransform().translate(*origin).rotate(rotation).map(outline)
    return outline


def dot(at, radius):
    outline = QPainterPath()
    outline.addEllipse(QPointF(*at), radius, radius)
    return outline


def line(points, width):
    if len(set(map(tuple, points))) == 1:
        return dot(points[0], width / 2)
    return paint.stroke_area(paint.trace_path(points), width)


def part_area(item, symbol, pins):
    area = rect(symbol.body, item['at'], item['rotation'])
    for pin in symbol.pins:
        start = pins[item['ref'], pin.number]
        end = transform(schematic_masks.pin_end(symbol, pin), item['at'], item['rotation'])
        area.addPath(line((start, end), 1.5))
    return area


def sheet_areas(editor):
    sheet = editor.get_sheet()
    pins = editor.schematic_pins(sheet)
    for key, item in fragments.entries(sheet, 'schematic'):
        kind, identity = key
        if not editor.can_pick(kind):
            continue
        if kind == 'part':
            area = part_area(item, editor.catalog.symbols[item['symbol']], pins)
        elif kind == 'block':
            bounds, terminals = schematic.block_geometry(editor.pages[item['child']])
            area = rect(bounds, item['at'])
            for _, outer, inner in terminals:
                area.addPath(line([transform(at, item['at']) for at in (outer, inner)], 1.5))
        elif kind == 'wire':
            area = line(schematic.wire_points(pins, item), 1.65)
        elif kind == 'bus':
            area = line(item['points'], 3.6)
        elif kind == 'busentry':
            area = line((item['at'], item['anchor']), 1.9)
        elif kind in schematic.ANCHOR_COLLECTIONS:
            at = schematic.anchor_at(pins, item['anchor'])
            if kind == 'label':
                area = rect((0, -23, max(20, paint.text_width(item['name'], 11.5, True) + 6), 2), at)
            elif kind in ('power', 'diffmarker'):
                area = paint.net_marker_area(kind, item, at)
            else:
                area = rect(paint.connector_limits(item), at, item['rotation'])
        elif kind == 'text':
            area = rect(paint.annotation_limits(item), item['at'], item['rotation'])
        elif kind == 'table':
            area = rect(schematic_table.bounds(item))
        elif kind == 'mask':
            area = paint.mask_outline(item)
        elif kind == 'short':
            area = paint.short_area(item)
        elif kind == 'noconnect':
            area = dot(pins[item['ref'], item['pin']], 4.6)
        else:
            area = paint.graphic_area(item)
        yield key, area


def board_areas(editor, pixel):
    layout = editor.doc['pcb']
    shown = editor.shown_layers
    if editor.can_pick('outline') and shown['Edge.Cuts']:
        yield ('outline', 'Edge.Cuts'), paint.stroke_area(paint.profile_path(layout['outline']), pixel)
    for key, item in fragments.entries(layout, 'pcb'):
        kind, identity = key
        if not editor.can_pick(kind):
            continue
        if kind == 'placement':
            footprint = editor.catalog.footprints[item['footprint']]
            area = QPainterPath()
            if ((shown['Bodies'] and shown[board.component_layer(item)]) or
                    (footprint.graphics and shown[board.component_layer(item, 'SilkS')])):
                area.addPath(rect(board.body_bounds(item, footprint)))
            if shown['Pads']:
                for at, pad in board.placed_pads(item, footprint):
                    if (pad := board.visible_pad(pad, editor.copper, shown, editor.active_layer)) is not None:
                        area.addPath(paint.pad_path(at, pad))
        elif kind == 'pad':
            pad = board.visible_pad(library.make_pad(item), editor.copper, shown, editor.active_layer)
            if not shown['Pads'] or pad is None:
                continue
            area = paint.pad_path(pad.at, pad)
        elif kind == 'via':
            if not shown['Pads'] or not any(shown[layer] for layer in board.via_layers(item, editor.copper)):
                continue
            area = dot(item['at'], item['diameter'] / 2)
        elif kind in ('track', 'silkline', 'silktext'):
            if not shown[item['layer']]:
                continue
            area = silk.text_path(item) if kind == 'silktext' else line(item['points'], item['width'])
        elif kind == 'silkshape':
            if not shown[item['layer']]:
                continue
            area = paint.stroke_area(paint.profile_path(item['shape']), item['width'])
        else:
            if not editor.profile_visible(key):
                continue
            area = paint.profile_path(item['shape'])
            if kind != 'keepout':
                area = paint.stroke_area(area, pixel)
        if not area.isEmpty():
            yield (kind, identity), area


def objects(editor, pixel):
    return board_areas(editor, pixel) if editor.view == 'pcb' else sheet_areas(editor)
