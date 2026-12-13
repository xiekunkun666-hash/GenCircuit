from copy import deepcopy
from math import dist

from . import arrange, arraying, board, library, profile, project, references, schematic, schematic_graphics, schematic_masks, testpoints
from .validation import ProjectError, angle, array, identifier, lookup, mapping, number, point, title


FORMAT = 1
MIME = 'application/x-gencircuit-selection+json'
CLIPBOARD_LIMIT = 32 * 1024 * 1024
SHEET_OBJECTS = {'part': ('parts', 'ref', ''), 'wire': ('wires', 'id', 'W'), 'label': ('labels', 'id', 'L'),
                 'connector': ('connectors', 'id', 'Link'), 'port': ('ports', 'id', 'Port'),
                 'noconnect': ('no_connects', None, ''), 'text': ('texts', 'id', 'Text'),
                 'bus': ('buses', 'id', 'Bus'), 'busentry': ('bus_entries', 'id', 'Entry'),
                 'block': ('blocks', 'id', 'Block'), 'graphic': ('graphics', 'id', 'Graphic'), 'table': ('tables', 'id', 'Table'),
                 'short': ('shorts', 'id', 'Short'), 'power': ('power_flags', 'id', 'Power'),
                 'diffmarker': ('diff_markers', 'id', 'Diff'),
                 'mask': ('mask_regions', 'id', 'Mask')}
BOARD_OBJECTS = {'placement': ('placements', 'ref', ''), 'track': ('tracks', 'id', 'T'), 'via': ('vias', 'id', 'V'),
                 'pad': ('pads', 'id', 'Pad'),
                 'cutout': ('cutouts', 'id', 'Cut'), 'pour': ('pours', 'id', 'Pour'), 'keepout': ('keepouts', 'id', 'Keepout'),
                 **{kind: (field, 'id', prefix) for kind, (field, prefix, _, _) in project.SILK_FIELDS.items()}}
BOARD_RECORDS = {'track': (('net', 'points', 'layer', 'width'), ()), 'via': (('net', 'at', 'diameter', 'drill', 'span'), ()),
                 'pad': (('net', 'connection', *library.PAD_GEOMETRY), (*library.PAD_EXTRAS, 'testpoint')),
                 'cutout': (('shape',), ()), 'pour': (('name', 'shape', 'layer', *project.POUR_CORE_DEFAULTS), project.pours.FILL_DEFAULTS),
                 'keepout': (('name', 'shape', *project.KEEPOUT_DEFAULTS), ()),
                 **{kind: (('layer', *fields, *defaults), ()) for kind, (_, _, fields, defaults) in project.SILK_FIELDS.items()}}
VIEWS = {'schematic': SHEET_OBJECTS, 'pcb': BOARD_OBJECTS}
LIBRARY_OBJECTS = {kind: {'graphics': 'id', terminal: 'number'} for kind, terminal in library.TERMINALS.items()}
CLIPBOARD_VIEWS = (*VIEWS, *LIBRARY_OBJECTS)
DESIGN_LIBRARY_PAIRS = {'schematic': 'symbol', 'pcb': 'footprint'}


def identity(kind, item, field):
    return f'{item["ref"]}.{item["pin"]}' if kind == 'noconnect' else item[field]


def entries(section, view):
    for kind, (collection, field, _) in VIEWS[view].items():
        for item in section[collection]:
            yield (kind, identity(kind, item, field)), item


def section_for(document, view, sheet_id=None):
    lookup(view, VIEWS, '编辑器类型')
    if view == 'pcb':
        if sheet_id is not None:
            raise ProjectError('PCB 选择不指定原理图页')
        return document['pcb']
    sheets = document['schematic']['sheets']
    return sheets[0] if sheet_id is None else project.find(sheets, 'id', identifier(sheet_id, '图页 ID'))


def targets(section, view, objects):
    pairs = set()
    for pair in array(objects, '选中对象'):
        kind, name = array(pair, '对象类型和 ID', 2)
        lookup(kind, VIEWS[view], '对象类型')
        pairs.add((kind, title(name, '对象 ID', 64)))
    found = {key: item for key, item in entries(section, view) if key in pairs}
    if missing := pairs - found.keys():
        kind, name = min(missing)
        raise ProjectError(f'找不到 {kind} {name}')
    if not found:
        raise ProjectError('请先选择对象')
    return found


def movable(view, keys):
    if view == 'pcb':
        return any(kind in BOARD_OBJECTS for kind, _ in keys)
    return any(kind not in ('busentry', 'noconnect') for kind, _ in keys)


def copyable(view, keys):
    return movable(view, keys) if view == 'schematic' else any(kind in BOARD_RECORDS for kind, _ in keys)


def partial_library(data, sheets):
    device_ids = {part['symbol'] for page in sheets for part in page['parts']}
    devices = [item for item in data['device'] if item['id'] in device_ids]
    symbols = {item['symbol'] for item in devices}
    footprints = {key for item in devices for key in (item['footprint'], *item['alternates'])}
    return {'device': devices, 'symbol': [item for item in data['symbol'] if item['id'] in symbols],
            'footprint': [item for item in data['footprint'] if item['id'] in footprints]}


def origin(points):
    coordinates = list(points)
    return [min(at[axis] for at in coordinates) for axis in (0, 1)]


def library_entries(entry, view):
    for group, field in LIBRARY_OBJECTS[view].items():
        for item in entry[group]:
            yield (group, item[field]), item


def capture_library(document, view, objects, entry_id):
    entry = project.find(document['library'][view], 'id', identifier(entry_id, '库条目 ID'))
    keys = set()
    for key in array(objects, '选中对象'):
        group, identity = array(key, '对象类别和 ID', 2)
        lookup(group, LIBRARY_OBJECTS[view], '库对象类别')
        keys.add((group, title(identity, '对象 ID', 32)))
    if not keys:
        raise ProjectError('请先选择库对象')
    selected = {key: item for key, item in library_entries(entry, view) if key in keys}
    if missing := keys - selected.keys():
        raise ProjectError(f'找不到库对象 {min(missing)[1]}')
    content, points = {group: [] for group in LIBRARY_OBJECTS[view]}, []
    for (group, _), item in selected.items():
        content[group].append(item)
        points.extend(library.graphic_points(item) if group == 'graphics' else [item['at']])
    return deepcopy({'format': FORMAT, 'view': view, 'origin': origin(points), 'objects': content})


def capture(document, view, objects, sheet_id=None, catalog=None, *, entry_id=None):
    if view in LIBRARY_OBJECTS:
        if sheet_id is not None:
            raise ProjectError('库对象不指定原理图页')
        return capture_library(document, view, objects, entry_id)
    if entry_id is not None:
        raise ProjectError('画布对象不指定库条目')
    section = section_for(document, view, sheet_id)
    selected = targets(section, view, objects)
    if not copyable(view, selected):
        raise ProjectError('请同时选择所属元件或总线' if view == 'schematic' else 'PCB 封装请从原理图复制后更新 PCB')
    if view == 'pcb':
        content, points = {kind: [] for kind in BOARD_RECORDS}, []
        for (kind, _), item in selected.items():
            if kind in content:
                content[kind].append(item)
                points.extend(item['points'] if 'points' in item else [item['at']] if 'at' in item else [profile.bounds(item['shape'])[:2]])
        return deepcopy({'format': FORMAT, 'view': view, 'origin': origin(points), 'objects': content})

    catalog = library.Catalog(document['library']) if catalog is None else catalog
    pages = {page['id']: page for page in document['schematic']['sheets']}
    pins = schematic.pin_positions(section, catalog=catalog, pages=pages)
    copied = schematic.new_sheet(section['id'], section['name'])
    copied['next_port_slot'] = section['next_port_slot']
    for key, item in entries(section, view):
        kind, _ = key
        include = (('part', item['ref']) in selected if kind == 'noconnect' else
                   ('bus', item['bus']) in selected if kind == 'busentry' else key in selected)
        if include:
            copied[SHEET_OBJECTS[kind][0]].append(deepcopy(item))

    def detach(target):
        if isinstance(target, dict):
            kind = 'part' if 'pin' in target else 'block'
            key = target['pin' if kind == 'part' else 'block'][0]
            if (kind, key) not in selected:
                return list(schematic.anchor_at(pins, target))
        return target

    project.remap_anchors(copied, detach)
    children = []
    queue = [block['child'] for block in copied['blocks']]
    for key in queue:
        page = pages[key]
        children.append(page)
        queue.extend(block['child'] for block in page['blocks'])
    geometry = [at for wire in copied['wires'] for at in schematic.wire_points(pins, wire)]
    geometry.extend(schematic.anchor_at(pins, mark['anchor']) for name in schematic.ANCHOR_COLLECTIONS.values() for mark in copied[name])
    geometry.extend(item['at'] for field in ('parts', 'blocks', 'texts', 'bus_entries', 'tables', 'shorts') for item in copied[field])
    geometry.extend(at for field in ('buses', 'graphics', 'mask_regions') for item in copied[field] for at in item['points'])
    children = deepcopy(children)
    for page in (copied, *children):
        for part in page['parts']:
            part.pop(references.UID, None)
    data = partial_library(document['library'], [copied, *children])
    return {'format': FORMAT, 'view': view, 'origin': origin(geometry), 'root': copied,
            'sheets': children, 'library': deepcopy(data)}


def upgrade_sheet(sheet):
    return {'tables': [], 'shorts': [], 'power_flags': [], 'diff_markers': [], 'mask_regions': [], **sheet} if isinstance(sheet, dict) else sheet


def read(fragment):
    mapping(fragment, '对象剪贴板', ('format', 'view', 'origin'), ('root', 'sheets', 'library', 'objects'))
    if type(fragment['format']) is not int or fragment['format'] != FORMAT:
        raise ProjectError('不支持的对象剪贴板格式')
    view = fragment['view']
    lookup(view, dict.fromkeys(CLIPBOARD_VIEWS), '剪贴板类型')
    point(fragment['origin'], '粘贴基准点')
    base = ('format', 'view', 'origin')
    if view in LIBRARY_OBJECTS:
        mapping(fragment, '库对象剪贴板', (*base, 'objects'))
        content = mapping(fragment['objects'], '库对象', LIBRARY_OBJECTS[view])
        normalized = library.normalized(view, {'id': 'Fragment', 'name': 'Clipboard', **content})
        if not any(content.values()) or any(content[key] != normalized[key] for key in content):
            raise ProjectError('剪贴板需要一组规范的库对象')
        return None, {}
    if view == 'pcb':
        mapping(fragment, 'PCB 剪贴板', (*base, 'objects'))
        optional_kinds = ('silkshape', 'pad')
        objects = mapping(fragment['objects'], 'PCB 对象', BOARD_RECORDS.keys() - set(optional_kinds), optional_kinds)
        layers = board.copper_layers({'stackup': board.preset_stackup(32)})
        for kind, items in objects.items():
            required, optional = BOARD_RECORDS[kind]
            for item in array(items, 'PCB 对象列表'):
                mapping(item, 'PCB 对象', ('id', *required), optional)
                identifier(item['id'], 'PCB 对象 ID')
                if kind == 'pad':
                    if project.normalize_pad(item) != item:
                        raise ProjectError('剪贴板需要规范的焊盘属性')
                    continue
                if 'net' in item and (kind != 'pour' or item['net'] is not None):
                    title(item['net'], 'PCB 网络名')
                if kind == 'silkshape':
                    project.validate_silk_shape(item)
                elif 'shape' in item:
                    if project.shape(item['shape'], '轮廓', 0.1) != item['shape']:
                        raise ProjectError('PCB 轮廓须使用规范坐标')
                if 'at' in item:
                    point(item['at'], 'PCB 坐标')
                if 'points' in item:
                    project.track_points(item['points'])
                    number(item['width'], '线宽', 0.01, 20)
                if kind in project.SILK_FIELDS:
                    lookup(item['layer'], board.SILK_LAYERS, '丝印层')
                elif kind in ('track', 'pour') and item['layer'] not in layers:
                    raise ProjectError(f'未知的铜层：{item["layer"]}')
                if kind == 'silktext':
                    title(item['text'], '丝印文本')
                    number(item['size'], '丝印字高', 0.1, 50)
                    angle(item['rotation'])
                if kind == 'via':
                    project.via_span(item['span'], layers)
                    if number(item['drill'], '过孔孔径', 0.05, 10) >= number(item['diameter'], '过孔外径', 0.1, 20):
                        raise ProjectError('过孔外径必须大于孔径')
        if not any(objects.values()):
            raise ProjectError('剪贴板没有可粘贴的 PCB 对象')
        return None, {}
    mapping(fragment, '原理图剪贴板', (*base, 'root', 'sheets', 'library'))
    root = upgrade_sheet(fragment['root'])
    sheets = [root, *(upgrade_sheet(page) for page in array(fragment['sheets'], '子图页'))]
    catalog = library.validate(fragment['library'])
    pages = project.validate_diagram({'sheets': sheets, 'global_labels': True}, catalog, fragment=True)
    standalone = pages.keys() - schematic.sheet_owners(sheets).keys()
    if standalone != {root['id']} or not any(root[name] for name in schematic.SHEET_CONTENTS):
        raise ProjectError('需要一组完整的原理图对象和子图页')
    return catalog, pages


def shift(at, delta):
    return point([at[0] + delta[0], at[1] + delta[1]], '对象坐标')


def shift_library(item, delta):
    if 'points' in item:
        return {**item, 'points': [shift(at, delta) for at in item['points']]}
    keys = ('at',) if 'at' in item else ('center',) if 'center' in item else ('start', 'end')
    return {**item, **{key: shift(item[key], delta) for key in keys}}


def translate_library(fragment, delta):
    return {group: [shift_library(item, delta) for item in items] for group, items in fragment['objects'].items()}


def _symbol_graphic(item, index):
    kind = item['type']
    points = item['points']
    geometry = ({'center': points[0], 'radius': dist(*points)} if kind == 'circle' else
                {'start': points[0], 'end': points[1]} if kind == 'rect' else {'points': points})
    return library.validate_graphic({'id': item['id'], 'type': kind, 'width': item['width'], **geometry,
                                     **{key: item[key] for key in library.GRAPHIC_STYLE}}, index, 'symbol')


def _library_fragment(header, view, graphics, terminals=()):
    return {**header, 'view': view, 'objects': {'graphics': graphics, library.TERMINALS[view]: list(terminals)}}


def _convert(fragment, target, layer):
    source = fragment['view']
    header = {'format': FORMAT, 'origin': fragment['origin']}
    if DESIGN_LIBRARY_PAIRS.get(source) != target and DESIGN_LIBRARY_PAIRS.get(target) != source:
        raise ProjectError('请切到同类编辑器，或在原理图与符号、PCB 与封装之间粘贴')
    if source == 'schematic':
        root = fragment['root']
        if fragment['sheets'] or any(root[key] for key in schematic.SHEET_CONTENTS if key != 'graphics'):
            raise ProjectError('粘贴到符号时，请只复制非电气图形')
        if any(item['type'] == 'image' for item in root['graphics']):
            raise ProjectError('符号暂不支持粘贴图片')
        if any(set(item).intersection(schematic_graphics.SIGNAL_FIELDS) for item in root['graphics']):
            raise ProjectError('带文字、关联、圆角或方向的信号框图只能粘贴到原理图')
        return _library_fragment(header, target, [_symbol_graphic(item, index) for index, item in enumerate(root['graphics'], 1)])
    if source == 'symbol':
        if fragment['objects']['pins']:
            raise ProjectError('粘贴到原理图时，请只复制图形；引脚可粘贴到另一个符号')
        root = schematic.new_sheet('P1', '符号图形')
        for item in fragment['objects']['graphics']:
            root['graphics'].append(schematic_graphics.normalized({
                'id': item['id'], 'type': 'polyline' if item['type'] == 'line' else item['type'], 'points': library.graphic_points(item),
                'width': item['width'], 'color': item.get('color', library.SYMBOL_INK),
                **{key: item[key] for key in ('style', 'fill') if key in item}}))
        return {**header, 'view': target, 'root': root, 'sheets': [], 'library': library.empty()}
    if source == 'pcb':
        items = fragment['objects']
        if any(rows for kind, rows in items.items() if kind not in ('silkline', 'silkshape', 'pad')):
            raise ProjectError('粘贴到封装时，请只复制独立焊盘或丝印线条、矩形、圆形')
        data = [*items['silkline'], *items.get('silkshape', ())]
        if len({item['layer'] for item in data}) > 1:
            raise ProjectError('封装丝印一次只能接收同一层的图形')
        graphics = []
        for index, item in enumerate(data, 1):
            if 'points' in item:
                geometry = {'type': 'polyline', 'points': item['points']}
            elif item['shape']['type'] == 'circle':
                geometry = dict(item['shape'])
            else:
                bounds = item['shape']['bounds']
                geometry = {'type': 'rect', 'start': bounds[:2], 'end': bounds[2:]}
            graphics.append(library.validate_graphic({'width': item['width'], **geometry}, index, 'footprint'))
        pads = [library.validate_pad({key: item[key] for key in (*library.PAD_GEOMETRY, *library.PAD_EXTRAS) if key in item})
                for item in items.get('pad', ())]
        used = {pad['number'] for pad in pads}
        assigned = set()
        index = 1
        for pad in pads:
            if pad['number'] in assigned:
                while str(index) in used:
                    index += 1
                pad['number'] = str(index)
                used.add(pad['number'])
            assigned.add(pad['number'])
        return _library_fragment(header, target, graphics, pads)
    content = {kind: [] for kind in BOARD_RECORDS}
    content['pad'] = [project.normalize_pad({'id': f'Pad{index}', 'net': None, 'connection': 'inherit', **item})
                      for index, item in enumerate(fragment['objects']['pads'], 1)]
    for item in fragment['objects']['graphics']:
        common = {'id': item['id'], 'layer': layer or 'F.SilkS', 'width': item['width']}
        kind = item['type']
        if kind in ('line', 'polyline'):
            content['silkline'].append({**common, 'points': library.graphic_points(item)})
        else:
            shape = ({'type': kind, 'center': item['center'], 'radius': item['radius']} if kind == 'circle' else
                     {'type': kind, 'bounds': list(profile.edge_bounds(item['start'], item['end']))})
            content['silkshape'].append({**common, 'shape': project.silk_shape(shape)})
    return {**header, 'view': target, 'objects': content}


def prepare(fragment, target=None, layer=None):
    catalog, pages = read(fragment)
    source = fragment['view']
    if source == 'schematic':
        fragment = {**fragment, 'root': pages[fragment['root']['id']], 'sheets': [pages[sheet['id']] for sheet in fragment['sheets']]}
    view = source if target is None else target
    lookup(view, dict.fromkeys(CLIPBOARD_VIEWS), '目标编辑器')
    if layer is not None and source == 'footprint' and view == 'pcb':
        lookup(layer, board.SILK_LAYERS, '目标丝印层')
    elif layer is not None:
        raise ProjectError('只有从封装向 PCB 粘贴时才指定丝印层')
    if view != source:
        fragment = _convert(fragment, view, layer)
        catalog, pages = read(fragment)
    return fragment, catalog, pages


def insert_library(document, fragment, entry_id, delta):
    view = fragment['view']
    entry = project.find(document['library'][view], 'id', identifier(entry_id, '目标库条目 ID'))
    groups = translate_library(fragment, delta)
    for group, items in groups.items():
        destination = entry[group]
        if group == 'graphics':
            for item in items:
                destination.append({**item, 'id': project.next_id(destination, 'G')})
        else:
            taken = {item['number'] for item in destination}
            reserved = taken.union(item['number'] for item in items)
            next_number = 1
            for item in items:
                if item['number'] in taken:
                    while str(next_number) in reserved:
                        next_number += 1
                    item['number'] = str(next_number)
                    next_number += 1
                destination.append(item)
    return library.validate(document['library'])


def map_board(item, map_at, turn=0):
    if 'at' in item:
        item['at'] = map_at(item['at'])
        if turn and ('rotation' in item or 'number' in item):
            item['rotation'] = round((item.get('rotation', 0) + turn) % 360, 6)
    elif 'points' in item:
        item['points'] = [map_at(at) for at in item['points']]
    else:
        shape = item['shape']
        if shape['type'] == 'rect':
            limits = shape['bounds']
            shape['bounds'] = list(profile.edge_bounds(map_at(limits[:2]), map_at(limits[2:])))
        elif shape['type'] == 'circle':
            shape['center'] = map_at(shape['center'])
        else:
            shape['points'] = [map_at(at) for at in shape['points']]


def translate_board(item, delta):
    map_board(item, lambda at: shift(at, delta))


def map_schematic(kind, item, map_at, remap, turn=0):
    if kind in ('part', 'block', 'text', 'busentry', 'table', 'short'):
        item['at'] = map_at(item['at'])
    if turn and 'rotation' in item and kind != 'graphic':
        item['rotation'] = (item['rotation'] + turn) % 360
    if kind in ('bus', 'graphic'):
        item['points'] = [map_at(at) for at in item['points']]
    elif kind == 'mask':
        (left, top), (right, bottom) = item['points']
        item['points'] = schematic_masks.corners(map_at(at) for at in ((left, top), (left, bottom), (right, top), (right, bottom)))
    elif kind == 'wire':
        item['points'] = [remap(at) for at in item['points']]
    elif kind in schematic.ANCHOR_COLLECTIONS or kind == 'busentry':
        item['anchor'] = remap(item['anchor'])


def translate_schematic(kind, item, delta, remap):
    map_schematic(kind, item, lambda at: shift(at, delta), remap)


def merge_library(existing, added):
    for kind, items in added.items():
        indexed = {item['id'].casefold(): item for item in existing[kind]}
        for item in items:
            old = indexed.get(item['id'].casefold())
            if old is None:
                existing[kind].append(item)
            elif old != item:
                raise ProjectError(f'{library.KINDS[kind]} {item["id"]} 与目标工程库中的定义不同')
    return library.validate(existing)


def insert_fragment(document, destination, fragment, catalog, pages, map_at, turn=0, *, inherit_net=False):
    view = fragment['view']
    if view == 'pcb':
        nets = board.net_names(destination)
        infer = inherit_net and nets and any(item['net'] is None for item in fragment['objects'].get('pad', ()))
        source_board = {**destination, 'pours': tuple(destination['pours'])} if infer else None
        conductors = tuple(board.copper_shapes(source_board, catalog)) if infer else None
        fills = board.fill_pours(source_board, conductors, catalog) if infer and source_board['pours'] else {}
        for kind, items in fragment['objects'].items():
            collection, _, default_prefix = BOARD_OBJECTS[kind]
            for source in items:
                item = deepcopy(source)
                if item.get('net') is not None and title(item['net'], 'PCB 网络名') not in nets:
                    raise ProjectError(f'目标 PCB 没有网络 {item["net"]}')
                map_board(item, map_at, turn)
                prefix = default_prefix
                if kind == 'pad' and item.get('testpoint'):
                    prefix = 'TPad'
                    item['number'] = testpoints.pasted_number(item['number'], destination[collection])
                item['id'] = project.next_id(destination[collection], prefix)
                if kind == 'pad':
                    item = project.normalize_pad(item)
                    if infer and item['net'] is None:
                        pad = library.make_pad(item)
                        layers = board.pad_layers(pad, board.copper_layers(destination))
                        hits = board.nets_at(source_board, pad.at, layers, catalog, conductors, fills)
                        if len(hits) == 1:
                            item['net'] = next(iter(hits))
                destination[collection].append(item)
        return catalog

    diagram = document['schematic']
    reserved_parts = schematic.all_parts(diagram)
    first_added_page = len(diagram['sheets'])
    link_ids = {fragment['root']['id']: destination['id']}
    added_graphics = []
    object_ids = {}

    def remap(at):
        if not isinstance(at, dict):
            return map_at(at)
        key = 'pin' if 'pin' in at else 'block'
        ref, pin = at[key]
        return {key: [object_ids['part' if key == 'pin' else 'block', ref], pin]}

    source_items = dict(entries(fragment['root'], view))
    for kind in ('part', 'block', 'bus', *(name for name in SHEET_OBJECTS if name not in ('part', 'block', 'bus'))):
        collection, field, prefix = SHEET_OBJECTS[kind]
        items = destination[collection]
        for (source_kind, original), source in source_items.items():
            if source_kind != kind:
                continue
            item = deepcopy(source)
            if kind == 'part':
                item['ref'] = project.next_id(reserved_parts, catalog.symbols[item['symbol']].prefix, 'ref')
                item[references.UID] = references.new_uid(diagram)
                item.pop(references.PENDING, None)
                reserved_parts.append(item)
                object_ids[kind, original] = item['ref']
            elif kind == 'noconnect':
                item['ref'] = object_ids['part', item['ref']]
            else:
                item[field] = project.next_id(items, prefix)
                if kind == 'block':
                    item['child'] = project.copy_block_tree(diagram, item['child'], pages, catalog, link_ids=link_ids)
                    reserved_parts = schematic.all_parts(diagram)
                elif kind == 'port':
                    item['slot'] = destination['next_port_slot']
                    destination['next_port_slot'] += 1
                elif kind == 'busentry':
                    item['bus'] = object_ids['bus', item['bus']]
                object_ids[kind, original] = item[field]
            map_schematic(kind, item, map_at, remap, turn)
            items.append(item)
            if kind == 'graphic':
                added_graphics.append(item)
    available = {page['id'] for page in diagram['sheets']}
    for page in diagram['sheets'][first_added_page:]:
        added_graphics.extend(page['graphics'])
    for item in added_graphics:
        schematic_graphics.remap_link(item, link_ids, available)
    return catalog


def paste(document, fragment, delta, sheet_id, catalog, *, target=None, entry_id=None, layer=None):
    fragment, _, pages = prepare(fragment, target, layer)
    view = fragment['view']
    if view in LIBRARY_OBJECTS:
        if sheet_id is not None:
            raise ProjectError('库对象不指定原理图页')
        return insert_library(document, fragment, entry_id, delta)
    if entry_id is not None:
        raise ProjectError('画布对象不指定库条目')
    destination = section_for(document, view, sheet_id)
    if view == 'schematic':
        catalog = merge_library(document['library'], fragment['library'])
    return insert_fragment(document, destination, fragment, catalog, pages, lambda at: shift(at, delta), inherit_net=True)


def array_source(document, view, objects, sheet_id, catalog):
    selected = targets(section_for(document, view, sheet_id), view, objects)
    if view == 'schematic':
        fragment = capture(document, view, objects, sheet_id, catalog)
        single = next(iter(selected.values())) if len(selected) == 1 else {}
        return selected, fragment, single.get('at', fragment['origin'])
    linked = any(kind == 'placement' for kind, _ in selected)
    if linked and any(item.get('net') is not None for item in selected.values()):
        raise ProjectError('请分开阵列元件和带网铜对象，避免把新元件接到原来的网络')
    fragment = capture(document, view, objects, None, catalog) if copyable(view, selected) else None
    points = []
    for item in selected.values():
        if 'at' in item:
            points.append(item['at'])
        elif 'points' in item:
            points.extend(item['points'])
        else:
            shape = item['shape']
            points.append(shape['center'] if shape['type'] == 'circle' else profile.bounds(shape)[:2])
    return selected, fragment, origin(points)


def array_size(fragment, placements, repetitions):
    objects = 2 * len(placements)
    if fragment is not None:
        if fragment['view'] == 'pcb':
            objects += sum(len(items) for items in fragment['objects'].values())
        else:
            pages = (fragment['root'], *fragment['sheets'])
            objects += sum(len(page[field]) for page in pages for field in schematic.SHEET_CONTENTS)
            embedded = sum(len(item.get('data', '')) for page in pages for item in page['graphics'])
            texts = [cell['text'] for page in pages for table in page['tables'] for cell in table['cells']]
            embedded += sum(len(text.encode('utf-8')) for text in texts)
            objects += len(texts)
            if embedded * repetitions > CLIPBOARD_LIMIT:
                raise ProjectError('阵列新增的图片和表格数据超过 32 MiB，请减少数量')
    if objects * repetitions > arraying.MAX_OBJECTS:
        raise ProjectError(f'一次阵列最多新建 {arraying.MAX_OBJECTS} 个对象')


def linked_copies(document, layout, placements, replicas, catalog):
    diagram = document['schematic']
    sheets = diagram['sheets']
    originals = {part[references.UID]: part for part in schematic.all_parts(diagram)}
    reserved = references.occupied(diagram, layout)
    sources = []
    for place in placements:
        part = originals.get(place[references.UID])
        if part is None or any(part[field] != place.get(field) for field in references.COMPONENT_FIELDS):
            raise ProjectError(f'{place["ref"]} 的器件与原理图不同，请先同步变更')
        sources.append((place, part))
    identity = project.next_id(sheets, 'P')
    page = schematic.new_sheet(identity, f'PCB 阵列 · {identity}')
    source_bounds = [arrange.bounds('schematic', 'part', {**part, 'at': (0, 0)}, catalog, {}) for _, part in sources]
    pitch = tuple(2 * max(max(abs(limits[axis]), abs(limits[axis + 2])) for limits in source_bounds) + 35 for axis in (0, 1))
    next_suffix = {}
    for cell, replica in enumerate(replicas):
        for index, (place, part) in enumerate(sources):
            prefix = catalog.symbols[part['symbol']].prefix
            suffix = next_suffix.get(prefix, 1)
            while f'{prefix}{suffix}' in reserved:
                suffix += 1
            ref = f'{prefix}{suffix}'
            next_suffix[prefix] = suffix + 1
            reserved.add(ref)
            row, column = divmod(cell * len(sources) + index, 12)
            at = point((column * pitch[0], row * pitch[1]), '阵列原理图坐标')
            uid = references.new_uid(diagram)
            copied_part = {**part, 'ref': ref, 'at': at, references.UID: uid}
            copied_part.pop(references.PENDING, None)
            page['parts'].append(copied_part)
            clone = {**place, 'ref': ref, references.UID: uid}
            clone.pop(references.PENDING, None)
            map_board(clone, replica.map, replica.rotation)
            layout['placements'].append(clone)
    sheets.append(page)


def array_items(document, view, data, catalog):
    sheet_id = data.get('sheet')
    selected, fragment, pivot = array_source(document, view, data['objects'], sheet_id, catalog)
    pattern = arraying.plan(data['pattern'], pivot)
    replicas = pattern.copies
    if any(kind == 'block' for kind, _ in selected) and any(replica.rotation for replica in replicas):
        raise ProjectError('层次模块可阵列，但不能旋转')
    if any(kind == 'table' for kind, _ in selected) and any(replica.rotation for replica in replicas):
        raise ProjectError('表格可阵列，但不能旋转')
    placements = [item for (kind, _), item in selected.items() if kind == 'placement']
    array_size(fragment, placements, len(replicas))
    section = section_for(document, view, sheet_id)
    before = {key for key, _ in entries(section, view)} if view == 'pcb' else set()
    if placements:
        linked_copies(document, section, placements, replicas, catalog)
    if fragment is not None:
        _, pages = read(fragment)
        for replica in replicas:
            insert_fragment(document, section, fragment, catalog, pages, replica.map, replica.rotation)
    if view == 'pcb':
        arrange.verify_keepouts(section, (key for key, _ in entries(section, view) if key not in before), catalog)
    return catalog


def added_preview(before, after, view, sheet_id, catalog):
    existing = {key for key, _ in entries(section_for(before, view, sheet_id), view)}
    section = section_for(after, view, sheet_id)
    added = {key: item for key, item in entries(section, view) if key not in existing}
    pages = {page['id']: page for page in after['schematic']['sheets']}
    if view == 'pcb':
        objects = {kind: [] for kind in BOARD_OBJECTS}
        for (kind, _), item in added.items():
            objects[kind].append(item)
        fragment = {'view': view, 'objects': objects}
    else:
        root = schematic.new_sheet(section['id'], section['name'])
        for (kind, _), item in added.items():
            root[SHEET_OBJECTS[kind][0]].append(item)
        fragment = {'view': view, 'root': root}
    return fragment, (0, 0), catalog, pages, frozenset(added)


def move_items(section, view, selected, offsets):
    for (kind, name), item in selected.items():
        delta = offsets[kind, name]
        if view == 'pcb':
            if kind == 'pour' and item.get('locked', False):
                raise ProjectError(f'铺铜 {name} 已锁定，请先解锁')
            if kind == 'pad' and any(delta):
                project.require_pad_unlocked(item)
            translate_board(item, delta)
        elif kind != 'busentry':
            translate_schematic(kind, item, delta, lambda at: at if isinstance(at, dict) else shift(at, delta))
    if view == 'schematic':
        for item in section['bus_entries']:
            if (delta := offsets.get(('bus', item['bus']))) is not None:
                translate_schematic('busentry', item, delta, lambda at: shift(at, delta))


def arrange_items(document, section, view, selected, operation, data, catalog):
    for (kind, identity), item in selected.items():
        if not arrange.can_arrange(view, kind, item):
            raise ProjectError(f'{kind} {identity} 已锁定或不支持此布局操作')
    pages = {page['id']: page for page in document['schematic']['sheets']}
    layers = board.copper_layers(section) if view == 'pcb' else ()
    if operation == 'selection.align':
        reference = None
        if 'reference' in data:
            key = arrange.reference_key(data['reference'])
            if key[0] not in arrange.KINDS[view]:
                raise ProjectError('该对象不能作为对齐参考')
            reference = targets(section, view, [key])
        offsets = arrange.align(view, data, selected, reference, catalog, pages, layers)
    else:
        offsets = arrange.distribute(view, data, selected, catalog, pages, layers)
    move_items(section, view, selected, offsets)
    if view == 'pcb':
        arrange.verify_keepouts(section, (key for key, delta in offsets.items() if any(delta)), catalog)


def change(document, operation, data, catalog):
    sheet_id = data.get('sheet')
    delta = point(data['offset'], '坐标偏移') if 'offset' in data else None
    if operation == 'selection.paste':
        return paste(document, data['fragment'], delta, sheet_id, catalog,
                     target=data.get('view'), entry_id=data.get('entry'), layer=data.get('layer'))
    view = data.get('view', 'schematic')
    if operation == 'selection.duplicate':
        fragment = capture(document, view, data['objects'], data.get('source', sheet_id), catalog)
        return paste(document, fragment, delta, sheet_id, catalog)
    if operation == 'selection.array':
        return array_items(document, view, data, catalog)
    section = section_for(document, view, sheet_id)
    selected = targets(section, view, data['objects'])
    if operation == 'selection.move':
        move_items(section, view, selected, dict.fromkeys(selected, delta))
    elif operation in ('selection.align', 'selection.distribute'):
        arrange_items(document, section, view, selected, operation, data, catalog)
    elif view == 'pcb':
        for (kind, _), item in selected.items():
            if kind == 'pad':
                project.require_pad_unlocked(item)
            section[BOARD_OBJECTS[kind][0]].remove(item)
    else:
        order = {'noconnect': 0, 'busentry': 0, 'wire': 0, 'label': 0, 'connector': 0}
        for (kind, name), item in sorted(selected.items(), key=lambda pair: order.get(pair[0][0], 1)):
            fields = {'sheet': section['id'], (SHEET_OBJECTS[kind][1] or 'id'): name}
            if kind == 'noconnect':
                project.change_sheet(document['schematic'], 'noconnect.set', {'sheet': section['id'], **item, 'enabled': False}, catalog)
            else:
                project.change_sheet(document['schematic'], kind + '.remove', fields, catalog)
    return catalog
