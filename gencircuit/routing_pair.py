from math import sqrt

from . import board, network_marks
from .geometry import distance
from .routing_geometry import (
    TOLERANCE, advance, centerline, checked_path, clean_points, dot, midpoint, normal, parallel, unit, vector,
)
from .routing_options import ANGLES, MAX_STEPS, PAIR_FIELDS
from .routing_plan import Plan
from .validation import ProjectError, array, lookup, mapping, number, point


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
