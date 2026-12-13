import json
import hashlib
import re
from pathlib import Path

from . import board, library, profile, project
from .storage import atomic_write
from .validation import ProjectError


RESOLUTION = 10
UNITS_PER_MM = RESOLUTION * 1000
DRILL_NAME = re.compile(r'(?:Via\[[^]]+\]_\d+(?:\.\d+)?:|drill_)(\d+(?:\.\d+)?)_?um', re.IGNORECASE)


def quote(value):
    value = str(value)
    if value and re.fullmatch(r'[A-Za-z0-9_$./:+-]+', value):
        return value
    return json.dumps(value, ensure_ascii=False)


def _mm(value):
    return f'{value:.6f}'.rstrip('0').rstrip('.') or '0'


def _coord(value):
    return str(round(value * UNITS_PER_MM))


def _coord_y(value):
    return _coord(-value)


def _um(value):
    return _mm(value * 1000)


def _units(unit, resolution):
    try:
        scale = float(resolution)
    except (TypeError, ValueError):
        raise ProjectError('SES 文件的坐标精度无效') from None
    factors = {'mm': 1, 'um': 1000, 'mil': 1000 / 25.4, 'inch': 1 / 25.4}
    key = str(unit).lower()
    if key not in factors or not 0 < scale <= 1_000_000:
        raise ProjectError(f'SES 文件使用了不支持的坐标单位 {unit!r}')
    return scale * factors[key]


def _tokens(text):
    return re.findall(r'"(?:\\.|[^"\\])*"|\(|\)|;[^\r\n]*|[^\s()]+', text)


def _atom(token):
    if len(token) >= 2 and token.startswith('"') and token.endswith('"'):
        try:
            return json.loads(token)
        except ValueError:
            raise ProjectError('SES 文件含有无效的字符串') from None
    return token


def parse_sexpressions(text):
    if not isinstance(text, str) or len(text) > 100_000_000:
        raise ProjectError('自动布线文件内容无效或过大')
    roots, stack = [], []
    for token in _tokens(text):
        if token.startswith(';'):
            continue
        if token == '(':
            node = []
            (stack[-1] if stack else roots).append(node)
            stack.append(node)
        elif token == ')':
            if not stack:
                raise ProjectError('自动布线文件括号不匹配')
            stack.pop()
        else:
            if not stack:
                raise ProjectError('自动布线文件括号外出现了内容')
            stack[-1].append(_atom(token))
        if len(stack) > 512:
            raise ProjectError('自动布线文件嵌套层数过深')
    if stack:
        raise ProjectError('自动布线文件括号不匹配')
    return roots


def _forms(node, name):
    return [item for item in node if isinstance(item, list) and item and item[0] == name]


def _walk(node):
    if isinstance(node, list):
        yield node
        for child in node:
            yield from _walk(child)


def _number(value, description):
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ProjectError(f'自动布线文件中的{description}不是数字') from None
    if not -1_000_000_000_000 <= result <= 1_000_000_000_000:
        raise ProjectError(f'自动布线文件中的{description}超出范围')
    return result


def _padstack(pad, layers):
    shapes = []
    selected_layers = board.pad_layers(pad, layers)
    for layer in layers:
        if layer not in selected_layers:
            continue
        geometry = pad.at_layer(layer, layers)
        shapes.append((layer, geometry))
    signature = '|'.join(f'{layer}:{pad.shape}:{pad.size}:{pad.rotation}:{pad.corner}:{pad.drill}:{pad.slot}:'
                         f'{pad.outline}:{pad.layer_shapes}' for layer, pad in shapes)
    key = 'Pad_' + hashlib.sha256(signature.encode('utf-8')).hexdigest()[:16]
    return key, shapes


def _shape_record(layer, pad):
    size = pad.size
    if pad.shape == 'circle' and not pad.outline:
        return f'(shape (circle {quote(layer)} {_um(size[0])}))'
    copper = board.pad_shape((0, 0), pad)
    polygon = copper.core.buffer(copper.radius, quad_segs=4) if copper.radius else copper.core
    if hasattr(polygon, 'geoms'):
        polygon = polygon.convex_hull
    points = list(polygon.exterior.coords) if hasattr(polygon, 'exterior') else list(polygon.coords)
    if len(points) < 4:
        raise ProjectError('无法转换这个异形焊盘为自动布线格式')
    coords = ' '.join(f'{_um(x)} {_um(-y)}' for x, y in points[:-1])
    return f'(shape (polygon {quote(layer)} 0.01 {coords}))'


def dsn_text(document, design_name=None):
    layout = document['pcb']
    catalog = library.Catalog(document['library'])
    layers = board.copper_layers(layout)
    nets = board.networks(layout)
    targets = board.pad_targets(layout, catalog)
    images, padstacks, placements = {}, {}, []
    image_pins = {}

    for place in layout['placements']:
        footprint = catalog.footprints[place['footprint']]
        image = quote(place['footprint'])
        placements.append((image, place['ref'], place['at'], place['side'], place['rotation']))
        pins = image_pins.setdefault(image, [])
        for pad in footprint.pads:
            key, shapes = _padstack(pad, layers)
            padstacks.setdefault(key, (pad, shapes))
            pins.append((key, pad.number, pad.at))

    for item in layout.get('pads', ()):
        pad = library.make_pad(item)
        image = quote('GenCircuitPad_' + item['id'])
        key, shapes = _padstack(pad, layers)
        padstacks.setdefault(key, (pad, shapes))
        image_pins[image] = [(key, item['number'], (0, 0))]
        placements.append((image, 'GC_PAD_' + item['id'], item['at'], 'bottom' if item.get('side') == 'B.Cu' else 'top', 0))

    pin_rows = []
    for net in nets:
        pins = [(ref, number) for ref, number in net['pins'] if (ref, number) in targets]
        pins.extend(('GC_PAD_' + item['id'], item['number']) for item in layout.get('pads', ()) if item.get('net') == net['name'])
        if pins:
            pin_rows.append((net['name'], sorted(set(pins))))

    via_defs = {}
    rules = board.CopperRules(layout)
    all_layers = list(layers)
    for name in board.net_names(layout):
        size = rules.via_size(name)
        key = f'Via[0-{len(layers) - 1}]_{_um(size["diameter"])}:{_um(size["drill"])}_um'
        via_defs.setdefault(key, (size['diameter'], size['drill'], all_layers))
    for via in layout['vias']:
        span = via.get('span', list(board.OUTER_LAYERS))
        first, last = sorted(layers.index(layer) for layer in span)
        name = f'Via[{first}-{last}]_{_um(via["diameter"])}:{_um(via["drill"])}_um'
        via_defs.setdefault(name, (via['diameter'], via['drill'], layers[first:last + 1]))
    identity = quote(Path(design_name or document.get('name', 'GenCircuit')).stem or 'GenCircuit')
    lines = [f'(pcb {identity}', ' (parser (space_in_quoted_tokens on))',
             f' (resolution um {RESOLUTION})', ' (unit um)', ' (structure']
    for index, layer in enumerate(layers):
        lines.append(f'  (layer {quote(layer)} (type signal) (property (index {index})))')
    outline = profile.vertices(layout['outline'])
    closed = [*outline, outline[0]]
    coords = ' '.join(f'{_coord(x)} {_coord_y(y)}' for x, y in closed)
    lines.append(f'  (boundary (path pcb 0 {coords}))')
    lines.extend(f'  (via {quote(name)})' for name in via_defs)
    lines.extend(('  (rule', f'   (width {_um(layout["rules"]["track_width"])})',
                  f'   (clearance {_um(layout["rules"]["clearance"])})', '  )', ' )', ' (placement'))
    for image, ref, at, side, rotation in placements:
        place_side = 'back' if side in ('bottom', 'B.Cu') else 'front'
        lines.append(f'  (component {image} (place {quote(ref)} {_coord(at[0])} {_coord_y(at[1])} {place_side} {(-rotation) % 360}))')
    lines.append(' )')
    lines.append(' (library')
    for image, pins in image_pins.items():
        lines.append(f'  (image {image}')
        for stack, number, at in pins:
            lines.append(f'   (pin {quote(stack)} {quote(number)} {_um(at[0])} {_um(-at[1])})')
        lines.append('  )')
    for name, (pad, shapes) in padstacks.items():
        lines.append(f'  (padstack {quote(name)}')
        lines.extend(f'   {_shape_record(layer, geometry)}' for layer, geometry in shapes)
        if pad.drill:
            lines.append(f'   (freerouting_drill_diameter {_um(pad.drill)})')
        lines.append('   (attach off)')
        lines.append('  )')
    for name, (diameter, drill, span) in via_defs.items():
        lines.append(f'  (padstack {quote(name)}')
        lines.extend(f'   (shape (circle {quote(layer)} {_um(diameter)}))' for layer in span)
        lines.append(f'   (freerouting_drill_diameter {_um(drill)})')
        lines.append('   (attach off)')
        lines.append('  )')
    lines.append(' )')
    lines.append(' (network')
    for name, pins in pin_rows:
        values = ' '.join(f'{quote(ref)}-{quote(pin)}' for ref, pin in pins)
        lines.append(f'  (net {quote(name)} (pins {values}))')
    via_names = ' '.join(map(quote, via_defs))
    for name, group in [('GenCircuit_Default', None), *((item['name'], item) for item in layout['net_classes'])]:
        assigned = [net for net in pin_rows if group is None or net[0] in group['nets']]
        net_names = ' '.join(quote(net) for net, _ in assigned)
        if not net_names:
            continue
        width = group['track_width'] if group else layout['rules'].get('route_width', layout['rules']['track_width'])
        clearance = group['clearance'] if group else layout['rules']['clearance']
        lines.append(f'  (class {quote(name)} "" {net_names}')
        if via_names:
            lines.append(f'   (circuit (use_via {via_names}))')
        lines.append(f'   (rule (width {_um(width)}) (clearance {_um(clearance)}))')
        lines.append('  )')
    lines.append(' )')
    lines.append(' (wiring')
    for track in layout['tracks']:
        coords = ' '.join(f'{_coord(x)} {_coord_y(y)}' for x, y in track['points'])
        lines.append(f'  (wire (path {quote(track["layer"])} {_um(track["width"])} {coords}) '
                     f'(net {quote(track["net"])}) (type protect))')
    via_lookup = {}
    for via in layout['vias']:
        first, last = sorted(layers.index(layer) for layer in via.get('span', list(board.OUTER_LAYERS)))
        via_lookup[via['id']] = f'Via[{first}-{last}]_{_um(via["diameter"])}:{_um(via["drill"])}_um'
    for via in layout['vias']:
        name = via_lookup[via['id']]
        lines.append(f'  (via {quote(name)} {_coord(via["at"][0])} {_coord_y(via["at"][1])} '
                     f'(net {quote(via["net"])}) (type protect))')
    lines.extend((' )', ')', ''))
    return '\n'.join(lines)


def write_dsn(document, target):
    atomic_write(target, dsn_text(document, Path(target).stem).encode('utf-8'))


def session_operations(text, document, expected_design=None):
    roots = parse_sexpressions(text)
    session = next((node for node in roots if node and node[0] == 'session'), None)
    if session is None:
        raise ProjectError('文件不是 Specctra SES 会话文件')
    base = next(iter(_forms(session, 'base_design')), None)
    routes = next(iter(_forms(session, 'routes')), None)
    if routes is None:
        raise ProjectError('SES 文件没有布线结果')
    resolutions = _forms(routes, 'resolution')
    resolution = resolutions[0] if resolutions else None
    if not resolution or len(resolution) != 3:
        raise ProjectError('SES 文件缺少有效的坐标精度')
    scale = _units(resolution[1], resolution[2])
    layout = document['pcb']
    layers = board.copper_layers(layout)
    known_nets = board.net_names(layout)
    library_out = next(iter(_forms(routes, 'library_out')), None)
    via_sizes = {}
    if library_out:
        for padstack in _forms(library_out, 'padstack'):
            if len(padstack) < 2:
                continue
            name = str(padstack[1])
            layer_shapes = {}
            for shape_form in _forms(padstack, 'shape'):
                shape = next(iter(_forms(shape_form, 'circle')), None)
                if shape and len(shape) >= 3:
                    layer_shapes[str(shape[1])] = _number(shape[2], '过孔直径') / 1000
            match = DRILL_NAME.search(name)
            drill_form = next(iter(_forms(padstack, 'freerouting_drill_diameter')), None)
            drill = (_number(drill_form[1], '过孔钻径') / 1000 if drill_form and len(drill_form) > 1 else
                     float(match.group(1)) / 1000 if match else None)
            found_layers = [layer for layer in layers if layer in layer_shapes]
            if len(found_layers) >= 2 and drill is not None:
                via_sizes[name] = {'diameter': max(layer_shapes.values()), 'drill': drill,
                                   'span': [found_layers[0], found_layers[-1]]}

    nets = []
    for node in _walk(routes):
        if node and node[0] == 'net' and len(node) >= 2:
            nets.append(node)
    tracks, vias = [], []
    for net in nets:
        net_name = str(net[1])
        if net_name not in known_nets:
            raise ProjectError(f'SES 文件包含工程里没有的网络：{net_name}')
        for wire in _forms(net[2:], 'wire'):
            path_form = next(iter(_forms(wire, 'path')), None)
            if not path_form or len(path_form) < 6:
                continue
            layer = str(path_form[1])
            if layer not in layers:
                raise ProjectError(f'SES 文件使用了工程没有的铜层：{layer}')
            width = _number(path_form[2], '线宽') / 1000
            values = [_number(value, '走线坐标') / scale for value in path_form[3:] if not isinstance(value, list)]
            if len(values) < 4 or len(values) % 2:
                raise ProjectError('SES 文件包含不完整的走线路径')
            points = [[round(values[index], 6), round(-values[index + 1], 6)] for index in range(0, len(values), 2)]
            if len(set(map(tuple, points))) < 2:
                continue
            tracks.append({'op': 'track.add', 'net': net_name, 'layer': layer, 'width': width, 'points': points})
        for via in _forms(net[2:], 'via'):
            if len(via) < 4:
                raise ProjectError('SES 文件包含无效的过孔')
            name = str(via[1])
            size = via_sizes.get(name)
            if size is None:
                raise ProjectError(f'SES 文件找不到过孔 {name} 的层跨度或钻孔尺寸')
            at = [round(_number(via[2], '过孔坐标') / scale, 6), round(-_number(via[3], '过孔坐标') / scale, 6)]
            vias.append({'op': 'via.add', 'net': net_name, 'at': at, **size})

    existing_tracks = {(item['net'], item['layer'], round(item['width'], 6), tuple(map(tuple, item['points'])))
                       for item in layout['tracks']}
    unique_tracks, seen = [], set()
    for item in tracks:
        key = (item['net'], item['layer'], round(item['width'], 6), tuple(map(tuple, item['points'])))
        if key not in existing_tracks and key not in seen:
            unique_tracks.append(item)
            seen.add(key)
    existing_vias = {(item['net'], tuple(item['at']), tuple(item.get('span', list(board.OUTER_LAYERS))),
                      item['diameter'], item['drill']) for item in layout['vias']}
    unique_vias, seen = [], set()
    for item in vias:
        key = (item['net'], tuple(item['at']), tuple(item['span']), item['diameter'], item['drill'])
        if key not in existing_vias and key not in seen:
            unique_vias.append(item)
            seen.add(key)
    operations = [*unique_tracks, *unique_vias]
    if not operations:
        raise ProjectError('SES 会话里没有新增走线或过孔')
    if expected_design is not None:
        if not base or len(base) < 2:
            raise ProjectError('SES 会话缺少原始 DSN 工程名')
        source = Path(str(base[1]).replace('\\', '/')).stem
        expected = Path(str(expected_design)).stem
        if source != expected:
            raise ProjectError(f'SES 会话来自 DSN {source}，当前匹配的 DSN 是 {expected}')
    try:
        project.apply(document, operations)
    except ProjectError as error:
        raise ProjectError(f'SES 布线没有通过工程检查：{error}') from None
    return operations


def apply_session(document, text, expected_design=None):
    operations = session_operations(text, document, expected_design)
    updated = project.apply(document, operations)

    def signature(issue):
        obj = tuple(issue.get('object', ()))
        return issue.get('severity'), issue.get('code'), obj, issue.get('other'), issue.get('message')

    existing = {signature(issue) for issue in project.check(document, 'pcb')['pcb'] if issue['severity'] == 'error'}
    introduced = [issue for issue in project.check(updated, 'pcb')['pcb']
                  if issue['severity'] == 'error' and signature(issue) not in existing]
    if introduced:
        raise ProjectError(f'导入的布线产生 DRC 错误：{introduced[0]["message"]}')
    return updated, operations
