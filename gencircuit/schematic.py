from bisect import bisect_left, bisect_right
from collections import defaultdict

from . import bus, references
from .geometry import Groups, distance, point_segment_distance, transform
from .library import BUILTIN

DEFAULT_SHEET = 'P1'
LEGACY_CONTENTS = ('parts', 'wires', 'labels', 'connectors', 'no_connects', 'texts')
HIERARCHY_CONTENTS = (*LEGACY_CONTENTS, 'buses', 'bus_entries', 'ports', 'blocks')
SHEET_CONTENTS = (*HIERARCHY_CONTENTS, 'graphics')
MARK_COLLECTIONS = {'label': 'labels', 'connector': 'connectors', 'port': 'ports'}
CONNECTOR_DIRECTIONS = {'input': '输入', 'output': '输出', 'bidirectional': '双向'}


def new_sheet(identity=DEFAULT_SHEET, name='原理图'):
    return {'id': identity, 'name': name, 'next_port_slot': 0, **{field: [] for field in SHEET_CONTENTS}}


def all_parts(diagram):
    return [part for sheet in diagram['sheets'] for part in sheet['parts']]


def sheet_index(diagram):
    owners = sheet_owners(diagram['sheets'])
    return [{'id': sheet['id'], 'name': sheet['name'], 'index': index, 'parent': owners.get(sheet['id'], ('', ''))[0],
             **{field: len(sheet[field]) for field in SHEET_CONTENTS}}
            for index, sheet in enumerate(diagram['sheets'])]


def sheet_owners(sheets):
    return {block['child']: (sheet['id'], block['id']) for sheet in sheets for block in sheet['blocks']}


def block_geometry(child):
    width, height = 200, 70
    pins = []
    for port in child['ports']:
        elevation = 40 + port['slot'] * 30
        outer, inner = (width + 20, width) if port['direction'] == 'output' else (-20, 0)
        pins.append((port, (outer, elevation), (inner, elevation)))
        height = max(height, elevation + 30)
    return (0, 0, width, height), pins


def pin_positions(sheet, preview=None, catalog=BUILTIN, pages=None):
    preview = preview or {}
    positions = {(part['ref'], pin.number): transform(pin.at, preview.get(part['ref'], part['at']), part['rotation'])
                 for part in sheet['parts'] for pin in catalog.symbols[part['symbol']].pins}
    for block in sheet['blocks']:
        origin = preview.get(('block', block['id']), block['at'])
        for port, outer, _ in block_geometry(pages[block['child']])[1]:
            positions['block', block['id'], port['id']] = transform(outer, origin)
    return positions


def pin_key(anchor):
    return tuple(anchor['pin']) if 'pin' in anchor else ('block', *anchor['block'])


def pin_anchor(key):
    return {'pin': list(key)} if len(key) == 2 else {'block': list(key[1:])}


def anchor_at(pins, anchor):
    if isinstance(anchor, dict):
        return pins[pin_key(anchor)]
    return tuple(round(value, 6) for value in anchor)


def wire_points(pins, wire):
    return [anchor_at(pins, anchor) for anchor in wire['points']]


def sheet_geometry(sheet, catalog=BUILTIN, pages=None):
    pins = pin_positions(sheet, catalog=catalog, pages=pages)
    wires = {wire['id']: wire_points(pins, wire) for wire in sheet['wires']}
    marks = [(kind, mark, anchor_at(pins, mark['anchor']))
             for kind, collection in MARK_COLLECTIONS.items() for mark in sheet[collection]]
    member_names = {item['id']: bus.members(item['name']) for item in sheet['buses']}
    marks.extend(('busentry', {**entry, 'name': member_names[entry['bus']][entry['member']]}, tuple(entry['anchor']))
                 for entry in sheet['bus_entries'])
    return pins, wires, marks


def join_sheet(groups, sheet_id, pins, wires, marks):
    points = set(pins.values()) | {point for path in wires.values() for point in path} | {point for _, _, point in marks}
    ordered = sorted(points)
    columns = [point[0] for point in ordered]
    neighbors = defaultdict(set)
    for path in wires.values():
        for start, end in zip(path, path[1:]):
            left, right = sorted((start[0], end[0]))
            low, high = sorted((start[1], end[1]))
            matches = [
                point for point in ordered[bisect_left(columns, left - 1e-6):bisect_right(columns, right + 1e-6)]
                if low - 1e-6 <= point[1] <= high + 1e-6 and point_segment_distance(point, start, end) <= 1e-6
            ]
            matches.sort(key=lambda point: distance(point, start))
            for first, second in zip(matches, matches[1:]):
                groups.join((sheet_id, first), (sheet_id, second))
                neighbors[first].add(second)
                neighbors[second].add(first)
    return sorted(point for point, attached in neighbors.items() if len(attached) > 2)


def analyze(diagram, membership=None, catalog=BUILTIN):
    groups = Groups()
    local_names, global_names = {}, {}
    geometries, junctions, electrical = {}, {}, {}
    connector_pages = defaultdict(set)
    sheets = diagram['sheets']
    pages = {sheet['id']: sheet for sheet in sheets}
    owners = sheet_owners(sheets)
    depths = {}
    for sheet_id in pages:
        chain, current = [], sheet_id
        while current not in depths and current in owners:
            chain.append(current)
            current = owners[current][0]
        depth = depths.setdefault(current, 0)
        for descendant in reversed(chain):
            depth += 1
            depths[descendant] = depth

    def global_mark(kind, sheet_id):
        return not depths[sheet_id] and (kind == 'connector' or (kind == 'label' and diagram['global_labels']))

    issues = []
    for sheet in sheets:
        sheet_id = sheet['id']
        issues.extend({'severity': 'warning', 'code': 'reference-unassigned', 'message': f'{references.display(part)} 尚未分配位号',
                       'sheet': sheet_id, 'object': ['part', part['ref']], 'at': part['at']}
                      for part in sheet['parts'] if references.PENDING in part)
        pins, wires, marks = geometries[sheet_id] = sheet_geometry(sheet, catalog, pages)
        electrical.update({(part['ref'], pin.number): pin.electrical for part in sheet['parts']
                           for pin in catalog.symbols[part['symbol']].pins})
        junctions[sheet_id] = join_sheet(groups, sheet_id, pins, wires, marks)
        for kind, mark, point in marks:
            name, location = mark['name'], (sheet_id, point)
            groups.join(local_names.setdefault((sheet_id, name), location), location)
            if kind == 'connector':
                connector_pages[name].add(sheet_id)
            if global_mark(kind, sheet_id):
                groups.join(global_names.setdefault(name, location), location)

    for sheet in sheets:
        sheet_id = sheet['id']
        for block in sheet['blocks']:
            child_id = block['child']
            child_pins = geometries[child_id][0]
            for port in pages[child_id]['ports']:
                outside = geometries[sheet_id][0]['block', block['id'], port['id']]
                groups.join((sheet_id, outside), (child_id, anchor_at(child_pins, port['anchor'])))
            if not pages[child_id]['ports']:
                issues.append({'severity': 'warning', 'code': 'block-no-port', 'sheet': sheet_id, 'at': block['at'],
                               'object': ['block', block['id']], 'message': f'层次图 {block["id"]} 的子页还没有网络端口'})

    pins_by_root = defaultdict(list)
    marks_by_root = defaultdict(list)
    wired_roots = set()
    for sheet_id, (pins, wires, marks) in geometries.items():
        wired_roots.update(groups.root((sheet_id, path[0])) for path in wires.values())
        for pin, point in pins.items():
            if len(pin) == 2:
                pins_by_root[groups.root((sheet_id, point))].append((pin, sheet_id, point))
        for kind, mark, point in marks:
            marks_by_root[groups.root((sheet_id, point))].append((kind, mark, sheet_id, point))
            if kind == 'connector' and (depths[sheet_id] or len(connector_pages[mark['name']]) < 2):
                issues.append({'severity': 'warning', 'code': 'connector-unpaired', 'sheet': sheet_id,
                               'message': f'跨页标识 {mark["name"]} 在其他图页没有同名标识',
                               'at': list(point), 'object': [kind, mark['id']]})

    no_connects = {(item['ref'], item['pin']) for sheet in diagram['sheets'] for item in sheet['no_connects']}
    nets, name_by_root = [], {}
    preference = {'connector': 0, 'label': 1, 'busentry': 2, 'port': 3}
    for root, marks in marks_by_root.items():
        def priority(entry):
            kind, mark, sheet_id, _ = entry
            return depths[sheet_id], not global_mark(kind, sheet_id), preference[kind], mark['name'], sheet_id

        kind, mark, sheet_id, point = min(marks, key=priority)
        name = mark['name']
        name_by_root[root] = name if global_mark(kind, sheet_id) else f'N${sheet_id}/{name}'
        explicit = defaultdict(list)
        for entry in marks:
            if entry[0] != 'port':
                explicit[entry[2] if depths[entry[2]] else ''].append(entry)
        for entries in explicit.values():
            names = {entry[1]['name'] for entry in entries}
            if len(names) > 1:
                conflict_kind, conflict, conflict_sheet, conflict_at = entries[0]
                issues.append({'severity': 'error', 'code': 'label-conflict', 'sheet': conflict_sheet, 'at': list(conflict_at),
                               'object': [conflict_kind, conflict['id']],
                               'message': f'同一根网连接了多个不同标签或总线成员：{"、".join(sorted(names))}'})
        if not pins_by_root.get(root):
            issues.append({'severity': 'warning', 'code': 'label-no-pin', 'sheet': sheet_id, 'at': list(point),
                           'object': [kind, mark['id']], 'message': f'网络 {name} 没有连接任何引脚'})
    for root, members in pins_by_root.items():
        members.sort()
        marks = marks_by_root.get(root, ())
        ref, number = members[0][0]
        if len(members) > 1 or marks:
            name = name_by_root.get(root, f'N${ref}.{number}')
            nets.append({'name': name, 'pins': [list(pin) for pin, _, _ in members]})
            name_by_root[root] = name
        elif (ref, number) not in no_connects and electrical[ref, number] != 'no_connect':
            _, sheet_id, point = members[0]
            issues.append({'severity': 'warning', 'code': 'pin-unconnected',
                           'message': f'{ref}.{number} 未连接', 'sheet': sheet_id, 'at': list(point), 'object': ['part', ref]})
        if len(members) > 1 or marks or root in wired_roots:
            for (ref, number), sheet_id, point in members:
                if (ref, number) in no_connects:
                    identity = f'{ref}.{number}'
                    issues.append({'severity': 'error', 'code': 'no-connect-wired', 'sheet': sheet_id, 'at': list(point),
                                   'object': ['noconnect', identity], 'message': f'{identity} 标为非连接，但仍有电气连接'})
                elif electrical[ref, number] == 'no_connect':
                    issues.append({'severity': 'error', 'code': 'pin-type-no-connect', 'sheet': sheet_id, 'at': list(point),
                                   'object': ['part', ref], 'message': f'{ref}.{number} 的引脚类型为不可连接，但已经接线'})
        drivers = [entry for entry in members if electrical[entry[0]] in ('output', 'power_out')]
        if len(drivers) > 1:
            (ref, _), sheet_id, point = drivers[0]
            names = '、'.join('.'.join(pin) for pin, _, _ in drivers)
            issues.append({'severity': 'error', 'code': 'output-conflict', 'sheet': sheet_id, 'at': list(point),
                           'object': ['part', ref], 'message': f'输出引脚直接相连：{names}'})
    if membership is not None:
        for sheet_id, (pins, wires, marks) in geometries.items():
            entries = membership[sheet_id] = {kind: {} for kind in ('wire', *MARK_COLLECTIONS, 'busentry', 'block_pin')}
            for identity, path in wires.items():
                entries['wire'][identity] = name_by_root.get(groups.root((sheet_id, path[0])))
            for kind, mark, point in marks:
                entries[kind][mark['id']] = name_by_root.get(groups.root((sheet_id, point)))
            entries['pin'] = {'.'.join(key): name_by_root.get(groups.root((sheet_id, point)))
                              for key, point in pins.items() if len(key) == 2}
            entries['block_pin'] = {f'{key[1]}.{key[2]}': name_by_root.get(groups.root((sheet_id, point)))
                                    for key, point in pins.items() if len(key) == 3}
    return sorted(nets, key=lambda net: net['name']), issues, junctions
