from bisect import bisect_left, bisect_right
from collections import defaultdict
import re

from . import bus, network_marks, references, schematic_masks, wire_markers
from .geometry import Groups, distance, point_segment_distance, transform
from .library import BUILTIN

DEFAULT_SHEET = 'P1'
LEGACY_CONTENTS = ('parts', 'wires', 'labels', 'connectors', 'no_connects', 'texts')
HIERARCHY_CONTENTS = (*LEGACY_CONTENTS, 'buses', 'bus_entries', 'ports', 'blocks')
GRAPHIC_CONTENTS = (*HIERARCHY_CONTENTS, 'graphics')
TABLE_CONTENTS = (*GRAPHIC_CONTENTS, 'tables')
SHORT_CONTENTS = (*TABLE_CONTENTS, 'shorts')
NETWORK_CONTENTS = (*SHORT_CONTENTS, 'power_flags', 'diff_markers')
SHEET_CONTENTS = (*NETWORK_CONTENTS, 'mask_regions')
MARK_COLLECTIONS = {'label': 'labels', 'connector': 'connectors', 'port': 'ports', 'power': 'power_flags'}
ANCHOR_COLLECTIONS = {**MARK_COLLECTIONS, 'diffmarker': 'diff_markers'}
PROBE_SYMBOL = 'testpoint'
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


def testpoint_origin(at, rotation, catalog=BUILTIN):
    offset = transform(catalog.symbols[PROBE_SYMBOL].pins[0].at, (0, 0), rotation)
    return transform((-offset[0], -offset[1]), at)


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


def mask_context(diagram, catalog):
    pages = {page['id']: page for page in diagram['sheets']}
    coverage = {identity: mask for identity, page in pages.items()
                if (mask := schematic_masks.Coverage(page.get('mask_regions', ())))}
    hidden_sheets = set()
    hidden_blocks = {}
    for identity, mask in coverage.items():
        blocks = [block for block in pages[identity]['blocks'] if mask.block(block, *block_geometry(pages[block['child']]))]
        hidden_blocks[identity] = {block['id'] for block in blocks}
        pending = [block['child'] for block in blocks]
        for child in pending:
            if child not in hidden_sheets:
                hidden_sheets.add(child)
                pending.extend(block['child'] for block in pages[child]['blocks'])
    hidden_parts = {identity: {part['ref'] for part in pages[identity]['parts']
                               if mask.part(part, catalog.symbols[part['symbol']])}
                    for identity, mask in coverage.items() if identity not in hidden_sheets}
    return pages, coverage, hidden_sheets, hidden_blocks, hidden_parts


def active_parts(diagram, catalog=BUILTIN, *, purpose=None):
    pages, _, hidden_sheets, _, hidden_parts = mask_context(diagram, catalog)
    return [part for identity, page in pages.items() if identity not in hidden_sheets for part in page['parts']
            if part['ref'] not in hidden_parts.get(identity, ()) and (purpose is None or part.get(purpose, True))]


def pcb_nets(nets, parts):
    allowed = {part['ref'] for part in parts}
    return [{**net, 'pins': pins} for net in nets if (pins := [pin for pin in net['pins'] if pin[0] in allowed])]


def masked_page(page, pages, mask, hidden_blocks, hidden_parts, catalog):
    pins = pin_positions(page, catalog=catalog, pages=pages)
    disabled = {key for key in pins if (key[0] in hidden_parts if len(key) == 2 else key[1] in hidden_blocks)}
    parts = [part for part in page['parts'] if part['ref'] not in hidden_parts]
    blocks = [block for block in page['blocks'] if block['id'] not in hidden_blocks]
    for part in parts:
        symbol = catalog.symbols[part['symbol']]
        for pin in symbol.pins:
            key = part['ref'], pin.number
            if mask.covers((pins[key], transform(schematic_masks.pin_end(symbol, pin), part['at'], part['rotation']))):
                disabled.add(key)
    for block in blocks:
        for port, _, inner in block_geometry(pages[block['child']])[1]:
            key = 'block', block['id'], port['id']
            if mask.covers((pins[key], transform(inner, block['at']))):
                disabled.add(key)

    def detached(anchor):
        return pins[pin_key(anchor)] if isinstance(anchor, dict) and pin_key(anchor) in disabled else anchor

    buses = [item for item in page['buses'] if not mask.covers(item['points'])]
    bus_ids = {item['id'] for item in buses}
    projected = {**page, 'parts': parts, 'blocks': blocks, 'buses': buses,
                 'wires': [{**item, 'points': [detached(at) for at in item['points']]} for item in page['wires']
                           if not mask.covers(wire_points(pins, item))],
                 'bus_entries': [item for item in page['bus_entries'] if item['bus'] in bus_ids
                                 and not mask.covers((item['at'], item['anchor']))],
                 'shorts': [item for item in page['shorts'] if not mask.covers(wire_markers.terminals(item))],
                 'no_connects': [item for item in page['no_connects'] if (item['ref'], item['pin']) not in disabled
                                 and not mask.covers((pins[item['ref'], item['pin']],))]}
    for collection in ANCHOR_COLLECTIONS.values():
        projected[collection] = [{**item, 'anchor': detached(item['anchor'])} for item in page[collection]
                                 if not mask.covers((anchor_at(pins, item['anchor']),))]
    return projected, disabled


def electrical_points(sheet, pins, marks):
    return set(pins.values()) | {at for _, _, at in marks} | {at for item in sheet['shorts'] for at in wire_markers.terminals(item)}


def join_sheet(groups, sheet_id, wires, terminals_and_marks, observations):
    points = terminals_and_marks | {point for path in wires.values() for point in path}
    ordered = sorted(points | observations.keys())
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
            for point in matches:
                if point in observations:
                    observations[point].add(start)
            matches = sorted((point for point in matches if point in points), key=lambda point: distance(point, start))
            for first, second in zip(matches, matches[1:]):
                groups.join((sheet_id, first), (sheet_id, second))
                neighbors[first].add(second)
                neighbors[second].add(first)
    return neighbors


def natural_name(name):
    return tuple(int(token) if index % 2 else token.casefold() for index, token in enumerate(re.split(r'([0-9]+)', name)))


def analyze(diagram, membership=None, catalog=BUILTIN, *, short_aliases=None, wire_data=None):
    groups = Groups()
    local_names, global_names = {}, {}
    geometries, junctions, electrical = {}, {}, {}
    connector_pages = defaultdict(set)
    shorts = []
    loose_power = set()
    surface_wires, local_ports, observed = {}, set(), {}
    flexible = diagram.get('wire_mode') == 'flexible'
    pages, masks, hidden_sheets, hidden_blocks, hidden_parts = mask_context(diagram, catalog)
    owners = sheet_owners(pages.values())
    junctions.update({identity: [] for identity in hidden_sheets})
    sheets, disabled_pins = {}, {}
    for identity, page in pages.items():
        if identity in hidden_sheets:
            continue
        if identity in masks:
            page, disabled_pins[identity] = masked_page(page, pages, masks[identity], hidden_blocks[identity], hidden_parts[identity], catalog)
        sheets[identity] = page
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
        return kind == 'power' or (not depths[sheet_id] and (kind == 'connector' or (kind == 'label' and diagram['global_labels'])))

    issues = []
    for sheet_id, sheet in sheets.items():
        issues.extend({'severity': 'warning', 'code': 'reference-unassigned', 'message': f'{references.display(part)} 尚未分配位号',
                       'sheet': sheet_id, 'object': ['part', part['ref']], 'at': part['at']}
                      for part in sheet['parts'] if references.PENDING in part)
        pins, wires, marks = sheet_geometry(sheet, catalog, pages)
        if disabled := disabled_pins.get(sheet_id):
            pins = {key: at for key, at in pins.items() if key not in disabled}
        geometries[sheet_id] = pins, wires, marks
        electrical.update({(part['ref'], pin.number): pin.electrical for part in sheet['parts']
                           for pin in catalog.symbols[part['symbol']].pins})
        occupied = electrical_points(sheet, pins, marks)
        queried = {anchor_at(pins, item['anchor']) for item in sheet['diff_markers']}
        observations = observed[sheet_id] = {at: {at} if at in occupied else set() for at in queried}
        neighbors = join_sheet(groups, sheet_id, wires, occupied, observations)
        junctions[sheet_id] = sorted(point for point, attached in neighbors.items() if len(attached) > 2)
        if sheet['power_flags']:
            connected = set(pins.values()) | set(neighbors) | {at for item in sheet['shorts'] for at in wire_markers.terminals(item)}
            for item in sheet['power_flags']:
                at = anchor_at(pins, item['anchor'])
                if at not in connected:
                    loose_power.add((sheet_id, item['id']))
                    issues.append({'severity': 'warning', 'code': 'power-unconnected', 'sheet': sheet_id, 'at': list(at),
                                   'object': ['power', item['id']], 'message': f'电源标识 {item["name"]} 未接到引脚或导线'})
        if sheet['shorts']:
            occupied = set(neighbors) | set(pins.values()) | {point for _, _, point in marks}
            terminals = [(item, *wire_markers.terminals(item)) for item in sheet['shorts']]
            terminal_counts = defaultdict(int)
            for _, first, last in terminals:
                terminal_counts[first] += 1
                terminal_counts[last] += 1
            for item, first, last in terminals:
                shorts.append((sheet_id, item, first, last))
                if any(at not in occupied and terminal_counts[at] < 2 for at in (first, last)):
                    issues.append({'severity': 'warning', 'code': 'short-unconnected', 'sheet': sheet_id, 'at': item['at'],
                                   'object': ['short', item['id']], 'message': f'短接符 {item["id"]} 有端点未接线'})
        surface = defaultdict(list)
        for kind, mark, point in marks:
            surface[groups.root((sheet_id, point))].append((kind, mark))
        surface_names = {root: sorted({mark['name'] for _, mark in entries}, key=lambda name: (natural_name(name), name))
                         for root, entries in surface.items()}
        if 'wire_mode' in diagram and sheet_id not in owners:
            local_ports.update((sheet_id, mark['id']) for root, entries in surface.items() if len(surface_names[root]) > 1
                               for kind, mark in entries if kind == 'port')
        if wire_data is not None:
            surface_wires[sheet_id] = {identity: surface_names.get(groups.root((sheet_id, path[0])), [])
                                       for identity, path in wires.items()}
        for kind, mark, point in marks:
            name, location = mark['name'], (sheet_id, point)
            groups.join(local_names.setdefault((sheet_id, name), location), location)
            if kind == 'connector':
                connector_pages[name].add(sheet_id)
            if global_mark(kind, sheet_id):
                groups.join(global_names.setdefault(name, location), location)

    for sheet_id, sheet in sheets.items():
        for block in sheet['blocks']:
            child_id = block['child']
            child_pins = geometries[child_id][0]
            for port in sheets[child_id]['ports']:
                key = 'block', block['id'], port['id']
                if key in geometries[sheet_id][0]:
                    groups.join((sheet_id, geometries[sheet_id][0][key]), (child_id, anchor_at(child_pins, port['anchor'])))
            if not pages[child_id]['ports']:
                issues.append({'severity': 'warning', 'code': 'block-no-port', 'sheet': sheet_id, 'at': block['at'],
                               'object': ['block', block['id']], 'message': f'层次图 {block["id"]} 的子页还没有网络端口'})

    preference = {'power': -1, 'connector': 0, 'label': 1, 'busentry': 2, 'port': 3}

    def priority(entry, natural=False):
        kind, mark, sheet_id, _ = entry
        name = mark['name']
        order = (natural_name(name), name, preference[kind]) if natural else (preference[kind], name)
        return not natural and kind != 'power', 0 if kind == 'power' else depths[sheet_id], not global_mark(kind, sheet_id), *order, sheet_id

    def scoped_name(entry):
        kind, mark, sheet_id, _ = entry
        name = mark['name']
        return name if global_mark(kind, sheet_id) else f'N${sheet_id}/{name}'

    physical_names = defaultdict(list)
    for sheet_id, (_, _, marks) in geometries.items():
        for kind, mark, point in marks:
            physical_names[groups.root((sheet_id, point))].append((kind, mark, sheet_id, point))
    conflicts = []
    for root, entries in physical_names.items():
        explicit = defaultdict(list)
        for entry in entries:
            if entry[0] != 'port' or (entry[2], entry[1]['id']) in local_ports:
                explicit[entry[2] if depths[entry[2]] else ''].append(entry)
        for entries in explicit.values():
            names = {entry[1]['name'] for entry in entries}
            if len(names) > 1:
                ordered = sorted(names, key=lambda name: (natural_name(name), name))
                preferred = min(entries, key=priority)
                if wire_data is not None:
                    fixed = {mark['name'] for kind, mark, _, _ in entries if kind == 'busentry'}
                    conflicts.append((root, {'names': ordered, 'preferred': preferred[1]['name'],
                                             'allowed': [name for name in ordered if not fixed - {name}],
                                             'marks': [{'kind': entry[0], 'id': entry[1]['id'], 'sheet': entry[2], 'name': entry[1]['name'],
                                                        'net': scoped_name(entry), 'at': list(entry[3])} for entry in entries]}, entries))
                if not flexible:
                    kind, mark, sheet_id, at = preferred
                    issues.append({'severity': 'error', 'code': 'label-conflict', 'sheet': sheet_id, 'at': list(at),
                                   'object': [kind, mark['id']], 'message': f'同一根网连接了多个不同标签或网络标识：{"、".join(ordered)}'})

    unlabelled = defaultdict(list)
    if short_aliases is not None and shorts:
        for sheet_id, (pins, _, _) in geometries.items():
            for pin, at in pins.items():
                if len(pin) == 2 and (root := groups.root((sheet_id, at))) not in physical_names:
                    unlabelled[root].append(pin)
    for sheet_id, _, first, last in shorts:
        groups.join((sheet_id, first), (sheet_id, last))
    short_roots = {groups.root((sheet_id, first)) for sheet_id, _, first, _ in shorts}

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

    no_connects = {(item['ref'], item['pin']) for sheet in sheets.values() for item in sheet['no_connects']}
    nets, name_by_root = [], {}
    for root, marks in marks_by_root.items():
        preferred = min(marks, key=lambda entry: priority(entry, root in short_roots))
        kind, mark, sheet_id, point = preferred
        name = mark['name']
        name_by_root[root] = scoped_name(preferred)
        if not pins_by_root.get(root) and not (kind == 'power' and (sheet_id, mark['id']) in loose_power):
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
    if short_aliases is not None:
        for original, entries in physical_names.items():
            root = groups.root(original)
            if root in short_roots:
                before = scoped_name(min(entries, key=priority))
                after = name_by_root[root]
                if before != after:
                    short_aliases[before] = after
        for original, members in unlabelled.items():
            root = groups.root(original)
            if len(members) > 1 and root in short_roots and (after := name_by_root.get(root)):
                before = 'N$' + '.'.join(min(members))
                if before != after:
                    short_aliases[before] = after
    net_set = {net['name'] for net in nets}
    diff_membership, marked, paired_markers = {}, set(), []
    for sheet_id, sheet in sheets.items():
        pins = geometries[sheet_id][0]
        diff_membership[sheet_id] = {}
        for item in sheet['diff_markers']:
            at = anchor_at(pins, item['anchor'])
            roots = {groups.root((sheet_id, root_at)) for root_at in observed[sheet_id][at]}
            name = name_by_root.get(next(iter(roots))) if len(roots) == 1 else None
            diff_membership[sheet_id][item['id']] = name
            if name in net_set and network_marks.split_net(name):
                marked.add(name)
                paired_markers.append((sheet_id, item, at, name))
            else:
                issue = ('标识位于未连接的交叉线上，请移到其中一条线上' if len(roots) > 1 else
                         '请将差分对标识接到命名为 _P/_N 或 +/- 的网络')
                issues.append({'severity': 'warning', 'code': 'diffmarker-network', 'sheet': sheet_id, 'at': list(at),
                               'object': ['diffmarker', item['id']], 'message': issue})
    pairs = network_marks.infer_pairs(marked)
    paired = set().union(*(network_marks.pair_nets(pair) for pair in pairs))
    for sheet_id, item, at, name in paired_markers:
        if name not in paired:
            issues.append({'severity': 'warning', 'code': 'diffmarker-unpaired', 'sheet': sheet_id, 'at': list(at),
                           'object': ['diffmarker', item['id']], 'message': f'{name} 缺少带标识的差分互补网络'})
    if wire_data is not None:
        aliases = defaultdict(set)
        if flexible:
            for original, _, entries in conflicts:
                after = name_by_root.get(groups.root(original))
                if after in net_set:
                    for entry in entries:
                        before = scoped_name(entry)
                        if before not in net_set:
                            aliases[before].add(after)
        resolved = {before: after for before, after in diagram.get('resolved_nets', {}).items()
                    if before not in net_set and after in net_set}
        testpoints = []
        for identity, page in sheets.items():
            pins = geometries[identity][0]
            for part in page['parts']:
                if part['symbol'] == PROBE_SYMBOL:
                    at = pins.get((part['ref'], '1'))
                    net = name_by_root.get(groups.root((identity, at))) if at is not None else None
                    testpoints.append({'sheet': identity, 'ref': part['ref'], 'value': part['value'],
                                       'net': net, 'at': list(at) if at is not None else None, 'to_pcb': part.get('to_pcb', True)})
        wire_data.update(conflicts=[item for _, item, _ in conflicts], pairs=pairs, testpoints=testpoints,
                         part_sheets={part['ref']: identity for identity, page in sheets.items() for part in page['parts']},
                         masked_sheets=sorted(hidden_sheets),
                         wire_names={identity: surface_wires.get(identity, {}) for identity in pages},
                         aliases={**resolved, **{before: next(iter(after)) for before, after in aliases.items() if len(after) == 1}})
    if membership is not None:
        for identity in pages:
            membership[identity] = {kind: {} for kind in ('wire', *ANCHOR_COLLECTIONS, 'busentry', 'block_pin', 'pin', 'short')}
        for sheet_id, (pins, wires, marks) in geometries.items():
            entries = membership[sheet_id]
            for identity, path in wires.items():
                entries['wire'][identity] = name_by_root.get(groups.root((sheet_id, path[0])))
            for kind, mark, point in marks:
                entries[kind][mark['id']] = name_by_root.get(groups.root((sheet_id, point)))
            entries['diffmarker'] = diff_membership[sheet_id]
            entries['pin'] = {'.'.join(key): name_by_root.get(groups.root((sheet_id, point)))
                              for key, point in pins.items() if len(key) == 2}
            entries['block_pin'] = {f'{key[1]}.{key[2]}': name_by_root.get(groups.root((sheet_id, point)))
                                    for key, point in pins.items() if len(key) == 3}
        for sheet_id, item, first, _ in shorts:
            membership[sheet_id]['short'][item['id']] = name_by_root.get(groups.root((sheet_id, first)))
    return sorted(nets, key=lambda net: net['name']), issues, junctions
