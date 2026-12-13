from copy import deepcopy

from . import annotation, board, bus, layout_transfer, library, netgroups, network_marks, pad_outline, pours, profile, references, region_layout, route_edit, routing, schematic, schematic_graphics, schematic_masks, schematic_table, testpoints, wire_markers
from .geometry import distance, point_segment_distance
from .validation import ProjectError, angle, array, identifier, lookup, mapping, number, point, title, unique

FORMAT = 22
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
NET_CLASS_FIELDS = ('name', 'nets', *netgroups.CLASS_RULES)
PORT_SLOT_LIMIT = 3000
DIAGRAM_NET_FIELDS = ('wire_mode', 'diff_pairs', 'resolved_nets', 'pcb_widths', 'shield_style')


def blank(name='未命名工程', *, wire_mode=None):
    settings = {} if wire_mode is None else {'wire_mode': wire_mode}
    if settings:
        lookup(wire_mode, network_marks.WIRE_MODES, '导线多网络模式')
    return {'format': FORMAT, 'name': title(name, '工程名称'), 'revision': 0,
            'library': library.empty(),
            'schematic': {'sheets': [schematic.new_sheet()], 'global_labels': True, references.COUNTER: 1, **settings},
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
    for kind, (field, *_) in netgroups.KINDS.items():
        netgroups.validate(layout.get(field, []), kind, names=nets, max_width=layout['rules'].get('max_track_width', 20), allow_source=True)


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
        optional = (references.COUNTER, *DIAGRAM_NET_FIELDS, *(('module_layouts',) if version >= 20 else ()),
                    *(netgroups.FIELDS if version >= 21 else ()))
        diagram = mapping(root['schematic'], '旧版原理图', ('sheets', 'global_labels'), optional)
        sheet_fields = (('next_port_slot', *schematic.SHORT_CONTENTS) if version >= 17 else
                        ('next_port_slot', *schematic.TABLE_CONTENTS) if version == 16 else
                        ('next_port_slot', *schematic.GRAPHIC_CONTENTS) if version >= 8 else
                        ('next_port_slot', *schematic.HIERARCHY_CONTENTS) if version == 7 else schematic.LEGACY_CONTENTS)
        root['schematic'] = {**diagram, 'sheets': [
            {**schematic.new_sheet(), **mapping(sheet, '旧版图页', ('id', 'name', *sheet_fields), ('power_flags', 'diff_markers', 'mask_regions'))}
            for sheet in array(diagram['sheets'], '图页列表')]}
    pcb_fields = ('outline', 'placements', 'nets', 'tracks', 'vias', 'rules') if version == 1 else PCB_V2_FIELDS
    if version >= 3:
        pcb_fields = (*pcb_fields, *PCB_REGION_FIELDS)
    if version >= 6:
        pcb_fields = (*pcb_fields, *(PCB_SILK_FIELDS if version >= 11 else PCB_V6_SILK_FIELDS))
    if version >= 12:
        pcb_fields = (*pcb_fields, *PCB_PAD_FIELDS)
    layout = dict(mapping(root['pcb'], '旧版 PCB', pcb_fields, ('diff_pairs', *(('length_groups',) if version >= 21 else ()))))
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
    if version < 12:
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


def validate_sheet(sheet, catalog, pages, *, fragment=False):
    for part in array(sheet['parts'], '元件列表'):
        mapping(part, '元件', ('ref', 'symbol', 'footprint', 'value', 'at', 'rotation'),
                (references.PENDING, references.UID, *schematic_masks.PART_FIELDS, netgroups.SIDE_FIELD))
        schematic_masks.preferences(part)
        if netgroups.SIDE_FIELD in part:
            lookup(part[netgroups.SIDE_FIELD], board.PLACEMENT_SIDES, '元件 PCB 面别')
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
    for kind, collection in schematic.ANCHOR_COLLECTIONS.items():
        extra = {'label': (), 'connector': ('direction', 'rotation'), 'port': ('direction', 'rotation', 'slot'),
                 'power': ('style', 'rotation'), 'diffmarker': ('rotation',)}[kind]
        for mark in array(sheet[collection], '标识列表'):
            mapping(mark, '网络标识', ('id', 'name', 'anchor', *extra))
            identifier(mark['id'], '标识 ID')
            name = network_marks.caption(mark['name']) if kind == 'diffmarker' else label_name(mark['name'])
            if name != mark['name']:
                raise ProjectError('网络名首尾不能有空格')
            if kind in ('connector', 'port'):
                lookup(mark['direction'], schematic.CONNECTOR_DIRECTIONS, '网络端口样式')
            if kind == 'power':
                lookup(mark['style'], network_marks.POWER_STYLES, '电源标识样式')
            if 'rotation' in mark:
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
        if not fragment and (related := schematic_graphics.sheet_link(graphic)) and related not in pages:
            raise ProjectError(f'找不到关联图页 {related}')
    for table in array(sheet['tables'], '表格列表'):
        if schematic_table.normalized(table) != table:
            raise ProjectError('表格数据未规范化，请用 table 操作保存')
    for short in array(sheet['shorts'], '短接符列表'):
        if wire_markers.short_record(short) != short:
            raise ProjectError('短接符坐标未规范化')
    for mask in array(sheet['mask_regions'], '屏蔽区域列表'):
        if schematic_masks.normalized(mask) != mask:
            raise ProjectError('屏蔽区域数据未规范化，请用 mask 操作保存')
    for kind in ('wires', *schematic.ANCHOR_COLLECTIONS.values(), 'texts', 'graphics', 'tables', 'shorts', 'mask_regions'):
        unique([item['id'] for item in sheet[kind]], '图页内对象 ID')
    validate_buses(sheet)


def validate_diagram(diagram, catalog, *, fragment=False):
    mapping(diagram, '原理图', ('sheets', 'global_labels'), (references.COUNTER, *DIAGRAM_NET_FIELDS, *netgroups.FIELDS, 'module_layouts'))
    if type(diagram['global_labels']) is not bool:
        raise ProjectError('global_labels 必须是布尔值')
    lookup(diagram.get('wire_mode', 'strict'), network_marks.WIRE_MODES, '导线多网络模式')
    network_marks.validate_pairs(diagram.get('diff_pairs', []))
    for kind, (field, *_) in netgroups.KINDS.items():
        netgroups.validate(diagram.get(field, []), kind)
    if 'pcb_widths' in diagram:
        network_marks.widths(diagram['pcb_widths'])
    if 'shield_style' in diagram and schematic_masks.shield_style(diagram['shield_style']) != diagram['shield_style']:
        raise ProjectError('元件屏蔽样式未规范化')
    aliases = diagram.get('resolved_nets', {})
    if not isinstance(aliases, dict):
        raise ProjectError('已合并网络必须是对象')
    for old, new in aliases.items():
        if title(old, '原网络名') != old or title(new, '最终网络名') != new or old == new:
            raise ProjectError('已合并的网络名无效')
    sheets = array(diagram['sheets'], '图页列表')
    if not sheets:
        raise ProjectError('原理图至少保留一个图页')
    pages = validate_hierarchy(sheets)
    for sheet in sheets:
        validate_sheet(sheet, catalog, pages, fragment=fragment)
    unique([sheet['name'].casefold() for sheet in sheets], '图页名称')
    unique([part['ref'] for part in schematic.all_parts(diagram)], '工程元件位号')
    return pages


def component_value(value):
    if not isinstance(value, str) or len(value) > 120 or any(not char.isprintable() for char in value):
        raise ProjectError('元件值必须是最长 120 字符的单行文字')
    return value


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


def require_pad_unlocked(item):
    if item.get('locked', False):
        label = '测试点' if item.get('testpoint') else '焊盘'
        raise ProjectError(f'{label} {item["number"]} 已锁定，请先解锁')


def validate(project, catalog=None):
    mapping(project, '工程', ('format', 'name', 'revision', 'schematic', 'pcb', 'library'))
    if type(project['format']) is not int or project['format'] != FORMAT:
        raise ProjectError(f'不支持的工程格式 {project["format"]}')
    if type(project['revision']) is not int or project['revision'] < 0:
        raise ProjectError('revision 必须是非负整数')
    title(project['name'], '工程名称')
    catalog = library.validate(project['library']) if catalog is None else catalog
    diagram = project['schematic']
    pages = validate_diagram(diagram, catalog)
    part_ids = [identifier(item.get(references.UID), '原理图元件 ID') for item in schematic.all_parts(diagram)]
    unique(part_ids, '原理图元件 ID')
    place_ids = validate_layout(project['pcb'], catalog)
    counter = diagram.get(references.COUNTER)
    if type(counter) is not int or not references.next_serial((*part_ids, *place_ids)) <= counter <= 10**12:
        raise ProjectError('下一个元件 ID 的编号无效')
    if 'module_layouts' in diagram:
        from . import reuse

        reuse.validate_layouts(diagram['module_layouts'], pages, catalog)
    return project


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


def arrange(footprint, layout, occupied, outer, cutouts, keepouts, catalog, *, side='top'):
    left, top, right, bottom = outer.bounds
    layers = board.copper_layers(layout)
    template = {'footprint': footprint, 'at': (0, 0), 'rotation': 0, 'side': side}
    local_left, local_top, local_right, local_bottom = board.footprint_bounds(template, catalog, layers)
    edge = layout['rules']['edge_clearance'] + 0.75
    separation = layout['rules']['clearance'] + 0.75
    start_x, start_y = left + edge - local_left, top + edge - local_top
    end_x, end_y = right - edge - local_right, bottom - edge - local_bottom

    def free(at):
        place = {**template, 'at': at}
        bounds = board.footprint_bounds(place, catalog, layers)
        if not all(bounds[2] + separation <= old[0] or old[2] + separation <= bounds[0]
                   or bounds[3] + separation <= old[1] or old[3] + separation <= bounds[1] for old in occupied):
            return False
        margin = max(edge - 0.25, 0.01)
        candidate = profile.Boundary(profile.rectangle((bounds[0] - margin, bounds[1] - margin, bounds[2] + margin, bounds[3] + margin)))
        return (outer.encloses(candidate) and not any(hole.overlaps(candidate) for hole in cutouts)
                and not keepouts.placement(place, layers))

    columns = max(0, min(120, 1 + int((end_x - start_x) // 5)))
    rows = max(0, min(120, 1 + int((end_y - start_y) // 5)))
    for row in range(rows):
        for column in range(columns):
            at = [round(start_x + column * 5, 6), round(start_y + row * 5, 6)]
            if free(at):
                return at
    outer_x = max(right, max((bounds[2] for bounds in occupied), default=right)) + separation - local_left
    return [round(outer_x, 6), round(start_y, 6)]


def allowed_net_changes(layout, renames, merges=None):
    merges = {old: new for old, new in (merges or {}).items() if old not in layout['local_nets'] and new not in layout['local_nets']}
    renames = {old: new for old, new in renames.items() if old not in layout['local_nets'] and old not in merges}
    return renames, merges


def reassign_net_references(layout, renames, nets, *, update_copper=True, merges=None):
    renames, merges = allowed_net_changes(layout, renames, merges)
    renamed = {**renames, **merges}
    if update_copper and renamed:
        conductors = copper_records(layout)
        unaffected = {item['net'] for item in conductors} - renamed.keys()
        if collisions := unaffected & set(renames.values()):
            raise ProjectError(f'PCB 有旧铜对象使用网络 {min(collisions)}，请先处理旧走线、过孔、铺铜或焊盘')
        for conductor in conductors:
            conductor['net'] = renamed.get(conductor['net'], conductor['net'])
    names = dict.fromkeys([*(net['name'] for net in nets), *layout['local_nets']])
    for field in netgroups.FIELDS:
        if field in layout:
            layout[field] = netgroups.remapped(layout[field], names, renames, merges)
    for pair in layout.get('diff_pairs', []):
        if 'source' not in pair:
            positive, negative = (renamed.get(pair[key], pair[key]) for key in ('positive', 'negative'))
            if positive != negative:
                pair.update(positive=positive, negative=negative)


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
    groups = [group for field in netgroups.FIELDS for group in layout.get(field, ()) if name in group['nets']]
    if action == 'remove':
        if not synced and (conductors or groups or any(name in network_marks.pair_nets(pair) for pair in layout.get('diff_pairs', []))):
            raise ProjectError(f'网络 {name} 仍在使用，请先更改铜对象、网络类、等长网络组或差分对')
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
    for pair in layout.get('diff_pairs', []):
        for key in ('positive', 'negative'):
            if pair[key] == name and pair['negative' if key == 'positive' else 'positive'] != target:
                pair[key] = target


def change_copper_region(layout, kind, action, data):
    if kind == 'pour':
        collection, field, prefix = layout['pours'], '铺铜', 'Pour'
        defaults = {**POUR_DEFAULTS, 'layer': 'F.Cu'}
        if data.get('net') is not None:
            data['net'] = title(data['net'], '网络名')
            if data['net'] not in board.net_names(layout):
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
    'part.add': (('symbol', 'at'), ('ref', 'value', 'footprint', 'rotation', references.PENDING, *schematic_masks.PART_FIELDS, netgroups.SIDE_FIELD)),
    'part.update': (('ref',), ('at', 'value', 'footprint', 'rotation', *schematic_masks.PART_FIELDS, netgroups.SIDE_FIELD)),
    'part.remove': (('ref',), ()),
    'part.shield': (('refs', *schematic_masks.PART_FIELDS), ()),
    'part.testpoint': (('anchor',), ('ref', 'value', 'rotation', *schematic_masks.PART_FIELDS, netgroups.SIDE_FIELD)),
    'wire.add': (('points',), ('id',)), 'wire.remove': (('id',), ()),
    'wire.name': (('id', 'name'), ()), 'network.merge': (('kind', 'id', 'name'), ()),
    'junction.add': (('at',), ()),
    'short.add': (('at',), ('id', 'rotation')), 'short.insert': (('wire', 'segment', 'at'), ('id',)),
    'short.update': (('id',), ('at', 'rotation')), 'short.remove': (('id',), ()),
    'label.add': (('name', 'anchor'), ('id',)), 'label.update': (('id', 'name'), ()), 'label.remove': (('id',), ()),
    'connector.add': (('name', 'anchor'), ('id', 'direction', 'rotation')),
    'connector.update': (('id',), ('name', 'anchor', 'direction', 'rotation')), 'connector.remove': (('id',), ()),
    'port.add': (('name', 'anchor'), ('id', 'direction', 'rotation')),
    'port.update': (('id',), ('name', 'anchor', 'direction', 'rotation')), 'port.remove': (('id',), ()),
    'power.add': (('anchor',), ('id', 'style', 'name', 'rotation')),
    'power.update': (('id',), ('anchor', 'style', 'name', 'rotation')), 'power.remove': (('id',), ()),
    'diffmarker.add': (('anchor',), ('id', 'name', 'rotation')),
    'diffmarker.update': (('id',), ('anchor', 'name', 'rotation')), 'diffmarker.remove': (('id',), ()),
    'mask.add': (('points',), ('id', *schematic_masks.DEFAULTS)),
    'mask.update': (('id',), ('points', *schematic_masks.DEFAULTS)), 'mask.remove': (('id',), ()),
    'bus.add': (('name', 'points'), ('id',)), 'bus.update': (('id',), ('name', 'points')), 'bus.remove': (('id',), ()),
    'busentry.add': (('bus', 'member', 'at', 'anchor'), ('id',)),
    'busentry.update': (('id',), ('member', 'at', 'anchor')), 'busentry.remove': (('id',), ()),
    'bus.fanout': (('id', 'segment'), ('at', 'name', 'members', 'spacing', 'length', 'side', 'reverse', 'skip_existing')),
    'block.add': (('child', 'at'), ('id', 'copy')), 'block.update': (('id', 'at'), ()), 'block.remove': (('id',), ()),
    'noconnect.set': (('ref', 'pin', 'enabled'), ()),
    'text.add': (('text', 'at'), ('id', 'size', 'rotation')),
    'text.update': (('id',), ('text', 'at', 'size', 'rotation')), 'text.remove': (('id',), ()),
    'graphic.add': (('type', 'points'), ('id', 'data', *schematic_graphics.DEFAULTS, *schematic_graphics.SIGNAL_FIELDS)),
    'graphic.update': (('id',), ('points', 'data', *schematic_graphics.DEFAULTS, *schematic_graphics.SIGNAL_FIELDS)), 'graphic.remove': (('id',), ()),
    **schematic_table.OPERATIONS,
}


OPERATIONS = {
    'project.rename': (('name',), ()),
    'sheet.add': ((), ('id', 'name')), 'sheet.update': (('id',), ('name', 'index')), 'sheet.remove': (('id',), ()),
    'module.new': (('name', 'at'), ('sheet',)),
    'module.place': (('module', 'at'), ('sheet',)), 'module.layout': (('root', 'at'), ()),
    'schematic.settings': ((), ('global_labels', 'wire_mode', 'shield_style')),
    'schematic.pcb_widths': (('widths',), ()),
    'diffpair.set': (('view', 'pairs'), ()),
    **{f'{kind}.set': (('view', 'groups'), ()) for kind in netgroups.KINDS},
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
    'sync.apply': (('target', 'preview', 'changes'), ('update_track_nets', 'include_rules')),
    'pcb.sync': ((), ('include_rules',)), 'pcb.outline': (('outline',), ()), 'pcb.rules': (('rules',), ()),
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
    'testpoint.add': (('at',), ('id', 'number', 'net', 'connection', 'side', *testpoints.GEOMETRY, 'locked')),
    'testpoint.update': (('id',), ('at', 'number', 'net', 'connection', 'side', *testpoints.GEOMETRY, 'locked')),
    'testpoint.remove': (('id',), ()),
    'testpoint.generate': (testpoints.REQUIRED, testpoints.OPTIONAL),
    **route_edit.PLANNERS,
    'track.add': (('net', 'layer', 'points'), ('id', 'width')),
    'track.update': (('id',), ('width', 'layer', 'net', 'points')), 'track.remove': (('id',), ()),
    'via.add': (('net', 'at'), ('id', 'diameter', 'drill', 'span')),
    'via.update': (('id',), ('at', 'diameter', 'drill', 'net', 'span')), 'via.remove': (('id',), ()),
}


def remap_anchors(sheet, replace):
    for wire in sheet['wires']:
        wire['points'] = [replace(item) for item in wire['points']]
    for collection in schematic.ANCHOR_COLLECTIONS.values():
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


def copy_block_tree(diagram, source, pages, catalog, *, link_ids=None, part_ids=None, reserved=(), keep_templates=False):
    sheets = diagram['sheets']
    reserved_parts = [*schematic.all_parts(diagram), *reserved]
    if keep_templates and part_ids is None:
        part_ids = {}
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
            original_uid = part.get(references.UID)
            part[references.UID] = references.new_uid(diagram)
            if part_ids is not None:
                part_ids[original_uid] = part[references.UID]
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
    remapped = {original: copy['id'] for original, copy in copies.items()}
    if link_ids is None:
        available = {sheet['id'] for sheet in sheets}
        for page in copies.values():
            for item in page['graphics']:
                schematic_graphics.remap_link(item, remapped, available)
    else:
        link_ids.update(remapped)
    if keep_templates and diagram.get('module_layouts'):
        from . import reuse

        reuse.copy_layouts(diagram, remapped, part_ids)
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

    if kind == 'wire.name':
        wire = find(sheet['wires'], 'id', data['id'])
        name = label_name(data['name'])
        details = {}
        schematic.analyze(diagram, catalog=catalog, wire_data=details)
        names = details['wire_names'][sheet['id']]
        if wire['id'] not in names:
            raise ProjectError('导线已被屏蔽，请先收起屏蔽区域再改名')
        if name not in names[wire['id']]:
            marks = sheet['labels']
            marks.append({'id': next_id(marks, 'L'), 'name': name, 'anchor': deepcopy(wire['points'][0])})
        return
    if kind == 'network.merge':
        resolve_network(diagram, sheet['id'], data, catalog)
        return
    if entity == 'junction' or kind == 'short.insert':
        positions, wires, marks = schematic.sheet_geometry(sheet, catalog, pages)
        occupied = schematic.electrical_points(sheet, positions, marks)
        at = point(data['at'], '导线标识坐标')
        if entity == 'junction':
            wire_markers.connect(sheet, wires, occupied, at)
        else:
            insert_short(sheet, wires, occupied, data, at)
        return
    if entity == 'short':
        items = sheet['shorts']
        if action == 'add':
            items.append(wire_markers.short_record({'id': next_id(items, 'Short'), 'rotation': 0, **data}))
        else:
            item = find(items, 'id', data['id'])
            if action == 'remove':
                items.remove(item)
            else:
                item.update(wire_markers.short_record({**item, **data}))
        return
    if entity in ('bus', 'busentry'):
        change_bus(sheet, entity, action, data)
        return
    if entity == 'table':
        items = sheet['tables']
        if action == 'add':
            items.append(schematic_table.create(next_id(items, 'Table'), data))
        else:
            item = find(items, 'id', data['id'])
            if action == 'remove':
                items.remove(item)
            else:
                items[items.index(item)] = schematic_table.change(item, action, data)
        return
    if entity == 'mask':
        items = sheet['mask_regions']
        if action == 'add':
            items.append(schematic_masks.normalized({'id': next_id(items, 'Mask'), **data}))
        else:
            item = find(items, 'id', data['id'])
            if action == 'remove':
                items.remove(item)
            else:
                items[items.index(item)] = schematic_masks.normalized({**item, **data})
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
                items[items.index(item)] = schematic_graphics.normalized({**item, **data})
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
                data['child'] = copy_block_tree(diagram, child, pages, catalog, keep_templates=True)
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
        if action == 'shield':
            options = schematic_masks.preferences(data)
            refs = [identifier(ref, '待屏蔽元件位号') for ref in array(data['refs'], '待屏蔽元件列表')]
            unique(refs, '待屏蔽元件位号')
            if not refs:
                raise ProjectError('请先选择待屏蔽的元件')
            for ref in refs:
                find(sheet['parts'], 'ref', ref).update(options)
            return
        if action == 'testpoint':
            positions, wires, marks = schematic.sheet_geometry(sheet, catalog, pages)
            target = schematic.anchor_at(positions, anchor(data.pop('anchor'), positions))
            occupied = schematic.electrical_points(sheet, positions, marks)
            if wire_markers.crossing(wires, occupied, target, wire_markers.TOLERANCE) is not None:
                raise ProjectError('此处是未连接的导线交叉点，请把测试点移到其中一条线上')
            rotation = angle(data.get('rotation', 0))
            data.update(symbol=schematic.PROBE_SYMBOL, at=schematic.testpoint_origin(target, rotation, catalog), rotation=rotation)
            action = 'add'
        if action == 'add':
            symbol = lookup(data['symbol'], catalog.symbols, '器件')
            if data.get(netgroups.SIDE_FIELD) is None:
                data.pop(netgroups.SIDE_FIELD, None)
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
            if netgroups.SIDE_FIELD in data and data[netgroups.SIDE_FIELD] is None:
                part.pop(netgroups.SIDE_FIELD, None)
                del data[netgroups.SIDE_FIELD]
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
                          'connector': ('connectors', 'Link'), 'port': ('ports', 'Port'), 'text': ('texts', 'Text'),
                          'power': ('power_flags', 'Power'), 'diffmarker': ('diff_markers', 'Diff')}[entity]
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
    elif entity in schematic.ANCHOR_COLLECTIONS:
        if 'name' in data:
            data['name'] = network_marks.caption(data['name']) if entity == 'diffmarker' else label_name(data['name'])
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
        if entity == 'power':
            style = data.get('style', 'vcc')
            defaults = {'style': style, 'name': lookup(style, network_marks.POWER_STYLES, '电源标识样式')[1], 'rotation': 0}
        elif entity == 'diffmarker':
            defaults = {'name': '', 'rotation': 0}
        if entity == 'port':
            defaults['slot'] = sheet['next_port_slot']
            sheet['next_port_slot'] += 1
        items.append({'id': next_id(items, prefix), **defaults, **data})


def resolve_network(diagram, sheet_id, data, catalog):
    details = {}
    schematic.analyze(diagram, catalog=catalog, wire_data=details)
    key = (sheet_id, data['kind'], data['id'])
    conflict = next((conflict for conflict in details['conflicts']
                     if any((mark['sheet'], mark['kind'], mark['id']) == key for mark in conflict['marks'])), None)
    if conflict is None:
        raise ProjectError('网络连接已变化，请重新选择要合并的网络')
    name = label_name(data['name'])
    if name not in conflict['allowed']:
        raise ProjectError('请选择列表里可用的网络名，总线成员不能直接改名')
    pages = {sheet['id']: sheet for sheet in diagram['sheets']}
    changed = set()
    for mark in conflict['marks']:
        if mark['name'] != name:
            items = pages[mark['sheet']][schematic.MARK_COLLECTIONS[mark['kind']]]
            find(items, 'id', mark['id'])['name'] = name
            changed.add(mark['net'])
    membership = {}
    schematic.analyze(diagram, membership, catalog)
    final = membership[sheet_id][data['kind']].get(data['id'])
    if final:
        previously = diagram.get('resolved_nets', {})
        updated = {old: (final if target in changed else target) for old, target in previously.items()}
        updated.update((old, final) for old in changed)
        diagram['resolved_nets'] = {old: target for old, target in updated.items() if old != target}


def insert_short(sheet, wires, occupied, data, at):
    identity, index = identifier(data['wire'], '导线 ID'), data['segment']
    short, start, end = wire_markers.inline_short(wires, occupied, identity, index, at)
    wire = find(sheet['wires'], 'id', identity)
    path = wires[identity]
    left, right = wire['points'][:index + 1], wire['points'][index + 1:]
    if path[index] != start:
        left.append(list(start))
    if path[index + 1] != end:
        right.insert(0, list(end))
    sections = [side for side in (left, right) if len(side) > 1]
    if sections:
        wire['points'] = sections[0]
        if len(sections) == 2:
            items = sheet['wires']
            items.insert(items.index(wire) + 1, {'id': next_id(items, 'W'), 'points': sections[1]})
    else:
        sheet['wires'].remove(wire)
    short_items = sheet['shorts']
    short_items.append(wire_markers.short_record({'id': data.get('id', next_id(short_items, 'Short')), **short}))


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


def change_pad(layout, action, data, catalog, *, is_testpoint=False):
    items = layout['pads']
    if action == 'add':
        defaults = {**PAD_DEFAULTS, 'drill': 0} if data.get('shape') == pad_outline.SHAPE else PAD_DEFAULTS
        if is_testpoint:
            serial = data['number'] if 'number' in data else next(testpoints.numbers(items))
            defaults = {**testpoints.DEFAULTS, 'testpoint': True, 'net': None, 'number': serial}
        item = normalize_pad({'id': next_id(items, 'TPad' if is_testpoint else 'Pad'), **defaults, **data})
        if 'net' not in data:
            pad = library.make_pad(item)
            nets = board.nets_at(layout, pad.at, board.pad_layers(pad, board.copper_layers(layout)), catalog)
            if len(nets) == 1:
                item['net'] = next(iter(nets))
    else:
        previous = find(items, 'id', data['id'])
        if is_testpoint and not previous.get('testpoint'):
            raise ProjectError(f'{previous["id"]} 不是测试点')
        if action == 'remove':
            require_pad_unlocked(previous)
            items.remove(previous)
            return
        raw = {**previous, **data}
        if previous['shape'] == pad_outline.SHAPE and raw['shape'] != pad_outline.SHAPE and 'outline' not in data:
            raw.pop('outline')
        if 'layer_shapes' in previous and 'layer_shapes' not in data:
            if raw['drill'] == 0:
                raw.pop('layer_shapes')
                raw.pop('slot', None)
            elif previous['layer_shapes'].get('F.Cu') is not None and any(key in data for key in library.PAD_DIMENSIONS):
                raise ProjectError('请通过 layer_shapes 修改分层尺寸，或设为 null 后修改通用尺寸')
        item = normalize_pad(raw)
        if item.get('locked', False) and any(previous.get(key) != item.get(key)
                                             for key in library.PAD_LOCKED_FIELDS):
            require_pad_unlocked(previous)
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
        require_pad_unlocked(item)
        if not item['drill']:
            item['side'] = board.opposite(item['side'])
        if item.get('rotation'):
            item['rotation'] = round(360 - item['rotation'], 6)
        if 'outline' in item:
            item['outline'] = [[-at_x, at_y] for at_x, at_y in item['outline']]
        if 'layer_shapes' in item:
            stack = board.copper_layers(layout)
            profiles = library.pad_layer_profiles(item, stack)
            profiles.update({layer: profiles[other] for layer, other in zip(stack, reversed(stack))})
            updated = normalize_pad({**item, 'layer_shapes': profiles})
            item.clear()
            item.update(updated)
        return
    collection, _, _, _ = lookup(kind, SILK_FIELDS, '可翻面对象类型')
    item = find(layout[collection], 'id', identity)
    item['layer'] = board.opposite(item['layer'])
    if kind == 'silkline':
        anchor_x = item['points'][0][0]
        item['points'] = [point((2 * anchor_x - at_x, at_y), '丝印折线坐标') for at_x, at_y in item['points']]


def set_net_groups(document, kind, data, catalog):
    field, label, _, _ = netgroups.KINDS[kind]
    section = lookup(data['view'], {'schematic': document['schematic'], 'pcb': document['pcb']}, f'{label}所在编辑器')
    groups = section.get(field, ())
    retained = [group for group in groups if 'source' in group]
    manual = [netgroups.record(group, kind) for group in array(data['groups'], f'{label}列表')]
    if section is document['schematic']:
        names = {net['name'] for net in schematic.analyze(section, catalog=catalog)[0]}
        existing = {group['id']: set(group['nets']) for group in groups}
        for group in manual:
            if missing := set(group['nets']) - existing.get(group['id'], set()) - names:
                raise ProjectError(f'{label} {group["name"]} 找不到网络 {"、".join(sorted(missing))}')
    updated = [*retained, *manual]
    if updated or field in section:
        section[field] = updated


def change_pcb_netclass(layout, action, data):
    classes = layout['net_classes']
    if action == 'add':
        group = {'id': next_id(classes, 'Class'), 'nets': [], 'clearance': layout['rules']['clearance'],
                 'track_width': layout['rules']['track_width'], 'via_diameter': board.DEFAULT_VIA['diameter'],
                 'via_drill': board.DEFAULT_VIA['drill'], **data}
        classes.append(netgroups.record(group, 'netclass'))
        return
    group = find(classes, 'id', data['id'])
    if 'source' in group:
        raise ProjectError('请在原理图编辑这个网络类，再同步到 PCB')
    if action == 'update':
        group.update(netgroups.record({**group, **data}, 'netclass'))
    else:
        classes.remove(group)


def changes_schematic_nets(kind, data):
    if kind.split('.')[0] in ('wire', 'network', 'junction', 'short', 'label', 'connector', 'port', 'power',
                              'bus', 'busentry', 'block', 'mask', 'sheet', 'selection', 'library', 'designator'):
        return True
    if kind in ('part.add', 'part.remove', 'part.testpoint', 'schematic.settings', 'search.replace', 'module.new', 'module.place'):
        return True
    if kind == 'part.update':
        return bool(data.keys() & {'at', 'rotation'})
    return kind == 'sync.apply' and data['target'] == 'schematic'


def plan_routing(layout, operation, catalog):
    context = routing.CopperCheck(layout, catalog)
    return context.verify(route_edit.preview(operation, context)), context


def apply_route_plan(layout, plan):
    def available(records, prefix):
        used = {item['id'] for item in records}
        index = 1
        while True:
            identity = f'{prefix}{index}'
            if identity not in used:
                yield identity
            index += 1

    track_ids, via_ids = (available(layout[field], prefix) for field, prefix in (('tracks', 'T'), ('vias', 'V')))
    changed = {track['id']: track for track in plan.tracks if 'id' in track}
    updated = []
    for track in layout['tracks']:
        identity = track['id']
        if identity in plan.cuts:
            for index, path in enumerate(plan.cuts[identity]):
                updated.append({**track, 'id': next(track_ids) if index else identity, 'points': path})
        else:
            updated.append(changed.get(identity, track))
    updated.extend({'id': next(track_ids), **track} for track in plan.tracks if 'id' not in track)
    gone = set(plan.removed_vias)
    layout['tracks'] = updated
    layout['vias'] = [*(via for via in layout['vias'] if via['id'] not in gone),
                      *({'id': next(via_ids), **via} for via in plan.vias)]


def apply(project, operations, *, reports=None):
    from . import exchange, fragments, reuse, search

    result = deepcopy(project)
    diagram, layout = result['schematic'], result['pcb']
    catalog = library.Catalog(result['library'])
    sheets = diagram['sheets']
    generated_reports = []
    previous_pins = None
    for index, operation in enumerate(array(operations, 'ops'), 1):
        try:
            if not isinstance(operation, dict):
                raise ProjectError('操作必须是对象')
            kind = operation.get('op')
            required, optional = lookup(kind, OPERATIONS, '操作')
            mapping(operation, kind, ('op', *required), optional)
            data = {key: deepcopy(value) for key, value in operation.items() if key != 'op'}
            entity, action = kind.rsplit('.', 1)
            group_edit = entity in netgroups.KINDS and action == 'set'
            if previous_pins is not None and (group_edit or kind in ('pcb.sync', 'sync.apply')):
                exchange.follow_schematic_groups(diagram, catalog, previous_pins)
                previous_pins = None
            if previous_pins is None and changes_schematic_nets(kind, data) and any(
                    group['nets'] for field in netgroups.FIELDS for group in diagram.get(field, ())):
                previous_pins = exchange.schematic_network_state(diagram, catalog)[0]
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
                if 'module_layouts' in diagram:
                    diagram['module_layouts'] = [item for item in diagram['module_layouts'] if item['root'] != data['id']]
                for page in sheets:
                    for item in page['graphics']:
                        if schematic_graphics.sheet_link(item) == data['id']:
                            del item['link']
            elif kind == 'schematic.settings':
                if 'shield_style' in data:
                    data['shield_style'] = schematic_masks.shield_style(data['shield_style'])
                diagram.update(data)
            elif kind == 'schematic.pcb_widths':
                if data['widths'] is None:
                    diagram.pop('pcb_widths', None)
                else:
                    diagram['pcb_widths'] = network_marks.widths(data['widths'])
            elif kind == 'diffpair.set':
                section = lookup(data['view'], {'schematic': diagram, 'pcb': layout}, '差分对所在编辑器')
                names = (board.net_names(layout) if section is layout else
                         {net['name'] for net in schematic.analyze(diagram, catalog=catalog)[0]})
                retained = [pair for pair in section.get('diff_pairs', []) if 'source' in pair]
                existing = {pair['id']: pair for pair in section.get('diff_pairs', [])}
                manual = [network_marks.pair_record(pair) for pair in array(data['pairs'], '差分对列表')]
                network_marks.validate_pairs([pair for pair in manual if pair != existing.get(pair['id'])], names)
                section['diff_pairs'] = [*retained, *manual]
            elif group_edit:
                set_net_groups(result, entity, data, catalog)
            elif kind == 'module.new':
                reuse.new(result, data)
            elif kind == 'module.place':
                catalog, report = reuse.place(result, data)
                if reports is not None:
                    generated_reports.append({'op': kind, **report})
            elif kind == 'module.layout':
                report = reuse.apply_layout(result, data, catalog)
                if reports is not None:
                    generated_reports.append({'op': kind, **report})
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
                exchange.Transfer(result, 'pcb', catalog, include_rules=data.get('include_rules', False)).apply()
            elif kind == 'sync.apply':
                exchange.apply(result, data, catalog)
            elif kind == 'pcb.outline':
                layout['outline'] = shape(data['outline'], '板框', 1, legacy=True)
            elif kind == 'pcb.stackup':
                previous = board.copper_layers(layout)
                layout['stackup'] = set_stackup(layout, data)
                current = board.copper_layers(layout)
                if current != previous:
                    known = tuple(dict.fromkeys((*previous, *current)))
                    for pad in layout['pads']:
                        if 'layer_shapes' in pad:
                            pad['layer_shapes'] = library.pad_layer_profiles(pad, known)
                    changed = False
                    for footprint in result['library']['footprint']:
                        for pad in footprint['pads']:
                            if 'layer_shapes' in pad:
                                pad['layer_shapes'] = library.pad_layer_profiles(pad, known)
                                changed = True
                    if changed:
                        catalog = library.validate(result['library'])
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
            elif entity == 'netclass':
                change_pcb_netclass(layout, action, data)
            elif kind == 'pcb.rules':
                mapping(data['rules'], '设计规则', (), (*board.DEFAULT_RULES, *board.OPTIONAL_RULES))
                for key, value in data['rules'].items():
                    if value is None and key in board.OPTIONAL_RULES:
                        layout['rules'].pop(key, None)
                    else:
                        layout['rules'][key] = value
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
            elif kind == 'testpoint.generate':
                report = testpoints.plan(layout, data, catalog)
                removed = {item['id'] for item in report['removed']}
                layout['pads'] = [item for item in layout['pads'] if item['id'] not in removed] + report['added']
                if reports is not None:
                    generated_reports.append(deepcopy({'op': kind, **report}))
            elif kind.startswith('testpoint.'):
                change_pad(layout, kind.split('.')[-1], data, catalog, is_testpoint=True)
            elif entity == 'route':
                plan, context = plan_routing(layout, operation, catalog)
                additions = plan.additions(context.tracks)
                apply_route_plan(layout, plan)
                if reports is not None:
                    generated_reports.append({'op': kind, 'mode': plan.mode, 'added_lengths': additions, 'tracks': len(plan.tracks),
                                              'vias': len(plan.vias), 'changed_tracks': [item['id'] for item in plan.tracks if 'id' in item],
                                              **plan.changes()})
            elif kind in ('track.add', 'track.update', 'via.add', 'via.update'):
                collection, prefix = (layout['tracks'], 'T') if kind.startswith('track') else (layout['vias'], 'V')
                if 'net' in data:
                    data['net'] = title(data['net'], '网络名')
                    if data['net'] not in board.net_names(layout):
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
                    'pcb.remove': (layout['placements'], 'ref'), 'track.remove': (layout['tracks'], 'id'), 'via.remove': (layout['vias'], 'id'),
                }[kind]
                collection.remove(find(collection, field, data[field]))
            validate(result, catalog)
        except ProjectError as error:
            raise ProjectError(f'第 {index} 条操作：{error}') from error
    if previous_pins is not None:
        exchange.follow_schematic_groups(diagram, catalog, previous_pins)
    if reports is not None:
        reports.extend(generated_reports)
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
    parts = schematic.active_parts(project['schematic'], catalog, purpose='to_pcb')
    issues, airwires = board.analyze(project['pcb'], schematic.pcb_nets(nets, parts), fills, catalog)
    if not references.synchronized(parts, project['pcb']['placements']):
        issues.insert(0, {'severity': 'error', 'code': 'placements-outdated', 'message': '原理图与 PCB 的元件不一致，请在「设计」里同步变更'})
    if any(issue['severity'] == 'error' for issue in sheet_issues):
        issues.insert(0, {'severity': 'error', 'code': 'schematic-errors', 'message': '原理图存在电气错误，请先修正后更新 PCB'})
    issues.extend({'severity': 'warning', 'code': 'reference-unassigned', 'message': f'{references.display(place)} 尚未分配位号',
                   'object': ['placement', place['ref']], 'at': place['at']}
                  for place in project['pcb']['placements'] if references.PENDING in place)
    return issues, airwires
