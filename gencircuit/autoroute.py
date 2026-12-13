from copy import deepcopy

from . import board, routing
from .geometry import distance
from .route_edit import Corridor, track_shapes
from .routing import checked_path
from .validation import ProjectError, array, point


DEFAULT_ANGLE = 45
DEFAULT_LAYER = 'auto'


def _signature(issue):
    return (issue['code'], tuple(issue.get('object', ())), tuple(issue.get('other', ())), issue['message'])


def _nets(value, layout):
    available = board.net_names(layout)
    if value is None:
        return available
    names = array(value, '自动布线网络')
    if any(not isinstance(name, str) for name in names):
        raise ProjectError('自动布线网络必须是网络名')
    unknown = sorted(set(names) - available)
    if unknown:
        raise ProjectError(f'PCB 中找不到网络 {unknown[0]}')
    return set(names)


def preview(data, context):
    layout, stack = context.layout, context.stack
    if not isinstance(data, dict):
        raise ProjectError('自动布线选项必须是对象')
    nets = _nets(data.get('nets'), layout)
    if not nets:
        raise ProjectError('PCB 中没有可布线的网络')
    angle = data.get('angle', DEFAULT_ANGLE)
    if type(angle) is not int or angle not in (45, 90):
        raise ProjectError('自动布线角度必须是 45° 或 90°')
    layer = data.get('layer', DEFAULT_LAYER)
    if layer != DEFAULT_LAYER and layer not in stack:
        raise ProjectError(f'找不到铜层 {layer}')
    allow_vias = data.get('allow_vias', False)
    if type(allow_vias) is not bool:
        raise ProjectError('自动布线换层选项必须是布尔值')

    issues, airwires = board.analyze(layout, catalog=context.catalog)
    targets = board.pad_targets(layout, context.catalog)
    net_by_pad = {endpoint: net for endpoint, (_, _, net) in targets.items() if net}
    connections = []
    missing = [issue for issue in issues if issue['code'] == 'missing-pad'
               and issue['message'].split(' 网络缺少焊盘', 1)[0] in nets]
    rows = [{'label': issue.get('message', '缺少焊盘'), 'status': 'skipped',
             'text': issue.get('message', '网络缺少焊盘')} for issue in missing]
    for first, second in airwires:
        net = net_by_pad.get(first)
        if net in nets and net_by_pad.get(second) == net:
            length = distance(targets[first][0], targets[second][0])
            connections.append((length, net, tuple(first), tuple(second)))
    connections.sort(key=lambda item: (-item[0], item[1], item[2], item[3]))

    plan = routing.Plan([], [], [], mode='walk')
    additional = []
    for length, net, first, second in connections:
        start, first_pad, _ = targets[first]
        end, second_pad, _ = targets[second]
        first_layers, second_layers = set(board.pad_layers(first_pad, stack)), set(board.pad_layers(second_pad, stack))
        common = first_layers & second_layers
        if common:
            if layer == DEFAULT_LAYER:
                layers = [name for name in stack if name in common]
            elif layer in common or allow_vias:
                layers = [layer]
            else:
                layers = []
        elif allow_vias:
            layers = sorted(stack, key=lambda name: (name not in first_layers, name not in second_layers, stack.index(name)))
            if layer != DEFAULT_LAYER:
                layers = [layer]
        else:
            layers = []
        failure = None
        routed = False
        for candidate_layer in layers:
            start_via = candidate_layer not in first_layers
            end_via = candidate_layer not in second_layers
            if ((not start_via and not context.terminal(start, net, candidate_layer))
                    or (not end_via and not context.terminal(end, net, candidate_layer))):
                continue
            spec = {'net': net, 'layer': candidate_layer, 'width': context.rules.route_width(net)}
            try:
                corridor = Corridor(context, spec, additional=additional)
                path = corridor.walk(start, end, angle)
                via_size = context.rules.via_size(net)
                vias = ([{'net': net, 'at': start, 'span': list(board.OUTER_LAYERS), **via_size}] if start_via else [])
                if end_via:
                    vias.append({'net': net, 'at': end, 'span': list(board.OUTER_LAYERS), **via_size})
                candidate = context.verify(routing.Plan(
                    [{**spec, 'points': routing.checked_path(path)}], vias, [], mode='walk'))
                if not candidate.tracks:
                    raise ProjectError('没有生成走线')
                plan.tracks.extend(candidate.tracks)
                plan.vias.extend(candidate.vias)
                for index, track in enumerate(candidate.tracks):
                    additional.extend(track_shapes(track, ('track', f'@auto-{len(rows)}-{index}')))
                via_offset = len(additional)
                additional.extend(context.via_shape(via, via_offset + index)
                                 for index, via in enumerate(candidate.vias))
                routed = True
                break
            except ProjectError as error:
                failure = str(error)
        label = f'{net} · {".".join(first)} → {".".join(second)}'
        if routed:
            via_count = len(vias)
            via_label = f' · {via_count} 个过孔' if via_count else ''
            rows.append({'label': label, 'status': 'routed', 'text': f'{candidate_layer}{via_label} · {length:.2f} mm'})
        else:
            reason = failure or ('两端没有共同铜层，需先扇出或手动换层' if not common else '所选铜层未同时接触两个焊盘')
            rows.append({'label': label, 'status': 'skipped', 'text': reason})

    if plan.tracks:
        simulated = deepcopy(layout)
        used = {item['id'] for item in simulated['tracks']}
        for index, track in enumerate(plan.tracks, 1):
            identity = f'__autoroute_{index}'
            while identity in used:
                identity += '_'
            used.add(identity)
            simulated['tracks'].append({'id': identity, **track})
        used_vias = {item['id'] for item in simulated['vias']}
        for index, via in enumerate(plan.vias, 1):
            identity = f'__autoroute_via_{index}'
            while identity in used_vias:
                identity += '_'
            used_vias.add(identity)
            simulated['vias'].append({'id': identity, **via})
        after_issues, remaining_airwires = board.analyze(simulated, catalog=context.catalog)
        before = {_signature(issue) for issue in issues if issue['severity'] == 'error' and issue['code'] != 'unrouted'}
        introduced = next((issue for issue in after_issues
                           if issue['severity'] == 'error' and issue['code'] != 'unrouted'
                           and _signature(issue) not in before), None)
        if introduced:
            raise ProjectError(f'自动布线结果会新增 DRC 错误：{introduced["message"]}')
    else:
        remaining_airwires = airwires

    remaining = (sum(net_by_pad.get(first) in nets and net_by_pad.get(second) == net_by_pad.get(first)
                     for first, second in remaining_airwires) + len(missing))
    plan.details = {'auto_route': {'rows': rows, 'requested': len(connections) + len(missing),
                                   'routed': len(plan.tracks), 'vias': len(plan.vias), 'remaining': remaining,
                                   'angle': angle, 'layer': layer}}
    return plan


def preview_sketch(data, context):
    if not isinstance(data, dict):
        raise ProjectError('草图布线选项必须是对象')
    raw_connections = array(data['connections'], '框选飞线')
    if not 1 <= len(raw_connections) <= 64:
        raise ProjectError('一次草图布线最多框选 64 条飞线')
    connections = []
    for raw_pair in raw_connections:
        pair = []
        for endpoint in array(raw_pair, '飞线端点', 2):
            endpoint = tuple(array(endpoint, '飞线端点'))
            if len(endpoint) not in (1, 2) or any(not isinstance(part, str) or not part for part in endpoint):
                raise ProjectError('草图布线端点无效')
            pair.append(endpoint)
        connections.append(tuple(pair))
    if len({frozenset(pair) for pair in connections}) != len(connections):
        raise ProjectError('草图布线中包含重复飞线')
    guide = array(data['guide'], '草图路径')
    if not 2 <= len(guide) <= 128:
        raise ProjectError('草图路径需要 2 到 128 个引导点')
    guide = [tuple(point(at, '草图路径坐标')) for at in guide]
    if any(distance(first, second) < routing.TOLERANCE for first, second in zip(guide, guide[1:])):
        raise ProjectError('草图拐点之间的距离太短')
    angle = data.get('angle', DEFAULT_ANGLE)
    if type(angle) is not int or angle not in (45, 90):
        raise ProjectError('草图布线角度必须是 45° 或 90°')
    layer = data.get('layer', DEFAULT_LAYER)
    if layer != DEFAULT_LAYER and layer not in context.stack:
        raise ProjectError(f'找不到铜层 {layer}')
    allow_vias = data.get('allow_vias', False)
    if type(allow_vias) is not bool:
        raise ProjectError('草图布线换层选项必须是布尔值')

    targets = board.pad_targets(context.layout, context.catalog)
    if any(endpoint not in targets for pair in connections for endpoint in pair):
        raise ProjectError('飞线端点已变化，请重新框选')
    _, airwires = board.analyze(context.layout, catalog=context.catalog)
    available = {frozenset(pair) for pair in airwires}
    valid = []
    rows = []
    for pair in connections:
        if frozenset(pair) not in available:
            rows.append({'label': ' → '.join('.'.join(endpoint) for endpoint in pair),
                         'status': 'skipped', 'text': '飞线已连接或已变化，请重新框选'})
            continue
        net = targets[pair[0]][2]
        if not net or targets[pair[1]][2] != net:
            raise ProjectError('飞线两端必须属于同一网络')
        valid.append((pair, net))

    if not valid:
        raise ProjectError('所选飞线已连接或已变化，请重新框选')

    first_pair = valid[0][0]
    first_center = tuple((targets[first_pair[0]][0][axis] + targets[first_pair[1]][0][axis]) / 2
                         for axis in (0, 1))
    direction = routing.unit(guide[0], guide[-1])
    normal = routing.normal(direction)
    plan = routing.Plan([], [], [], mode='walk')
    additional = []
    for pair, net in valid:
        direct = (distance(targets[pair[0]][0], guide[0]) + distance(targets[pair[1]][0], guide[-1]),
                  distance(targets[pair[1]][0], guide[0]) + distance(targets[pair[0]][0], guide[-1]))
        endpoints = pair if direct[0] <= direct[1] else tuple(reversed(pair))
        start, first_pad, _ = targets[endpoints[0]]
        end, second_pad, _ = targets[endpoints[1]]
        center = tuple((start[axis] + end[axis]) / 2 for axis in (0, 1))
        shift = sum((center[axis] - first_center[axis]) * normal[axis] for axis in (0, 1))
        shifted_guide = [(at[0] + normal[0] * shift, at[1] + normal[1] * shift) for at in guide]
        first_layers = set(board.pad_layers(first_pad, context.stack))
        second_layers = set(board.pad_layers(second_pad, context.stack))
        common = first_layers & second_layers
        if common:
            layers = ([name for name in context.stack if name in common] if layer == DEFAULT_LAYER
                      else [layer] if layer in common or allow_vias else [])
        elif allow_vias:
            layers = sorted(context.stack, key=lambda name: (name not in first_layers, name not in second_layers,
                                                             context.stack.index(name)))
            if layer != DEFAULT_LAYER:
                layers = [layer]
        else:
            layers = []

        failure = ('两端没有共同铜层，请允许过孔后再布线' if not common else
                   '所选铜层未同时接触两个焊盘') if not layers else None
        candidate = None
        for candidate_layer in layers:
            start_via, end_via = candidate_layer not in first_layers, candidate_layer not in second_layers
            if ((not start_via and not context.terminal(start, net, candidate_layer))
                    or (not end_via and not context.terminal(end, net, candidate_layer))):
                failure = '草图路径没有连接到焊盘的有效铜层'
                continue
            spec = {'net': net, 'layer': candidate_layer, 'width': context.rules.route_width(net)}
            try:
                path = []
                sections = [start, *shifted_guide, end]
                for first, last in zip(sections, sections[1:]):
                    corridor = Corridor(context, spec, additional=additional)
                    segment = corridor.walk(first, last, angle)
                    path.extend(segment if not path else segment[1:])
                track = {**spec, 'points': checked_path(path)}
                vias = []
                via_size = context.rules.via_size(net)
                if start_via:
                    vias.append({'net': net, 'at': start, 'span': list(board.OUTER_LAYERS), **via_size})
                if end_via:
                    vias.append({'net': net, 'at': end, 'span': list(board.OUTER_LAYERS), **via_size})
                candidate = context.verify(routing.Plan([track], vias, [], mode='walk'))
                break
            except ProjectError as error:
                failure = str(error)

        label = f'{net} · {".".join(endpoints[0])} → {".".join(endpoints[1])}'
        if candidate is None:
            rows.append({'label': label, 'status': 'skipped', 'text': failure or '找不到可行铜层'})
            continue
        plan.tracks.extend(candidate.tracks)
        plan.vias.extend(candidate.vias)
        for index, track in enumerate(candidate.tracks):
            additional.extend(track_shapes(track, ('track', f'@sketch-{len(rows)}-{index}')))
        via_offset = len(additional)
        additional.extend(context.via_shape(via, via_offset + index) for index, via in enumerate(candidate.vias))
        rows.append({'label': label, 'status': 'routed',
                     'text': f'{candidate_layer} · {len(candidate.vias)} 个过孔' if candidate.vias else candidate_layer})

    if plan.tracks:
        plan = context.verify(plan)
    plan.details = {'sketch_route': {'rows': rows, 'requested': len(connections),
                                     'routed': len(plan.tracks), 'vias': len(plan.vias), 'guide': guide}}
    return plan
