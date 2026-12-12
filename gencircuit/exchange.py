from collections import defaultdict
import csv
import hashlib
import io
import json

from . import board, library, profile, project, references, schematic, storage
from .validation import ProjectError, array, lookup, unique


TARGETS = {'pcb': 'PCB', 'schematic': '原理图'}
ACTIONS = {'add': '添加元件', 'remove': '移除元件', 'ref': '修改属性', 'device': '修改属性',
           'value': '修改属性', 'net': '修改网络', 'erc': '电气错误'}
PROPERTIES = {'ref': '位号', 'device': '器件 / 封装', 'value': '数值 / 型号'}
UID = references.UID
PENDING = references.PENDING


def stamp(document, target):
    payload = json.dumps((target, document), sort_keys=True, separators=(',', ':')).encode('ascii')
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


def automatic(name):
    return name is not None and name.startswith('N$') and '/' not in name


def with_designator(item, source):
    item['ref'] = source['ref']
    if PENDING in source:
        item[PENDING] = source[PENDING]
    else:
        item.pop(PENDING, None)


class Transfer:
    def __init__(self, document, target, catalog=None):
        lookup(target, TARGETS, '变更目标')
        self.document, self.target = document, target
        self.catalog = library.Catalog(document['library']) if catalog is None else catalog
        self.diagram, self.layout = document['schematic'], document['pcb']
        self.parts = {part[UID]: part for part in schematic.all_parts(self.diagram)}
        self.sheets = {part[UID]: sheet['id'] for sheet in self.diagram['sheets'] for part in sheet['parts']}
        self.places = {place[UID]: place for place in self.layout['placements']}
        nets, issues, _ = schematic.analyze(self.diagram, catalog=self.catalog)
        self.from_schematic = pins_by_name(nets, {part['ref']: identity for identity, part in self.parts.items()})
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
            if before is None:
                self.add(('add', identity), after['ref'], '', references.display(after), detail='元件',
                         reason='' if forward else 'PCB 独有的元件不能添加到原理图')
            elif after is None:
                self.add(('remove', identity), before['ref'], references.display(before), '', detail='元件',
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

    def device_text(self, symbol, item):
        return f'{symbol} / {item["footprint"]}' if symbol else item['footprint']

    def report(self):
        rows = list(self.rows.values())
        count = sum(row['allowed'] for row in rows)
        return {'target': self.target, 'revision': self.document['revision'], 'preview': stamp(self.document, self.target), 'rows': rows,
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
        project.reassign_net_references(self.layout, net_renames(self.from_board, pins), nets, update_copper=update_track_nets)
        self.layout.update(placements=list(active.values()), nets=nets)

    def place_new(self, active, add):
        occupied = [board.footprint_bounds(place, self.catalog) for place in active.values()]
        outer = profile.Boundary(self.layout['outline'])
        cutouts = [profile.Boundary(cutout['shape']) for cutout in self.layout['cutouts']]
        keepouts = board.Keepouts(self.layout, self.catalog)
        for part in add:
            at = project.arrange(part['footprint'], self.layout, occupied, outer, cutouts, keepouts, self.catalog)
            place = {UID: part[UID], **references.component(part), 'at': at, 'rotation': 0, 'side': 'top'}
            active[part[UID]] = place
            occupied.append(board.footprint_bounds(place, self.catalog))


def apply(document, data, catalog):
    target = data['target']
    lookup(target, TARGETS, '变更目标')
    if data['preview'] != stamp(document, target):
        raise ProjectError('工程已变化，请重新预览变更')
    update = data.get('update_track_nets', True)
    if type(update) is not bool or (target != 'pcb' and 'update_track_nets' in data):
        raise ProjectError('update_track_nets 是仅用于导入 PCB 的布尔值')
    Transfer(document, target, catalog).apply(data['changes'], update)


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
