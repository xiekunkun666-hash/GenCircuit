from . import board, library, netgroups, network_marks, pad_outline, pours, profile, references, testpoints
from .project_schema import (
    KEEPOUT_DEFAULTS, PAD_CONNECTIONS, PCB_PAD_FIELDS, PCB_REGION_FIELDS, PCB_SILK_FIELDS, PCB_V2_FIELDS,
    POUR_CONNECTIONS, POUR_CORE_DEFAULTS, SILK_FIELDS, SILK_SHAPE_TYPES, component_value, label_name, track_points,
)
from .validation import ProjectError, angle, array, identifier, lookup, mapping, number, point, title, unique


def shape(value, field, minimum, legacy=False):
    if legacy and isinstance(value, (tuple, list)):
        value = profile.rectangle(value)
    if not isinstance(value, dict):
        raise ProjectError(f'{field}必须是轮廓对象')
    kind = value.get('type')
    if kind not in profile.KINDS:
        raise ProjectError(f'未知的轮廓形状：{kind}')
    if kind == 'rect':
        mapping(value, field, ('type', 'bounds'))
        limits = [round(number(item, f'{field}坐标'), 6) for item in array(value['bounds'], '矩形范围', 4)]
        left, top, right, bottom = limits
        if right - left + profile.EPS < minimum or bottom - top + profile.EPS < minimum:
            raise ProjectError(f'{field}的宽、高至少为 {minimum:g} mm')
        return profile.rectangle(limits)
    if kind == 'circle':
        mapping(value, field, ('type', 'center', 'radius'))
        center = point(value['center'], f'{field}圆心')
        radius = round(number(value['radius'], '半径', minimum / 2, 100000), 6)
        if max(map(abs, center)) + radius > 100000 + profile.EPS:
            raise ProjectError(f'{field}超出可用坐标范围')
        return {'type': kind, 'center': center, 'radius': radius}
    mapping(value, field, ('type', 'points'))
    positions = array(value['points'], f'{field}顶点')
    if not 3 <= len(positions) <= 513:
        raise ProjectError(f'{field}需要 3–512 个顶点')
    points = [point(item, f'{field}顶点') for item in positions]
    if points[0] == points[-1]:
        points.pop()
    if not 3 <= len(points) <= 512:
        raise ProjectError(f'{field}需要 3–512 个顶点')
    contour = {'type': kind, 'points': points}
    left, top, right, bottom = profile.bounds(contour)
    if min(right - left, bottom - top) + profile.EPS < minimum or not profile.simple_polygon(points, minimum**2 / 2):
        raise ProjectError(f'{field}必须是足够大的简单多边形，不可重叠或自交')
    return contour


def silk_shape(value):
    if not isinstance(value, dict) or value.get('type') not in SILK_SHAPE_TYPES:
        raise ProjectError('丝印图形须为矩形或圆形')
    minimum = 0.000002 if value['type'] == 'circle' else 0.000001
    return shape(value, '丝印图形', minimum)


def validate_silk_shape(item):
    if silk_shape(item['shape']) != item['shape']:
        raise ProjectError('丝印图形须使用规范坐标')
    number(item['width'], '丝印线宽 (mm)', 0.01, 20)


def stackup(value):
    mapping(value, '物理叠层', ('copper', 'dielectric'))
    count = len(array(value['copper'], '铜厚列表'))
    if count not in board.LAYER_COUNTS:
        raise ProjectError('铜层数须为 2 到 32 间的偶数')
    result = {
        'copper': [round(number(item, '铜厚 (mm)', 0.001, 2), 6) for item in value['copper']],
        'dielectric': [round(number(item, '介质厚度 (mm)', 0.005, 20), 6)
                       for item in array(value['dielectric'], '介质厚度列表', count - 1)],
    }
    number(board.total_thickness(result), '总板厚 (mm)', 0.1, 20)
    return result


def via_span(value, layers):
    start, end = array(value, '过孔起止层', 2)
    if start == end or start not in layers or end not in layers:
        raise ProjectError('过孔须连接当前叠层中两个不同的铜层')
    return sorted((start, end), key=layers.index)


def region_layers(value, layers, field):
    if value == 'all':
        return value
    targets = array(value, f'{field}铜层列表')
    if not targets or any(layer not in layers for layer in targets):
        raise ProjectError(f'{field}必须指定当前叠层中的铜层，或选择所有铜层')
    unique(targets, f'{field}铜层')
    return sorted(targets, key=layers.index)


def region_blocks(value):
    choices = array(value, '禁止项')
    if not choices or any(not isinstance(item, str) or item not in board.KEEPOUT_BLOCKS for item in choices):
        raise ProjectError('请选择至少一项禁止对象：走线、过孔、铺铜、元件或焊盘')
    unique(choices, '禁止项')
    return [kind for kind in board.KEEPOUT_BLOCKS if kind in choices]


def normalize_pad(item):
    mapping(item, '独立焊盘', ('id', 'net', 'connection', *library.PAD_GEOMETRY), (*library.PAD_EXTRAS, 'testpoint'))
    geometry = library.validate_pad({key: item[key] for key in (*library.PAD_GEOMETRY, *library.PAD_EXTRAS) if key in item})
    net = None if item['net'] is None else title(item['net'], '网络名')
    connection = item['connection']
    lookup(connection, PAD_CONNECTIONS, '焊盘连接方式')
    result = {'id': identifier(item['id'], '焊盘 ID'), 'net': net, 'connection': connection, **geometry}
    if 'testpoint' in item:
        if item['testpoint'] is not True:
            raise ProjectError('测试点标记必须为 true')
        if geometry.get('slot'):
            raise ProjectError('多层测试点使用圆形钻孔')
        if geometry['shape'] == pad_outline.SHAPE:
            raise ProjectError('测试点的焊盘形状须为圆形、矩形或长圆形')
        if 'layer_shapes' in geometry:
            raise ProjectError('测试点使用统一焊盘尺寸')
        result['testpoint'] = True
    return result


def validate_regions(layout, layers, nets):
    left, top, right, bottom = profile.bounds(layout['outline'])
    for zone in array(layout['pours'], '铺铜区域列表'):
        mapping(zone, '铺铜区域', ('id', 'name', 'shape', 'layer', *POUR_CORE_DEFAULTS), pours.FILL_DEFAULTS)
        identity = identifier(zone['id'], '铺铜 ID')
        title(zone['name'], '铺铜名')
        shape(zone['shape'], '铺铜轮廓', 0.1)
        if zone['layer'] not in layers:
            raise ProjectError(f'铺铜 {identity} 的铜层 {zone["layer"]} 不在当前叠层')
        if zone['net'] is not None:
            title(zone['net'], '网络名')
        if type(zone['priority']) is not int or not -1000000 <= zone['priority'] <= 1000000:
            raise ProjectError('铺铜优先级必须是 -1000000 到 1000000 的整数')
        if type(zone['keep_islands']) is not bool:
            raise ProjectError('保留孤岛必须是 true 或 false')
        lookup(zone['connection'], POUR_CONNECTIONS, '铺铜连接方式')
        number(zone['thermal_gap'], '热焊盘间隙 (mm)', 0.05, 10)
        number(zone['spoke_width'], '热焊盘辐条宽度 (mm)', 0.05, 10)
        options = {**pours.FILL_DEFAULTS, **zone}
        pitch = number(options['grid_pitch'], '网格间距 (mm)', 0.1, 50)
        width = number(options['grid_width'], '网格线宽 (mm)', 0.05, 20)
        if width >= pitch:
            raise ProjectError('网格线宽必须小于网格间距')
        if type(options['locked']) is not bool:
            raise ProjectError('锁定轮廓必须是 true 或 false')
        lookup(options['fill_style'], pours.FILL_STYLES, '铺铜样式')
        if options['fill_style'] != 'solid':
            zone_left, zone_top, zone_right, zone_bottom = profile.bounds(zone['shape'])
            limits = (max(left, zone_left), max(top, zone_top), min(right, zone_right), min(bottom, zone_bottom))
            if limits[0] < limits[2] and limits[1] < limits[3]:
                _, columns, rows = pours.grid_layout(limits, options['fill_style'], pitch, width)
                if (len(columns) + 1) * (len(rows) + 1) > pours.MAX_GRID_CELLS:
                    raise ProjectError(f'铺铜 {identity} 的网格太密，请增大网格间距或缩小轮廓')
    for region in array(layout['keepouts'], '禁止区域列表'):
        mapping(region, '禁止区域', ('id', 'name', 'shape', *KEEPOUT_DEFAULTS))
        identity = identifier(region['id'], '禁区 ID')
        title(region['name'], '禁区名')
        shape(region['shape'], '禁区轮廓', 0.1)
        region_layers(region['layers'], layers, f'禁区 {identity}')
        region_blocks(region['blocks'])
    for kind, (field, *_) in netgroups.KINDS.items():
        netgroups.validate(layout.get(field, []), kind, names=nets, max_width=layout['rules'].get('max_track_width', 20), allow_source=True)


def validate_layout(layout, catalog):
    mapping(layout, 'PCB', (*PCB_V2_FIELDS, *PCB_REGION_FIELDS, *PCB_SILK_FIELDS, *PCB_PAD_FIELDS), ('diff_pairs', 'length_groups'))
    outline = profile.Boundary(shape(layout['outline'], '板框', 1))
    stackup(layout['stackup'])
    layers = board.copper_layers(layout)
    cutouts = []
    for cutout in array(layout['cutouts'], '挖槽列表'):
        mapping(cutout, '挖槽', ('id', 'shape'))
        identity = identifier(cutout['id'], '挖槽 ID')
        geometry = profile.Boundary(shape(cutout['shape'], '挖槽', 0.1))
        if not outline.encloses(geometry):
            raise ProjectError(f'挖槽 {identity} 必须完整位于板框内且不接触板边')
        if any(geometry.overlaps(existing) for existing in cutouts):
            raise ProjectError(f'挖槽 {identity} 与另一个挖槽相交或重叠')
        cutouts.append(geometry)
    rules = mapping(layout['rules'], '设计规则', board.DEFAULT_RULES.keys(), board.OPTIONAL_RULES)
    for rule, value in rules.items():
        number(value, rule, 0.01, 20)
    board.validate_width_limits(rules)
    network_marks.validate_pairs(layout.get('diff_pairs', []), allow_source=True)
    for place in array(layout['placements'], '封装列表'):
        mapping(place, '封装', ('ref', 'footprint', 'at', 'rotation', 'side', references.UID), (references.PENDING, 'symbol', 'value'))
        identifier(place['ref'], '位号')
        identifier(place[references.UID], 'PCB 元件 ID')
        references.validate_pending(place)
        lookup(place['footprint'], catalog.footprints, '封装')
        if 'symbol' in place:
            lookup(place['symbol'], catalog.symbols, '器件')
        if 'value' in place:
            component_value(place['value'])
        point(place['at'], '封装坐标')
        angle(place['rotation'])
        lookup(place['side'], board.PLACEMENT_SIDES, '封装面别')
    unique([place['ref'] for place in layout['placements']], '封装位号')
    place_ids = [place[references.UID] for place in layout['placements']]
    unique(place_ids, 'PCB 元件 ID')
    for kind, (collection, _, fields, defaults) in SILK_FIELDS.items():
        for item in array(layout[collection], '丝印列表'):
            mapping(item, '丝印', ('id', 'layer', *fields, *defaults))
            identifier(item['id'], '丝印 ID')
            lookup(item['layer'], board.SILK_LAYERS, '丝印层')
            if kind == 'silkline':
                track_points(item['points'], '丝印折线', 512)
                number(item['width'], '丝印线宽 (mm)', 0.01, 20)
            elif kind == 'silkshape':
                validate_silk_shape(item)
            else:
                point(item['at'], '丝印文本坐标')
                if title(item['text'], '丝印文本') != item['text']:
                    raise ProjectError('丝印文本首尾不能有空格')
                number(item['size'], '丝印字高 (mm)', 0.1, 50)
                angle(item['rotation'])
    all_pins = set()
    for net in array(layout['nets'], 'PCB 网络列表'):
        mapping(net, 'PCB 网络', ('name', 'pins'))
        title(net['name'], '网络名', 120)
        for pin in array(net['pins'], '网络引脚列表'):
            ref, pad = array(pin, '网络引脚', 2)
            identifier(ref, '网络位号')
            title(pad, '网络引脚号', 32)
            if (ref, pad) in all_pins:
                raise ProjectError(f'{ref}.{pad} 不能属于多个 PCB 网络')
            all_pins.add((ref, pad))
    unique([net['name'] for net in layout['nets']], 'PCB 网络名')
    local = array(layout['local_nets'], 'PCB 本地网络列表')
    if any(label_name(name) != name for name in local):
        raise ProjectError('PCB 本地网络名首尾不能有空格')
    unique(local, 'PCB 本地网络名')
    validate_regions(layout, layers, board.net_names(layout))
    for pad in array(layout['pads'], '独立焊盘列表'):
        if normalize_pad(pad) != pad:
            raise ProjectError('独立焊盘须使用规范的尺寸、坐标和开口设置')
    unique([item['number'].casefold() for item in testpoints.entries(layout)], '测试点编号')
    for track in array(layout['tracks'], '走线列表'):
        mapping(track, '走线', ('id', 'net', 'layer', 'width', 'points'))
        identifier(track['id'], '走线 ID')
        title(track['net'], '网络名')
        if track['layer'] not in layers:
            raise ProjectError(f'走线 {track["id"]} 的铜层 {track["layer"]} 不在当前叠层')
        number(track['width'], '走线宽度', 0.01, 20)
        track_points(track['points'])
    for via in array(layout['vias'], '过孔列表'):
        mapping(via, '过孔', ('id', 'net', 'at', 'diameter', 'drill', 'span'))
        identifier(via['id'], '过孔 ID')
        title(via['net'], '网络名')
        point(via['at'], '过孔坐标')
        try:
            via_span(via['span'], layers)
        except ProjectError as error:
            raise ProjectError(f'过孔 {via["id"]}：{error}') from error
        if number(via['drill'], '过孔孔径', 0.05, 10) >= number(via['diameter'], '过孔外径', 0.1, 20):
            raise ProjectError('过孔外径必须大于孔径')
    for items in (layout['tracks'], layout['vias'], layout['cutouts'], layout['pads'],
                  *(layout[field] for field in (*PCB_REGION_FIELDS, *PCB_SILK_FIELDS))):
        unique([item['id'] for item in items], '对象 ID')
    return place_ids
