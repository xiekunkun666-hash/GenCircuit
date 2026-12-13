import ast
from dataclasses import dataclass, field
from math import cos, floor, isfinite, pi, sin, sqrt
from operator import add, mul, neg, pos, sub, truediv

from shapely.geometry import LineString, Point, box
from shapely.strtree import STRtree

from . import board, network_marks, profile
from .geometry import bend, distance, project_point
from .validation import ProjectError, array, lookup, mapping, number, point


PAIR_TOOL = 'route-diff'
STRETCH_TOOL = 'stretch'
TUNE_TOOLS = ('tune', 'tune-diff')
ROUTE_TOOLS = ('route', STRETCH_TOOL, PAIR_TOOL)
TOOLS = (*ROUTE_TOOLS, *TUNE_TOOLS)
ANGLES = (45, 90, 0)
MODES = {'push': '推挤', 'block': '阻挡', 'walk': '环绕', 'ignore': '忽略'}
DEFAULT_MODE = 'block'
CORNERS = {'miter': '线条 45°', 'square': '线条 90°', 'round': '圆弧 90°'}
DEFAULT_TUNE = {'corner': 'round', 'both_sides': False, 'spacing': 0.3, 'amplitude': 0.5}
PAIR_FIELDS = (('pair', 'layer', 'start', 'steps'), ('end', 'angle', 'reverse', 'width', 'gap', 'mode', 'remove_loop'))
SINGLE_FIELDS = (('net', 'layer', 'start', 'steps'), ('width', 'angle', 'reverse', 'mode', 'remove_loop'))
STRETCH_FIELDS = (('track', 'offset'), ('segment', 'vertex', 'mate', 'angle', 'mode'))
TUNE_FIELDS = (('track', 'segment', 'range', 'side'), ('mate', 'add', *DEFAULT_TUNE))
TOLERANCE = board.COPPER_TOLERANCE
MAX_STEPS, MAX_LOBES, ARC_STEPS = 128, 32, 8


def vector(start, end):
    return end[0] - start[0], end[1] - start[1]


def dot(first, second):
    return first[0] * second[0] + first[1] * second[1]


def normal(direction):
    return -direction[1], direction[0]


def advance(at, direction, length):
    return at[0] + direction[0] * length, at[1] + direction[1] * length


def midpoint(first, second):
    return (first[0] + second[0]) / 2, (first[1] + second[1]) / 2


def unit(start, end):
    length = distance(start, end)
    if length < TOLERANCE:
        raise ProjectError('走线顶点太靠近')
    return tuple(value / length for value in vector(start, end))


def length(points):
    return sum(distance(start, end) for start, end in zip(points, points[1:]))


def clean_points(values):
    result = []
    for at in values:
        at = point(at, '走线坐标')
        if not result or at != result[-1]:
            result.append(at)
    return result


def checked_path(points):
    points = clean_points(points)
    if len(points) < 2 or not LineString(points).is_simple:
        raise ProjectError('生成的走线重合或相交，请拉开路径')
    return points


def centerline(start, waypoints, angle):
    path = [start]
    for at, reverse in waypoints:
        if distance(path[-1], at) < TOLERANCE:
            continue
        turn = bend(at, path[-1], angle) if reverse else bend(path[-1], at, angle)
        path.extend((*turn, at))
    return clean_points(path)


def parallel(path, offset):
    directions = [unit(start, end) for start, end in zip(path, path[1:])]
    normals = list(map(normal, directions))
    result = [advance(path[0], normals[0], offset)]
    for at, first, second in zip(path[1:], normals, normals[1:]):
        scale = 1 + dot(first, second)
        if scale < 0.05:
            raise ProjectError('平行走线无法在这里折返，请拉开拐角')
        result.append(advance(at, (first[0] + second[0], first[1] + second[1]), offset / scale))
    result.append(advance(path[-1], normals[-1], offset))
    if any(dot(vector(start, end), direction) < TOLERANCE for start, end, direction in zip(result, result[1:], directions)):
        raise ProjectError('拐角处空间不足，请拉开顶点或缩小间距')
    return result


def track_shapes(track, key):
    return [board.Copper(key, track['net'], (track['layer'],), tuple(start), tuple(end), track['width'] / 2)
            for start, end in zip(track['points'], track['points'][1:])]


@dataclass
class Plan:
    tracks: list
    vias: list
    removals: list
    attachments: dict = field(default_factory=dict)
    mode: str = DEFAULT_MODE
    pair_gap: float = 0
    pair_nets: frozenset = frozenset()
    cuts: dict = field(default_factory=dict)
    removed_vias: list = field(default_factory=list)
    removed_sections: list = field(default_factory=list)
    details: dict = field(default_factory=dict)

    def has_edits(self):
        return bool(self.tracks or self.vias or self.cuts or self.removed_vias)

    def changes(self):
        return {'removed_tracks': [identity for identity, paths in self.cuts.items() if not paths],
                'trimmed_tracks': {identity: paths for identity, paths in self.cuts.items() if paths},
                'removed_vias': self.removed_vias, **self.details}

    def preview_lengths(self, totals, original):
        return {net: (totals.get(net, 0), totals.get(net, 0) + amount)
                for net, amount in self.additions(original).items()}

    def additions(self, original):
        result = {}
        for track in self.tracks:
            net = track['net']
            result[net] = result.get(net, 0) + length(track['points'])
            if track.get('id') in original:
                result[net] -= length(original[track['id']]['points'])
        for identity, paths in self.cuts.items():
            track = original[identity]
            net = track['net']
            result[net] = result.get(net, 0) + sum(map(length, paths)) - length(track['points'])
        return result


class CopperCheck:
    def __init__(self, layout, catalog):
        self.layout, self.catalog = layout, catalog
        self.rules = board.CopperRules(layout)
        self.stack = board.copper_layers(layout)
        self.tracks = {track['id']: track for track in layout['tracks']}
        self.totals = network_marks.lengths(layout)
        self.edge = profile.Boundary(layout['outline'])
        self.cutouts = [(item['id'], profile.Boundary(item['shape'])) for item in layout['cutouts']]
        self.keepouts = board.Keepouts(layout, catalog)
        self.shapes = list(board.copper_shapes(layout, catalog))
        self.index = STRtree([box(*shape.limits) for shape in self.shapes])

    def neighbors(self, bounds, gap=0):
        left, top, right, bottom = bounds
        return (self.shapes[index] for index in self.index.query(box(left - gap, top - gap, right + gap, bottom + gap)))

    def terminal(self, at, net, layer):
        probe = Point(at)
        return any(shape.net == net and layer in shape.layers and shape.core.distance(probe) <= shape.radius + TOLERANCE
                   for shape in self.neighbors((*at, *at), TOLERANCE))

    def contacts(self, shape):
        return (other for other in self.neighbors(shape.limits, TOLERANCE)
                if other.key != shape.key and other.net == shape.net and set(shape.layers) & set(other.layers)
                and shape.distance_to(other) <= TOLERANCE)

    def fixed_problem(self, shape):
        edge_gap = self.rules.default['edge_clearance']
        if shape.inside_gap(self.edge) + TOLERANCE < edge_gap:
            return f'{shape.net} 超出板框或离板边太近', None, 0
        for identity, boundary in self.cutouts:
            if shape.outside_gap(boundary) + TOLERANCE < edge_gap:
                return f'{shape.net} 离挖槽 {identity} 太近', boundary.bounds, edge_gap
        for identity, boundary in self.keepouts.for_layers(shape.key[0], shape.layers):
            if profile.bounds_overlap(shape.limits, boundary.bounds) and shape.outside_gap(boundary) <= profile.EPS:
                return f'{shape.net} 碰到禁止区域 {identity}', boundary.bounds, 0
        return None

    def via_shape(self, via, index):
        at = tuple(via['at'])
        return board.Copper(('via', f'@{index}'), via['net'], board.via_layers(via, self.stack), at, at,
                            via['diameter'] / 2, via['drill'])

    def verify(self, plan):
        shapes, replaced = [], {('track', track['id']) for track in plan.tracks if 'id' in track}
        updated_shapes = {}
        for index, track in enumerate(plan.tracks):
            key = ('track', track.get('id', f'@{index}'))
            if not self.rules.minimum_width(track['net']) <= track['width'] <= self.rules.maximum_width():
                raise ProjectError(f'{track["net"]} 的线宽超出设计规则')
            segments = track_shapes(track, key)
            owner = ('track', plan.attachments.get(index, key[1]))
            updated_shapes.setdefault(owner, []).extend(segments)
            shapes.extend(segments)
        for index, via in enumerate(plan.vias):
            at = tuple(via['at'])
            shapes.append(board.Copper(('via', f'@{index}'), via['net'], board.via_layers(via, self.stack), at, at,
                                       via['diameter'] / 2, via['drill']))
        extent = max(self.rules.maximum_clearance, plan.pair_gap) + TOLERANCE
        new_index = STRtree([box(*shape.limits) for shape in shapes])
        for index, shape in enumerate(shapes):
            if problem := self.fixed_problem(shape):
                raise ProjectError(problem[0])
            if plan.mode != 'ignore':
                for other in self.neighbors(shape.limits, extent):
                    if other.key not in replaced and (problem := self.gap_problem(shape, other)):
                        raise ProjectError(problem[0])
            left, top, right, bottom = shape.limits
            for neighbor in new_index.query(box(left - extent, top - extent, right + extent, bottom + extent)):
                if neighbor <= index:
                    continue
                other = shapes[neighbor]
                paired = shape.net != other.net and shape.net in plan.pair_nets and other.net in plan.pair_nets
                if (paired or plan.mode != 'ignore') and (problem := self.gap_problem(shape, other, plan.pair_gap if paired else 0)):
                    raise ProjectError(problem[0])
        for original in plan.removals:
            for other in self.contacts(original):
                targets = updated_shapes.get(other.key, (other,))
                if not any(shape.distance_to(target) <= TOLERANCE for shape in updated_shapes[original.key] for target in targets):
                    raise ProjectError(f'走线修改会断开 {other.key[1]}，请避开焊盘、过孔或分支')
        return plan

    def gap_problem(self, first, second, pair_gap=0):
        if first.net == second.net or not set(first.layers) & set(second.layers):
            return None
        minimum = max(self.rules.between(first, second), pair_gap if first.key[0] == second.key[0] == 'track' else 0)
        if first.distance_to(second) + TOLERANCE < minimum:
            label = second.net if second.key[1].startswith('@') else second.key[1]
            return f'{first.net} 与 {label} 的铜间距不足 {minimum:g} mm', second.limits, minimum
        return None


def pair_for(layout, net):
    names = board.net_names(layout)
    matches = [pair for pair in layout.get('diff_pairs', ()) if net in network_marks.pair_nets(pair)
               and network_marks.pair_nets(pair) <= names]
    if len(matches) > 1:
        raise ProjectError(f'{net} 属于多个差分对，请先在差分对管理器中调整')
    return next(iter(matches), None)


def pair_options(rules, nets, data):
    minimum = max(rules.minimum_width(net) for net in nets)
    default = max(minimum, rules.default.get('diff_width', max(rules.route_width(net) for net in nets)))
    width = number(data.get('width', default), '差分线宽 (mm)', minimum, rules.maximum_width())
    minimum_gap = max(rules.clearance(*nets), rules.default.get('diff_gap', 0))
    return width, number(data.get('gap', minimum_gap), '差分铜间距 (mm)', minimum_gap, 20)


def ordered_ends(value, context, nets, layer):
    ends = [point(at, '差分对端点') for at in array(value, '差分对端点（正、负）', 2)]
    for net, at in zip(nets, ends):
        if not context.terminal(at, net, layer):
            raise ProjectError(f'{layer} 上的端点必须落在 {net} 的焊盘、走线或过孔上')
    return ends


def orientation(axis, ends):
    direction = dot(normal(axis), vector(ends[1], ends[0]))
    if abs(direction) < TOLERANCE:
        raise ProjectError('第一段走线须从两个端点之间向外，不能沿焊盘排列方向挤过去')
    return 1 if direction > 0 else -1


def lead(anchor, beginning, following, going, right_angle, *, at_corner):
    lateral = dot(vector(beginning, anchor), normal(going))
    axial = dot(vector(beginning, anchor), going)
    ramp = 0 if right_angle else abs(lateral)
    join = max(0, axial + ramp) if at_corner else axial + ramp
    if join > dot(vector(beginning, following), going) - TOLERANCE:
        raise ProjectError('端点扇出空间不足，请先拉出一段直线')
    if abs(lateral) < TOLERANCE:
        return [anchor]
    return [anchor, advance(beginning, going, axial + ramp), advance(beginning, going, join)]


def on_section(center, ends, finish, width, gap, angle):
    initial, final = unit(*center[:2]), unit(*center[-2:])
    polarity = orientation(initial, ends)
    if finish is not None and polarity != orientation(final, finish):
        raise ProjectError('差分对的正负端顺序相反，请改变进入端点的方向')
    half = (width + gap) / 2
    for index, anchor in enumerate(ends):
        lane = parallel(center, polarity * half * (1 if index == 0 else -1))
        start = lead(anchor, lane[0], lane[1], initial, angle == 90, at_corner=len(lane) > 2)
        end = lane[-1:] if finish is None else lead(finish[index], lane[-1], lane[-2], (-final[0], -final[1]), angle == 90, at_corner=len(lane) > 2)[::-1]
        if len(lane) == 2 and dot(vector(start[-1], end[0]), initial) < TOLERANCE:
            raise ProjectError('两个端点之间没有足够的差分扇出空间')
        yield checked_path([*start, *lane[1:-1], *end])


def pair(data, context, *, walk=None):
    mapping(data, '差分布线', *PAIR_FIELDS)
    layout, stack = context.layout, context.stack
    layers = {layer: layer for layer in stack}
    pair_id = data['pair']
    definition = next((item for item in layout.get('diff_pairs', ()) if item['id'] == pair_id), None)
    if definition is None or not network_marks.pair_nets(definition) <= context.rules.net_names:
        raise ProjectError(f'找不到可布线的差分对 {pair_id}')
    nets = (definition['positive'], definition['negative'])
    width, gap = pair_options(context.rules, nets, data)
    layer = lookup(data['layer'], layers, '布线铜层')
    angle = data.get('angle', 45)
    reverse = data.get('reverse', False)
    if type(angle) is not int or angle not in ANGLES or type(reverse) is not bool:
        raise ProjectError('布线角度必须是 45、90 或 0，reverse 必须是布尔值')
    steps = array(data['steps'], '差分走线步骤')
    if len(steps) > MAX_STEPS:
        raise ProjectError(f'一次差分走线最多 {MAX_STEPS} 个拐点或换层点')
    ends = ordered_ends(data['start'], context, nets, layer)
    plan, waypoints = Plan([], [], []), []

    def path_to(waypoints, finish=None):
        start = midpoint(*ends)
        if walk is None:
            return centerline(start, waypoints, angle)
        path = [start]
        envelope = {'net': nets[0], 'layer': layer, 'width': (width + gap) * (sqrt(2) if angle == 90 else 1.09) + width}
        targets, previous = [], start
        for at, turn in waypoints:
            if distance(previous, at) > TOLERANCE:
                targets.append((at, turn))
                previous = at
        for index, (at, turn) in enumerate(targets):
            anchors = ends if index == 0 else None, finish if index == len(targets) - 1 else None
            path.extend(walk(path[-1], at, angle, turn, envelope, nets, anchors, (width + gap) / 2)[1:])
        return clean_points(path)

    def append(center, finish):
        if len(center) < 2:
            raise ProjectError('请选择不同的差分走线端点')
        plan.tracks.extend({'layer': layer, 'net': net, 'width': width, 'points': lane}
                           for net, lane in zip(nets, on_section(center, ends, finish, width, gap, angle)))

    for step in steps:
        if not isinstance(step, dict):
            waypoints.append((point(step, '差分走线拐点'), reverse))
            continue
        mapping(step, '差分走线步骤', ('at',), ('reverse', 'layer', 'span'))
        turn = step.get('reverse', reverse)
        if type(turn) is not bool:
            raise ProjectError('reverse 必须是布尔值')
        at = point(step['at'], '差分走线坐标')
        if 'layer' not in step:
            if 'span' in step:
                raise ProjectError('指定过孔起止层时也需要目标铜层')
            waypoints.append((at, turn))
            continue
        next_layer = lookup(step['layer'], layers, '目标铜层')
        if next_layer == layer:
            raise ProjectError('请选择不同的目标铜层')
        span = array(step.get('span', board.OUTER_LAYERS), '过孔起止层', 2)
        if span[0] == span[1] or any(item not in stack for item in span):
            raise ProjectError('过孔起止层必须是当前叠层中的两个不同铜层')
        span = sorted(span, key=stack.index)
        if not {layer, next_layer} <= set(board.via_layers({'span': span}, stack)):
            raise ProjectError('两个走线铜层都要位于过孔的起止层之间')
        center = path_to([*waypoints, (at, turn)])
        if len(center) < 2:
            raise ProjectError('先从起点拉出一段走线，再放置过孔')
        polarity = orientation(unit(*center[:2]), ends)
        across = normal(unit(*center[-2:]))
        sizes = [context.rules.via_size(net) for net in nets]
        radii = [item['diameter'] / 2 for item in sizes]
        lane_offset = (width + gap) / 2
        half = max(lane_offset, (sum(radii) + gap) / 2,
                   max(radii) + width / 2 + context.rules.clearance(*nets) - lane_offset)
        via_ends = [point(advance(at, across, polarity * half * sign), '过孔坐标') for sign in (1, -1)]
        append(center, via_ends)
        plan.vias.extend({'net': net, 'at': position, 'span': span, **size}
                         for net, position, size in zip(nets, via_ends, sizes))
        ends, layer, waypoints = via_ends, next_layer, []
    finish = ordered_ends(data['end'], context, nets, layer) if 'end' in data else None
    if finish:
        waypoints.append((midpoint(*finish), reverse))
    center = path_to(waypoints, finish)
    if len(center) > 1 or finish:
        append(center, finish)
    if not plan.tracks:
        raise ProjectError('请拉出一段差分走线')
    return plan, gap


def tune_settings(data):
    values = {**DEFAULT_TUNE, **data}
    lookup(values['corner'], CORNERS, '等长拐角')
    if type(values['both_sides']) is not bool:
        raise ProjectError('走线方式必须是单边或双边')
    for key, label in (('spacing', '间距 W'), ('amplitude', '最小振幅 H')):
        values[key] = number(values[key], f'{label} (mm)', 0.01, 100)
    if 'add' in values:
        values['add'] = number(values['add'], '增加长度 (mm)', 0.001, 10000)
    return values


def expression(text):
    operators = {ast.Add: add, ast.Sub: sub, ast.Mult: mul, ast.Div: truediv, ast.UAdd: pos, ast.USub: neg}

    def evaluate(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            value = node.value
        elif isinstance(node, ast.BinOp) and type(node.op) in operators:
            value = operators[type(node.op)](evaluate(node.left), evaluate(node.right))
        elif isinstance(node, ast.UnaryOp) and type(node.op) in operators:
            value = operators[type(node.op)](evaluate(node.operand))
        else:
            raise ValueError
        if not isfinite(value) or abs(value) > 1e12:
            raise ValueError
        return value

    try:
        if not 1 <= len(text) <= 64:
            raise ValueError
        return evaluate(ast.parse(text.strip(), mode='eval').body)
    except (ValueError, SyntaxError, ArithmeticError) as error:
        raise ProjectError('增加长度请输入数字或四则运算，例如 5+2') from error


def added_length(context, nets):
    group = next((item for item in context.layout.get('length_groups', ()) if set(nets) <= set(item['nets'])), None)
    candidates = set(group['nets']) if group else set()
    if len(nets) == 1 and not (candidates - set(nets)) and (definition := pair_for(context.layout, nets[0])):
        candidates = network_marks.pair_nets(definition)
    total = max(context.totals.get(net, 0) for net in nets)
    target = max((context.totals.get(net, 0) for net in candidates - set(nets)), default=0)
    if target - total < 0.001:
        raise ProjectError('没有更长的参考网络，请按 Tab 输入要增加的长度')
    return target - total


def track_segment(context, identity, index):
    track = context.tracks.get(identity) if isinstance(identity, str) else None
    if not track or type(index) is not int or not 0 <= index < len(track['points']) - 1:
        raise ProjectError(f'找不到走线 {identity} 的第 {index} 段')
    return track, track['points'][index], track['points'][index + 1]


def fillet(points, corner, style):
    if not corner:
        return points
    result = [points[0]]
    for start, at, end in zip(points, points[1:], points[2:]):
        before, after = unit(start, at), unit(at, end)
        incoming, outgoing = advance(at, before, -corner), advance(at, after, corner)
        if style == 'round':
            center = advance(incoming, after, corner)
            for step in range(ARC_STEPS + 1):
                angle = step * pi / (2 * ARC_STEPS)
                result.append(advance(advance(center, after, -corner * cos(angle)), before, corner * sin(angle)))
        else:
            result.extend((incoming, outgoing))
    result.append(points[-1])
    return result


def meander(span, extra, side, separation, width, clearance, settings):
    style = settings['corner']
    corner = 0 if style == 'square' else separation / 2 + max(0.08, width / 2)
    length_loss = 0 if not corner else 4 * corner * (2 - (2 * ARC_STEPS * sin(pi / (4 * ARC_STEPS)) if style == 'round' else sqrt(2)))
    pitch = separation + width + max(clearance, settings['spacing'])
    stride = 2 * corner + pitch
    min_height = max(settings['amplitude'], 2 * corner + max(TOLERANCE * 10, separation if not corner else width / 4))
    min_gain = 2 * min_height - length_loss
    count = min(MAX_LOBES, floor(span / (2 * stride)), floor((extra + TOLERANCE) / min_gain))
    if count < 1:
        if span < 2 * stride:
            raise ProjectError(f'这一段太短，等长至少需要 {2 * stride:.3f} mm 的直线')
        raise ProjectError(f'当前设置至少增加 {min_gain:.3f} mm；可减小振幅、改用直角或指定更大的长度')
    height = (extra / count + length_loss) / 2
    margin = (span - (2 * count - 1) * stride) / 2
    points = [(0, 0)]
    for index in range(count):
        start = margin + 2 * index * stride
        signed = height * side * (-1 if settings['both_sides'] and index % 2 else 1)
        points.extend(((start, 0), (start, signed), (start + stride, signed), (start + stride, 0)))
    points.append((span, 0))
    return fillet(points, corner, style)


def mate_interval(primary, other, low, high):
    _, start, end = primary
    _, other_start, other_end = other
    going, other_going = unit(start, end), unit(other_start, other_end)
    span = distance(start, end)
    cross_axis = normal(going)
    offset = dot(vector(start, other_start), cross_axis)
    if abs(dot(other_going, cross_axis)) > TOLERANCE or abs(offset) < TOLERANCE:
        raise ProjectError('请选择同一铜层上两段平行的差分走线')
    other_min, other_max = sorted(dot(vector(start, at), going) for at in (other_start, other_end))
    return offset, max(low, other_min / span), min(high, other_max / span), dot(going, other_going) < 0


def tune(data, context):
    mapping(data, '等长调节', *TUNE_FIELDS)
    settings = tune_settings({key: data[key] for key in (*DEFAULT_TUNE, 'add') if key in data})
    primary = track_segment(context, data['track'], data['segment'])
    track, start, end = primary
    side = data['side']
    if type(side) is not int or side not in (-1, 1):
        raise ProjectError('等长方向必须是 -1 或 1')
    low, high = sorted(number(value, '调节范围', 0, 1) for value in array(data['range'], '调节范围', 2))
    going = unit(start, end)
    full_length = distance(start, end)
    mate, offset, flipped = None, 0, False
    nets = [track['net']]
    if 'mate' in data:
        fields = mapping(data['mate'], '另一段差分走线', ('track', 'segment'))
        mate = track_segment(context, fields['track'], fields['segment'])
        definition = pair_for(context.layout, track['net'])
        if not definition or mate[0]['net'] == track['net'] or mate[0]['net'] not in network_marks.pair_nets(definition):
            raise ProjectError('两段走线必须属于同一个差分对')
        if mate[0]['layer'] != track['layer']:
            raise ProjectError('两段差分走线必须在同一铜层')
        offset, shared_low, shared_high, flipped = mate_interval(primary, mate, low, high)
        if (shared_low - low) * full_length > TOLERANCE or (high - shared_high) * full_length > TOLERANCE:
            raise ProjectError('调节范围必须位于两段差分走线的平行重叠区内')
        nets.append(mate[0]['net'])
    extra = settings['add'] if 'add' in settings else added_length(context, nets)
    width = max(track['width'], mate[0]['width']) if mate else track['width']
    clearance = max(*(context.rules.clearance(net, net) for net in nets), context.rules.diff_gap if mate else 0)
    shape = meander((high - low) * full_length, extra, side, abs(offset), width, clearance, settings)
    across = normal(going)
    origin = advance(advance(start, going, low * full_length), across, offset / 2)
    plan = Plan([], [], [])
    segments = [(track, data['segment'], -offset / 2, False)]
    if mate:
        segments.append((mate[0], data['mate']['segment'], offset / 2, flipped))
    for current, index, lateral, reverse in segments:
        local = parallel(shape, lateral) if lateral else shape
        wave = [advance(advance(origin, going, x), across, y) for x, y in local]
        if reverse:
            wave.reverse()
        points = current['points']
        old = [project_point(at, points[index], points[index + 1]) for at in (wave[0], wave[-1])]
        wave[0], wave[-1] = old
        plan.tracks.append({**current, 'points': checked_path([*points[:index + 1], *wave, *points[index + 1:]])})
        plan.removals.extend(track_shapes({**current, 'points': old}, ('track', current['id'])))
    if any(abs(value - extra) > 0.001 for value in plan.additions(context.tracks).values()):
        raise ProjectError('生成的长度超出 0.001 mm 容差，请缩短调节范围')
    return plan


