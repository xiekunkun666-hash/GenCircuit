from . import network_marks
from .validation import ProjectError, array, identifier, lookup, mapping, number, title, unique


CLASS_RULES = ('clearance', 'track_width', 'via_diameter', 'via_drill')
LENGTH_RULES = ('max_delta',)
KINDS = {'netclass': ('net_classes', '网络类', 'Class', CLASS_RULES),
         'lengthgroup': ('length_groups', '等长网络组', 'Length', LENGTH_RULES)}
FIELDS = tuple(config[0] for config in KINDS.values())
SIDE_FIELD = 'pcb_side'
DEFAULT_DELTA = 0.5


def record(item, kind, *, allow_source=False):
    _, label, _, fields = lookup(kind, KINDS, '网络分组类型')
    mapping(item, label, ('id', 'name', 'nets', *fields), ('source',) if allow_source else ())
    nets = [title(name, '网络名称') for name in array(item['nets'], '成员网络')]
    unique(nets, f'{label}成员网络')
    result = {'id': identifier(item['id'], f'{label} ID'), 'name': title(item['name'], f'{label}名称'), 'nets': nets}
    if kind == 'netclass':
        result.update(clearance=number(item['clearance'], '最小铜间距 (mm)', 0.01, 20),
                      track_width=number(item['track_width'], '最小线宽 (mm)', 0.01, 20),
                      via_diameter=number(item['via_diameter'], '过孔外径 (mm)', 0.1, 20),
                      via_drill=number(item['via_drill'], '过孔孔径 (mm)', 0.05, 10))
        if result['via_drill'] >= result['via_diameter']:
            raise ProjectError('网络类过孔外径必须大于孔径')
    else:
        result['max_delta'] = number(item['max_delta'], '最大铜走线长度差 (mm)', 0, 10000)
    if 'source' in item:
        lookup(item['source'], {'schematic': True}, f'{label}来源')
        result['source'] = item['source']
    return result


def validate(items, kind, *, names=None, max_width=20, allow_source=False):
    _, label, _, _ = KINDS[kind]
    assigned = {}
    for item in array(items, f'{label}列表'):
        if record(item, kind, allow_source=allow_source) != item:
            raise ProjectError(f'{label}名称或成员网络首尾不能有空格')
        if kind == 'netclass' and item['track_width'] > max_width:
            raise ProjectError(f'网络类 {item["name"]} 的最小线宽大于 PCB 最大线宽')
        for name in item['nets']:
            if names is not None and name not in names:
                raise ProjectError(f'PCB 中找不到网络 {name}，请更新 PCB')
            if name in assigned:
                raise ProjectError(f'网络 {name} 只能加入一个{label}：{assigned[name]}、{item["name"]}')
            assigned[name] = item['name']
    unique([item['id'] for item in items], f'{label} ID')
    unique([item['name'].casefold() for item in items], f'{label}名')


def owners(groups):
    return {name: group for group in groups for name in group['nets']}


def remapped(groups, names, renames, merges):
    assigned = owners(groups)
    claimed = {new: assigned[old]['id'] for old, new in renames.items() if old in assigned}
    for old, group in assigned.items():
        if old not in renames and old not in merges:
            claimed.setdefault(old, group['id'])
    for old, new in sorted(merges.items()):
        if old in assigned:
            claimed.setdefault(new, assigned[old]['id'])
    members = {}
    for name in names:
        if name in claimed:
            members.setdefault(claimed[name], []).append(name)
    return [{**group, 'nets': members.get(group['id'], [])} for group in groups]


def follow_schematic(diagram, names, aliases):
    for field in FIELDS:
        groups = diagram.get(field, ())
        assigned = owners(groups)
        candidates = {old: new for old, new in aliases.items() if old in assigned and old not in names and new in names}
        claims = {}
        for old, new in candidates.items():
            claims.setdefault(new, set()).add(assigned[old]['id'])
        for group in groups:
            updated = []
            for old in group['nets']:
                new = candidates.get(old, old)
                owner = assigned.get(new)
                available = claims.get(new) == {group['id']} and (owner is None or owner is group)
                updated.append(new if available else old)
            group['nets'] = list(dict.fromkeys(updated))


def transfer(entry, kind, names, aliases):
    members = sorted({name if name in names else aliases.get(name, name) for name in entry['nets']})
    prefix = 'SchClass' if kind == 'netclass' else 'SchLen'
    return {**entry, 'id': network_marks.pair_key(prefix, entry['id']), 'nets': members, 'source': 'schematic'}


def summary(group, kind):
    if not group:
        return ''
    members = '、'.join(group['nets']) or '无成员'
    if kind == 'netclass':
        return f'{members} · 宽 {group["track_width"]:g} / 距 {group["clearance"]:g} / 孔 {group["via_diameter"]:g}:{group["via_drill"]:g} mm'
    return f'{members} · 公差 {group["max_delta"]:g} mm'


def reports(section, kind, names, lengths=None):
    field = lookup(kind, KINDS, '网络分组类型')[0]
    rows = []
    for group in section.get(field, ()):
        row = {**group, 'missing': sorted(set(group['nets']) - names)}
        if kind == 'lengthgroup' and lengths is not None:
            measured = {name: round(lengths.get(name, 0), 6) for name in group['nets'] if name in names}
            row.update(lengths_mm=measured, delta_mm=round(max(measured.values()) - min(measured.values()), 6)
                       if len(measured) > 1 and all(measured.values()) else None)
        rows.append(row)
    return rows


def report(section, names, *, pcb=False):
    lengths = network_marks.lengths(section) if pcb else None
    return {'networks': sorted(names), **{field: reports(section, kind, names, lengths) for kind, (field, *_) in KINDS.items()}}


def length_violations(layout, unrouted):
    groups = [group for group in layout.get('length_groups', ()) if len(group['nets']) > 1 and not set(group['nets']) & unrouted]
    if not groups:
        return
    lengths = network_marks.lengths(layout)
    tracks = {}
    for track in layout['tracks']:
        tracks.setdefault(track['net'], track)
    for group in groups:
        if any(not lengths.get(name) for name in group['nets']):
            continue
        shortest = min(group['nets'], key=lengths.__getitem__)
        longest = max(group['nets'], key=lengths.__getitem__)
        delta = lengths[longest] - lengths[shortest]
        if delta > group['max_delta'] + 1e-8:
            yield f'{group["name"]}：{longest} 与 {shortest} 的累计铜走线长度差 {delta:.3f} mm，大于 {group["max_delta"]:g} mm', tracks[longest]
