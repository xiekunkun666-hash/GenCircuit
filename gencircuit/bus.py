import re

from .geometry import distance, project_point
from .validation import ProjectError, array, number, point, title, unique


RANGE = re.compile(r'([^\[\]]+)\[([0-9]{1,6}):([0-9]{1,6})\]')
TOLERANCE = 2e-6


def members(name):
    name = title(name, '总线名称', 64)
    match = RANGE.fullmatch(name)
    if match is None or name.startswith('N$') or match[1].rstrip() != match[1]:
        raise ProjectError('总线名称应为 NET[0:5] 或 P0.[0:7] 这样的编号范围')
    start, end = int(match[2]), int(match[3])
    if abs(end - start) >= 256:
        raise ProjectError('一条总线最多包含 256 个成员')
    step = 1 if end >= start else -1
    padding = max((len(value) for value in match.groups()[1:] if len(value) > 1 and value.startswith('0')), default=1)
    return {index: f'{match[1]}{index:0{padding}d}' for index in range(start, end + step, step)}


def segments(bus):
    return zip(bus['points'], bus['points'][1:])


def next_member(bus, entries):
    indices = list(members(bus['name']))
    last = next((entry['member'] for entry in reversed(entries) if entry['bus'] == bus['id']), None)
    return indices[(indices.index(last) + 1) % len(indices)] if last in indices else indices[0]


def frame(start, end):
    start, end = sorted((tuple(start), tuple(end)))
    length = distance(start, end)
    return start, (end[0] - start[0]) / length, (end[1] - start[1]) / length, length


def offset(at, along, across, unit_x, unit_y, side):
    return (at[0] + along * unit_x - across * unit_y * side,
            at[1] + along * unit_y + across * unit_x * side)


def nearest(buses, at, limit):
    result = None
    for bus in buses:
        for index, (start, end) in enumerate(segments(bus)):
            position = project_point(at, start, end)
            if (gap := distance(at, position)) <= limit:
                result, limit = (bus, index, position), gap
    return result


def wire_entry(hit, toward, entries, jog=10):
    bus, segment, at = hit
    _, unit_x, unit_y, _ = frame(*bus['points'][segment:segment + 2])
    delta_x, delta_y = toward[0] - at[0], toward[1] - at[1]
    side = 1 if delta_y * unit_x - delta_x * unit_y >= 0 else -1
    along = jog if delta_x * unit_x + delta_y * unit_y >= 0 else -jog
    anchor = point(offset(at, along, jog, unit_x, unit_y, side), '分支接线点')
    return {'bus': bus['id'], 'member': next_member(bus, entries), 'at': list(at), 'anchor': anchor}


def fanout(bus, entries, segment, *, at=None, selected=None, spacing=30, side=1, reverse=False, skip_existing=True, length=40):
    if type(segment) is not int or not 0 <= segment < len(bus['points']) - 1:
        raise ProjectError('请选择有效的总线线段')
    if type(side) is not int or side not in (-1, 1):
        raise ProjectError('分支方向须为 1 或 -1')
    if type(reverse) is not bool or type(skip_existing) is not bool:
        raise ProjectError('分支反序和跳过已有分支须为布尔值')
    spacing = number(spacing, '分支间距', 1, 10000)
    length = number(length, '分支长度', 2, 10000)
    name_map = members(bus['name'])
    indices = list(name_map) if selected is None else array(selected, '扇出分支成员')
    if not indices or any(type(index) is not int or index not in name_map for index in indices):
        raise ProjectError('请选择属于这条总线的成员')
    unique(indices, '扇出分支成员')
    existing = {entry['member'] for entry in entries if entry['bus'] == bus['id']}
    chosen = set(indices)
    indices = [index for index in name_map if index in chosen and (not skip_existing or index not in existing)]
    if not indices:
        return []
    first, second = bus['points'][segment:segment + 2]
    start, unit_x, unit_y, available = frame(first, second)
    span = (len(indices) - 1) * spacing
    end = offset(start, available, 0, unit_x, unit_y, 1)
    cursor = 0 if at is None else distance(start, project_point(point(at, '扇出位置'), start, end))
    preferred = cursor - span if reverse else cursor
    occupied = sorted(distance(start, entry['at']) for entry in entries
                      if distance(entry['at'], project_point(entry['at'], start, end)) <= TOLERANCE)
    gaps, left = [], 0
    for used in occupied:
        gaps.append((left, used - spacing / 2))
        left = max(left, used + spacing / 2)
    gaps.append((left, available))
    possible = [max(low, min(preferred, high - span)) for low, high in gaps if high - low + 1e-9 >= span]
    if not possible:
        raise ProjectError('这段总线放不下这些分支，请减小间距、减少分支或延长总线')
    origin = min(possible, key=lambda position: abs(position - preferred))
    jog = min(10, spacing * 0.4, length * 0.5)
    result = []
    for index, member in enumerate(indices):
        along = origin + (len(indices) - 1 - index if reverse else index) * spacing
        tap = point(offset(start, along, 0, unit_x, unit_y, side), '总线分支坐标')
        anchor = point(offset(start, along + jog, jog, unit_x, unit_y, side), '分支接线点')
        tip = point(offset(start, along + jog, length, unit_x, unit_y, side), '分支末端')
        result.append(({'bus': bus['id'], 'member': member, 'at': tap, 'anchor': anchor}, [anchor, tip]))
    return result
