from collections import defaultdict
from dataclasses import replace

from . import board, library, pours, profile

MASK_ALLOWANCE = 0.1


def opening_expansion(pad, surface):
    expansion = getattr(pad, surface)
    if expansion is None:
        if surface == 'paste' and (pad.drill or pad.testpoint):
            return None
        expansion = MASK_ALLOWANCE / 2 if surface == 'mask' else 0
    return expansion


def pad_opening(pad, surface):
    expansion = opening_expansion(pad, surface)
    if expansion is None or pad.outline:
        return None
    width, height = (round(dimension + 2 * expansion, 6) for dimension in pad.size)
    if min(width, height) < 0.000002:
        return None
    corner = min(50, max(0, pad.radius + expansion) * 100 / min(width, height)) if pad.corner else 0
    return replace(pad, diameter=width, height=height, corner=corner)


def shaped_openings(at, pad, surface):
    expansion = opening_expansion(pad, surface)
    if expansion is not None:
        core = board.pad_shape(at, pad).core
        yield from pours.polygons(pours.rounded(core, abs(expansion), inward=expansion < 0))


def surface_pads(pads, layer, stack):
    for at, pad in pads:
        if layer in pad.layers:
            yield at, pad.at_layer(layer, stack)


def drill_spans(layout, pads, layers):
    numbered = {layer: index for index, layer in enumerate(layers)}
    drills = defaultdict(set)
    drills[0, len(layers) - 1] = {(pad.drill, *sorted(pad.drill_points(at))) for at, pad in pads if pad.drill}
    for via in layout['vias']:
        start, end = sorted(numbered[layer] for layer in via['span'])
        at = tuple(via['at'])
        drills[start, end].add((via['drill'], at, at))
    return {span: sorted(holes) for span, holes in sorted(drills.items()) if holes}


def legend_primitives(layout, catalog):
    strokes, circles = defaultdict(list), defaultdict(list)
    for place in layout['placements']:
        layer = board.component_layer(place, 'SilkS')
        for graphic in catalog.footprints[place['footprint']].graphics:
            width = graphic['width']
            kind = graphic['type']
            if kind == 'circle':
                circles[layer].append((width, board.placed_point(place, graphic['center']), graphic['radius']))
            elif kind == 'rect':
                points = profile.vertices(profile.rectangle(profile.edge_bounds(graphic['start'], graphic['end'])))
                corners = [board.placed_point(place, at) for at in points]
                strokes[layer].extend((width, start, end) for start, end in profile.edges(corners))
            else:
                points = [board.placed_point(place, at) for at in library.graphic_points(graphic)]
                strokes[layer].extend((width, start, end) for start, end in zip(points, points[1:]))
    for item in layout['silk_lines']:
        strokes[item['layer']].extend((item['width'], start, end) for start, end in zip(item['points'], item['points'][1:]))
    for item in layout['silk_shapes']:
        layer, width, shape = item['layer'], item['width'], item['shape']
        if shape['type'] == 'circle':
            circles[layer].append((width, tuple(shape['center']), shape['radius']))
        else:
            strokes[layer].extend((width, start, end) for start, end in profile.edges(profile.vertices(shape)))
    return strokes, circles
