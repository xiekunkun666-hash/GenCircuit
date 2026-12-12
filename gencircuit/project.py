from copy import deepcopy

from . import annotation, board, bus, layout_transfer, library, pours, profile, references, region_layout, schematic, schematic_graphics
from .geometry import distance, point_segment_distance
from .validation import ProjectError, angle, array, identifier, lookup, mapping, number, point, title, unique

FORMAT = 12
READABLE_FORMATS = tuple(range(1, FORMAT + 1))
PCB_V2_FIELDS = ('outline', 'cutouts', 'stackup', 'placements', 'nets', 'tracks', 'vias', 'rules')
PCB_REGION_FIELDS = ('pours', 'keepouts', 'net_classes')
PCB_PAD_FIELDS = ('pads', 'local_nets')
PAD_DEFAULTS = {'size': (1.8, 1.8), 'shape': 'circle', 'side': 'F.Cu', 'drill': 0.8, 'number': '1',
                'net': None, 'connection': 'inherit'}
PAD_CONNECTIONS = {'inherit': '跟随铺铜', 'solid': '直连', 'thermal': '热焊', 'none': '不连接'}
SILK_FIELDS = {'silkline': ('silk_lines', 'SL', ('points',), {'width': 0.2}),
               'silktext': ('silk_texts', 'ST', ('at', 'text'), {'size': 1.5, 'rotation': 0}),
               'silkshape': ('silk_shapes', 'SS', ('shape',), {'width': 0.2})}
PCB_SILK_FIELDS = tuple(config[0] for config in SILK_FIELDS.values())
PCB_V6_SILK_FIELDS = ('silk_lines', 'silk_texts')
SILK_SHAPE_TYPES = ('rect', 'circle')
POUR_CORE_DEFAULTS = {'net': None, 'priority': 0, 'keep_islands': False, 'connection': 'solid', 'thermal_gap': 0.3, 'spoke_width': 0.3}
POUR_DEFAULTS = {**POUR_CORE_DEFAULTS, **pours.FILL_DEFAULTS}
POUR_CONNECTIONS = {'solid': '直连', 'thermal': '热焊盘'}
KEEPOUT_DEFAULTS = {'layers': 'all', 'blocks': tuple(board.KEEPOUT_BLOCKS)}
NET_CLASS_FIELDS = ('name', 'nets', 'clearance', 'track_width', 'via_diameter', 'via_drill')
PORT_SLOT_LIMIT = 3000


def blank(name='未命名工程'):
    return {'format': FORMAT, 'name': title(name, '工程名称'), 'revision': 0,
            'library': library.empty(),
            'schematic': {'sheets': [schematic.new_sheet()], 'global_labels': True, references.COUNTER: 1},
            'pcb': {'outline': profile.rectangle([0, 0, 50, 35]), 'cutouts': [], 'stackup': board.preset_stackup(),
                    'placements': [], 'nets': [], 'tracks': [], 'vias': [], 'rules': dict(board.DEFAULT_RULES),
                    **{field: [] for field in (*PCB_REGION_FIELDS, *PCB_SILK_FIELDS, *PCB_PAD_FIELDS)}}}


def label_name(value):
    result = title(value, '网络标签', 64)
    if result.startswith('N$'):
        raise ProjectError('N$ 前缀留给自动生成的网络名')
    return result


def anchor(value, pins):
    if not isinstance(value, dict):
        return point(value, '连线坐标')
    kind = 'block' if 'block' in value else 'pin'
    mapping(value, '引脚锚点', (kind,))
    identity, pin = array(value[kind], '引脚锚点', 2)
    if (not isinstance(identity, str) or not isinstance(pin, str)
            or schematic.pin_key({kind: [identity, pin]}) not in pins):
        subject = '层次图端口' if kind == 'block' else '原理图引脚'
        raise ProjectError(f'找不到{subject} {identity}.{pin}')
    return {kind: [identity, pin]}


def track_points(value, field='走线', limit=None):
    points = array(value, f'{field}路径')
    if limit and len(points) > limit:
        raise ProjectError(f'{field}不能超过 {limit} 个顶点')
    result = [point(item, f'{field}坐标') for item in points]
    if len(result) < 2 or any(first == second for first, second in zip(result, result[1:])):
        raise ProjectError(f'{field}至少需要两个不同的点，相邻的点不能重合')
    return result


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


def set_stackup(layout, data):
    if 'stackup' in data:
        if len(data) != 1:
            raise ProjectError('物理叠层明细不能与预设层数或总厚度一起指定')
        return stackup(data['stackup'])
    if not data:
        raise ProjectError('请提供层数、总厚度或叠层明细')
    current = layout['stackup']
    count = data.get('count', len(current['copper']))
    if type(count) is not int or count not in board.LAYER_COUNTS:
        raise ProjectError('铜层数须为 2 到 32 间的偶数')
    if count == len(current['copper']) and 'thickness' not in data:
        return current
    thickness = number(data.get('thickness', board.total_thickness(current)), '总板厚 (mm)', 0.1, 20)
    if count == len(current['copper']):
        copper = current['copper']
        old_gap = sum(current['dielectric'])
        new_gap = round(thickness - sum(copper), 6)
        dielectric = [round(value * new_gap / old_gap, 6) for value in current['dielectric'][:-1]]
        candidate = {'copper': copper, 'dielectric': dielectric + [round(new_gap - sum(dielectric), 6)]}
    else:
        candidate = board.preset_stackup(count, thickness)
    return stackup(candidate)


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
    assigned = set()
    for group in array(layout['net_classes'], '网络类列表'):
        mapping(group, '网络类', ('id', *NET_CLASS_FIELDS))
        identifier(group['id'], '网络类 ID')
        title(group['name'], '网络类名')
        number(group['clearance'], '网络类间距 (mm)', 0.01, 20)
        number(group['track_width'], '网络类线宽 (mm)', 0.01, 20)
        if number(group['via_drill'], '网络类过孔孔径 (mm)', 0.05, 10) >= number(group['via_diameter'], '网络类过孔外径 (mm)', 0.1, 20):
            raise ProjectError('网络类过孔外径必须大于孔径')
        for net in array(group['nets'], '网络类成员'):
            title(net, '网络名')
            if net not in nets:
                raise ProjectError(f'PCB 中找不到网络 {net}，请更新 PCB')
            if net in assigned:
                raise ProjectError(f'网络 {net} 只能加入一个网络类')
            assigned.add(net)
    unique([group['name'].strip().casefold() for group in layout['net_classes']], '网络类名')


def migrate(document):
    if (not isinstance(document, dict) or type(document.get('format')) is not int
            or document['format'] not in READABLE_FORMATS[:-1]):
        return document
    version = document['format']
    fields = ('format', 'name', 'revision', 'schematic', 'pcb')
    root = dict(mapping(document, '工程', (*fields, 'library') if version >= 5 else fields))
    if version < 5:
        root['library'] = library.empty()
    if version < 4:
        saved_sheet = mapping(root['schematic'], '旧版原理图', ('parts', 'wires', 'labels'))
        root['schematic'] = {'sheets': [{**schematic.new_sheet(), **saved_sheet}], 'global_labels': True}
    else:
        diagram = mapping(root['schematic'], '旧版原理图', ('sheets', 'global_labels'), (references.COUNTER,))
        sheet_fields = (('next_port_slot', *schematic.SHEET_CONTENTS) if version >= 8 else
                        ('next_port_slot', *schematic.HIERARCHY_CONTENTS) if version == 7 else schematic.LEGACY_CONTENTS)
        root['schematic'] = {**diagram, 'sheets': [
            {**schematic.new_sheet(), **mapping(sheet, '旧版图页', ('id', 'name', *sheet_fields))}
            for sheet in array(diagram['sheets'], '图页列表')]}
    pcb_fields = ('outline', 'placements', 'nets', 'tracks', 'vias', 'rules') if version == 1 else PCB_V2_FIELDS
    if version >= 3:
        pcb_fields = (*pcb_fields, *PCB_REGION_FIELDS)
    if version >= 6:
        pcb_fields = (*pcb_fields, *(PCB_SILK_FIELDS if version >= 11 else PCB_V6_SILK_FIELDS))
    layout = dict(mapping(root['pcb'], '旧版 PCB', pcb_fields))
    if version == 1:
        array(layout['outline'], '旧版板框', 4)
        vias = [{**mapping(via, '旧版过孔', ('id', 'net', 'at', 'diameter', 'drill')), 'span': list(board.OUTER_LAYERS)}
                for via in array(layout['vias'], '过孔列表')]
        layout.update(outline=shape(layout['outline'], '板框', 1, legacy=True), stackup=board.preset_stackup(), cutouts=[], vias=vias)
    if version < 3:
        layout.update({field: [] for field in PCB_REGION_FIELDS})
    if version < 6:
        layout['placements'] = [{**mapping(place, '旧版封装', ('ref', 'footprint', 'at', 'rotation'),
                                          (references.UID, references.PENDING, 'symbol', 'value')), 'side': 'top'}
                                for place in array(layout['placements'], '封装列表')]
        layout.update({field: [] for field in PCB_V6_SILK_FIELDS})
    layout.setdefault('silk_shapes', [])
    layout.update({field: [] for field in PCB_PAD_FIELDS})
    if version >= 10:
        return {**root, 'format': FORMAT, 'pcb': layout}
    migrated_parts = {}
    for sheet in root['schematic']['sheets']:
        migrated = []
        for part in array(sheet['parts'], '旧版元件列表'):
            mapping(part, '旧版元件', ('ref', 'symbol', 'footprint', 'value', 'at', 'rotation'), (references.PENDING, references.UID))
            ref = identifier(part['ref'], '位号')
            updated = {references.UID: references.legacy_uid(ref), **part}
            migrated.append(updated)
            migrated_parts[ref] = updated
        sheet['parts'] = migrated
    migrated_places = []
    for place in array(layout['placements'], '旧版封装列表'):
        mapping(place, '旧版封装', ('ref', 'footprint', 'at', 'rotation', 'side'), (references.UID, references.PENDING, 'symbol', 'value'))
        ref = identifier(place['ref'], '位号')
        source = migrated_parts.get(ref, {})
        migrated_places.append({references.UID: source.get(references.UID, references.legacy_uid(ref)),
                                **{key: source[key] for key in ('symbol', 'value') if key in source}, **place})
    layout['placements'] = migrated_places
    root['schematic'].setdefault(references.COUNTER, references.next_serial(
        item[references.UID] for item in (*migrated_parts.values(), *migrated_places)))
    return {**root, 'format': FORMAT, 'pcb': layout}


def validate_hierarchy(sheets):
    pages, owners = {}, {}
    for sheet in sheets:
        mapping(sheet, '图页', ('id', 'name', 'next_port_slot', *schematic.SHEET_CONTENTS))
        identity = identifier(sheet['id'], '图页 ID')
        if identity in pages:
            raise ProjectError('图页 ID 不能重复')
        pages[identity] = sheet
        if title(sheet['name'], '图页名称', 64) != sheet['name']:
            raise ProjectError('图页名称首尾不能有空格')
        next_slot = sheet['next_port_slot']
        if type(next_slot) is not int or not 0 <= next_slot <= PORT_SLOT_LIMIT:
            raise ProjectError('图页端口计数超出范围')
        for port in array(sheet['ports'], '网络端口列表'):
            mapping(port, '网络端口', ('id', 'name', 'anchor', 'direction', 'rotation', 'slot'))
            identifier(port['id'], '标识 ID')
            if type(port['slot']) is not int or not 0 <= port['slot'] < next_slot:
                raise ProjectError('图页网络端口的引脚位置无效')
            if label_name(port['name']) != port['name']:
                raise ProjectError('网络名首尾不能有空格')
            lookup(port['direction'], schematic.CONNECTOR_DIRECTIONS, '端口样式')
        unique([port['slot'] for port in sheet['ports']], '层次图引脚位置')
        for block in array(sheet['blocks'], '层次图列表'):
            mapping(block, '层次图', ('id', 'at', 'child'))
            identifier(block['id'], '层次图 ID')
            child = identifier(block['child'], '子图页 ID')
            point(block['at'], '层次图位置')
            if child in owners:
                raise ProjectError(f'图页 {child} 已被引用，放置第二个实例时请选复制图页')
            owners[child] = identity
        unique([block['id'] for block in sheet['blocks']], '层次图 ID')
    if missing := set(owners) - pages.keys():
        raise ProjectError(f'找不到层次图的子图页：{"、".join(sorted(missing))}')
    checked = set()
    for identity in owners:
        current, chain = identity, set()
        while current in owners and current not in checked:
            if current in chain:
                raise ProjectError('层次图不能循环引用')
            chain.add(current)
            current = owners[current]
        checked.update(chain)
    return pages


def validate_buses(sheet):
    names, paths = {}, {}
    for item in array(sheet['buses'], '总线列表'):
        mapping(item, '总线', ('id', 'name', 'points'))
        identity = identifier(item['id'], '总线 ID')
        names[identity] = bus.members(item['name'])
        if item['name'] != item['name'].strip():
            raise ProjectError('总线名称首尾不能有空格')
        paths[identity] = track_points(item['points'], '总线', 512)
    for entry in array(sheet['bus_entries'], '总线分支列表'):
        mapping(entry, '总线分支', ('id', 'bus', 'member', 'at', 'anchor'))
        identifier(entry['id'], '总线分支 ID')
        indices = lookup(entry['bus'], names, '总线')
        if type(entry['member']) is not int or entry['member'] not in indices:
            raise ProjectError(f'分支 {entry["id"]} 的编号不在总线 {entry["bus"]} 的范围内')
        at = point(entry['at'], '分支起点')
        end = point(entry['anchor'], '分支接线点')
        points = paths[entry['bus']]
        if not any(point_segment_distance(at, first, second) <= bus.TOLERANCE for first, second in zip(points, points[1:])):
            raise ProjectError(f'分支 {entry["id"]} 的起点必须落在所属总线上')
        if distance(at, end) <= bus.TOLERANCE:
            raise ProjectError('分支起点不能与接线点重合')
    for collection in ('buses', 'bus_entries'):
        unique([item['id'] for item in sheet[collection]], '图页内对象 ID')


def validate_sheet(sheet, catalog, pages):
    for part in array(sheet['parts'], '元件列表'):
        mapping(part, '元件', ('ref', 'symbol', 'footprint', 'value', 'at', 'rotation'), (references.PENDING, references.UID))
        identifier(part['ref'], '位号')
        references.validate_pending(part)
        lookup(part['symbol'], catalog.symbols, '器件')
        if part['footprint'] not in catalog.choices[part['symbol']]:
            raise ProjectError(f'{part["ref"]} 的封装与符号不匹配')
        component_value(part['value'])
        point(part['at'], '元件坐标')
        angle(part['rotation'])
    unique([part['ref'] for part in sheet['parts']], '元件位号')
    pins = schematic.pin_positions(sheet, catalog=catalog, pages=pages)
    for wire in array(sheet['wires'], '导线列表'):
        mapping(wire, '导线', ('id', 'points'))
        identifier(wire['id'], '导线 ID')
        if len(array(wire['points'], '导线路径')) < 2:
            raise ProjectError('导线至少需要两个点')
        for item in wire['points']:
            anchor(item, pins)
    for kind, collection in schematic.MARK_COLLECTIONS.items():
        extra = {'label': (), 'connector': ('direction', 'rotation'), 'port': ('direction', 'rotation', 'slot')}[kind]
        for mark in array(sheet[collection], '标识列表'):
            mapping(mark, '网络标识', ('id', 'name', 'anchor', *extra))
            identifier(mark['id'], '标识 ID')
            if label_name(mark['name']) != mark['name']:
                raise ProjectError('网络名首尾不能有空格')
            if extra:
                lookup(mark['direction'], schematic.CONNECTOR_DIRECTIONS, '网络标识样式')
                angle(mark['rotation'])
            anchor(mark['anchor'], pins)
    disconnected = []
    for mark in array(sheet['no_connects'], '非连接列表'):
        mapping(mark, '非连接', ('ref', 'pin'))
        pin = anchor({'pin': [mark['ref'], mark['pin']]}, pins)['pin']
        disconnected.append(tuple(pin))
    unique(disconnected, '非连接引脚')
    for text in array(sheet['texts'], '文本列表'):
        mapping(text, '文本', ('id', 'text', 'at', 'size', 'rotation'))
        identifier(text['id'], '文本 ID')
        if title(text['text'], '文本', 500) != text['text']:
            raise ProjectError('文本首尾不能有空格')
        point(text['at'], '文本坐标')
        number(text['size'], '字高', 4, 200)
        angle(text['rotation'])
    for graphic in array(sheet['graphics'], '图形列表'):
        if schematic_graphics.normalized(graphic) != graphic:
            raise ProjectError('图形数据未规范化，请用 graphic 操作保存')
    for kind in ('wires', *schematic.MARK_COLLECTIONS.values(), 'texts', 'graphics'):
        unique([item['id'] for item in sheet[kind]], '图页内对象 ID')
    validate_buses(sheet)


def validate_diagram(diagram, catalog):
    mapping(diagram, '原理图', ('sheets', 'global_labels'), (references.COUNTER,))
    if type(diagram['global_labels']) is not bool:
        raise ProjectError('global_labels 必须是布尔值')
    sheets = array(diagram['sheets'], '图页列表')
    if not sheets:
        raise ProjectError('原理图至少保留一个图页')
    pages = validate_hierarchy(sheets)
    for sheet in sheets:
        validate_sheet(sheet, catalog, pages)
    unique([sheet['name'].casefold() for sheet in sheets], '图页名称')
    unique([part['ref'] for part in schematic.all_parts(diagram)], '工程元件位号')
    return pages


def component_value(value):
    if not isinstance(value, str) or len(value) > 120 or any(not char.isprintable() for char in value):
        raise ProjectError('元件值必须是最长 120 字符的单行文字')
    return value


def normalize_pad(item):
    mapping(item, '独立焊盘', ('id', 'net', 'connection', *library.PAD_GEOMETRY), library.PAD_EXTRAS)
    geometry = library.validate_pad({key: item[key] for key in (*library.PAD_GEOMETRY, *library.PAD_EXTRAS) if key in item})
    net = None if item['net'] is None else title(item['net'], '网络名')
    return {'id': identifier(item['id'], '焊盘 ID'), 'net': net,
            'connection': lookup(item['connection'], PAD_CONNECTIONS, '焊盘连接方式'), **geometry}


def validate(project, catalog=None):
    mapping(project, '工程', ('format', 'name', 'revision', 'schematic', 'pcb', 'library'))
    if type(project['format']) is not int or project['format'] != FORMAT:
        raise ProjectError(f'不支持的工程格式 {project["format"]}')
    if type(project['revision']) is not int or project['revision'] < 0:
        raise ProjectError('revision 必须是非负整数')
    title(project['name'], '工程名称')
    catalog = library.validate(project['library']) if catalog is None else catalog
    validate_diagram(project['schematic'], catalog)
    part_ids = [identifier(item.get(references.UID), '原理图元件 ID') for item in schematic.all_parts(project['schematic'])]
    unique(part_ids, '原理图元件 ID')
    layout = mapping(project['pcb'], 'PCB', (*PCB_V2_FIELDS, *PCB_REGION_FIELDS, *PCB_SILK_FIELDS, *PCB_PAD_FIELDS))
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
    rules = mapping(layout['rules'], '设计规则', board.DEFAULT_RULES.keys())
    for rule, value in rules.items():
        number(value, rule, 0.01, 20)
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
    counter = project['schematic'].get(references.COUNTER)
    if type(counter) is not int or not references.next_serial((*part_ids, *place_ids)) <= counter <= 10**12:
        raise ProjectError('下一个元件 ID 的编号无效')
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
    return project


def next_id(items, prefix, key='id'):
    in_use = {item[key] for item in items}
    index = 1
    while f'{prefix}{index}' in in_use:
        index += 1
    return f'{prefix}{index}'


def find(items, key, value):
    for item in items:
        if item[key] == value:
            return item
    raise ProjectError(f'找不到对象 {value}')


def arrange(footprint, layout, occupied, outer, cutouts, keepouts, catalog):
    left, top, right, bottom = outer.bounds
    template = {'footprint': footprint, 'at': (0, 0), 'rotation': 0, 'side': 'top'}
    local_left, local_top, local_right, local_bottom = board.footprint_bounds(template, catalog)
    edge = layout['rules']['edge_clearance'] + 0.75
    separation = layout['rules']['clearance'] + 0.75
    start_x, start_y = left + edge - local_left, top + edge - local_top
    end_x, end_y = right - edge - local_right, bottom - edge - local_bottom

    def free(at):
        place = {**template, 'at': at}
        bounds = board.footprint_bounds(place, catalog)
        if not all(bounds[2] + separation <= old[0] or old[2] + separation <= bounds[0]
                   or bounds[3] + separation <= old[1] or old[3] + separation <= bounds[1] for old in occupied):
            return False
        margin = max(edge - 0.25, 0.01)
        candidate = profile.Boundary(profile.rectangle((bounds[0] - margin, bounds[1] - margin, bounds[2] + margin, bounds[3] + margin)))
        return (outer.encloses(candidate) and not any(hole.overlaps(candidate) for hole in cutouts)
                and not keepouts.placement(place, board.copper_layers(layout)))

    columns = max(0, min(120, 1 + int((end_x - start_x) // 5)))
    rows = max(0, min(120, 1 + int((end_y - start_y) // 5)))
    for row in range(rows):
        for column in range(columns):
            at = [round(start_x + column * 5, 6), round(start_y + row * 5, 6)]
            if free(at):
                return at
    outer_x = max(right, max((bounds[2] for bounds in occupied), default=right)) + separation - local_left
    return [round(outer_x, 6), round(start_y, 6)]


def reassign_net_references(layout, renames, nets, *, update_copper=True):
    renames = {old: new for old, new in renames.items() if old not in layout['local_nets']}
    if update_copper and renames:
        conductors = copper_records(layout)
        unaffected = {item['net'] for item in conductors} - renames.keys()
        if collisions := unaffected & set(renames.values()):
            raise ProjectError(f'PCB 有旧铜对象使用网络 {min(collisions)}，请先处理旧走线、过孔、铺铜或焊盘')
        for conductor in conductors:
            conductor['net'] = renames.get(conductor['net'], conductor['net'])
    owners = {net: group['id'] for group in layout['net_classes'] for net in group['nets']}
    claimed = {new: owners[old] for old, new in renames.items() if old in owners}
    for old, group in owners.items():
        if old not in renames:
            claimed.setdefault(old, group)
    names = dict.fromkeys([*(net['name'] for net in nets), *layout['local_nets']])
    for group in layout['net_classes']:
        group['nets'] = [name for name in names if claimed.get(name) == group['id']]


def copper_records(layout):
    return (*layout['tracks'], *layout['vias'], *layout['pours'], *layout['pads'])


def change_local_net(layout, action, data):
    name = label_name(data['name'])
    local = layout['local_nets']
    if action == 'add':
        if name in board.net_names(layout):
            raise ProjectError(f'网络 {name} 已存在')
        local.append(name)
        return
    if name not in local:
        raise ProjectError(f'PCB 本地网络 {name} 不存在')
    synced = any(net['name'] == name for net in layout['nets'])
    conductors = [item for item in copper_records(layout) if item['net'] == name]
    groups = [group for group in layout['net_classes'] if name in group['nets']]
    if action == 'remove':
        if not synced and (conductors or groups):
            raise ProjectError(f'网络 {name} 仍在使用，请先更改铜对象和网络类')
        local.remove(name)
        return
    target = label_name(data['new_name'])
    if target == name:
        return
    if synced:
        raise ProjectError(f'网络 {name} 已和同名原理图网络相连，请在原理图改名')
    if target in board.net_names(layout) or any(item['net'] == target for item in copper_records(layout)):
        raise ProjectError(f'PCB 里已有铜对象或网络使用名称 {target}')
    local[local.index(name)] = target
    for item in conductors:
        item['net'] = target
    for group in groups:
        group['nets'] = [target if net == name else net for net in group['nets']]


def change_copper_region(layout, kind, action, data):
    if kind == 'pour':
        collection, field, prefix = layout['pours'], '铺铜', 'Pour'
        defaults = {**POUR_DEFAULTS, 'layer': 'F.Cu'}
        if data.get('net') is not None and title(data['net'], '网络名') not in board.net_names(layout):
            raise ProjectError(f'PCB 中找不到网络 {data["net"]}，请更新 PCB')
    else:
        collection, field, prefix = layout['keepouts'], '禁区', 'Keepout'
        defaults = KEEPOUT_DEFAULTS
    if 'name' in data:
        data['name'] = title(data['name'], f'{field}名')
    if 'shape' in data:
        data['shape'] = shape(data['shape'], f'{field}轮廓', 0.1)
    if action == 'add':
        identity = data.get('id', next_id(collection, prefix))
        if kind == 'pour' and 'priority' not in data:
            boundary = profile.Boundary(data['shape'])
            parents = [zone['priority'] for zone in collection if zone['layer'] == data.get('layer', 'F.Cu')
                       and profile.Boundary(zone['shape']).encloses(boundary)]
            if parents:
                defaults['priority'] = min(1000000, max(parents) + 1)
        updated = {'id': identity, 'name': identity, **defaults, **data}
    else:
        item = find(collection, 'id', data['id'])
        if kind == 'pour' and item.get('locked', False) and 'shape' in data and data['shape'] != item['shape']:
            raise ProjectError(f'铺铜 {item["id"]} 的轮廓已锁定，请先解锁')
        updated = {**item, **data}
    if kind == 'keepout':
        updated['layers'] = region_layers(updated['layers'], board.copper_layers(layout), field)
        updated['blocks'] = region_blocks(updated['blocks'])
    if action == 'add':
        collection.append(updated)
    else:
        item.update(updated)


SHEET_OPERATIONS = {
    'part.add': (('symbol', 'at'), ('ref', 'value', 'footprint', 'rotation', references.PENDING)),
    'part.update': (('ref',), ('at', 'value', 'footprint', 'rotation')),
    'part.remove': (('ref',), ()),
    'wire.add': (('points',), ('id',)), 'wire.remove': (('id',), ()),
    'label.add': (('name', 'anchor'), ('id',)), 'label.update': (('id', 'name'), ()), 'label.remove': (('id',), ()),
    'connector.add': (('name', 'anchor'), ('id', 'direction', 'rotation')),
    'connector.update': (('id',), ('name', 'anchor', 'direction', 'rotation')), 'connector.remove': (('id',), ()),
    'port.add': (('name', 'anchor'), ('id', 'direction', 'rotation')),
    'port.update': (('id',), ('name', 'anchor', 'direction', 'rotation')), 'port.remove': (('id',), ()),
    'bus.add': (('name', 'points'), ('id',)), 'bus.update': (('id',), ('name', 'points')), 'bus.remove': (('id',), ()),
    'busentry.add': (('bus', 'member', 'at', 'anchor'), ('id',)),
    'busentry.update': (('id',), ('member', 'at', 'anchor')), 'busentry.remove': (('id',), ()),
    'bus.fanout': (('id', 'segment'), ('at', 'name', 'members', 'spacing', 'length', 'side', 'reverse', 'skip_existing')),
    'block.add': (('child', 'at'), ('id', 'copy')), 'block.update': (('id', 'at'), ()), 'block.remove': (('id',), ()),
    'noconnect.set': (('ref', 'pin', 'enabled'), ()),
    'text.add': (('text', 'at'), ('id', 'size', 'rotation')),
    'text.update': (('id',), ('text', 'at', 'size', 'rotation')), 'text.remove': (('id',), ()),
    'graphic.add': (('type', 'points'), ('id', 'data', *schematic_graphics.DEFAULTS)),
    'graphic.update': (('id',), ('points', 'data', *schematic_graphics.DEFAULTS)), 'graphic.remove': (('id',), ()),
}


OPERATIONS = {
    'project.rename': (('name',), ()),
    'sheet.add': ((), ('id', 'name')), 'sheet.update': (('id',), ('name', 'index')), 'sheet.remove': (('id',), ()),
    'schematic.settings': (('global_labels',), ()),
    **library.OPERATIONS,
    **{op: (required, (*optional, 'sheet')) for op, (required, optional) in SHEET_OPERATIONS.items()},
    'selection.paste': (('fragment', 'offset'), ('sheet', 'view', 'entry', 'layer')),
    'selection.duplicate': (('objects', 'offset'), ('view', 'source', 'sheet')),
    'selection.array': (('objects', 'pattern'), ('view', 'sheet')),
    'selection.move': (('objects', 'offset'), ('view', 'sheet')),
    'selection.align': (('objects', 'mode'), ('view', 'sheet', 'reference', 'grid')),
    'selection.distribute': (('objects', 'mode'), ('view', 'sheet', 'spacing')),
    'selection.properties': (('objects', 'fields'), ('view', 'sheet')),
    'selection.remove': (('objects',), ('view', 'sheet')),
    'search.replace': (('query', 'replacement'), ('target', 'local')),
    'designator.assign': (annotation.REQUIRED, annotation.OPTIONAL),
    'designator.rename': (('ref', 'new_ref'), ('view',)),
    'sync.apply': (('target', 'preview', 'changes'), ('update_track_nets',)),
    'pcb.sync': ((), ()), 'pcb.outline': (('outline',), ()), 'pcb.rules': (('rules',), ()),
    'pcb.stackup': ((), ('count', 'thickness', 'stackup')),
    'pcb.net.add': (('name',), ()), 'pcb.net.rename': (('name', 'new_name'), ()), 'pcb.net.remove': (('name',), ()),
    'cutout.add': (('shape',), ('id',)), 'cutout.update': (('id', 'shape'), ()), 'cutout.remove': (('id',), ()),
    'pour.add': (('shape',), ('id', 'name', 'layer', *POUR_DEFAULTS)),
    'pour.update': (('id',), ('name', 'shape', 'layer', *POUR_DEFAULTS)), 'pour.remove': (('id',), ()),
    'keepout.add': (('shape',), ('id', 'name', *KEEPOUT_DEFAULTS)),
    'keepout.update': (('id',), ('name', 'shape', *KEEPOUT_DEFAULTS)), 'keepout.remove': (('id',), ()),
    'netclass.add': (('name',), ('id', *NET_CLASS_FIELDS[1:])),
    'netclass.update': (('id',), NET_CLASS_FIELDS), 'netclass.remove': (('id',), ()),
    'pcb.place': (('ref',), ('at', 'rotation', 'side')), 'pcb.remove': (('ref',), ()),
    'pcb.component.update': (('ref',), references.COMPONENT_FIELDS),
    'pcb.place_region': (('refs', 'bounds'), ('spacing', 'grid')),
    'pcb.transfer_layout': (layout_transfer.REQUIRED, layout_transfer.OPTIONAL),
    'pcb.flip': (('kind', 'id'), ()),
    **{f'{kind}.{action}': (required, optional)
       for kind, (_, _, fields, defaults) in SILK_FIELDS.items()
       for action, required, optional in (('add', fields, ('id', 'layer', *defaults)),
                                          ('update', ('id',), ('layer', *fields, *defaults)), ('remove', ('id',), ()))},
    'pad.add': (('at',), ('id', *PAD_DEFAULTS, *library.PAD_EXTRAS)),
    'pad.update': (('id',), ('at', *PAD_DEFAULTS, *library.PAD_EXTRAS)), 'pad.remove': (('id',), ()),
    'track.add': (('net', 'layer', 'points'), ('id', 'width')),
    'track.update': (('id',), ('width', 'layer', 'net', 'points')), 'track.remove': (('id',), ()),
    'via.add': (('net', 'at'), ('id', 'diameter', 'drill', 'span')),
    'via.update': (('id',), ('at', 'diameter', 'drill', 'net', 'span')), 'via.remove': (('id',), ()),
}


def remap_anchors(sheet, replace):
    for wire in sheet['wires']:
        wire['points'] = [replace(item) for item in wire['points']]
    for collection in schematic.MARK_COLLECTIONS.values():
        for mark in sheet[collection]:
            mark['anchor'] = replace(mark['anchor'])


def board_rename_plan(layout, names):
    occupied = {*(item['ref'] for item in layout['placements']), *(ref for net in layout['nets'] for ref, _ in net['pins'])}
    unique([names.get(ref, ref) for ref in occupied], '修改后的 PCB 位号')
    nets, renames = [], {}
    for net in layout['nets']:
        name, pins = net['name'], net['pins']
        if not any(ref in names for ref, _ in pins):
            nets.append(net)
            continue
        updated = sorted([names.get(ref, ref), pad] for ref, pad in pins)
        new_name = 'N$' + '.'.join(updated[0]) if name.startswith('N$') and '/' not in name else name
        if new_name != name:
            renames[name] = new_name
        nets.append({'name': new_name, 'pins': updated})
    unique([net['name'] for net in nets], '修改后的 PCB 网络名')
    current = {net['name'] for net in layout['nets']}
    stale = {item['net'] for field in ('tracks', 'vias', 'pours') for item in layout[field]} - current
    if collisions := stale & set(renames.values()):
        raise ProjectError(f'PCB 有旧铜对象使用网络 {min(collisions)}，请先处理旧走线、过孔或铺铜')
    return sorted(nets, key=lambda net: net['name']) if renames else nets, renames


def designator_changes(document, changes, view, local):
    parts = schematic.all_parts(document['schematic'])
    places = document['pcb']['placements']
    sides = {'schematic': parts, 'pcb': places}
    source = lookup(view, sides, '编辑器')
    primary = {item['ref']: item[references.UID] for item in source}
    others = {item['ref']: item[references.UID] for side, items in sides.items() if side != view for item in items}
    targets = {}
    for ref, (new, pending) in changes.items():
        identity = primary.get(ref) or (others.get(ref) if not local else None)
        if identity is None:
            raise ProjectError(f'找不到元件 {ref}')
        if identity in targets:
            raise ProjectError('同一元件不能同时分配两个位号')
        targets[identity] = identifier(new, '新位号'), pending
    return tuple({item['ref']: targets[item[references.UID]] for item in items if item[references.UID] in targets}
                 if not local or side == view else {} for side, items in sides.items())


def changed_refs(changes):
    return {old: new for old, (new, _) in changes.items() if old != new}


def designator_plan(document, data, catalog=None):
    result = annotation.plan(document, data, catalog)
    changes = {row['ref']: (row['new_ref'], row['pending_prefix']) for row in result['rows'] if row['changed']}
    part_changes, place_changes = designator_changes(document, changes, result['view'], data.get('local', False))
    check_schematic_refs(document['schematic'], changed_refs(part_changes))
    if place_names := changed_refs(place_changes):
        board_rename_plan(document['pcb'], place_names)
    return result


def check_schematic_refs(diagram, names):
    if names:
        unique([names.get(part['ref'], part['ref']) for part in schematic.all_parts(diagram)], '修改后的原理图位号')


def reassign_schematic(diagram, changes):
    if not changes:
        return
    names = changed_refs(changes)
    check_schematic_refs(diagram, names)
    if names:
        def anchor_ref(at):
            if isinstance(at, dict) and 'pin' in at:
                old, pin = at['pin']
                return {'pin': [names.get(old, old), pin]}
            return at

        for sheet in diagram['sheets']:
            if any(part['ref'] in names for part in sheet['parts']):
                remap_anchors(sheet, anchor_ref)
                for mark in sheet['no_connects']:
                    mark['ref'] = names.get(mark['ref'], mark['ref'])
    change_designator_fields(schematic.all_parts(diagram), changes)


def change_designator_fields(objects, changes):
    for item in objects:
        if change := changes.get(item['ref']):
            item['ref'], pending = change
            if pending is None:
                item.pop(references.PENDING, None)
            else:
                item[references.PENDING] = pending


def reassign_designators(document, changes, view='schematic', *, local=False):
    part_changes, place_changes = designator_changes(document, changes, view, local)
    reassign_schematic(document['schematic'], part_changes)
    layout = document['pcb']
    if names := changed_refs(place_changes):
        nets, renames = board_rename_plan(layout, names)
        if renames:
            reassign_net_references(layout, renames, nets)
        layout['nets'] = nets
    change_designator_fields(layout['placements'], place_changes)


def detach_anchors(sheet, pins, matches):
    remap_anchors(sheet, lambda target: list(schematic.anchor_at(pins, target))
                  if isinstance(target, dict) and matches(target) else target)


def copy_block_tree(diagram, source, pages, catalog):
    sheets = diagram['sheets']
    reserved_parts = schematic.all_parts(diagram)
    names = {sheet['name'].casefold() for sheet in sheets}
    queue, copies = [source], {}
    for identity in queue:
        new = deepcopy(pages[identity])
        queue.extend(block['child'] for block in new['blocks'])
        name = new['name']
        index = 2
        while new['name'].casefold() in names:
            suffix = f' · {index}'
            new['name'] = name[:64 - len(suffix)].rstrip() + suffix
            index += 1
        names.add(new['name'].casefold())
        new['id'] = next_id(sheets, 'P')
        copies[identity] = new
        reference_map = {}
        for part in new['parts']:
            ref = next_id(reserved_parts, catalog.symbols[part['symbol']].prefix, 'ref')
            reference_map[part['ref']] = part['ref'] = ref
            part[references.UID] = references.new_uid(diagram)
            part.pop(references.PENDING, None)
            reserved_parts.append(part)
        remap_anchors(new, lambda target: {'pin': [reference_map[target['pin'][0]], target['pin'][1]]}
                      if isinstance(target, dict) and 'pin' in target else target)
        for item in new['no_connects']:
            item['ref'] = reference_map[item['ref']]
        sheets.append(new)
    for new in copies.values():
        for block in new['blocks']:
            block['child'] = copies[block['child']]['id']
    return copies[source]['id']


def change_bus(sheet, entity, action, data):
    collection = sheet['buses' if entity == 'bus' else 'bus_entries']
    if action != 'add':
        item = find(collection, 'id', data['id'])
    if action == 'remove':
        collection.remove(item)
        if entity == 'bus':
            sheet['bus_entries'] = [entry for entry in sheet['bus_entries'] if entry['bus'] != item['id']]
        return
    if 'name' in data:
        data['name'] = title(data['name'], '总线名称', 64)
        bus.members(data['name'])
    if action == 'fanout':
        updated = {**item, 'name': data.get('name', item['name'])}
        options = {key: value for key, value in data.items() if key not in ('id', 'name', 'members')}
        for entry, points in bus.fanout(updated, sheet['bus_entries'], selected=data.get('members'), **options):
            sheet['bus_entries'].append({'id': next_id(sheet['bus_entries'], 'Entry'), **entry})
            sheet['wires'].append({'id': next_id(sheet['wires'], 'W'), 'points': points})
        item['name'] = updated['name']
        return
    if 'points' in data:
        data['points'] = track_points(data['points'], '总线', 512)
    for key in ('at', 'anchor'):
        if key in data:
            data[key] = point(data[key], '分支坐标')
    if action == 'update':
        item.update(data)
    else:
        collection.append({'id': next_id(collection, 'Bus' if entity == 'bus' else 'Entry'), **data})


def change_sheet(diagram, kind, data, catalog):
    sheets = diagram['sheets']
    sheet = find(sheets, 'id', data.pop('sheet', sheets[0]['id']))
    entity, action = kind.split('.')
    pages = {page['id']: page for page in sheets}

    def pins(page=sheet):
        return schematic.pin_positions(page, catalog=catalog, pages=pages)

    if entity in ('bus', 'busentry'):
        change_bus(sheet, entity, action, data)
        return
    if entity == 'graphic':
        items = sheet['graphics']
        if action == 'add':
            items.append(schematic_graphics.normalized({'id': next_id(items, 'Graphic'), **data}))
        else:
            item = find(items, 'id', data['id'])
            if action == 'remove':
                items.remove(item)
            else:
                item.update(schematic_graphics.normalized({**item, **data}))
        return
    if entity == 'block':
        if action == 'add':
            child = identifier(data['child'], '子图页 ID')
            if child not in pages:
                raise ProjectError(f'找不到层次图的子图页 {child}')
            copy = data.pop('copy', False)
            if type(copy) is not bool:
                raise ProjectError('复制图页 copy 须为布尔值')
            if copy:
                data['child'] = copy_block_tree(diagram, child, pages, catalog)
            sheet['blocks'].append({'id': next_id(sheet['blocks'], 'Block'), **data, 'at': point(data['at'], '层次图位置')})
        else:
            block = find(sheet['blocks'], 'id', data['id'])
            if action == 'remove':
                detach_anchors(sheet, pins(), lambda target: target.get('block', (None,))[0] == block['id'])
                sheet['blocks'].remove(block)
            else:
                block['at'] = point(data['at'], '层次图位置')
        return
    if entity == 'part':
        if action == 'add':
            symbol = lookup(data['symbol'], catalog.symbols, '器件')
            sheet['parts'].append({
                'ref': next_id(schematic.all_parts(diagram), symbol.prefix, 'ref'), 'value': symbol.value,
                'footprint': symbol.footprint, 'rotation': 0, **data, 'at': point(data['at'], '元件坐标'),
                references.UID: references.new_uid(diagram),
            })
            return
        ref = data['ref']
        part = find(sheet['parts'], 'ref', ref)
        if action == 'update':
            if 'at' in data:
                data['at'] = point(data['at'], '元件坐标')
            part.update(data)
        else:
            detach_anchors(sheet, pins(), lambda target: target.get('pin', (None,))[0] == ref)
            sheet['no_connects'] = [mark for mark in sheet['no_connects'] if mark['ref'] != ref]
            sheet['parts'].remove(part)
        return
    if entity == 'noconnect':
        candidate = {'ref': data['ref'], 'pin': data['pin']}
        anchor({'pin': [data['ref'], data['pin']]}, pins())
        if type(data['enabled']) is not bool:
            raise ProjectError('非连接 enabled 必须是布尔值')
        if data['enabled'] and candidate not in sheet['no_connects']:
            sheet['no_connects'].append(candidate)
        elif not data['enabled'] and candidate in sheet['no_connects']:
            sheet['no_connects'].remove(candidate)
        return
    collection, prefix = {'wire': ('wires', 'W'), 'label': ('labels', 'L'),
                          'connector': ('connectors', 'Link'), 'port': ('ports', 'Port'), 'text': ('texts', 'Text')}[entity]
    items = sheet[collection]
    if action == 'remove':
        if entity == 'port' and (owner := schematic.sheet_owners(sheets).get(sheet['id'])):
            parent, block = owner
            key = ('block', block, data['id'])
            detach_anchors(pages[parent], pins(pages[parent]), lambda target: schematic.pin_key(target) == key)
        items.remove(find(items, 'id', data['id']))
        return
    if entity == 'wire':
        positions = pins()
        data['points'] = [anchor(item, positions) for item in array(data['points'], '导线路径')]
    elif entity in schematic.MARK_COLLECTIONS:
        if 'name' in data:
            data['name'] = label_name(data['name'])
        if 'anchor' in data:
            data['anchor'] = anchor(data['anchor'], pins())
    else:
        if 'text' in data:
            data['text'] = title(data['text'], '文本', 500)
        if 'at' in data:
            data['at'] = point(data['at'], '文本坐标')
    if action == 'update':
        find(items, 'id', data['id']).update(data)
    else:
        defaults = {'direction': 'bidirectional', 'rotation': 0} if entity in ('connector', 'port') else {'size': 18, 'rotation': 0} if entity == 'text' else {}
        if entity == 'port':
            defaults['slot'] = sheet['next_port_slot']
            sheet['next_port_slot'] += 1
        items.append({'id': next_id(items, prefix), **defaults, **data})


def change_silk(layout, kind, action, data):
    collection, prefix, _, defaults = SILK_FIELDS[kind]
    items = layout[collection]
    if 'points' in data:
        data['points'] = track_points(data['points'], '丝印折线', 512)
    if 'at' in data:
        data['at'] = point(data['at'], '丝印文本坐标')
    if 'text' in data:
        data['text'] = title(data['text'], '丝印文本')
    if 'shape' in data:
        data['shape'] = silk_shape(data['shape'])
    if action == 'add':
        items.append({'id': next_id(items, prefix), 'layer': 'F.SilkS', **defaults, **data})
    else:
        item = find(items, 'id', data['id'])
        if action == 'update':
            item.update(data)
        else:
            items.remove(item)


def change_pad(layout, action, data, catalog):
    items = layout['pads']
    if action == 'add':
        item = normalize_pad({'id': next_id(items, 'Pad'), **PAD_DEFAULTS, **data})
        if 'net' not in data:
            pad = library.make_pad(item)
            nets = board.nets_at(layout, pad.at, board.pad_layers(pad, board.copper_layers(layout)), catalog)
            if len(nets) == 1:
                item['net'] = next(iter(nets))
    else:
        previous = find(items, 'id', data['id'])
        if action == 'remove':
            items.remove(previous)
            return
        item = normalize_pad({**previous, **data})
    if 'net' in data and item['net'] is not None and item['net'] not in board.net_names(layout):
        raise ProjectError(f'PCB 中找不到网络 {item["net"]}')
    if action == 'add':
        items.append(item)
    else:
        items[items.index(previous)] = item


def flip(layout, kind, identity):
    if kind == 'placement':
        place = find(layout['placements'], 'ref', identity)
        place['side'] = 'bottom' if place['side'] == 'top' else 'top'
        return
    if kind == 'pad':
        item = find(layout['pads'], 'id', identity)
        if not item['drill']:
            item['side'] = board.opposite(item['side'])
        if item.get('rotation'):
            item['rotation'] = round(360 - item['rotation'], 6)
        return
    collection, _, _, _ = lookup(kind, SILK_FIELDS, '可翻面对象类型')
    item = find(layout[collection], 'id', identity)
    item['layer'] = board.opposite(item['layer'])
    if kind == 'silkline':
        anchor_x = item['points'][0][0]
        item['points'] = [point((2 * anchor_x - at_x, at_y), '丝印折线坐标') for at_x, at_y in item['points']]


def apply(project, operations):
    from . import exchange, fragments, search

    result = deepcopy(project)
    diagram, layout = result['schematic'], result['pcb']
    catalog = library.Catalog(result['library'])
    sheets = diagram['sheets']
    for index, operation in enumerate(array(operations, 'ops'), 1):
        try:
            if not isinstance(operation, dict):
                raise ProjectError('操作必须是对象')
            kind = operation.get('op')
            required, optional = lookup(kind, OPERATIONS, '操作')
            mapping(operation, kind, ('op', *required), optional)
            data = {key: deepcopy(value) for key, value in operation.items() if key != 'op'}
            if kind == 'project.rename':
                result['name'] = title(data['name'], '工程名称')
            elif kind in library.OPERATIONS:
                library.change(result['library'], kind, data)
                catalog = library.validate(result['library'])
            elif kind == 'sheet.add':
                identity = identifier(data.get('id', next_id(sheets, 'P')), '图页 ID')
                sheets.append(schematic.new_sheet(identity, title(data.get('name', identity), '图页名称', 64)))
            elif kind == 'sheet.update':
                sheet = find(sheets, 'id', data['id'])
                if 'name' in data:
                    sheet['name'] = title(data['name'], '图页名称', 64)
                if 'index' in data:
                    destination = data['index']
                    if type(destination) is not int or not 0 <= destination < len(sheets):
                        raise ProjectError('图页位置超出范围')
                    sheets.remove(sheet)
                    sheets.insert(destination, sheet)
            elif kind == 'sheet.remove':
                if len(sheets) == 1:
                    raise ProjectError('不能删除最后一个图页')
                if data['id'] in schematic.sheet_owners(sheets):
                    raise ProjectError('该图页被层次图引用，请先删除父页上的层次图符号')
                sheets.remove(find(sheets, 'id', data['id']))
            elif kind == 'schematic.settings':
                diagram.update(data)
            elif kind in SHEET_OPERATIONS:
                change_sheet(diagram, kind, data, catalog)
            elif kind == 'search.replace':
                search.replace(result, data, catalog)
            elif kind == 'designator.assign':
                report = annotation.plan(result, data, catalog)
                changes = {row['ref']: (row['new_ref'], row['pending_prefix']) for row in report['rows'] if row['changed']}
                reassign_designators(result, changes, report['view'], local=data.get('local', False))
            elif kind == 'designator.rename':
                ref = identifier(data['ref'], '原位号')
                new_ref = identifier(data['new_ref'], '新位号')
                reassign_designators(result, {ref: (new_ref, None)}, data.get('view', 'schematic'), local='view' in data)
            elif kind == 'selection.properties':
                search.batch_edit(result, data, catalog)
            elif kind.startswith('selection.'):
                catalog = fragments.change(result, kind, data, catalog)
            elif kind == 'pcb.sync':
                exchange.Transfer(result, 'pcb', catalog).apply()
            elif kind == 'sync.apply':
                exchange.apply(result, data, catalog)
            elif kind == 'pcb.outline':
                layout['outline'] = shape(data['outline'], '板框', 1, legacy=True)
            elif kind == 'pcb.stackup':
                layout['stackup'] = set_stackup(layout, data)
            elif kind.startswith('pcb.net.'):
                change_local_net(layout, kind.rsplit('.', 1)[-1], data)
            elif kind in ('cutout.add', 'cutout.update'):
                outline = shape(data['shape'], '挖槽', 0.1)
                if kind == 'cutout.add':
                    layout['cutouts'].append({'id': data.get('id', next_id(layout['cutouts'], 'Cut')), 'shape': outline})
                else:
                    find(layout['cutouts'], 'id', data['id'])['shape'] = outline
            elif kind in ('pour.add', 'pour.update', 'keepout.add', 'keepout.update'):
                change_copper_region(layout, *kind.split('.'), data)
            elif kind in ('netclass.add', 'netclass.update'):
                if 'name' in data:
                    data['name'] = title(data['name'], '网络类名')
                if kind == 'netclass.add':
                    classes = layout['net_classes']
                    classes.append({'id': next_id(classes, 'Class'), 'nets': [], 'clearance': layout['rules']['clearance'],
                                    'track_width': layout['rules']['track_width'], 'via_diameter': board.DEFAULT_VIA['diameter'],
                                    'via_drill': board.DEFAULT_VIA['drill'], **data})
                else:
                    find(layout['net_classes'], 'id', data['id']).update(data)
            elif kind == 'pcb.rules':
                mapping(data['rules'], '设计规则', (), board.DEFAULT_RULES.keys())
                layout['rules'].update(data['rules'])
            elif kind == 'pcb.place':
                if 'at' in data:
                    data['at'] = point(data['at'], '封装坐标')
                find(layout['placements'], 'ref', data['ref']).update(data)
            elif kind == 'pcb.component.update':
                exchange.update_component(result, data, catalog)
            elif kind == 'pcb.place_region':
                moves = region_layout.plan(layout, data, catalog)
                for place in layout['placements']:
                    if place['ref'] in moves:
                        place['at'] = moves[place['ref']]
            elif kind == 'pcb.transfer_layout':
                layout_transfer.apply(result, data, catalog)
            elif kind == 'pcb.flip':
                flip(layout, data['kind'], data['id'])
            elif kind.split('.')[0] in SILK_FIELDS:
                change_silk(layout, *kind.split('.'), data)
            elif kind.startswith('pad.'):
                change_pad(layout, kind.split('.')[-1], data, catalog)
            elif kind in ('track.add', 'track.update', 'via.add', 'via.update'):
                collection, prefix = (layout['tracks'], 'T') if kind.startswith('track') else (layout['vias'], 'V')
                if 'net' in data and title(data['net'], '网络名') not in board.net_names(layout):
                    raise ProjectError(f'PCB 中找不到网络 {data["net"]}，请更新 PCB')
                if 'points' in data:
                    data['points'] = track_points(data['points'])
                if 'at' in data:
                    data['at'] = point(data['at'], '过孔坐标')
                if 'span' in data:
                    data['span'] = via_span(data['span'], board.copper_layers(layout))
                if kind.endswith('.update'):
                    find(collection, 'id', data['id']).update(data)
                else:
                    rules = board.CopperRules(layout)
                    if prefix == 'T':
                        defaults = {'width': rules.route_width(data['net'])}
                    else:
                        drill = number(data['drill'], '过孔孔径', 0.05, 10) if 'drill' in data else None
                        defaults = {**rules.via_size(data['net'], drill), 'span': list(board.OUTER_LAYERS)}
                    collection.append({'id': next_id(collection, prefix), **defaults, **data})
            else:
                collection, field = {
                    'cutout.remove': (layout['cutouts'], 'id'),
                    'pour.remove': (layout['pours'], 'id'), 'keepout.remove': (layout['keepouts'], 'id'),
                    'netclass.remove': (layout['net_classes'], 'id'),
                    'pcb.remove': (layout['placements'], 'ref'), 'track.remove': (layout['tracks'], 'id'), 'via.remove': (layout['vias'], 'id'),
                }[kind]
                collection.remove(find(collection, field, data[field]))
            validate(result, catalog)
        except ProjectError as error:
            raise ProjectError(f'第 {index} 条操作：{error}') from error
    return result


def check(project, view, fills=None, catalog=None):
    catalog = library.Catalog(project['library']) if catalog is None else catalog
    nets, sheet_issues, _ = schematic.analyze(project['schematic'], catalog=catalog)
    checks = {}
    if view in ('schematic', 'all'):
        checks['schematic'] = sheet_issues
    if view in ('pcb', 'all'):
        checks['pcb'] = check_layout(project, nets, fills, sheet_issues, catalog)[0]
    return checks


def check_layout(project, nets, fills=None, sheet_issues=(), catalog=None):
    catalog = library.Catalog(project['library']) if catalog is None else catalog
    issues, airwires = board.analyze(project['pcb'], nets, fills, catalog)
    if not references.synchronized(schematic.all_parts(project['schematic']), project['pcb']['placements']):
        issues.insert(0, {'severity': 'error', 'code': 'placements-outdated', 'message': '原理图与 PCB 的元件不一致，请在「设计」里同步变更'})
    if any(issue['severity'] == 'error' for issue in sheet_issues):
        issues.insert(0, {'severity': 'error', 'code': 'schematic-errors', 'message': '原理图存在电气错误，请先修正后更新 PCB'})
    issues.extend({'severity': 'warning', 'code': 'reference-unassigned', 'message': f'{references.display(place)} 尚未分配位号',
                   'object': ['placement', place['ref']], 'at': place['at']}
                  for place in project['pcb']['placements'] if references.PENDING in place)
    return issues, airwires
