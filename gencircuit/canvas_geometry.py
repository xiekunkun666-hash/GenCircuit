import math

from . import arrange, board, paint, profile, silk
from .editor import MM_PER_MIL
from .geometry import point_segment_distance, transform


def limits_between(first, second):
    return [min(first[0], second[0]), min(first[1], second[1]), max(first[0], second[0]), max(first[1], second[1])]


def mask_corners(first, last, square):
    if square:
        delta_x, delta_y = last[0] - first[0], last[1] - first[1]
        span = max(abs(delta_x), abs(delta_y))
        last = first[0] + math.copysign(span, delta_x), first[1] + math.copysign(span, delta_y)
    return [first, last]


def bounds_hit(at, item_at, rotation, limits, padding):
    local = transform((at[0] - item_at[0], at[1] - item_at[1]), (0, 0), (360 - rotation) % 360)
    return limits[0] - padding <= local[0] <= limits[2] + padding and limits[1] - padding <= local[1] <= limits[3] + padding


def hit_path(at, points, radius):
    return any(point_segment_distance(at, first, second) <= radius for first, second in zip(points, points[1:]))


def move_path(points, at):
    offset = (at[0] - points[0][0], at[1] - points[0][1])
    return [transform(point, offset) for point in points]


def fit_bounds(bounds, width, height, padding, maximum):
    left, top, right, bottom = bounds
    scale = min(max(80, width - padding) / max(right - left, 0.001),
                max(80, height - padding - 22) / max(bottom - top, 0.001), maximum)
    return scale, (left + right) / 2, (top + bottom) / 2


def fit_document(editor, key, width, height):
    mode, identity = key
    if mode == 'schematic':
        bounds = paint.schematic_bounds(editor.pages[identity], editor.catalog, editor.pages)
        return fit_bounds(bounds, width, height, 70, 2.4)
    content = editor.doc['pcb']
    left, top, right, bottom = profile.bounds(content['outline'])
    positions = []
    pad_bounds = (board.pad_bounds(at, pad, editor.copper)
                  for at, pad, _ in board.pad_targets(content, editor.catalog).values())
    for left_pad, top_pad, right_pad, bottom_pad in pad_bounds:
        positions.extend(((left_pad, top_pad), (right_pad, bottom_pad)))
    positions.extend(point for track in content['tracks'] for point in track['points'])
    positions.extend(via['at'] for via in content['vias'])
    positions.extend(at for item in content['silk_lines'] for at in item['points'])
    for item in content['silk_shapes']:
        shape_left, shape_top, shape_right, shape_bottom = arrange.bounds(mode, 'silkshape', item, editor.catalog, editor.pages)
        positions.extend(((shape_left, shape_top), (shape_right, shape_bottom)))
    for item in content['silk_texts']:
        rect = silk.text_path(item).boundingRect()
        positions.extend(((rect.left(), rect.top()), (rect.right(), rect.bottom())))
    if positions:
        left = min(left, min(at[0] for at in positions))
        top = min(top, min(at[1] for at in positions))
        right = max(right, max(at[0] for at in positions))
        bottom = max(bottom, max(at[1] for at in positions))
    return fit_bounds((left, top, right, bottom), width, height, 86, 48)


def drawing_origin(camera, width, height, direction):
    scale, center_x, center_y = camera
    return width / 2 - center_x * scale * direction, height / 2 - center_y * scale


def ruler_for(editor, mode, scale, origin, direction):
    unit = editor.units if mode == 'pcb' else ''
    return {'scale': scale * MM_PER_MIL if unit == 'mil' else scale, 'x': origin[0], 'y': origin[1],
            'unit': unit, 'xDirection': direction}
