from . import board, routing
from .geometry import distance
from .route_edit import Corridor, track_shapes
from .routing import checked_path
from .validation import ProjectError, array, point


def preview(data, context):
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
    angle = data.get('angle', 45)
    if type(angle) is not int or angle not in (45, 90):
        raise ProjectError('草图布线角度必须是 45° 或 90°')
    layer = data.get('layer', 'auto')
    if layer != 'auto' and layer not in context.stack:
        raise ProjectError(f'找不到铜层 {layer}')
    allow_vias = data.get('allow_vias', False)
    if type(allow_vias) is not bool:
        raise ProjectError('草图布线换层选项必须是布尔值')

    targets = board.pad_targets(context.layout, context.catalog)
    if any(endpoint not in targets for pair in connections for endpoint in pair):
        raise ProjectError('飞线端点已变化，请重新框选')
    _, airwires = board.analyze(context.layout, catalog=context.catalog)
    available = {frozenset(pair) for pair in airwires}
    valid, rows = [], []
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
            layers = ([name for name in context.stack if name in common] if layer == 'auto'
                      else [layer] if layer in common or allow_vias else [])
        elif allow_vias:
            layers = sorted(context.stack, key=lambda name: (name not in first_layers, name not in second_layers,
                                                             context.stack.index(name)))
            if layer != 'auto':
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
                    segment = Corridor(context, spec, additional=additional).walk(first, last, angle)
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
