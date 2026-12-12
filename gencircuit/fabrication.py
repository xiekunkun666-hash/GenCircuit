from collections import defaultdict

from . import board, profile

MASK_ALLOWANCE = 0.1


def drill_spans(layout, pads, layers):
    numbered = {layer: index for index, layer in enumerate(layers)}
    drills = defaultdict(set)
    drills[0, len(layers) - 1] = {(pad.drill, at) for at, pad in pads if pad.drill}
    for via in layout['vias']:
        start, end = sorted(numbered[layer] for layer in via['span'])
        drills[start, end].add((via['drill'], tuple(via['at'])))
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
                start, end = (board.placed_point(place, graphic[key]) for key in ('start', 'end'))
                strokes[layer].append((width, start, end))
    for item in layout['silk_lines']:
        strokes[item['layer']].extend((item['width'], start, end) for start, end in zip(item['points'], item['points'][1:]))
    return strokes, circles
