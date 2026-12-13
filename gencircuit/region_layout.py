import math

from . import board, profile
from .validation import ProjectError, array, number, point, title, unique


MAX_PARTS = 256
MAX_TRIALS = 120_000
EPS = 1e-7


def default_spacing(layout):
    return max(1.0, layout['rules']['clearance'])


def axis_candidates(start, stop, grid, offsets, obstacles, axis, sample):
    first = math.ceil((start - EPS) / grid)
    last = math.floor((stop + EPS) / grid)
    if last < first:
        return ()
    local_start, local_stop = offsets[axis], offsets[axis + 2]
    indices = {first, last}
    for bounds, gap in obstacles:
        indices.add(math.floor((bounds[axis] - gap - local_stop + EPS) / grid))
        indices.add(math.ceil((bounds[axis + 2] + gap - local_start - EPS) / grid))
    if sample:
        indices.update(range(first, last, max(1, math.ceil((last - first) / 64))))
    return [round(index * grid, 6) for index in sorted(indices) if first <= index <= last]


def row_candidates(xs, at_y, local, occupied, gap):
    top, bottom = at_y + local[1], at_y + local[3]
    spans = sorted((left - gap - local[2], right + gap - local[0]) for left, low, right, high in occupied
                   if top < high + gap - EPS and bottom > low - gap + EPS)
    blocked = iter(spans)
    span = next(blocked, None)
    for at_x in xs:
        while span is not None and span[1] <= at_x + EPS:
            span = next(blocked, None)
        if span is None or at_x <= span[0] + EPS:
            yield at_x


def grow(bounds, gap):
    return (bounds[0] - gap, bounds[1] - gap, bounds[2] + gap, bounds[3] + gap)


def plan(layout, data, catalog):
    refs = [title(ref, '元件位号', 64) for ref in array(data['refs'], '选中元件')]
    if not 2 <= len(refs) <= MAX_PARTS:
        raise ProjectError(f'请选择 2–{MAX_PARTS} 个 PCB 元件')
    unique(refs, '元件位号')
    selected = set(refs)
    placements = {place['ref']: place for place in layout['placements']}
    if missing := selected - placements.keys():
        raise ProjectError(f'PCB 中找不到元件 {min(missing)}')
    limits = array(data['bounds'], '分布选框 [左, 上, 右, 下]', 4)
    left, top = point(limits[:2], '分布选框起点')
    right, bottom = point(limits[2:], '分布选框终点')
    if left >= right or top >= bottom:
        raise ProjectError('请拖出有宽度和高度的矩形区域')
    minimum_gap = max(0.01, layout['rules']['clearance'])
    gap = number(data.get('spacing', default_spacing(layout)), '元件间距 (mm)', minimum_gap, 100)
    grid = round(number(data.get('grid', 0.1), '摆放网格 (mm)', 0.000001, 100), 6)
    margin = layout['rules']['edge_clearance']
    outer = profile.Boundary(layout['outline'])
    start_x, start_y = max(left, outer.bounds[0] + margin), max(top, outer.bounds[1] + margin)
    end_x, end_y = min(right, outer.bounds[2] - margin), min(bottom, outer.bounds[3] - margin)
    if start_x >= end_x or start_y >= end_y:
        raise ProjectError('选框没有覆盖可摆放的板内区域')
    active = (start_x, start_y, end_x, end_y)
    holes = [profile.Boundary(item['shape']) for item in layout['cutouts']]
    holes = [hole for hole in holes if profile.bounds_overlap(active, grow(hole.bounds, margin))]
    keepouts = board.Keepouts(layout, catalog)
    layers = board.copper_layers(layout)
    zones = [geometry for _, geometry in keepouts.for_layers('placement', layers)
             if profile.bounds_overlap(active, geometry.bounds)]
    occupied = [bounds for ref, place in placements.items() if ref not in selected
                and profile.bounds_overlap(active, grow(bounds := board.footprint_bounds(place, catalog, layers), gap))]
    occupied.extend(bounds for bounds in board.independent_pad_bounds(layout) if profile.bounds_overlap(active, grow(bounds, gap)))
    samples = outer.kind != 'rect' or any(zone.kind != 'rect' for zone in (*holes, *zones))
    obstacles = [(hole.bounds, margin + EPS) for hole in holes] + [(zone.bounds, 2 * EPS) for zone in zones]
    footprints = {ref: board.footprint_bounds({**placements[ref], 'at': (0, 0)}, catalog, layers) for ref in refs}

    def size(ref):
        local_left, local_top, local_right, local_bottom = footprints[ref]
        width, height = local_right - local_left, local_bottom - local_top
        return (-width * height, -max(width, height), ref)

    def fits(ref, at, bounds):
        if outer.kind != 'rect' or holes:
            padded = profile.Boundary(profile.rectangle(grow(bounds, max(0, margin - EPS))))
            if (outer.kind != 'rect' and not outer.encloses(padded)) or any(hole.overlaps(padded) for hole in holes):
                return False
        return (not any(profile.bounds_overlap(bounds, zone.bounds) for zone in zones)
                or not keepouts.placement({**placements[ref], 'at': at}, layers))

    moves = {}
    trials = 0
    for ref in sorted(refs, key=size):
        local = footprints[ref]
        edges = obstacles + [(bounds, gap) for bounds in occupied]
        xs = axis_candidates(start_x - local[0], end_x - local[2], grid, local, edges, 0, samples)
        ys = axis_candidates(start_y - local[1], end_y - local[3], grid, local, edges, 1, samples)
        for at_y in ys:
            for at_x in row_candidates(xs, at_y, local, occupied, gap):
                trials += 1
                if trials > MAX_TRIALS:
                    raise ProjectError('区域太复杂，请缩小选框或分批摆放')
                at = [at_x, at_y]
                bounds = (at_x + local[0], at_y + local[1], at_x + local[2], at_y + local[3])
                if fits(ref, at, bounds):
                    moves[ref] = point(at, '封装坐标')
                    occupied.append(bounds)
                    break
            if ref in moves:
                break
        if ref not in moves:
            raise ProjectError(f'没有给 {ref} 找到空位，请扩大选框或减小间距')
    return moves
