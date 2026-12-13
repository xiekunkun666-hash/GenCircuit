from collections import defaultdict
from heapq import heappop, heappush

from shapely.geometry import LineString
from shapely.ops import nearest_points

from . import board, fanout, profile, route_cleanup, routing
from .geometry import bend, distance, point_segment_distance, project_point
from .routing import TOLERANCE, advance, checked_path, dot, normal, track_shapes, unit, vector
from .validation import ProjectError, array, lookup, mapping, number, point


MAX_OBSTACLES, MAX_SHOVED = 10, 8
PADDING = 0.00004
PLANNERS = {'route.single': routing.SINGLE_FIELDS, 'route.stretch': routing.STRETCH_FIELDS,
            'route.pair': routing.PAIR_FIELDS, 'route.tune': routing.TUNE_FIELDS,
            'route.fanout': fanout.FIELDS, 'route.clear': route_cleanup.CLEAR_FIELDS,
            'route.auto': ((), ('nets', 'angle', 'layer', 'allow_vias')),
            'route.sketch': (('connections', 'guide'), ('angle', 'layer', 'allow_vias'))}


def angle_choice(angle):
    if type(angle) is not int or angle not in routing.ANGLES:
        raise ProjectError('布线角度必须是 45、90 或 0')
    return angle


def choice(value, options, field):
    if not isinstance(value, str) or value not in options:
        raise ProjectError(f'未知的{field}：{value}')
    return value


def elbow_path(start, end, angle, reverse=False):
    return [start, *(bend(end, start, angle) if reverse else bend(start, end, angle)), end]


def expanded(bounds, gap):
    left, top, right, bottom = bounds
    return left - gap, top - gap, right + gap, bottom + gap


class Corridor:
    def __init__(self, context, track, *, excluded=(), additional=(), nets=None):
        self.context = context
        self.net, self.layer, self.radius = track['net'], track['layer'], track['width'] / 2
        self.excluded, self.additional = set(excluded), additional
        self.nets = nets or (self.net,)
        self.reach = context.rules.maximum_clearance + TOLERANCE

    def problem(self, start, end):
        shape = board.Copper(('track', '@probe'), self.net, (self.layer,), tuple(start), tuple(end), self.radius)
        if problem := self.context.fixed_problem(shape):
            return problem
        vicinity = expanded(shape.limits, self.reach)
        candidates = (*self.context.neighbors(shape.limits, self.reach),
                      *(item for item in self.additional if profile.bounds_overlap(item.limits, vicinity)))
        for other in candidates:
            if other.key in self.excluded or other.net in self.nets or self.layer not in other.layers:
                continue
            if len(self.nets) == 1:
                if problem := self.context.gap_problem(shape, other):
                    return problem
            else:
                gap = max(self.context.rules.clearance(net, other.net) for net in self.nets)
                if shape.distance_to(other) + TOLERANCE < gap:
                    return f'差分对与 {other.key[1]} 的铜间距不足 {gap:g} mm', other.limits, gap
        return None

    def nearby_free(self, at):
        hit = self.problem(at, at)
        if not hit:
            return at
        _, bounds, clearance = hit
        if bounds is not None:
            left, top, right, bottom = expanded(bounds, clearance + self.radius + PADDING)
            choices = ((left, at[1]), (right, at[1]), (at[0], top), (at[0], bottom))
            for candidate in sorted(choices, key=lambda item: (distance(at, item), item)):
                if not self.problem(candidate, candidate):
                    return candidate
        raise ProjectError(f'{hit[0]}，附近没有可推挤的位置')

    def walk(self, start, end, angle, reverse=False):
        if distance(start, end) < TOLERANCE:
            return [start, end]
        corners, first_error, cached = {}, None, {}

        def candidate(first, last):
            nonlocal first_error
            key = tuple(first), tuple(last)
            if key in cached:
                return cached[key]
            for turn in (reverse, not reverse) if angle else (False,):
                path = elbow_path(first, last, angle, turn)
                for left, right in zip(path, path[1:]):
                    if hit := self.problem(left, right):
                        message, bounds, clear = hit
                        first_error = first_error or message
                        if bounds is not None and len(corners) < 4 * MAX_OBSTACLES:
                            bounds = expanded(bounds, clear + self.radius + PADDING)
                            left, top, right, bottom = bounds
                            corners[bounds] = ((left, top), (left, bottom), (right, top), (right, bottom))
                        break
                else:
                    cached[key] = path
                    return path
            cached[key] = None
            return None

        if direct := candidate(start, end):
            return direct
        known = None
        for _ in range(4):
            ranked = sorted(corners, key=lambda bounds: (point_segment_distance(((bounds[0] + bounds[2]) / 2,
                                                                                 (bounds[1] + bounds[3]) / 2), start, end), bounds))[:MAX_OBSTACLES]
            if not ranked or ranked == known:
                break
            known = ranked
            nodes = list(dict.fromkeys((tuple(start), tuple(end), *(at for bounds in ranked for at in corners[bounds]))))
            scores, queue, previous = {0: 0}, [(0, 0)], {}
            while queue:
                score, current = heappop(queue)
                if score != scores[current]:
                    continue
                if current == 1:
                    pieces = []
                    while current:
                        current, leg = previous[current]
                        pieces.append(leg[1:])
                    return [start, *(at for leg in reversed(pieces) for at in leg)]
                for neighbor in range(1, len(nodes)):
                    if score + distance(nodes[current], nodes[neighbor]) >= scores.get(neighbor, float('inf')):
                        continue
                    leg = candidate(nodes[current], nodes[neighbor])
                    if not leg:
                        continue
                    cost = score + routing.length(leg)
                    if cost < scores.get(neighbor, float('inf')):
                        scores[neighbor], previous[neighbor] = cost, (current, leg)
                        heappush(queue, (cost, neighbor))
        raise ProjectError(f'{first_error}，找不到环绕路径，请手动增加拐点')


def single(data, context, mode):
    net = choice(data['net'], context.rules.net_names, 'PCB 网络')
    stack = context.stack
    layer = choice(data['layer'], stack, '布线铜层')
    width = number(data.get('width', context.rules.route_width(net)), '走线宽度 (mm)',
                   context.rules.minimum_width(net), context.rules.maximum_width())
    angle = angle_choice(data.get('angle', 45))
    reverse = data.get('reverse', False)
    if type(reverse) is not bool:
        raise ProjectError('reverse 必须是布尔值')
    steps = array(data['steps'], '单路布线步骤')
    if len(steps) > routing.MAX_STEPS:
        raise ProjectError(f'一次单路布线最多 {routing.MAX_STEPS} 个拐点或换层点')
    current = [point(data['start'], '走线起点')]
    plan = routing.Plan([], [], [], mode=mode)
    spec = {'net': net, 'width': width, 'layer': layer}
    for step in steps:
        fields = mapping(step, '单路布线步骤', ('at',), ('angle', 'reverse', 'layer', 'span')) if isinstance(step, dict) else {'at': step}
        at = point(fields['at'], '走线坐标')
        turn = fields.get('reverse', reverse)
        turn_angle = angle_choice(fields.get('angle', angle))
        if type(turn) is not bool:
            raise ProjectError('reverse 必须是布尔值')
        if distance(current[-1], at) >= TOLERANCE:
            if mode == 'walk':
                extra = [context.via_shape(via, index) for index, via in enumerate(plan.vias)]
                local = Corridor(context, spec, additional=extra).walk(current[-1], at, turn_angle, turn)
            else:
                local = elbow_path(current[-1], at, turn_angle, turn)
            current.extend(local[1:])
        if 'layer' not in fields:
            if 'span' in fields:
                raise ProjectError('指定过孔起止层时也需要目标铜层')
            continue
        next_layer = choice(fields['layer'], stack, '目标铜层')
        if next_layer == layer:
            raise ProjectError('请选择不同的目标铜层')
        span = array(fields.get('span', board.OUTER_LAYERS), '过孔起止层', 2)
        if span[0] == span[1] or any(item not in stack for item in span):
            raise ProjectError('过孔起止层必须是当前叠层中的两个不同铜层')
        span = sorted(span, key=stack.index)
        if not {layer, next_layer} <= set(board.via_layers({'span': span}, stack)):
            raise ProjectError('两个走线铜层都要位于过孔的起止层之间')
        if len(current) > 1:
            plan.tracks.append({**spec, 'points': checked_path(current)})
        plan.vias.append({'net': net, 'at': at, 'span': span, **context.rules.via_size(net)})
        current, layer, spec = [at], next_layer, {**spec, 'layer': next_layer}
    if len(current) > 1:
        plan.tracks.append({**spec, 'points': checked_path(current)})
    if not (plan.tracks or plan.vias):
        raise ProjectError('请拉出一段走线或放置过孔')
    return plan


def original_segments(track):
    return track_shapes(track, ('track', track['id']))


def lead_anchor(original, other):
    return nearest_points(original.core, other.core)[0].coords[0]


def moved_track(plan, context, track, before, points, angle, *, keep_leads=True):
    updated = {**track, 'points': checked_path(points)}
    corridor = Corridor(context, updated, excluded=(('track', track['id']),)) if plan.mode == 'walk' and not plan.pair_nets else None
    if corridor:
        updated['points'] = follow_path(corridor, updated['points'], angle)
    copper = original_segments(updated)
    center = LineString(updated['points'])
    plan.tracks.append(updated)
    plan.removals.extend(before)
    if not keep_leads:
        return
    leads = set()
    for original in before:
        for other in context.contacts(original):
            if any(part.distance_to(other) <= TOLERANCE for part in copper):
                continue
            at = lead_anchor(original, other)
            finish = nearest_points(center, other.core)[0].coords[0]
            if at in leads:
                continue
            leads.add(at)
            plan.attachments[len(plan.tracks)] = track['id']
            lead = corridor.walk(at, finish, angle) if corridor else elbow_path(at, finish, angle)
            plan.tracks.append({**{key: track[key] for key in ('net', 'layer', 'width')}, 'points': checked_path(lead)})


def follow_path(corridor, points, angle):
    result = [points[0]]
    for start, end in zip(points, points[1:]):
        if corridor.problem(start, end):
            result.extend(corridor.walk(start, end, angle)[1:])
        else:
            result.append(end)
    return checked_path(result)


def blocked_prefix(context, tracks):
    clear = []
    for track in tracks:
        corridor = Corridor(context, track)
        points = track['points']
        for index, (start, end) in enumerate(zip(points, points[1:])):
            if not corridor.problem(start, end):
                continue
            if corridor.problem(start, start):
                return clear, tuple(start)
            low, high = 0, 1
            axis = vector(start, end)
            for _ in range(24):
                middle = (low + high) / 2
                if corridor.problem(start, advance(start, axis, middle)):
                    high = middle
                else:
                    low = middle
            stop = advance(start, axis, low)
            clear.append({**track, 'points': [*points[:index + 1], stop]})
            return clear, stop
        clear.append(track)
    return [], None


def offset_section(start, end, shift, angle, shoulder=0):
    axis = unit(start, end)
    across = normal(axis)
    ramp = abs(shift) if angle == 45 else 0
    if distance(start, end) <= 2 * (shoulder + ramp) + TOLERANCE:
        raise ProjectError('线段太短，无法拉到这个位置，请减小位移或改用直角')
    inside = advance(start, axis, shoulder)
    outside = advance(end, axis, -shoulder)
    return routing.clean_points((start, inside, advance(advance(inside, axis, ramp), across, shift),
                                 advance(advance(outside, axis, -ramp), across, shift), outside, end))


def miter_at(outer, joint, axis, shift, trim):
    adjacent = vector(outer, joint)
    lateral = dot(adjacent, normal(axis))
    if abs(lateral) < TOLERANCE:
        return None
    fraction = 1 + shift / lateral
    moved = advance(outer, adjacent, fraction)
    if fraction > 0 and distance(joint, moved) <= 3 * abs(shift) + trim:
        return moved
    return None


def stretch_segment(context, plan, track, index, shift, angle):
    points, shapes = track['points'], original_segments(track)
    start, end = points[index:index + 2]
    axis, before, after = unit(start, end), index, index + 1
    ramp = abs(shift) if angle == 45 else 0
    left = advance(advance(start, normal(axis), shift), axis, ramp)
    right = advance(advance(end, normal(axis), shift), axis, -ramp)
    if index and not any(context.contacts(shapes[index - 1])):
        candidate = miter_at(points[index - 1], start, axis, shift, ramp)
        if candidate is not None and dot(vector(candidate, right), axis) > TOLERANCE:
            left, before = candidate, index - 1
    if index + 2 < len(points) and not any(context.contacts(shapes[index + 1])):
        candidate = miter_at(points[index + 2], end, axis, shift, ramp)
        if candidate is not None and dot(vector(left, candidate), axis) > TOLERANCE:
            right, after = candidate, index + 2
    if dot(vector(left, right), axis) <= TOLERANCE:
        raise ProjectError('线段太短，无法拉到这个位置，请减小位移或改用直角')
    moved_track(plan, context, track, shapes[before:after], [*points[:before + 1], left, right, *points[after:]], angle)


def stretch_vertex(context, plan, track, index, delta, angle):
    points, shapes = track['points'], original_segments(track)
    at = advance(points[index], delta, 1)
    first, last = max(0, index - 1), min(index + 1, len(points) - 1)
    for reverse in (False, True):
        local = elbow_path(points[first], at, angle, reverse) if first != index else [at]
        if last != index:
            local += elbow_path(at, points[last], angle, reverse)[1:]
        candidate = [*points[:first], *local, *points[last + 1:]]
        clean = routing.clean_points(candidate)
        if len(clean) > 1 and LineString(clean).is_simple:
            moved_track(plan, context, track, shapes[first:last], candidate, angle)
            return
    raise ProjectError('这里的拐点拉伸会让走线重合或相交')


def stretch_pair(context, plan, primary, index, mate, shift, angle):
    track, start, end = primary
    fields = mapping(mate, '另一段差分走线', ('track', 'segment'))
    other = routing.track_segment(context, fields['track'], fields['segment'])
    definition = routing.pair_for(context.layout, track['net'])
    if (not definition or other[0]['net'] == track['net'] or other[0]['net'] not in (definition['positive'], definition['negative'])
            or other[0]['layer'] != track['layer']):
        raise ProjectError('请选择同一铜层上属于同一个差分对的两段走线')
    gap, low, high, flipped = routing.mate_interval(primary, other, 0, 1)
    if high <= low:
        raise ProjectError('两段差分走线需要有平行重叠区')
    axis = unit(start, end)
    span = distance(start, end)
    origin = advance(start, normal(axis), gap / 2)
    positions = offset_section(advance(origin, axis, low * span), advance(origin, axis, high * span),
                               shift, angle, abs(gap))
    plan.pair_nets = frozenset((track['net'], other[0]['net']))
    for current, segment, offset, reverse in ((track, index, -gap / 2, False), (other[0], fields['segment'], gap / 2, flipped)):
        local = routing.parallel(positions, offset)
        if reverse:
            local.reverse()
        points = current['points']
        local[0], local[-1] = (project_point(at, points[segment], points[segment + 1]) for at in (local[0], local[-1]))
        moved_track(plan, context, current, original_segments(current)[segment:segment + 1],
                    [*points[:segment + 1], *local, *points[segment + 1:]], angle)


def stretch(data, context, mode):
    if ('segment' in data) == ('vertex' in data) or ('mate' in data and 'segment' not in data):
        raise ProjectError('拉伸需指定 segment 或 vertex；差分拉伸须指定两条线段')
    offset = point(data['offset'], '拉伸位移')
    angle = angle_choice(data.get('angle', 45))
    plan = routing.Plan([], [], [], mode=mode)
    if 'segment' in data:
        primary = routing.track_segment(context, data['track'], data['segment'])
        track, start, end = primary
        shift = dot(offset, normal(unit(start, end)))
        if abs(shift) <= TOLERANCE:
            raise ProjectError('请沿线段的垂直方向拉伸')
        if 'mate' in data:
            stretch_pair(context, plan, primary, data['segment'], data['mate'], shift, angle)
        else:
            stretch_segment(context, plan, track, data['segment'], shift, angle)
    else:
        index = data['vertex']
        track = context.tracks.get(data['track']) if isinstance(data['track'], str) else None
        if not track or type(index) is not int or not 0 <= index < len(track['points']):
            raise ProjectError('找不到要拉伸的走线顶点')
        if distance(offset, (0, 0)) <= TOLERANCE:
            raise ProjectError('请移动走线顶点')
        stretch_vertex(context, plan, track, index, offset, angle)
    return plan


def shove(context, plan, angle):
    excluded, active, blocked = set(), [], defaultdict(set)
    for index, track in enumerate(plan.tracks):
        key = ('track', track.get('id', f'@{index}'))
        if 'id' in track:
            excluded.add(key)
        active.extend(track_shapes(track, ('track', f'@{index}')))
    active.extend(context.via_shape(via, index) for index, via in enumerate(plan.vias))
    pair_nets = {net for pair in context.layout.get('diff_pairs', ()) for net in (pair['positive'], pair['negative'])}
    for shape in active:
        for other in context.neighbors(shape.limits, context.rules.maximum_clearance + TOLERANCE):
            if other.key in excluded or not (problem := context.gap_problem(shape, other)):
                continue
            if other.key[0] != 'track' or other.net in pair_nets:
                raise ProjectError(f'{problem[0]}，推挤不会挪动焊盘、过孔或单根差分线')
            blocked[other.key].add(other)
            if len(blocked) > MAX_SHOVED:
                raise ProjectError(f'同时撞到超过 {MAX_SHOVED} 条走线，请分段布线')
    excluded.update(blocked)
    for key, hits in sorted(blocked.items()):
        track = context.tracks[key[1]]
        original = original_segments(track)
        points = list(map(tuple, track['points']))
        corridor = Corridor(context, track, excluded=excluded, additional=active)
        affected = {index for index, shape in enumerate(original) if shape in hits}
        vertices = {index for start in affected for index in (start, start + 1)}
        for index in sorted(vertices):
            at = points[index]
            probe = board.Copper(key, track['net'], (track['layer'],), at, at, track['width'] / 2)
            if not any(context.contacts(probe)):
                points[index] = corridor.nearby_free(at)
        result, removed = [points[0]], []
        for index, shape in enumerate(original):
            first, last = points[index:index + 2]
            if index not in affected and (first, last) == (shape.start, shape.end):
                result.append(last)
                continue
            removed.append(shape)
            axis = unit(shape.start, shape.end)
            contacts = sorted({lead_anchor(shape, other) for other in context.contacts(shape)} - {first, last},
                              key=lambda at: dot(vector(shape.start, at), axis))
            anchors = [first, *contacts, last]
            for start, end in zip(anchors, anchors[1:]):
                result.extend(corridor.walk(start, end, angle)[1:])
        moved_track(plan, context, track, removed, result, angle, keep_leads=False)
        active.extend(track_shapes(plan.tracks[-1], ('track', '@pushed-' + key[1])))
    return plan


def stub_length(at, axis, anchors, half_pitch, angle, margin):
    if anchors is None:
        return margin
    polarity = routing.orientation(axis, anchors)
    spans = []
    for sign, anchor in zip((1, -1), anchors):
        local = vector(at, anchor)
        ramp = abs(dot(local, normal(axis)) - sign * polarity * half_pitch) if angle != 90 else 0
        spans.append(dot(local, axis) + ramp)
    return max(0, *spans) + margin


def walk_pair(context, start, end, angle, reverse, spec, nets, anchors, half_pitch):
    corridor = Corridor(context, spec, nets=nets)
    direct = routing.clean_points(elbow_path(start, end, angle, reverse))
    if not any(corridor.problem(first, last) for first, last in zip(direct, direct[1:])):
        return direct
    incoming, outgoing = unit(*direct[:2]), unit(direct[-1], direct[-2])
    lead_in = stub_length(start, incoming, anchors[0], half_pitch, angle, spec['width'])
    lead_out = stub_length(end, outgoing, anchors[1], half_pitch, angle, spec['width'])
    entry, exit_at = advance(start, incoming, lead_in), advance(end, outgoing, lead_out)
    if (lead_in < distance(*direct[:2]) and lead_out < distance(*direct[-2:])
            and (len(direct) > 2 or lead_in + lead_out < distance(start, end))
            and not (corridor.problem(start, entry) or corridor.problem(exit_at, end))):
        try:
            result = [start, *corridor.walk(entry, exit_at, angle, reverse), end]
            checked_path(result)
            return result
        except ProjectError:
            pass
    return corridor.walk(start, end, angle, reverse)


def preview(operation, context):
    kind = operation.get('op') if isinstance(operation, dict) else None
    required, optional = lookup(kind, PLANNERS, '走线操作')
    mapping(operation, kind, ('op', *required), optional)
    data = {key: value for key, value in operation.items() if key != 'op'}
    if kind == 'route.fanout':
        return fanout.preview(data, context)
    if kind == 'route.clear':
        return route_cleanup.cleanup(data, context)
    if kind == 'route.auto':
        from . import autoroute

        return autoroute.preview(data, context)
    if kind == 'route.sketch':
        from . import sketch_autoroute

        return sketch_autoroute.preview(data, context)
    remove_loop = data.get('remove_loop', False)
    if type(remove_loop) is not bool:
        raise ProjectError('remove_loop 必须是布尔值')
    mode = choice(data.get('mode', routing.DEFAULT_MODE), routing.MODES, '布线模式')
    if kind == 'route.single':
        plan = single(data, context, mode)
    elif kind == 'route.stretch':
        plan = stretch(data, context, mode)
    elif kind == 'route.pair':
        def walk(center_start, center_end, angle, reverse, spec, nets, anchors, half_pitch):
            return walk_pair(context, center_start, center_end, angle, reverse, spec, nets, anchors, half_pitch)

        plan, gap = routing.pair(data, context, walk=walk if mode == 'walk' else None)
        plan.mode, plan.pair_gap = mode, gap
        plan.pair_nets = frozenset(track['net'] for track in plan.tracks)
    else:
        plan = routing.tune(data, context)
    if mode == 'push':
        shove(context, plan, data.get('angle', 45))
    if remove_loop:
        route_cleanup.remove_loops(context, plan)
    return plan
