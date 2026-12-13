from copy import deepcopy

from . import library, profile, project, references, schematic
from .fragment_format import BOARD_OBJECTS, BOARD_RECORDS, FORMAT, LIBRARY_OBJECTS, SHEET_OBJECTS, VIEWS
from .fragment_geometry import origin
from .validation import ProjectError, array, identifier, lookup, title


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
