from collections import defaultdict
import csv
import hashlib
import io
import json

from . import board, library, netgroups, network_marks, profile, project, references, schematic, storage
from .validation import ProjectError, array, lookup, unique


TARGETS = {'pcb': 'PCB', 'schematic': '原理图'}
ACTIONS = {'add': '添加元件', 'remove': '移除元件', 'ref': '修改属性', 'device': '修改属性',
           'value': '修改属性', 'side': '翻面', 'net': '修改网络', 'erc': '电气错误', 'diffpair': '差分对', 'width': '设计规则',
           **{kind: label for kind, (_, label, *_) in netgroups.KINDS.items()}}
PROPERTIES = {'ref': '位号', 'device': '器件 / 封装', 'value': '数值 / 型号'}
UID = references.UID
PENDING = references.PENDING


def stamp(document, target, include_rules=False):
    payload = json.dumps((target, include_rules, document), sort_keys=True, separators=(',', ':')).encode('ascii')
    return hashlib.sha256(payload).hexdigest()


def pin_signature(symbol):
    return sorted((pin.number, pin.at, pin.electrical) for pin in symbol.pins)


def compatible(catalog, old, new):
    return old == new or pin_signature(catalog.symbols[old]) == pin_signature(catalog.symbols[new])


def update_component(document, data, catalog):
    place = project.find(document['pcb']['placements'], 'ref', data['ref'])
    part = next((part for part in schematic.all_parts(document['schematic']) if part[UID] == place[UID]), {})
    current = place.get('symbol') or part.get('symbol')
    symbol = data.get('symbol', current)
    if not symbol:
        raise ProjectError('请先为封装指定器件')
    device = lookup(symbol, catalog.symbols, '器件')
    if current is not None and not compatible(catalog, current, symbol):
        raise ProjectError('替换器件的引脚编号、位置或电气类型不同')
    if part and not compatible(catalog, part['symbol'], symbol):
        raise ProjectError('替换器件与对应原理图元件的引脚不兼容')
    footprint = data.get('footprint', place['footprint'] if current == symbol else device.footprint)
    if footprint not in catalog.choices[symbol]:
        raise ProjectError(f'{symbol} 与封装 {footprint} 不匹配')
    value = data.get('value', place.get('value', device.value) if current == symbol else device.value)
    place.update(symbol=symbol, footprint=footprint, value=project.component_value(value))


def pins_by_name(nets, identities):
    return {(identities.get(ref, '?' + ref), pad): net['name'] for net in nets for ref, pad in net['pins']}


def pin_groups(pins):
    grouped = defaultdict(set)
    for pin, name in pins.items():
        grouped[name].add(pin)
    return grouped


def net_renames(before, after):
    existing = {frozenset(pins): name for name, pins in pin_groups(before).items()}
    return {old: name for name, pins in pin_groups(after).items()
            if (old := existing.get(frozenset(pins))) is not None and old != name}


def schematic_network_state(diagram, catalog):
    shorts, wires = {}, {}
    nets = schematic.analyze(diagram, catalog=catalog, short_aliases=shorts, wire_data=wires)[0]
    identities = {part['ref']: part[UID] for part in schematic.all_parts(diagram)}
    return pins_by_name(nets, identities), {**shorts, **wires['aliases']}


def follow_schematic_groups(diagram, catalog, before):
    after, aliases = schematic_network_state(diagram, catalog)
    netgroups.follow_schematic(diagram, set(after.values()), {**net_renames(before, after), **aliases})


def automatic(name):
    return name is not None and name.startswith('N$') and '/' not in name


def with_designator(item, source):
    item['ref'] = source['ref']
    if PENDING in source:
        item[PENDING] = source[PENDING]
    else:
        item.pop(PENDING, None)


class Transfer:
    def __init__(self, document, target, catalog=None, *, include_rules=False):
        lookup(target, TARGETS, '变更目标')
        if type(include_rules) is not bool or (include_rules and target != 'pcb'):
            raise ProjectError('include_rules 是仅用于导入 PCB 的布尔值')
        self.document, self.target = document, target
        self.include_rules = include_rules
        self.catalog = library.Catalog(document['library']) if catalog is None else catalog
        self.diagram, self.layout = document['schematic'], document['pcb']
        self.parts = {part[UID]: part for part in schematic.active_parts(self.diagram, self.catalog, purpose='to_pcb')}
        self.sheets = {part[UID]: sheet['id'] for sheet in self.diagram['sheets'] for part in sheet['parts']}
        self.shielded = self.sheets.keys() - self.parts.keys()
        self.places = {place[UID]: place for place in self.layout['placements']}
        self.short_aliases = {}
        wire_data = {}
        nets, issues, _ = schematic.analyze(self.diagram, catalog=self.catalog, short_aliases=self.short_aliases, wire_data=wire_data)
        self.aliases = {**self.short_aliases, **wire_data['aliases']}
        self.schematic_names = {net['name'] for net in nets}
        self.to_groups = {}
        self.from_pairs = {pair['id']: pair for pair in self.layout.get('diff_pairs', []) if 'source' in pair}
        self.to_pairs = {}
        if include_rules:
            for source_kind, pairs in (('marker', wire_data['pairs']), ('manual', self.diagram.get('diff_pairs', []))):
                for pair in pairs:
                    identity = network_marks.pair_key('Sch', f'{source_kind}:{pair["id"]}')
                    self.to_pairs[identity] = {**pair, 'id': identity, 'source': 'schematic', 'origin': source_kind}
        self.from_schematic = pins_by_name(schematic.pcb_nets(nets, self.parts.values()),
                                          {part['ref']: identity for identity, part in self.parts.items()})
        self.from_board = pins_by_name(self.layout['nets'], {place['ref']: identity for identity, place in self.places.items()})
        self.rows = {}
        self.errors = [issue for issue in issues if issue['severity'] == 'error'] if target == 'pcb' else []
        if self.errors:
            for index, issue in enumerate(self.errors):
                kind, ref = issue.get('object', ('', ''))
                self.add(('erc', str(index)), issue['sheet'], '', '', reason=issue['message'],
                         focus={'view': 'schematic', 'sheet': issue['sheet'], 'kind': kind, 'ref': ref, 'at': issue.get('at', [])})
        else:
            self.compare()
            if include_rules:
                self.compare_rules(set(self.from_schematic.values()) | set(self.layout['local_nets']))

    def location(self, identity):
        if (self.target == 'schematic' or identity not in self.places) and identity in self.parts:
            return {'view': 'schematic', 'sheet': self.sheets[identity], 'kind': 'part', 'ref': self.parts[identity]['ref'], 'uid': identity}
        if identity in self.places:
            return {'view': 'pcb', 'sheet': '', 'kind': 'placement', 'ref': self.places[identity]['ref'], 'uid': identity}
        return {}

    def add(self, key, subject, before, after, *, detail='', reason='', focus=None, requires=''):
        kind, identity, *_ = key
        self.rows[key] = {'id': '/'.join(key), 'kind': kind, 'action': ACTIONS[kind], 'subject': subject, 'detail': detail,
                          'before': before, 'after': after, 'reason': reason, 'allowed': not reason, 'requires': requires,
                          'focus': self.location(identity) if focus is None else focus}

    def compare(self):
        forward = self.target == 'pcb'
        target, source = (self.places, self.parts) if forward else (self.parts, self.places)
        for identity in dict.fromkeys((*target, *source)):
            before, after = target.get(identity), source.get(identity)
            shielded = identity in self.shielded
            if before is None:
                side = board.PLACEMENT_SIDES.get(after.get(netgroups.SIDE_FIELD), '') if forward else ''
                self.add(('add', identity), after['ref'], '', references.display(after), detail=f'元件 · {side}' if side else '元件',
                         reason='' if forward else '原理图已屏蔽此元件' if shielded else 'PCB 独有的元件不能添加到原理图')
            elif after is None:
                self.add(('remove', identity), before['ref'], references.display(before), '', detail='元件 · 原理图已屏蔽' if shielded else '元件',
                         reason='' if forward else 'PCB 缺少此元件，原理图不会删除它')
            else:
                self.compare_part(identity, before, after)

        old, new = (self.from_board, self.from_schematic) if forward else (self.from_schematic, self.from_board)
        renamed = {} if forward else net_renames(old, new)
        for identity, pad in sorted(old.keys() | new.keys()):
            old_name, new_name = old.get((identity, pad)), new.get((identity, pad))
            if old_name == new_name or (automatic(old_name) and automatic(new_name) and renamed.get(old_name) == new_name):
                continue
            if forward and identity in self.places and identity not in self.parts:
                continue
            ref = (source.get(identity) or target.get(identity) or {'ref': identity.removeprefix('?')})['ref']
            self.add(('net', identity, pad), ref, old_name or '', new_name or '', detail=f'引脚 {pad}',
                     reason='' if forward else '网络变更不能回传到原理图',
                     requires=f'add/{identity}' if forward and identity not in target and identity in source else '')

    def compare_part(self, identity, before, after):
        subject = after['ref']
        if (before['ref'], before.get(PENDING)) != (after['ref'], after.get(PENDING)):
            self.add(('ref', identity), subject, references.display(before), references.display(after), detail=PROPERTIES['ref'])
        old_symbol, new_symbol = before.get('symbol'), after.get('symbol')
        if before['footprint'] != after['footprint'] or (new_symbol is not None and old_symbol != new_symbol):
            reason = ''
            if self.target == 'schematic':
                new_symbol = new_symbol or old_symbol
                if not compatible(self.catalog, old_symbol, new_symbol) or after['footprint'] not in self.catalog.choices[new_symbol]:
                    reason = '器件的引脚或封装不兼容，请到原理图中检查'
            self.add(('device', identity), subject, self.device_text(old_symbol, before), self.device_text(new_symbol, after),
                     detail=PROPERTIES['device'], reason=reason)
        if 'value' in after and before.get('value') != after['value']:
            self.add(('value', identity), subject, before.get('value', ''), after['value'], detail=PROPERTIES['value'])
        if self.target == 'pcb' and (side := after.get(netgroups.SIDE_FIELD)) and side != before['side']:
            self.add(('side', identity), subject, board.PLACEMENT_SIDES[before['side']], board.PLACEMENT_SIDES[side], detail='PCB 面别')

    def compare_rules(self, names):
        def summary(pair):
            return f'+ {pair["positive"]}  /  − {pair["negative"]}' if pair else ''

        local_ids = {pair['id'] for pair in self.layout.get('diff_pairs', []) if 'source' not in pair}
        for identity in sorted(self.from_pairs.keys() | self.to_pairs.keys()):
            old, new = self.from_pairs.get(identity), self.to_pairs.get(identity)
            if old == new:
                continue
            pair = new or old
            missing = network_marks.pair_nets(new) - names if new else set()
            reason = ('目标板有相同 ID 的手工差分对' if identity in local_ids else
                      f'找不到网络 {"、".join(sorted(missing))}' if missing else '')
            origin = {'marker': '标识生成', 'manual': '手工定义'}.get(pair.get('origin'), '原理图')
            change = '同步' if old and new else '添加' if new else '移除'
            self.add(('diffpair', identity), pair['name'], summary(old), summary(new),
                     detail=f'{change} / {origin}', reason=reason, focus={})
        self.compare_groups(names)
        if widths := self.diagram.get('pcb_widths'):
            previous = self.layout['rules']
            if any(previous.get(key) != value for key, value in widths.items()):
                def width_text(settings):
                    return ' / '.join(f'{settings[key]:g}' if key in settings else '—' for key in network_marks.WIDTH_FIELDS) + ' mm'

                adjusted = {key[1] for key, row in self.rows.items() if key[0] == 'netclass' and row['allowed']}
                desired = self.to_groups['netclass']
                remaining = [group for group in self.layout['net_classes'] if group['id'] not in adjusted]
                remaining.extend(desired[identity] for identity in adjusted if identity in desired)
                conflict = next((group['name'] for group in remaining if group['track_width'] > widths['max_track_width']), '')
                reason = f'PCB 网络类 {conflict} 的最小线宽超过新的最大线宽' if conflict else ''
                self.add(('width', 'routing'), '导线线宽', width_text(previous), width_text(widths),
                         detail='最小 / 默认 / 最大', reason=reason, focus={})

    def compare_groups(self, names):
        renames, merges = project.allowed_net_changes(self.layout, *self.net_name_changes(self.from_schematic))
        maximum = self.layout['rules'].get('max_track_width', 20)
        proposed_maximum = self.diagram.get('pcb_widths', {}).get('max_track_width', maximum)
        if any('source' not in group and group['track_width'] > proposed_maximum for group in self.layout['net_classes']):
            proposed_maximum = maximum
        forward_names = set(self.from_schematic.values())
        for kind, (field, label, *_) in netgroups.KINDS.items():
            stored = self.layout.get(field, ())
            old = {group['id']: {**group, 'nets': sorted(group['nets'])} for group in stored if 'source' in group}
            desired = [netgroups.transfer(group, kind, self.schematic_names, self.aliases) for group in self.diagram.get(field, ())]
            new = self.to_groups[kind] = {group['id']: group for group in desired}
            manual = [group for group in netgroups.remapped(stored, sorted(names), renames, merges) if 'source' not in group]
            claimed = netgroups.owners(manual)
            local_ids = {group['id'] for group in manual}
            local_names = {group['name'].casefold() for group in manual}
            incoming = defaultdict(list)
            for group in desired:
                for net in group['nets']:
                    incoming[net].append(group['name'])
            for identity in sorted(old.keys() | new.keys()):
                before, after = old.get(identity), new.get(identity)
                if before == after:
                    continue
                group = after or before
                reason = ''
                if after:
                    if missing := set(after['nets']) - forward_names:
                        reason = f'找不到可转到 PCB 的网络 {"、".join(sorted(missing))}'
                    elif identity in local_ids or after['name'].casefold() in local_names:
                        reason = f'目标板有重名或相同 ID 的手工{label}'
                    elif occupied := next((net for net in after['nets'] if net in claimed), ''):
                        reason = f'{occupied} 已加入 PCB 手工{label} {claimed[occupied]["name"]}'
                    elif repeated := next((net for net in after['nets'] if len(incoming[net]) > 1), ''):
                        reason = f'{repeated} 合并后同时属于原理图分组 {"、".join(incoming[repeated])}'
                    elif kind == 'netclass' and after['track_width'] > max(maximum, proposed_maximum):
                        reason = '网络类的最小线宽超过 PCB 最大线宽'
                change = '更新' if before and after else '添加' if after else '移除'
                self.add((kind, identity), group['name'], netgroups.summary(before, kind), netgroups.summary(after, kind),
                         detail=f'{change}{label}', reason=reason, focus={})

    def device_text(self, symbol, item):
        return f'{symbol} / {item["footprint"]}' if symbol else item['footprint']

    def report(self):
        rows = list(self.rows.values())
        count = sum(row['allowed'] for row in rows)
        return {'target': self.target, 'revision': self.document['revision'], 'include_rules': self.include_rules,
                 'preview': stamp(self.document, self.target, self.include_rules), 'rows': rows,
                'count': count, 'warnings': len(rows) - count, 'blocked': bool(self.errors)}

    def selected(self, changes):
        index = {row['id']: key for key, row in self.rows.items() if row['allowed']}
        keys = [lookup(identity, index, '可应用的变更；请重新预览') for identity in array(changes, '勾选的变更')]
        unique(keys, '勾选的变更')
        chosen = set(changes)
        for key in keys:
            row = self.rows[key]
            if row['requires'] and row['requires'] not in chosen:
                raise ProjectError(f'请同时勾选添加元件 {row["subject"]}，再更新它的网络')
        requested = set(keys)
        return [key for key in self.rows if key in requested]

    def apply(self, changes=None, update_track_nets=True):
        if self.errors:
            first = self.errors[0]
            raise ProjectError(f'{first["sheet"]}：{first["message"]}')
        keys = [key for key, row in self.rows.items() if row['allowed']] if changes is None else self.selected(changes)
        if keys:
            if self.target == 'pcb':
                self.to_board(keys, update_track_nets)
            else:
                self.to_schematic(keys)

    def to_schematic(self, keys):
        changes = {}
        for kind, identity in keys:
            part, place = self.parts[identity], self.places[identity]
            if kind == 'ref':
                changes[part['ref']] = place['ref'], place.get(PENDING)
            elif kind == 'device':
                part.update(symbol=place.get('symbol', part['symbol']), footprint=place['footprint'])
            elif kind == 'value':
                part['value'] = place['value']
        project.reassign_schematic(self.diagram, changes)

    def to_board(self, keys, update_track_nets):
        active = dict(self.places)
        add, removed = [], set()
        pins = dict(self.from_board)
        for kind, identity, *terminal in keys:
            if kind == 'add':
                add.append(self.parts[identity])
            elif kind == 'remove':
                del active[identity]
                removed.add(identity)
            elif kind == 'net':
                pin = (identity, terminal[0])
                if pin in self.from_schematic:
                    pins[pin] = self.from_schematic[pin]
                else:
                    pins.pop(pin, None)
            elif kind == 'ref':
                with_designator(active[identity], self.parts[identity])
            elif kind == 'device':
                part = self.parts[identity]
                active[identity].update(symbol=part['symbol'], footprint=part['footprint'])
            elif kind == 'value':
                active[identity]['value'] = self.parts[identity]['value']
            elif kind == 'side':
                active[identity]['side'] = self.parts[identity][netgroups.SIDE_FIELD]
        pins = {key: name for key, name in pins.items() if key[0] not in removed}
        if add:
            self.place_new(active, add)
        unique([place['ref'] for place in active.values()], '导入后的 PCB 位号（请勾选相关改号或移除项）')
        refs = {place['ref']: identity for identity, place in active.items()}
        groups = defaultdict(list)
        for (identity, pad), name in pins.items():
            ref = active[identity]['ref'] if identity in active else identity.removeprefix('?')
            if refs.get(ref, identity) != identity:
                raise ProjectError(f'{ref} 仍有旧焊盘网络，请同时勾选旧网络的移除项')
            groups[name].append([ref, pad])
        nets = [{'name': name, 'pins': sorted(members)} for name, members in sorted(groups.items())]
        renames, merges = self.net_name_changes(pins)
        project.reassign_net_references(self.layout, renames, nets, update_copper=update_track_nets, merges=merges)
        self.layout.update(placements=list(active.values()), nets=nets)
        self.apply_rules(keys)

    def net_name_changes(self, pins):
        before = pin_groups(self.from_board)
        copper_names = {item['net'] for item in project.copper_records(self.layout)} if self.aliases else set()
        merges = {old: target for old, members in before.items()
                  if (target := self.aliases.get(old)) and all(pins.get(pin) == target for pin in members)
                  and (all(pins.get(pin) == target for pin in before[target]) if target in before else target not in copper_names)}
        return net_renames(self.from_board, pins), merges

    def apply_rules(self, keys):
        changed = {identity for kind, identity, *_ in keys if kind == 'diffpair'}
        names = board.net_names(self.layout)
        if changed:
            selected = [self.to_pairs[key] for key in sorted(changed) if key in self.to_pairs]
            for pair in selected:
                if missing := network_marks.pair_nets(pair) - names:
                    raise ProjectError(f'请同时勾选差分对 {pair["name"]} 的网络变更：{"、".join(sorted(missing))}')
            self.layout['diff_pairs'] = [pair for pair in self.layout.get('diff_pairs', []) if pair['id'] not in changed] + selected
        if ('width', 'routing') in keys:
            self.layout['rules'].update(self.diagram['pcb_widths'])
        maximum = self.layout['rules'].get('max_track_width', 20)
        for kind, (field, label, *_) in netgroups.KINDS.items():
            changed = {identity for row_kind, identity, *_ in keys if row_kind == kind}
            if not changed:
                continue
            incoming = self.to_groups[kind]
            selected = [incoming[key] for key in sorted(changed) if key in incoming]
            for group in selected:
                if missing := set(group['nets']) - names:
                    raise ProjectError(f'请同时勾选{label} {group["name"]} 的网络变更：{"、".join(sorted(missing))}')
            groups = [group for group in self.layout.get(field, ()) if group['id'] not in changed] + selected
            try:
                netgroups.validate(groups, kind, names=names, max_width=maximum, allow_source=True)
            except ProjectError as error:
                raise ProjectError(f'{error}，请同时勾选相关规则变更或调整 PCB 分组') from error
            self.layout[field] = groups

    def place_new(self, active, add):
        layers = board.copper_layers(self.layout)
        occupied = [board.footprint_bounds(place, self.catalog, layers) for place in active.values()]
        occupied.extend(board.independent_pad_bounds(self.layout))
        outer = profile.Boundary(self.layout['outline'])
        cutouts = [profile.Boundary(cutout['shape']) for cutout in self.layout['cutouts']]
        keepouts = board.Keepouts(self.layout, self.catalog)
        for part in add:
            side = part.get(netgroups.SIDE_FIELD, 'top')
            at = project.arrange(part['footprint'], self.layout, occupied, outer, cutouts, keepouts, self.catalog, side=side)
            place = {UID: part[UID], **references.component(part), 'at': at, 'rotation': 0, 'side': side}
            active[part[UID]] = place
            occupied.append(board.footprint_bounds(place, self.catalog, layers))


def apply(document, data, catalog):
    target = data['target']
    lookup(target, TARGETS, '变更目标')
    include_rules = data.get('include_rules', False)
    if type(include_rules) is not bool or ('include_rules' in data and target != 'pcb'):
        raise ProjectError('include_rules 是仅用于导入 PCB 的布尔值')
    if data['preview'] != stamp(document, target, include_rules):
        raise ProjectError('工程已变化，请重新预览变更')
    update = data.get('update_track_nets', True)
    if type(update) is not bool or (target != 'pcb' and 'update_track_nets' in data):
        raise ProjectError('update_track_nets 是仅用于导入 PCB 的布尔值')
    Transfer(document, target, catalog, include_rules=include_rules).apply(data['changes'], update)


def write_report(report, path, changes=None):
    chosen = None if changes is None else set(changes)
    output = io.StringIO(newline='')
    writer = csv.writer(output)
    writer.writerow(('勾选', '动作', '对象', '属性', '导入前', '导入后', '提示'))
    for row in report['rows']:
        fields = [row[key] for key in ('action', 'subject', 'detail', 'before', 'after', 'reason')]
        safe = ["'" + value if value.startswith(('=', '+', '-', '@')) else value for value in fields]
        writer.writerow((('是' if chosen is None or row['id'] in chosen else '否') if row['allowed'] else '仅提示', *safe))
    storage.atomic_write(path, output.getvalue().encode('utf-8-sig'))
