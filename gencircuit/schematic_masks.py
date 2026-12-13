from . import schematic_graphics
from .geometry import transform
from .validation import ProjectError, array, identifier, lookup, mapping, number, point


PART_FIELDS = ('in_bom', 'to_pcb')
DEFAULTS = {'enabled': True, 'width': 1.6, 'style': 'solid', 'color': '#526a8d', 'fill': '#edf3fc'}
SHIELD_STYLE = {'color': '#77869a', 'pattern': 'cross'}
PATTERNS = {'cross': '菱形网格', 'diagonal': '斜线', 'solid': '实色'}
EPSILON = 1e-6


def preferences(values):
    for key in PART_FIELDS:
        if key in values and type(values[key]) is not bool:
            raise ProjectError(f'{key} 必须是布尔值')
    return {key: values[key] for key in PART_FIELDS if key in values}


def shield_style(value):
    mapping(value, '元件屏蔽样式', SHIELD_STYLE)
    lookup(value['pattern'], PATTERNS, '元件屏蔽图案')
    return {**value, 'color': schematic_graphics.color(value['color'])}


def corners(points):
    left, top, right, bottom = schematic_graphics.limits(points)
    return [[left, top], [right, bottom]]


def normalized(item):
    mapping(item, '屏蔽区域', ('id', 'points'), DEFAULTS)
    settings = {**DEFAULTS, **item}
    points = corners([point(at, '屏蔽区域坐标') for at in array(item['points'], '屏蔽区域角点', 2)])
    if any(last - first < 1 for first, last in zip(*points)):
        raise ProjectError('屏蔽区域的宽度和高度至少为 1')
    if type(settings['enabled']) is not bool:
        raise ProjectError('屏蔽区域 enabled 必须是布尔值')
    lookup(settings['style'], schematic_graphics.STYLES, '屏蔽区域线型')
    return {**settings, 'id': identifier(item['id'], '屏蔽区域 ID'), 'points': points,
            'width': number(settings['width'], '屏蔽区域线宽', *schematic_graphics.STROKE_RANGE),
            'color': schematic_graphics.color(settings['color']),
            'fill': None if settings['fill'] is None else schematic_graphics.color(settings['fill'])}


def drawn_points(item):
    if item['enabled']:
        return item['points']
    (left, top), (right, bottom) = item['points']
    return [(left, top), (min(right, left + 84), min(bottom, top + 24))]


def body_corners(bounds, at, rotation=0):
    left, top, right, bottom = bounds
    return [transform((x_coord, y_coord), at, rotation) for x_coord in (left, right) for y_coord in (top, bottom)]


def pin_end(symbol, pin):
    if symbol.custom:
        return pin.end
    left, top, right, bottom = symbol.body
    at_x, at_y = pin.at
    return min(max(at_x, left), right), min(max(at_y, top), bottom)


class Coverage:
    def __init__(self, regions):
        self.regions = [schematic_graphics.limits(region['points']) for region in regions if region['enabled']]

    def __bool__(self):
        return bool(self.regions)

    def covers(self, points):
        left, top, right, bottom = schematic_graphics.limits(points)
        return any(mask_left - EPSILON <= left <= right <= mask_right + EPSILON
                   and mask_top - EPSILON <= top <= bottom <= mask_bottom + EPSILON
                   for mask_left, mask_top, mask_right, mask_bottom in self.regions)

    def part(self, part, symbol):
        at, rotation = part['at'], part['rotation']
        return self.covers([*body_corners(symbol.body, at, rotation),
                            *(transform(end, at, rotation) for pin in symbol.pins for end in (pin.at, pin_end(symbol, pin)))])

    def block(self, block, bounds, terminals):
        at = block['at']
        return self.covers([*body_corners(bounds, at),
                            *(transform(end, at) for _, outer, inner in terminals for end in (outer, inner))])
