from itertools import combinations

from .geometry import distance, point_segment_distance, project_point, snap, transform
from .validation import ProjectError, angle, identifier, mapping, point


TOLERANCE = 1e-6
JUNCTION_RADIUS = 20
JUNCTION_ERROR = '连接点标识只能放置在尚未连接的导线交叉处'
SHORT_HALF_SPAN = 20
SHORT_BODY = (-9, -5, 9, 5)


def terminals(item):
    return tuple(transform((offset, 0), item['at'], item['rotation']) for offset in (-SHORT_HALF_SPAN, SHORT_HALF_SPAN))


def short_record(item):
    mapping(item, '短接符', ('id', 'at', 'rotation'))
    result = {'id': identifier(item['id'], '短接符 ID'), 'at': point(item['at'], '短接符位置'), 'rotation': angle(item['rotation'])}
    for terminal in terminals(result):
        point(terminal, '短接符端点')
    return result


def segments(wires):
    return ((identity, index, first, last) for identity, path in wires.items()
            for index, (first, last) in enumerate(zip(path, path[1:])) if first != last)


def intersection(first, last, other_first, other_last):
    delta_x, delta_y = last[0] - first[0], last[1] - first[1]
    other_x, other_y = other_last[0] - other_first[0], other_last[1] - other_first[1]
    cross = delta_x * other_y - delta_y * other_x
    if abs(cross) <= 1e-12:
        return None
    offset_x, offset_y = other_first[0] - first[0], other_first[1] - first[1]
    along_first = (offset_x * other_y - offset_y * other_x) / cross
    along_other = (offset_x * delta_y - offset_y * delta_x) / cross
    if 0 < along_first < 1 and 0 < along_other < 1:
        return round(first[0] + along_first * delta_x, 6), round(first[1] + along_first * delta_y, 6)
    return None


def crossing(wires, terminals_and_marks, cursor, radius):
    nearby = [segment[2:] for segment in segments(wires) if point_segment_distance(cursor, *segment[2:]) <= radius + TOLERANCE]
    if len(nearby) < 2:
        return None
    occupied = {at for path in wires.values() for at in path} | set(terminals_and_marks)
    candidates = {at for first, second in combinations(nearby, 2) if (at := intersection(*first, *second)) is not None
                  and distance(cursor, at) <= radius and at not in occupied}
    for at in sorted(candidates, key=lambda at: (distance(cursor, at), at)):
        if not any(distance(at, existing) <= TOLERANCE for existing in occupied):
            return at
    return None


def connect(sheet, wires, terminals_and_marks, requested):
    at = crossing(wires, terminals_and_marks, requested, TOLERANCE)
    if at is None:
        raise ProjectError(JUNCTION_ERROR)
    for wire in sheet['wires']:
        path = wires[wire['id']]
        points = [wire['points'][0]]
        for index, (first, last) in enumerate(zip(path, path[1:]), 1):
            if first != last and point_segment_distance(at, first, last) <= TOLERANCE:
                points.append(list(at))
            points.append(wire['points'][index])
        wire['points'] = points


def nearby_segment(wires, cursor, grid, radius):
    best = None
    for identity, index, first, last in segments(wires):
        projected = project_point(cursor, first, last)
        gap = distance(cursor, projected)
        if gap <= radius and (best is None or gap < best[0]):
            target = project_point(snap(projected, grid), first, last)
            best = gap, identity, index, list(target)
    return None if best is None else best[1:]


def free_short(wires, terminals_and_marks, cursor, grid, radius, rotation):
    ends = {at for path in wires.values() for at in path} | terminals_and_marks
    offsets = terminals({'at': (0, 0), 'rotation': rotation})
    candidates = []
    for at in ends:
        if distance(at, cursor) > SHORT_HALF_SPAN + radius:
            continue
        for offset in offsets:
            center = transform(at, (-offset[0], -offset[1]))
            if (gap := distance(center, cursor)) <= radius:
                matches = sum(transform(delta, center) in ends for delta in offsets)
                candidates.append((-matches, gap, center))
    return min(candidates)[2] if candidates else snap(cursor, grid)


def inline_short(wires, terminals_and_marks, identity, index, at):
    path = wires.get(identity, ())
    if type(index) is not int or not 0 <= index < len(path) - 1:
        raise ProjectError('找不到要插入短接符的线段')
    first, last = path[index:index + 2]
    horizontal, vertical = first[1] == last[1], first[0] == last[0]
    if horizontal == vertical or point_segment_distance(at, first, last) > TOLERANCE:
        raise ProjectError('请选择足够长的横向或纵向导线，或在空白处放置后接线')
    axis = int(vertical)
    position = list(at)
    position[1 - axis] = first[1 - axis]
    lower, upper = sorted((first[axis], last[axis]))
    if not lower <= position[axis] - SHORT_HALF_SPAN < position[axis] + SHORT_HALF_SPAN <= upper:
        raise ProjectError('导线这段太短，请移到较长的直线段')
    rotation = (90 if vertical else 0) + (180 if first[axis] > last[axis] else 0)
    short = {'at': position, 'rotation': rotation}
    start, end = terminals(short)
    minimum, maximum = sorted((start[axis], end[axis]))
    occupied = {at for path in wires.values() for at in path} | set(terminals_and_marks)
    if any(minimum < at[axis] < maximum and point_segment_distance(at, start, end) <= TOLERANCE for at in occupied):
        raise ProjectError('短接符会压到引脚、标签或导线节点，请换个位置')
    if any((wire, segment) != (identity, index) and (other_first[1 - axis] == other_last[1 - axis] == position[1 - axis])
           and max(minimum, min(other_first[axis], other_last[axis])) < min(maximum, max(other_first[axis], other_last[axis]))
           for wire, segment, other_first, other_last in segments(wires)):
        raise ProjectError('短接符不能插在两条重叠的导线上')
    return short, start, end
