from collections import defaultdict
from math import floor

from shapely.geometry import Point

from . import board, profile, route_cleanup, routing
from .geometry import distance, transform
from .validation import ProjectError, array, identifier, lookup, number, point, title


DIRECTIONS = {'up': (0, -1), 'down': (0, 1), 'left': (-1, 0), 'right': (1, 0), 'up-left': (-1, -1),
              'down-left': (-1, 1), 'up-right': (1, -1), 'down-right': (1, 1)}
TYPES = {'bga': 'BGA', 'via-in-pad': '盘中孔', **dict(zip(DIRECTIONS, ('上', '下', '左', '右', '左上', '左下', '右上', '右下'))),
         'outward': '向外', 'inward': '向内', 'alternate': '向外和向内'}
RADIAL = ('outward', 'inward', 'alternate')
FIELDS = ((), ('refs', 'pads', 'action', 'type', 'direction', 'distance_mode', 'gap', 'channel', 'outer_rows',
               'ignore_drc', 'width', 'via_diameter', 'via_drill', 'span'))
MAX_PADS = 4096
DEFAULT_GAP, DEFAULT_CHANNEL = 0.2, 0.25
EPS = routing.TOLERANCE


class Grid:
    def __init__(self, cell):
        self.cell = cell
        self.index = defaultdict(list)

    def cells(self, bounds, expand):
        left, top, right, bottom = bounds
        for column in range(floor((left - expand) / self.cell), floor((right + expand) / self.cell) + 1):
            for row in range(floor((top - expand) / self.cell), floor((bottom + expand) / self.cell) + 1):
                yield column, row

    def insert(self, shape):
        for cell in self.cells(shape.limits, 0):
            self.index[cell].append(shape)

    def query(self, bounds, gap):
        return dict.fromkeys(shape for cell in self.cells(bounds, gap) for shape in self.index.get(cell, ()))


class Footprint:
    def __init__(self, place, footprint):
        self.place = place
        self.axes = tuple(sorted({pad.at[index] for pad in footprint.pads}) for index in range(2))
        self.positions = {pad.number: pad.at for pad in footprint.pads}
        self.center = tuple((axis[0] + axis[-1]) / 2 if axis else 0 for axis in self.axes)
        self.pitch = min((last - first for axis in self.axes for first, last in zip(axis, axis[1:]) if last - first > EPS), default=0)
        groups = defaultdict(list)
        for pin, at in self.positions.items():
            groups[self.side(at)].append((at, pin))
        self.polarity = {pin: (-1 if index % 2 else 1) for group in groups.values() for index, (_, pin) in enumerate(sorted(group))}

    def side(self, at):
        columns, rows = map(len, self.axes)
        relative = routing.vector(self.center, at)
        x_axis, y_axis = self.axes
        if columns <= 2 < rows:
            index = 0 if columns == 2 else 1
        elif rows <= 2 < columns:
            index = 1 if rows == 2 else 0
        else:
            horizontal = abs(relative[0]) / max(EPS, x_axis[-1] - x_axis[0])
            vertical = abs(relative[1]) / max(EPS, y_axis[-1] - y_axis[0])
            index = 0 if horizontal >= vertical else 1
        sign = -1 if relative[index] < -EPS else 1
        return (sign, 0) if index == 0 else (0, sign)

    def outer(self, at):
        return any(axis.index(value) < 2 or axis.index(value) >= len(axis) - 2 for value, axis in zip(at, self.axes))

    def axis(self, pin, kind, direction):
        at = self.positions[pin]
        if kind == 'bga':
            delta = routing.vector(self.center, at)
            signs = tuple(-1 if value < -EPS else 1 for value in delta)
            local = signs if direction == 45 else ((signs[0], 0) if signs[0] == signs[1] else (0, signs[1]))
        else:
            polarity = -1 if kind == 'inward' else self.polarity[pin] if kind == 'alternate' else 1
            local = tuple(value * polarity for value in self.side(at))
        return transform((-local[0] if self.place['side'] == 'bottom' else local[0], local[1]), (0, 0), self.place['rotation'])


def selection(data, context):
    targets = board.pad_targets(context.layout, context.catalog)
    places = {place['ref']: place for place in context.layout['placements']}
    refs = {identifier(ref, '位号') for ref in array(data.get('refs', ()), '扇出元件列表')}
    if unknown := refs - places.keys():
        raise ProjectError(f'找不到扇出元件 {"、".join(sorted(unknown))}')
    chosen = {key for key in targets if len(key) == 2 and key[0] in refs}
    for row in array(data.get('pads', ()), '扇出焊盘列表'):
        row = array(row, '扇出焊盘（独立焊盘 ID，或位号和编号）')
        if len(row) not in (1, 2):
            raise ProjectError('扇出焊盘须指定独立焊盘 ID，或封装位号和焊盘编号')
        key = (identifier(row[0], '焊盘或封装 ID'), *((title(row[1], '焊盘编号', 32),) if len(row) == 2 else ()))
        if key not in targets:
            raise ProjectError(f'找不到扇出焊盘 {".".join(key)}')
        chosen.add(key)
    if not chosen:
        raise ProjectError('请在 PCB 上选中元件或焊盘')
    if len(chosen) > MAX_PADS:
        raise ProjectError(f'单次扇出最多处理 {MAX_PADS} 个焊盘')
    footprint_refs = {key[0] for key in chosen if len(key) == 2}
    footprints = {ref: Footprint(places[ref], context.catalog.footprints[places[ref]['footprint']]) for ref in footprint_refs}
    return [(key, *targets[key], footprints.get(key[0]) if len(key) == 2 else None) for key in targets if key in chosen]


def span_for(value, stack):
    via_span = array(value, '扇出过孔起止层', 2)
    if via_span[0] == via_span[1] or any(layer not in stack for layer in via_span):
        raise ProjectError('扇出过孔须连接当前叠层中的两个不同铜层')
    return sorted(via_span, key=stack.index)


def gap_length(at, axis, pad, diameter, gap):
    core = pad.core
    left, top, right, bottom = pad.limits
    limit = distance((left, top), (right, bottom)) + diameter / 2 + gap
    low, high = 0, limit
    for _ in range(28):
        middle = (low + high) / 2
        if core.distance(Point(routing.advance(at, axis, middle))) - pad.radius < diameter / 2 + gap:
            low = middle
        else:
            high = middle
    return high + EPS


def add_fanout(data, context, selected, plan):
    kind = lookup(data.get('type', 'bga'), {name: name for name in TYPES}, '扇出类型')
    direction = data.get('direction', 45)
    if type(direction) is not int or direction not in (45, 90):
        raise ProjectError('BGA 扇出方向须为 45 或 90 度')
    outer, ignore = data.get('outer_rows', True), data.get('ignore_drc', False)
    if type(outer) is not bool or type(ignore) is not bool:
        raise ProjectError('outer_rows 和 ignore_drc 必须是布尔值')
    plan.mode = 'ignore' if ignore else routing.DEFAULT_MODE
    distance_mode = lookup(data.get('distance_mode', 'gap' if kind in RADIAL else 'midpoint'),
                           {'gap': 'gap', 'midpoint': 'midpoint'}, '过孔-焊盘间距模式')
    if kind in RADIAL and distance_mode != 'gap':
        raise ProjectError('向内／向外扇出须使用自定义过孔-焊盘间距')
    gap = number(data.get('gap', DEFAULT_GAP), '过孔-焊盘间距 (mm)', 0, 30)
    channel = number(data.get('channel', DEFAULT_CHANNEL), '最小通道间距 (mm)', 0, 20) if kind in RADIAL else 0
    width_override = number(data['width'], '扇出线宽 (mm)', 0.01, 20) if 'width' in data else None
    via_diameter = number(data['via_diameter'], '扇出过孔外径 (mm)', 0.1, 20) if 'via_diameter' in data else None
    via_drill = number(data['via_drill'], '扇出过孔孔径 (mm)', 0.05, 10) if 'via_drill' in data else None
    span = span_for(data.get('span', board.OUTER_LAYERS), context.stack)
    layers = board.via_layers({'span': span}, context.stack)
    reach = max(context.rules.maximum_clearance, channel) + EPS
    accepted = Grid(max(1, reach, (via_diameter or 0) / 2))
    via_owners = {}
    rows = plan.details['pads']
    for key, at, pad, net, footprint in selected:
        row = {'pad': list(key), 'net': net, 'status': 'skipped', 'at': list(at)}
        rows.append(row)
        try:
            if net not in context.rules.net_names:
                raise ProjectError('焊盘没有可用网络')
            if pad.drill:
                raise ProjectError('焊盘已自带镀孔')
            if pad.side not in layers:
                raise ProjectError(f'过孔跨度不包含 {pad.side}')
            if kind == 'bga' and not outer and footprint and footprint.outer(footprint.positions[key[1]]):
                raise ProjectError('位于 BGA 外面两行')
            source = board.pad_shape(at, pad, board.pad_key(key), net, context.stack)
            if source.core.distance(Point(at)) > source.radius + EPS:
                raise ProjectError('焊盘中心没有铜，请手动选择出线位置')
            if any(other.key[0] in ('track', 'via') for other in context.contacts(source)):
                raise ProjectError('已连有走线或过孔，请先移除原扇出')
            base = context.rules.via_size(net, via_drill)
            diameter = via_diameter if via_diameter is not None else base['diameter']
            if (diameter - base['drill']) / 2 + EPS < context.rules.default['via_ring']:
                raise ProjectError('过孔尺寸不足以保留规则要求的环宽')
            width = width_override if width_override is not None else context.rules.route_width(net)
            if kind != 'via-in-pad' and not context.rules.minimum_width(net) <= width <= context.rules.maximum_width():
                raise ProjectError('扇出线宽超出该网络的设计规则')
            raw_axis = (footprint.axis(key[1], kind, direction) if footprint and (kind == 'bga' or kind in RADIAL)
                        else DIRECTIONS.get(kind, (1, 1) if kind == 'bga' and direction == 45 else (-1, 0) if kind == 'inward' else (1, 0)))
            axis = routing.unit((0, 0), raw_axis)
            length = 0
            if kind != 'via-in-pad':
                if distance_mode == 'midpoint' and footprint and footprint.pitch:
                    length = footprint.pitch / (2 * max(map(abs, axis)))
                else:
                    length = gap_length(at, axis, source, diameter, gap)
            for attempt in range(12 if channel else 1):
                finish = point(routing.advance(at, axis, length + attempt * max(0.025, (diameter + channel) / 4)), '扇出过孔坐标')
                via = {'net': net, 'at': finish, 'span': span, 'diameter': diameter, 'drill': base['drill']}
                track = None if kind == 'via-in-pad' else {'net': net, 'layer': pad.side, 'width': width, 'points': [list(at), finish]}
                via_shape = context.via_shape(via, len(plan.vias))
                shapes = [via_shape, *(routing.track_shapes(track, ('track', f'@{len(plan.tracks)}')) if track else ())]
                if track and distance(at, finish) < EPS:
                    problem = '扇出线太短'
                else:
                    problem = candidate_problem(context, shapes, accepted, reach, ignore, channel, key, via_owners)
                if not problem:
                    if track:
                        plan.tracks.append(track)
                    plan.vias.append(via)
                    for shape in shapes:
                        accepted.insert(shape)
                    via_owners[via_shape.key] = key
                    row.update(status='added', via=via, track=track)
                    break
            else:
                raise ProjectError(problem)
        except ProjectError as error:
            row['reason'] = str(error)


def candidate_problem(context, shapes, accepted, reach, ignore, channel, key, owners):
    for shape in shapes:
        if problem := context.fixed_problem(shape):
            return problem[0]
        left, top, right, bottom = shape.limits
        bounds = (left - reach, top - reach, right + reach, bottom + reach)
        for other in (*context.neighbors(shape.limits, reach), *accepted.query(shape.limits, reach)):
            if not profile.bounds_overlap(other.limits, bounds) or not set(shape.layers).intersection(other.layers):
                continue
            if shape.drill and other.drill and shape.bore.distance(other.bore) + EPS < (shape.drill + other.drill) / 2:
                return f'过孔与 {other.key[1]} 的钻孔重叠'
            if not ignore and (problem := context.gap_problem(shape, other)):
                return problem[0]
            if (channel and shape.key[0] == other.key[0] == 'via' and len(key) == 2 and
                    owners.get(other.key, (None,))[0] == key[0] and shape.distance_to(other) + EPS < channel):
                return f'相邻扇出过孔的通道小于 {channel:g} mm'
    return ''


def remove_fanout(context, selected, plan):
    nets = {row[3] for row in selected if row[3] in context.rules.net_names}
    graph = route_cleanup.Connections(context, nets)
    planes = route_cleanup.plane_contacts(context, nets)
    removed = set()
    for key, at, pad, net, _ in selected:
        row = {'pad': list(key), 'net': net, 'status': 'skipped', 'at': list(at)}
        plan.details['pads'].append(row)
        if net not in nets or pad.drill:
            row['reason'] = '没有可识别的表贴扇出焊盘'
            continue
        root = graph.node(board.pad_key(key))
        around = graph.neighbors(root)
        endpoint, edges = root, []
        if len(around) == 1 and not graph.vias.get(root):
            edges, nodes = graph.trace(root, around[0])
            if not any(graph.vias.get(node) for node in nodes[1:-1]):
                endpoint = nodes[-1]
        vias = graph.vias.get(endpoint, ())
        expected_pads = [] if edges else [board.pad_key(key)]
        if (len(vias) != 1 or len(around if endpoint == root else graph.neighbors(endpoint)) != bool(edges) or
                list(graph.pads.get(endpoint, ())) != expected_pads or len(graph.pads[root]) != 1 or
                vias[0] in planes or any(('track', graph.sections[edge].track) in planes for edge in edges)):
            row['reason'] = '没有可单独移除的扇出，或扇出已接到其他铜箔'
            continue
        removed.update(edges)
        plan.removed_vias.append(vias[0][1])
        row.update(status='removed', via_id=vias[0][1])
    graph.cuts(plan, removed)


def preview(data, context):
    action = lookup(data.get('action', 'add'), {'add': 'add', 'remove': 'remove'}, '扇出操作')
    if action == 'remove' and data.keys() - {'action', 'pads', 'refs'}:
        raise ProjectError('移除扇出只需要指定元件或焊盘')
    selected = selection(data, context)
    plan = routing.Plan([], [], [], details={'action': action, 'selected': len(selected), 'pads': []})
    if action == 'remove':
        remove_fanout(context, selected, plan)
    else:
        add_fanout(data, context, selected, plan)
    return plan
