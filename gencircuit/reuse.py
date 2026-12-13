from copy import deepcopy
import json
from pathlib import Path

from . import board, fragments, library, profile, project, references, schematic, schematic_graphics, storage, testpoints
from .validation import ProjectError, array, identifier, mapping, point, title, unique


FORMAT = 1
SUFFIX = '.gcm'
MAX_BYTES = 32 * 1024 * 1024
COPIED_KINDS = ('track', 'via', 'pad', 'pour', 'silkline', 'silktext', 'silkshape')
UID = references.UID


def tree(diagram, root):
    root = identifier(root, '模块图页 ID')
    pages = {page['id']: page for page in diagram['sheets']}
    if root not in pages:
        raise ProjectError(f'找不到模块图页 {root}')
    pending = [root]
    for identity in pending:
        pending.extend(block['child'] for block in pages[identity]['blocks'])
    return {identity: pages[identity] for identity in pending}


def capture(document, root, name=None, *, with_pcb=False):
    diagram = document['schematic']
    pages = deepcopy(tree(diagram, root))
    name = title(pages[root]['name'] if name is None else name, '模块名称', 64)
    if type(with_pcb) is not bool:
        raise ProjectError('with_pcb 须为布尔值')
    other_names = {page['name'].casefold() for identity, page in pages.items() if identity != root}
    if name.casefold() in other_names:
        raise ProjectError('模块名称与子图页名称重复')
    pages[root]['name'] = name
    for page in pages.values():
        for item in page['graphics']:
            schematic_graphics.remap_link(item, {}, pages.keys())
    snapshot = project.blank(name)
    snapshot['library'] = deepcopy(fragments.partial_library(document['library'], pages.values()))
    snapshot['schematic'].update({key: deepcopy(diagram[key]) for key in ('global_labels', 'wire_mode', 'shield_style') if key in diagram})
    snapshot['schematic']['sheets'] = list(pages.values())
    if with_pcb:
        snapshot['pcb'] = deepcopy(document['pcb'])
    parts = schematic.all_parts(snapshot['schematic'])
    snapshot['schematic'][references.COUNTER] = references.next_serial(item[UID] for item in (*parts, *snapshot['pcb']['placements']))
    return validate({'format': FORMAT, 'root': root, 'project': snapshot, 'with_pcb': with_pcb})


def pin_groups(nets):
    return {frozenset(map(tuple, net['pins'])) for net in nets if net['pins']}


def synchronized_board(snapshot, catalog):
    diagram, layout = snapshot['schematic'], snapshot['pcb']
    parts = schematic.active_parts(diagram, catalog, purpose='to_pcb')
    all_refs = {part['ref'] for part in schematic.all_parts(diagram)}
    if not layout['placements'] or {place['ref'] for place in layout['placements']} - all_refs:
        raise ProjectError('保留 PCB 时，请选择包含板上全部元件的根图页；单独的子图页可先保存原理图')
    if not references.synchronized(parts, layout['placements']):
        raise ProjectError('模块原理图与 PCB 元件不一致，请先同步 PCB')
    nets, issues, _ = schematic.analyze(diagram, catalog=catalog)
    if error := next((item['message'] for item in issues if item['severity'] == 'error'), ''):
        raise ProjectError(f'模块原理图：{error}')
    if pin_groups(schematic.pcb_nets(nets, parts)) != pin_groups(layout['nets']):
        raise ProjectError('模块原理图与 PCB 的焊盘网络不一致，请先同步 PCB')
    if error := next((item['message'] for item in board.analyze(layout, catalog=catalog)[0]
                      if item['severity'] == 'error' and item['code'] != 'unrouted'), ''):
        raise ProjectError(f'模块 PCB：{error}')


def validate(module):
    mapping(module, '复用模块', ('format', 'root', 'project', 'with_pcb'))
    if type(module['format']) is not int or module['format'] != FORMAT or type(module['with_pcb']) is not bool:
        raise ProjectError('不支持的复用模块格式')
    snapshot = project.migrate(module['project'])
    mapping(snapshot, '模块工程', ('format', 'name', 'revision', 'schematic', 'pcb', 'library'))
    if isinstance(snapshot['schematic'], dict) and 'module_layouts' in snapshot['schematic']:
        raise ProjectError('模块文件内不能嵌套未放置的 PCB 模板')
    catalog = library.validate(snapshot['library'])
    project.validate(snapshot, catalog)
    diagram = snapshot['schematic']
    if len(tree(diagram, module['root'])) != len(diagram['sheets']):
        raise ProjectError('模块文件只能包含一个根图页和它引用的子图页')
    if module['with_pcb']:
        synchronized_board(snapshot, catalog)
    return {**module, 'project': snapshot}


def load(path):
    with Path(path).open('rb') as stream:
        payload = stream.read(MAX_BYTES + 1)
    if len(payload) > MAX_BYTES:
        raise ProjectError('复用模块文件不能超过 32 MiB')
    try:
        return validate(json.loads(payload.decode('utf-8-sig')))
    except ProjectError:
        raise
    except (ValueError, RecursionError) as error:
        raise ProjectError(f'无法读取复用模块：{error}') from error


def save(path, module, *, force=False):
    path = Path(path)
    if path.suffix.lower() != SUFFIX:
        raise ProjectError(f'复用模块文件须使用 {SUFFIX} 扩展名')
    payload = (json.dumps(module, ensure_ascii=False, allow_nan=False, separators=(',', ':')) + '\n').encode('utf-8')
    if len(payload) > MAX_BYTES:
        raise ProjectError('复用模块文件不能超过 32 MiB')
    with storage.project_lock(path):
        if not force and path.exists():
            raise ProjectError('该路径已有复用模块，请换个文件名')
        storage.atomic_write(path, payload)


def info(module):
    snapshot = module['project']
    diagram = snapshot['schematic']
    page = project.find(diagram['sheets'], 'id', module['root'])
    return {'name': snapshot['name'], 'root': module['root'], 'sheets': len(diagram['sheets']),
            'parts': len(schematic.all_parts(diagram)),
            'ports': [{field: port[field] for field in ('name', 'direction')} for port in page['ports']],
            'with_pcb': module['with_pcb'], 'tracks': len(snapshot['pcb']['tracks']) if module['with_pcb'] else 0}


def merge_dependencies(existing, added):
    renamed = {kind: {} for kind in existing}
    for kind in ('symbol', 'footprint', 'device'):
        used = {item['id'].casefold(): item for item in existing[kind]}
        for source in added[kind]:
            item = deepcopy(source)
            original = item['id']
            if kind == 'device':
                symbols, footprints = renamed['symbol'], renamed['footprint']
                item['symbol'] = symbols.get(item['symbol'], item['symbol'])
                item['footprint'] = footprints.get(item['footprint'], item['footprint'])
                item['alternates'] = [footprints.get(key, key) for key in item['alternates']]
            index = 2
            reserved = library.FOOTPRINTS if kind == 'footprint' else library.SYMBOLS
            builtin = {identity.casefold() for identity in reserved}
            while item['id'].casefold() in builtin or (item['id'].casefold() in used and used[item['id'].casefold()] != item):
                suffix = f'_{index}'
                item['id'] = original[:32 - len(suffix)] + suffix
                index += 1
            renamed[kind][original] = item['id']
            if item['id'].casefold() not in used:
                existing[kind].append(item)
                used[item['id'].casefold()] = item
    return renamed, library.validate(existing)


def add_symbol(parent, child, at):
    block = {'id': project.next_id(parent['blocks'], 'Block'), 'child': child, 'at': point(at, '模块位置')}
    parent['blocks'].append(block)
    return block['id']


def new(document, data):
    parent = fragments.section_for(document, 'schematic', data.get('sheet'))
    pages = document['schematic']['sheets']
    page = schematic.new_sheet(project.next_id(pages, 'P'), title(data['name'], '模块名称', 64))
    pages.append(page)
    add_symbol(parent, page['id'], data['at'])


def place(document, data):
    module = validate(data['module'])
    source = module['project']
    renamed, catalog = merge_dependencies(document['library'], source['library'])
    source_pages = deepcopy(tree(source['schematic'], module['root']))
    for page in source_pages.values():
        remap_dependencies(page['parts'], renamed)
    parent = fragments.section_for(document, 'schematic', data.get('sheet'))
    diagram = document['schematic']
    identities, links = {}, {}
    root = project.copy_block_tree(diagram, module['root'], source_pages, catalog, link_ids=links, part_ids=identities,
                                   reserved=document['pcb']['placements'])
    for page in diagram['sheets']:
        if page['id'] in links.values():
            for item in page['graphics']:
                schematic_graphics.remap_link(item, links, ())
    identity = add_symbol(parent, root, data['at'])
    if module['with_pcb']:
        layout = deepcopy(source['pcb'])
        remap_dependencies(layout['placements'], renamed)
        for item in layout['placements']:
            item[UID] = identities[item[UID]]
        layout['cutouts'] = []
        layout['keepouts'] = []
        diagram.setdefault('module_layouts', []).append({'root': root, 'pcb': layout})
    return catalog, {'sheet': parent['id'], 'block': identity, 'root': root, 'with_pcb': module['with_pcb']}


def remap_dependencies(items, renamed):
    for item in items:
        for key, kind in (('symbol', 'device'), ('footprint', 'footprint')):
            if item.get(key) in renamed[kind]:
                item[key] = renamed[kind][item[key]]


def copy_layouts(diagram, pages, parts):
    templates = diagram['module_layouts']
    copies = []
    for template in templates:
        if template['root'] not in pages or any(item[UID] not in parts for item in template['pcb']['placements']):
            continue
        layout = deepcopy(template['pcb'])
        for item in layout['placements']:
            item[UID] = parts[item[UID]]
        copies.append({'root': pages[template['root']], 'pcb': layout})
    templates.extend(copies)


def validate_layouts(layouts, pages, catalog):
    roots, parts = [], []
    for template in array(layouts, 'PCB 复用模板列表'):
        mapping(template, 'PCB 复用模板', ('root', 'pcb'), ('applied_at',))
        root = identifier(template['root'], '模块根图页')
        if root not in pages:
            raise ProjectError(f'找不到 PCB 模板对应的模块图页 {root}')
        roots.append(root)
        parts.extend(project.validate_layout(template['pcb'], catalog))
        if 'applied_at' in template:
            point(template['applied_at'], '模板落位')
        if not template['pcb']['placements']:
            raise ProjectError('PCB 复用模板至少包含一个封装')
    unique(roots, 'PCB 模板根图页')
    unique(parts, 'PCB 模板元件 ID')


def layouts(document):
    diagram = document['schematic']
    names = {page['id']: page['name'] for page in diagram['sheets']}
    return [{'root': entry['root'], 'name': names[entry['root']], 'applied': 'applied_at' in entry, **counts(entry['pcb'])}
            for entry in diagram.get('module_layouts', ())]


def counts(layout):
    return {key: len(layout[key]) for key in ('placements', 'tracks', 'vias', 'pads', 'pours')}


def source_origin(layout, catalog):
    boxes = [board.footprint_bounds(item, catalog, board.copper_layers(layout)) for item in layout['placements']]
    boxes.extend(shape.limits for shape in board.copper_shapes(layout, catalog))
    boxes.extend(profile.bounds(item['shape']) for item in layout['pours'])
    return fragments.origin(bounds[:2] for bounds in boxes)


def destination_nets(source, layout, existing, root, schematic_nets):
    pin_nets = board.pin_nets(layout)
    mapped, local = {}, []
    for net in source['nets']:
        if not net['pins']:
            continue
        pins = [(existing.get(ref, {}).get('ref'), pad) for ref, pad in net['pins']]
        names = {pin_nets.get(pin) for pin in pins}
        if None in names or any(pin_nets.get(pin) != schematic_nets.get(pin) for pin in pins):
            raise ProjectError(f'模块网络 {net["name"]} 尚未同步到 PCB，请先导入原理图变更')
        if len(names) != 1:
            raise ProjectError(f'模块网络 {net["name"]} 在目标板上已拆分，不能套用旧走线')
        mapped[net['name']] = names.pop()
    used = board.net_names(layout)
    for name in source['local_nets']:
        if name in mapped:
            continue
        base = f'{root}_{name}'[:64].rstrip()
        candidate, index = base, 2
        while candidate in used:
            suffix = f'_{index}'
            candidate = base[:64 - len(suffix)].rstrip() + suffix
            index += 1
        used.add(candidate)
        mapped[name] = candidate
        local.append(candidate)
    return mapped, local


def plan_layout(document, root, at, catalog=None, *, verify=True):
    diagram, layout = document['schematic'], document['pcb']
    template = project.find(diagram.get('module_layouts', ()), 'root', identifier(root, '模块根图页'))
    if 'applied_at' in template:
        raise ProjectError('该实例已放置布局布线模板，请直接编辑板上的对象')
    catalog = library.Catalog(document['library']) if catalog is None else catalog
    source = template['pcb']
    offset = [value - start for value, start in zip(point(at, 'PCB 模板落位'), source_origin(source, catalog))]
    src_layers, dst_layers = board.copper_layers(source), board.copper_layers(layout)
    used_layers = {item['layer'] for field in ('tracks', 'pours') for item in source[field]}
    used_layers.update(layer for item in source['vias'] for layer in item['span'])
    if not set(used_layers) <= set(dst_layers):
        raise ProjectError(f'目标 PCB 缺少模板所需铜层：{"、".join(sorted(used_layers - set(dst_layers)))}')
    if src_layers != dst_layers and (any(item.get('layer_shapes') for item in source['pads']) or
                                    any(item['span'] != list(board.OUTER_LAYERS) for item in source['vias']) or
                                    any(pad.layer_shapes for item in source['placements'] for pad in catalog.footprints[item['footprint']].pads)):
        raise ProjectError('包含分层焊盘或盲埋孔的模板需要相同的铜层叠层')
    places = {item[UID]: item for item in layout['placements']}
    descendants = tree(diagram, root)
    active = {part[UID]: part for part in schematic.active_parts(diagram, catalog, purpose='to_pcb')}
    owned = {item[UID] for page in descendants.values() for item in page['parts']}
    objects, matched = {'placement': []}, {}
    for item in source['placements']:
        identity = item[UID]
        part, previous = active.get(identity), places.get(identity)
        if identity not in owned or part is None or previous is None:
            raise ProjectError('找不到模块的 PCB 元件，请先导入原理图变更并检查屏蔽设置')
        if previous['footprint'] != item['footprint'] or part['footprint'] != item['footprint']:
            raise ProjectError(f'{previous["ref"]} 的封装已改变，请重新制作模块模板')
        updated = {**previous, **{key: item[key] for key in ('rotation', 'side')}, 'at': fragments.shift(item['at'], offset)}
        matched[item['ref']] = previous
        objects['placement'].append(updated)
    nets = schematic.pcb_nets(schematic.analyze(diagram, catalog=catalog)[0], active.values())
    mapped, local = destination_nets(source, layout, matched, root, board.pin_nets({'nets': nets}))
    moved = {item[UID]: item for item in objects['placement']}
    result = {**layout, 'placements': [moved.get(item[UID], item) for item in layout['placements']],
              'local_nets': [*layout['local_nets'], *local]}
    for kind in COPIED_KINDS:
        field, _, prefix = fragments.BOARD_OBJECTS[kind]
        new_items = objects[kind] = []
        if not source[field]:
            continue
        collection = result[field] = list(layout[field])
        for original in source[field]:
            item = deepcopy(original)
            if item.get('net') is not None:
                net = item['net']
                if net not in mapped:
                    raise ProjectError(f'找不到模板走线对应的网络 {net}')
                item['net'] = mapped[net]
            fragments.translate_board(item, offset)
            item['id'] = project.next_id(collection, 'TPad' if item.get('testpoint') else prefix)
            if item.get('testpoint'):
                item['number'] = testpoints.pasted_number(item['number'], collection)
            collection.append(item)
            new_items.append(item)
    if verify:
        check_placement(layout, result, objects['placement'], catalog)
        project.validate_layout(result, catalog)
    return result, objects


def check_placement(before, after, placements, catalog):
    layers = board.copper_layers(after)
    boundary = profile.Boundary(after['outline'])
    cutouts = [profile.Boundary(item['shape']) for item in after['cutouts']]
    refs = {item['ref'] for item in placements}
    fixed = [item for item in before['placements'] if item['ref'] not in refs]
    occupied = [(item, profile.Boundary(profile.rectangle(board.body_bounds(item, catalog.footprints[item['footprint']])))) for item in fixed]
    for item in placements:
        body = profile.Boundary(profile.rectangle(board.footprint_bounds(item, catalog, layers)))
        if not boundary.encloses(body) or any(cutout.overlaps(body) for cutout in cutouts):
            raise ProjectError(f'模块元件 {item["ref"]} 超出板框或进入挖槽，请换个位置')
        body = profile.Boundary(profile.rectangle(board.body_bounds(item, catalog.footprints[item['footprint']])))
        if conflict := next((other['ref'] for other, region in occupied if other['side'] == item['side'] and region.overlaps(body)), ''):
            raise ProjectError(f'模块元件 {item["ref"]} 与现有元件 {conflict} 重叠')
    previous = {item['ref']: item for item in before['placements']}
    moved = {item['ref'] for item in placements if item != previous[item['ref']]}
    if moved:
        copper = list(board.copper_shapes(before, catalog))
        moving_keys = {('placement', ref) for ref in moved}
        fixed_copper = [shape for shape in copper if board.object_ref(shape.key) not in moving_keys]
        for pad in copper:
            kind, ref = board.object_ref(pad.key)
            if kind == 'placement' and ref in moved and any(set(pad.layers) & set(fixed.layers) and pad.distance_to(fixed) <= profile.EPS for fixed in fixed_copper):
                raise ProjectError(f'{ref} 已接到板上的铜箔，移动会断线；请先处理原有布线')

    def fingerprint(issue):
        return issue['code'], tuple(issue.get('object', ())), tuple(issue.get('at', ())), issue['message']

    baseline = {fingerprint(issue) for issue in board.analyze(before, catalog=catalog)[0]}
    for issue in board.analyze(after, catalog=catalog)[0]:
        if issue['severity'] == 'error' and issue['code'] != 'unrouted' and fingerprint(issue) not in baseline:
            raise ProjectError(f'放置模板会引入 DRC 错误：{issue["message"]}')


def apply_layout(document, data, catalog):
    root = data['root']
    result, objects = plan_layout(document, root, data['at'], catalog)
    document['pcb'].update(result)
    project.find(document['schematic']['module_layouts'], 'root', root)['applied_at'] = point(data['at'], 'PCB 模板落位')
    return {'root': root, 'objects': {kind: len(items) for kind, items in objects.items()}}
