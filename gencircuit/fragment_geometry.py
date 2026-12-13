from . import profile, schematic, schematic_masks
from .validation import point


def origin(points):
    coordinates = list(points)
    return [min(at[axis] for at in coordinates) for axis in (0, 1)]


def shift(at, delta):
    return point([at[0] + delta[0], at[1] + delta[1]], '对象坐标')


def shift_library(item, delta):
    if 'points' in item:
        return {**item, 'points': [shift(at, delta) for at in item['points']]}
    keys = ('at',) if 'at' in item else ('center',) if 'center' in item else ('start', 'end')
    return {**item, **{key: shift(item[key], delta) for key in keys}}


def translate_library(fragment, delta):
    return {group: [shift_library(item, delta) for item in items] for group, items in fragment['objects'].items()}


def map_board(item, map_at, turn=0):
    if 'at' in item:
        item['at'] = map_at(item['at'])
        if turn and ('rotation' in item or 'number' in item):
            item['rotation'] = round((item.get('rotation', 0) + turn) % 360, 6)
    elif 'points' in item:
        item['points'] = [map_at(at) for at in item['points']]
    else:
        shape = item['shape']
        if shape['type'] == 'rect':
            limits = shape['bounds']
            shape['bounds'] = list(profile.edge_bounds(map_at(limits[:2]), map_at(limits[2:])))
        elif shape['type'] == 'circle':
            shape['center'] = map_at(shape['center'])
        else:
            shape['points'] = [map_at(at) for at in shape['points']]


def translate_board(item, delta):
    map_board(item, lambda at: shift(at, delta))


def map_schematic(kind, item, map_at, remap, turn=0):
    if kind in ('part', 'block', 'text', 'busentry', 'table', 'short'):
        item['at'] = map_at(item['at'])
    if turn and 'rotation' in item and kind != 'graphic':
        item['rotation'] = (item['rotation'] + turn) % 360
    if kind in ('bus', 'graphic'):
        item['points'] = [map_at(at) for at in item['points']]
    elif kind == 'mask':
        (left, top), (right, bottom) = item['points']
        item['points'] = schematic_masks.corners(map_at(at) for at in ((left, top), (left, bottom), (right, top), (right, bottom)))
    elif kind == 'wire':
        item['points'] = [remap(at) for at in item['points']]
    elif kind in schematic.ANCHOR_COLLECTIONS or kind == 'busentry':
        item['anchor'] = remap(item['anchor'])


def translate_schematic(kind, item, delta, remap):
    map_schematic(kind, item, lambda at: shift(at, delta), remap)
