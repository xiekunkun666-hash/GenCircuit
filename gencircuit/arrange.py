from . import board, library, paint, profile, schematic, schematic_graphics, schematic_masks, schematic_table, silk
from .geometry import snap, transform
from .validation import ProjectError, array, number, title


ALIGN = {
    'left': ('左对齐', 'Ctrl+Shift+L', 0, 'start'), 'right': ('右对齐', 'Ctrl+Shift+R', 0, 'end'),
    'top': ('顶部对齐', 'Ctrl+Shift+O', 1, 'start'), 'bottom': ('底部对齐', 'Ctrl+Shift+B', 1, 'end'),
    'center-x': ('左右居中', 'Ctrl+Shift+E', 0, 'center'), 'center-y': ('上下居中', 'Ctrl+Shift+H', 1, 'center'),
    'grid': ('对齐网格', 'Ctrl+Shift+G', None, 'grid'),
}
DISTRIBUTE = {
    'horizontal-gap': ('水平等距分布', 0, 'gap'), 'vertical-gap': ('垂直等距分布', 1, 'gap'),
    'left': ('左边沿等距分布', 0, 'edge'), 'top': ('上边沿等距分布', 1, 'edge'),
    'horizontal-center-step': ('水平指定中心间距分布', 0, 'center-step'),
    'vertical-center-step': ('垂直指定中心间距分布', 1, 'center-step'),
    'horizontal-edge-step': ('水平指定边沿间距分布', 0, 'edge-step'),
    'vertical-edge-step': ('垂直指定边沿间距分布', 1, 'edge-step'),
}
KINDS = {
    'schematic': ('part', 'block', 'graphic', 'text', 'table', 'mask'),
    'pcb': ('placement', 'track', 'via', 'pad', 'silkline', 'silktext', 'silkshape', 'cutout', 'pour', 'keepout'),
}


def can_arrange(view, kind, item):
    return kind in KINDS[view] and not item.get('locked', False)


def pad_limits(limits, padding):
    return limits[0] - padding, limits[1] - padding, limits[2] + padding, limits[3] + padding


def bounds(view, kind, item, catalog, pages, layers=library.PAD_STACK_LAYERS):
    if kind == 'part':
        symbol = catalog.symbols[item['symbol']]
        at, rotation = item['at'], item['rotation']
        points = paint.rotated_corners(symbol.body, at, rotation)
        points.extend(transform(pin.at, at, rotation) for pin in symbol.pins)
        return schematic_graphics.limits(points)
    if kind == 'block':
        body, terminals = schematic.block_geometry(pages[item['child']])
        points = paint.rotated_corners(body, item['at'], 0)
        points.extend(transform(outer, item['at']) for _, outer, _ in terminals)
        return schematic_graphics.limits(points)
    if kind == 'graphic':
        return paint.graphic_area(item).boundingRect().getCoords()
    if kind == 'table':
        return schematic_table.bounds(item)
    if kind == 'mask':
        return schematic_graphics.limits(schematic_masks.drawn_points(item))
    if kind == 'text':
        silk.ensure_gui()
        return schematic_graphics.limits(paint.rotated_corners(paint.annotation_limits(item), item['at'], item['rotation']))
    if kind == 'placement':
        return board.footprint_bounds(item, catalog, layers)
    if kind == 'via':
        return pad_limits((*item['at'], *item['at']), item['diameter'] / 2)
    if kind == 'pad':
        return board.pad_bounds(item['at'], library.make_pad(item), layers)
    if kind in ('track', 'silkline'):
        return pad_limits(schematic_graphics.limits(item['points']), item['width'] / 2)
    if kind == 'silktext':
        return silk.text_path(item).boundingRect().getCoords()
    if kind == 'silkshape':
        return pad_limits(profile.bounds(item['shape']), item['width'] / 2)
    if view == 'pcb':
        return profile.bounds(item['shape'])
    raise ProjectError(f'对象 {kind} 不支持此布局操作')


def feature(limits, axis, side):
    if side == 'start':
        return limits[axis]
    if side == 'end':
        return limits[axis + 2]
    return (limits[axis] + limits[axis + 2]) / 2


def offset(axis, shift):
    return (round(shift, 6), 0) if axis == 0 else (0, round(shift, 6))


def grid_anchor(item):
    if 'at' in item:
        return item['at']
    if 'points' in item:
        return item['points'][0]
    shape = item['shape']
    return shape['center'] if shape['type'] == 'circle' else shape['points'][0] if shape['type'] == 'polygon' else shape['bounds'][:2]


def align(view, data, selected, reference, catalog, pages, layers=library.PAD_STACK_LAYERS):
    mode = data['mode']
    if not isinstance(mode, str) or mode not in ALIGN:
        raise ProjectError('未知的对齐方式')
    if mode == 'grid':
        if 'reference' in data or 'grid' not in data:
            raise ProjectError('对齐网格需要指定 grid，不使用参考对象')
        grid = number(data['grid'], '网格间距', 0.000001, 100000)
        shifts = {}
        for key, item in selected.items():
            at = grid_anchor(item)
            shifts[key] = tuple(round(new - old, 6) for old, new in zip(at, snap(at, grid)))
        return shifts
    if 'grid' in data:
        raise ProjectError('grid 只用于对齐网格')
    if len(selected) < 2:
        raise ProjectError('至少选中两个对象才能对齐')
    _, _, axis, side = ALIGN[mode]
    boxes = {key: bounds(view, key[0], item, catalog, pages, layers) for key, item in selected.items()}
    if reference:
        ref_key, ref_item = next(iter(reference.items()))
        target = feature(boxes[ref_key] if ref_key in boxes else bounds(view, ref_key[0], ref_item, catalog, pages, layers), axis, side)
    else:
        low, high = min(limits[axis] for limits in boxes.values()), max(limits[axis + 2] for limits in boxes.values())
        target = low if side == 'start' else high if side == 'end' else (low + high) / 2
    return {key: offset(axis, target - feature(limits, axis, side)) for key, limits in boxes.items()}


def distribute(view, data, selected, catalog, pages, layers=library.PAD_STACK_LAYERS):
    mode = data['mode']
    if not isinstance(mode, str) or mode not in DISTRIBUTE:
        raise ProjectError('未知的分布方式')
    _, axis, method = DISTRIBUTE[mode]
    fixed = method.endswith('-step')
    if fixed != ('spacing' in data):
        raise ProjectError('只有指定间距的分布方式需要填写 spacing')
    minimum = 2 if fixed else 3
    if len(selected) < minimum:
        raise ProjectError(f'至少选中 {minimum} 个对象才能分布')
    side = 'center' if method == 'center-step' else 'start'
    boxes = {key: bounds(view, key[0], item, catalog, pages, layers) for key, item in selected.items()}
    keys = sorted(boxes, key=lambda key: (feature(boxes[key], axis, side), boxes[key][axis + 2], key))

    def width(key):
        limits = boxes[key]
        return limits[axis + 2] - limits[axis]

    first, last = keys[0], keys[-1]
    cursor = feature(boxes[first], axis, side)
    if fixed:
        step = number(data['spacing'], '分布间距', 0, 100000)
    elif method == 'edge':
        step = (boxes[last][axis] - cursor) / (len(keys) - 1)
    else:
        step = (boxes[last][axis] - cursor - sum(width(key) for key in keys[:-1])) / (len(keys) - 1)
        if step < -1e-6:
            raise ProjectError('两端之间放不下这些对象，请改用指定间距分布')
        step = max(0, step)
    shifts = {}
    for key in keys:
        shifts[key] = offset(axis, cursor - feature(boxes[key], axis, side))
        cursor += step + (width(key) if method in ('gap', 'edge-step') else 0)
    return shifts


def reference_key(value):
    kind, identity = array(value, '参考对象', 2)
    return title(kind, '对象类型', 32), title(identity, '对象 ID', 64)


def verify_keepouts(layout, changed, catalog):
    if not layout['keepouts']:
        return
    changed = set(changed)
    keepouts = board.Keepouts(layout, catalog)
    layers = board.copper_layers(layout)
    if any(key[0] == 'placement' for key in changed):
        for item in layout['placements']:
            if ('placement', item['ref']) in changed and (hits := keepouts.placement(item, layers)):
                raise ProjectError(f'{item["ref"]} 进入禁止放置元件的区域 {hits[0]}')
    if any(key[0] in ('track', 'via', 'pad') for key in changed):
        for shape in board.copper_shapes(layout, catalog):
            if shape.key in changed and (identity := next(keepouts.copper(shape), None)):
                raise ProjectError(f'{shape.key[1]} 进入禁止{board.KEEPOUT_BLOCKS[shape.key[0]]}的区域 {identity}')
