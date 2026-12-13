import ast
from math import cos, floor, isfinite, pi, sin, sqrt
from operator import add, mul, neg, pos, sub, truediv

from . import network_marks
from .geometry import distance, project_point
from .routing_geometry import TOLERANCE, advance, checked_path, normal, parallel, track_segment, track_shapes, unit
from .routing_options import CORNERS, DEFAULT_TUNE, TUNE_FIELDS
from .routing_pair import mate_interval, pair_for
from .routing_plan import Plan
from .validation import ProjectError, array, lookup, mapping, number


MAX_LOBES, ARC_STEPS = 32, 8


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
        wave = [advance(advance(origin, going, along), across, sideways) for along, sideways in local]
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
