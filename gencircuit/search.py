from dataclasses import dataclass
import fnmatch
import re

from . import arrange, board, bus, fragments, library, netgroups, project, references, schematic, schematic_graphics, schematic_masks
from .validation import ProjectError, array, identifier, lookup, mapping, number, unique


KINDS = {
    'schematic': {'part': '元件', 'wire': '导线', 'label': '网络标签', 'port': '网络端口',
                  'connector': '跨页连接标识', 'bus': '总线', 'busentry': '总线分支', 'block': '层次模块',
                  'noconnect': '非连接标识', 'pin': '引脚', 'text': '文本', 'graphic': '图形 / 图片', 'table': '表格', 'short': '短接符',
                  'power': '网络标识', 'diffmarker': '差分对标识', 'mask': '屏蔽区域'},
    'pcb': {'placement': '元件', 'track': '走线', 'via': '过孔', 'silkline': '丝印折线', 'silktext': '丝印文本',
            'silkshape': '丝印图形',
            'pour': '铺铜区域', 'keepout': '禁止区域', 'cutout': '挖槽', 'outline': '板框', 'pad': '焊盘'},
}
FIELDS = {'ref': '位号', 'id': '对象 ID', 'symbol': '器件', 'value': '数值 / 型号', 'footprint': '封装', 'rotation': '角度',
          'net': '网络', 'name': '名称', 'direction': '方向', 'bus': '所属总线', 'member': '分支编号', 'child': '子图页',
          'text': '文字', 'size': '字高', 'type': '图形类型', 'style': '线型', 'width': '线宽', 'color': '线色', 'fill': '填充色',
          'side': '面别', 'layer': '层', 'span': '起止层', 'diameter': '外径', 'drill': '孔径', 'priority': '优先级',
          'locked': '锁定', 'shape': '形状', 'layers': '适用层', 'pin': '编号', 'electrical': '电气类型', 'link': '关联文档',
          'in_bom': '加入 BOM', 'to_pcb': '转到 PCB', 'enabled': '启用屏蔽', netgroups.SIDE_FIELD: 'PCB 面别'}
KIND_FIELDS = {
    'part': ('ref', 'symbol', 'value', 'footprint', 'rotation', 'in_bom', 'to_pcb', netgroups.SIDE_FIELD), 'wire': ('id', 'net'), 'label': ('id', 'name'),
    'port': ('id', 'name', 'direction', 'rotation'), 'connector': ('id', 'name', 'direction', 'rotation'),
    'power': ('id', 'name', 'net', 'style', 'rotation'), 'diffmarker': ('id', 'name', 'net', 'rotation'),
    'bus': ('id', 'name'), 'busentry': ('id', 'bus', 'member', 'net'), 'block': ('id', 'child', 'name'),
    'noconnect': ('id', 'ref', 'pin'), 'pin': ('id', 'ref', 'pin', 'name', 'electrical', 'net'),
    'text': ('id', 'text', 'size', 'rotation'), 'short': ('id', 'net', 'rotation'),
    'graphic': ('id', 'type', 'width', 'style', 'color', 'fill', 'text', 'link'), 'table': ('id', 'text'),
    'mask': ('id', 'enabled', 'width', 'style', 'color', 'fill'),
    'placement': ('ref', 'footprint', 'value', 'side', 'rotation', 'layer'), 'track': ('id', 'net', 'layer', 'width'),
    'via': ('id', 'net', 'span', 'diameter', 'drill'), 'silkline': ('id', 'layer', 'width'), 'silkshape': ('id', 'layer', 'width', 'shape'),
    'silktext': ('id', 'text', 'layer', 'size', 'rotation'), 'pour': ('id', 'name', 'net', 'layer', 'priority', 'locked', 'shape'),
    'keepout': ('id', 'name', 'layers', 'shape'), 'cutout': ('id', 'shape'), 'outline': ('id', 'shape'),
    'pad': ('id', 'ref', 'pin', 'net', 'layers', 'shape', 'drill'),
}
EDITABLE = {
    'part': ('value', 'footprint', 'rotation', *schematic_masks.PART_FIELDS, netgroups.SIDE_FIELD), 'label': ('name',), 'port': ('name', 'direction', 'rotation'),
    'connector': ('name', 'direction', 'rotation'), 'text': ('text', 'size', 'rotation'),
    'graphic': ('width', 'style', 'color', 'fill'), 'mask': ('enabled', 'width', 'style', 'color', 'fill'), 'bus': ('name',),
    'placement': ('side', 'rotation'), 'track': ('layer', 'width'), 'via': ('diameter', 'drill'),
    'silkline': ('layer', 'width'), 'silktext': ('text', 'layer', 'size', 'rotation'), 'silkshape': ('layer', 'width'),
    'pour': ('name', 'layer', 'priority', 'locked'), 'keepout': ('name',),
}
REPLACEABLE = {'part': ('ref', 'value'), 'text': ('text',), 'graphic': ('text',),
               **dict.fromkeys(('label', 'port', 'connector', 'bus'), ('name',))}
SCOPES = {'schematic': ('sheet', 'hierarchy', 'project', 'selection'), 'pcb': ('board', 'selection')}
TEXT_MATCH = ('contains', 'exact', 'wildcard', 'regex')
PROPERTY_MATCH = ('eq', 'ne', 'contains', 'wildcard', 'regex')
NUMERIC = ('rotation', 'size', 'width', 'member', 'diameter', 'drill', 'priority')
INTEGERS = ('rotation', 'member', 'priority')
BOOLEANS = ('locked', 'enabled', 'in_bom', 'to_pcb')
MAX_TEXT = 500
MAX_ROWS = 5000


@dataclass(frozen=True)
class Record:
    sheet: str
    sheet_name: str
    kind: str
    identity: str
    item: dict
    values: dict
    owner: tuple[str, str] | None = None

    @property
    def selectable(self):
        return self.owner or (self.kind, self.identity)


@dataclass(frozen=True)
class Hit:
    record: Record
    field: str
    value: str
    editable: bool

    @property
    def key(self):
        return self.record.sheet, self.record.kind, self.record.identity, self.field

    def row(self):
        record = self.record
        view = 'schematic' if record.sheet else 'pcb'
        return {'key': list(self.key), 'sheet': record.sheet, 'sheet_name': record.sheet_name,
                'object': [record.kind, record.identity], 'kind_name': KINDS[view][record.kind],
                'selection': list(record.selectable),
                'field': self.field, 'field_name': FIELDS.get(self.field, '相似属性'), 'value': self.value,
                'replaceable': self.editable}


def display(value):
    if value is None:
        return ''
    if type(value) is bool:
        return 'true' if value else 'false'
    return str(int(value)) if type(value) is float and value.is_integer() else str(value)


def as_text(value, field, allow_empty=False):
    if not isinstance(value, str) or len(value) > MAX_TEXT or any(not char.isprintable() for char in value):
        raise ProjectError(f'{field}须为最长 {MAX_TEXT} 字符的单行文字')
    if not allow_empty and not value.strip():
        raise ProjectError(f'请输入{field}')
    return value


def property_value(key, value):
    if key in BOOLEANS:
        if type(value) is bool:
            return value
        if value in ('true', 'false'):
            return value == 'true'
        raise ProjectError(f'{FIELDS[key]}须为 true 或 false')
    if key == 'fill' and value in ('', None):
        return None
    if key == netgroups.SIDE_FIELD:
        return None if value in ('', None) else project.lookup(value, {side: side for side in board.PLACEMENT_SIDES}, FIELDS[key])
    if key not in NUMERIC:
        return as_text(value, FIELDS[key], allow_empty=True)
    if isinstance(value, str):
        try:
            value = float(value.strip())
        except ValueError as error:
            raise ProjectError(f'{FIELDS[key]}须为数字') from error
    value = number(value, FIELDS[key], -1_000_000, 1_000_000)
    if key in INTEGERS:
        if int(value) != value:
            raise ProjectError(f'{FIELDS[key]}须为整数')
        return int(value)
    return value


class Expression:
    def __init__(self, text, case_sensitive):
        from PySide6.QtCore import QRegularExpression

        options = QRegularExpression.PatternOption
        flags = options.UseUnicodePropertiesOption
        if not case_sensitive:
            flags |= options.CaseInsensitiveOption
        self.pattern = QRegularExpression('(*LIMIT_MATCH=15000)(*LIMIT_DEPTH=256)' + text, flags)
        if not self.pattern.isValid():
            raise ProjectError(f'表达式无效：{self.pattern.errorString()}')

    def search(self, value):
        hit = self.pattern.match(value)
        if not hit.isValid():
            raise ProjectError('表达式匹配步骤太多，请缩小范围或简化表达式')
        return hit.hasMatch()

    def substitute(self, value, replacement):
        text, insert = value.encode('utf-16-le'), replacement.encode('utf-16-le')
        iterator = self.pattern.globalMatch(value)
        segments, cursor = [], 0
        while iterator.hasNext():
            hit = iterator.next()
            start, end = 2 * hit.capturedStart(), 2 * hit.capturedEnd()
            segments.extend((text[cursor:start], insert))
            cursor = end
        if not iterator.isValid():
            raise ProjectError('表达式匹配步骤太多，请缩小范围或简化表达式')
        segments.append(text[cursor:])
        return b''.join(segments).decode('utf-16-le')


def text_pattern(text, match, case_sensitive):
    as_text(text, '查找内容')
    if match == 'regex':
        return Expression(text, case_sensitive)
    flags = 0 if case_sensitive else re.IGNORECASE
    return re.compile(fnmatch.translate(text) if match == 'wildcard' else re.escape(text), flags)


def query_context(document, query):
    view = query.get('view', 'schematic')
    scopes = lookup(view, SCOPES, '编辑器')
    scope = query.get('scope', scopes[0])
    if scope not in scopes:
        raise ProjectError(f'当前编辑器不支持查找范围：{scope}')
    case_sensitive = query.get('case_sensitive', False)
    if type(case_sensitive) is not bool:
        raise ProjectError('区分大小写须为布尔值')
    if view == 'pcb' and 'sheet' in query:
        raise ProjectError('PCB 查找不指定图页')
    sheets = document['schematic']['sheets']
    sheet = query.get('sheet', sheets[0]['id']) if view == 'schematic' else ''
    if view == 'schematic' and all(page['id'] != sheet for page in sheets):
        raise ProjectError(f'找不到图页 {sheet}')
    if ('objects' in query) != (scope == 'selection'):
        raise ProjectError('只在当前选择范围传入 objects')
    return view, scope, sheet, case_sensitive


def selected_keys(items, view):
    keys = set()
    for pair in array(items, '选中对象'):
        kind, identity = array(pair, '对象类型与 ID', 2)
        lookup(kind, KINDS[view], '对象类型')
        keys.add((kind, as_text(identity, '对象 ID')))
    if not keys:
        raise ProjectError('请先选中要查找的对象')
    return keys


def sections(document, view, scope, sheet):
    if view == 'pcb':
        return [('', 'PCB1', document['pcb'])]
    sheets = document['schematic']['sheets']
    included = {sheet}
    if scope == 'hierarchy':
        owners = schematic.sheet_owners(sheets)
        while sheet in owners:
            sheet = owners[sheet][0]
        included = {sheet}
        for page in sheets:
            identity = page['id']
            ancestor = identity
            while ancestor in owners:
                ancestor = owners[ancestor][0]
            if ancestor == sheet:
                included.add(identity)
    return [(page['id'], page['name'], page) for page in sheets if scope == 'project' or page['id'] in included]


def records(document, catalog, view, scope, sheet, objects=None, kinds=None, membership=None):
    keys = selected_keys(objects, view) if scope == 'selection' else None
    kinds = set(KINDS[view] if kinds is None else kinds)
    if view == 'schematic' and membership is None and kinds & {'wire', 'pin', 'short', 'power', 'diffmarker'}:
        membership = {}
        schematic.analyze(document['schematic'], membership, catalog)
    membership = membership or {}
    pages = {page['id']: page['name'] for page in document['schematic']['sheets']}
    for identity, name, section in sections(document, view, scope, sheet):
        entries = [(key, item, None) for key, item in fragments.entries(section, view)]
        if view == 'pcb':
            entries.append((('outline', 'Edge.Cuts'), {'shape': section['outline']}, None))
        pins_requested = bool(kinds & {'pin', 'pad'}) or (keys is not None and any(key[0] in ('pin', 'pad') for key in keys))
        if pins_requested:
            entries.extend(pin_entries(section, view, catalog, membership.get(identity, {}).get('pin', {})))
        if keys is not None and (missing := keys - {key for key, _, _ in entries}):
            raise ProjectError(f'找不到选中对象 {min(missing)[1]}，请重新选择')
        buses = {item['id']: bus.members(item['name']) for item in section['buses']} if 'busentry' in kinds else {}
        for (entity, object_id), item, owner in entries:
            if entity not in kinds or (keys is not None and (entity, object_id) not in keys and owner not in keys):
                continue
            values = {key: item.get(key) for key in KIND_FIELDS[entity]}
            if 'id' in values:
                values['id'] = object_id
            if entity in ('part', 'placement'):
                values['ref'] = references.display(item)
            if entity == 'part':
                values.update(in_bom=item.get('in_bom', True), to_pcb=item.get('to_pcb', True))
            if entity == 'placement':
                values.update(layer=board.component_layer(item), value=item.get('value'))
            if entity in ('wire', 'short', 'power', 'diffmarker'):
                values['net'] = membership.get(identity, {}).get(entity, {}).get(object_id)
            elif entity == 'busentry':
                values['net'] = buses[item['bus']][item['member']]
            elif entity == 'block':
                values['name'] = pages[item['child']]
            elif entity == 'table':
                values['text'] = '\n'.join(cell['text'] for cell in item['cells'] if cell['text'])
            elif entity == 'graphic':
                values['text'] = item.get('caption', {}).get('text')
            elif entity == 'pad' and owner is None:
                values.update(pin=item['number'], layers=board.pad_layers(library.make_pad(item), board.copper_layers(section)))
            if 'shape' in values and isinstance(item['shape'], dict):
                values['shape'] = item['shape']['type']
            for key in ('span', 'layers'):
                if isinstance(values.get(key), (tuple, list)):
                    values[key] = ', '.join(values[key])
            yield Record(identity, name, entity, object_id, item, values, owner)


def pin_entries(section, view, catalog, net_by_pin):
    if view == 'schematic':
        for part in section['parts']:
            ref = part['ref']
            for pin in catalog.symbols[part['symbol']].pins:
                key = f'{ref}.{pin.number}'
                yield ('pin', key), {'ref': ref, 'pin': pin.number, 'name': pin.name,
                                    'electrical': pin.electrical, 'net': net_by_pin.get(key)}, ('part', ref)
        return
    nets, layers = board.pin_nets(section), board.copper_layers(section)
    for placement in section['placements']:
        ref = placement['ref']
        for _, pad in board.placed_pads(placement, catalog.footprints[placement['footprint']]):
            yield ('pad', f'{ref}.{pad.number}'), {'ref': ref, 'pin': pad.number, 'net': nets.get((ref, pad.number)),
                                                  'layers': board.pad_layers(pad, layers), 'shape': pad.shape,
                                                  'drill': pad.drill}, ('placement', ref)


def criteria_for(kind, comparisons, case_sensitive):
    criteria = []
    for entry in array(comparisons, '属性条件'):
        mapping(entry, '属性条件', ('field', 'match', 'value'))
        field, match = entry['field'], entry['match']
        if field not in (*KIND_FIELDS[kind], '*') or match not in PROPERTY_MATCH:
            raise ProjectError(f'不支持此属性条件：{field} / {match}')
        if match in ('contains', 'wildcard', 'regex'):
            value = text_pattern(entry['value'], match, case_sensitive)
        elif field == '*':
            value = as_text(entry['value'], '全部属性', allow_empty=True)
        else:
            value = property_value(field, entry['value'])
        criteria.append((field, match, value))
    unique([field for field, _, _ in criteria], '查找条件属性')
    return criteria


def compare(actual, match, expected, case_sensitive):
    if match in ('contains', 'regex'):
        return bool(expected.search(display(actual)))
    if match == 'wildcard':
        return bool(expected.fullmatch(display(actual)))
    if isinstance(expected, str):
        actual = display(actual)
        if not case_sensitive:
            actual, expected = actual.casefold(), expected.casefold()
    equal = actual == expected
    return equal if match == 'eq' else not equal


def property_matches(values, field, match, expected, case_sensitive):
    if field != '*':
        return compare(values[field], match, expected, case_sensitive)
    matched = any(compare(value, 'eq' if match == 'ne' else match, expected, case_sensitive) for value in values.values())
    return not matched if match == 'ne' else matched


QUERY_FIELDS = ('view', 'scope', 'sheet', 'objects', 'kind', 'kinds', 'within', 'case_sensitive', 'text', 'match', 'field', 'criteria')


def matches(document, query, catalog, membership=None):
    mapping(query, '查找参数', ('type',), QUERY_FIELDS)
    view, scope, sheet, case_sensitive = query_context(document, query)
    kind = query.get('kind')
    if kind is not None:
        lookup(kind, KINDS[view], '对象类型')
    kinds = (kind,) if kind is not None else None
    if 'kinds' in query:
        if kind is not None or query['type'] != 'text':
            raise ProjectError('仅文字查找可以用 kinds 指定多种对象类型')
        kinds = array(query['kinds'], '查找对象类型')
        if not kinds:
            raise ProjectError('至少选择一种查找对象')
        for key in kinds:
            lookup(key, KINDS[view], '对象类型')
        unique(kinds, '查找对象类型')
    rows = records(document, catalog, view, scope, sheet, query.get('objects'), kinds, membership)
    if 'within' in query:
        allowed = array(query['within'], '结果对象范围')
        if len(allowed) > MAX_ROWS:
            raise ProjectError(f'结果对象范围最多 {MAX_ROWS} 项')
        targets = set()
        for item in allowed:
            page, entity, identity = array(item, '结果对象 [图页, 类型, ID]', 3)
            as_text(page, '图页', allow_empty=view == 'pcb')
            lookup(entity, KINDS[view], '对象类型')
            targets.add((page, entity, as_text(identity, '对象 ID')))
        rows = (row for row in rows if (row.sheet, row.kind, row.identity) in targets)
    mode = query['type']
    if mode == 'similar':
        if kind is None or any(key in query for key in ('text', 'field', 'match')):
            raise ProjectError('查找相似对象须指定 kind 与属性条件')
        criteria = criteria_for(kind, query.get('criteria', []), case_sensitive)
        for row in rows:
            if all(property_matches(row.values, field, match, expected, case_sensitive) for field, match, expected in criteria):
                value = ' · '.join(display(row.values[field]) or '—' for field, _, _ in criteria if field != '*')
                if not value:
                    value = next((display(row.values[key]) for key in ('name', 'text', 'value', 'net', 'footprint', 'type', 'shape')
                                  if row.values.get(key) is not None), row.identity)
                yield Hit(row, '', value, False)
        return
    if mode != 'text' or 'criteria' in query:
        raise ProjectError('查找类型须为 text 或 similar')
    mode = query.get('match', 'contains')
    if mode not in TEXT_MATCH:
        raise ProjectError(f'未知的文字匹配方式：{mode}')
    scope_fields = {key for name in (KINDS[view] if kinds is None else kinds) for key in KIND_FIELDS[name]}
    field = query.get('field', '')
    if not isinstance(field, str) or (field and field not in scope_fields):
        raise ProjectError(f'不支持查找属性：{field}')
    pattern = text_pattern(query.get('text'), mode, case_sensitive)
    test = pattern.search if mode in ('contains', 'regex') else pattern.fullmatch
    for row in rows:
        for key, raw in row.values.items():
            if (not field or key == field) and (raw is not None) and test(value := display(raw)):
                yield Hit(row, key, value, view == 'schematic' and key in REPLACEABLE.get(row.kind, ()))


def report(document, query, catalog=None, membership=None, limit=MAX_ROWS, offset=0):
    if type(limit) is not int or not 1 <= limit <= MAX_ROWS or type(offset) is not int or offset < 0:
        raise ProjectError(f'查找 limit 须为 1–{MAX_ROWS} 的整数，offset 须为非负整数')
    catalog = library.Catalog(document['library']) if catalog is None else catalog
    view, scope, sheet, _ = query_context(document, mapping(query, '查找参数', ('type',), QUERY_FIELDS))
    rows, count, editable = [], 0, 0
    for hit in matches(document, query, catalog, membership):
        if offset <= count < offset + limit:
            rows.append(hit.row())
        count += 1
        editable += hit.editable
    return {'type': query['type'], 'view': view, 'scope': scope, 'sheet': sheet, 'rows': rows,
            'count': count, 'replaceable': editable, 'offset': offset, 'limited': offset + len(rows) < count}


def replace(document, data, catalog):
    query = data['query']
    if not isinstance(query, dict) or query.get('type') != 'text' or query.get('view', 'schematic') != 'schematic':
        raise ProjectError('替换仅用于原理图文字查找')
    local = data.get('local', False)
    if type(local) is not bool:
        raise ProjectError('local 必须是布尔值')
    replacement = as_text(data['replacement'], '替换内容', allow_empty=True)
    target = tuple(array(data['target'], '替换目标 [图页, 类型, ID, 属性]', 4)) if 'target' in data else None
    changes = [hit for hit in matches(document, query, catalog) if hit.editable and (target is None or hit.key == target)]
    if target is not None and not changes:
        raise ProjectError('当前行不能替换或已不匹配，请重新查找')
    mode = query.get('match', 'contains')
    pattern = text_pattern(query['text'], mode, query.get('case_sensitive', False))
    refs = {}
    for hit in changes:
        record, key = hit.record, hit.field
        if mode == 'regex':
            value = pattern.substitute(hit.value, replacement)
        elif mode == 'contains':
            value = pattern.sub(lambda _: replacement, hit.value)
        else:
            value = replacement
        if value == hit.value:
            continue
        if key == 'ref':
            refs[record.identity] = identifier(value, '替换后的位号')
        elif record.kind == 'part':
            record.item[key] = value
        elif record.kind == 'graphic':
            project.change_sheet(document['schematic'], 'graphic.update',
                                 {'sheet': record.sheet, 'id': record.identity, 'caption': {**record.item['caption'], 'text': value}}, catalog)
        else:
            project.change_sheet(document['schematic'], record.kind + '.update',
                                 {'sheet': record.sheet, 'id': record.identity, key: value}, catalog)
    if refs:
        project.reassign_designators(document, {old: (new, None) for old, new in refs.items()}, local=local)


def editable_fields(kind, items):
    keys = EDITABLE.get(kind, ())
    if kind == 'graphic':
        if any(item['type'] == 'image' for item in items):
            return ()
        if any(item['type'] not in schematic_graphics.CLOSED for item in items):
            return tuple(key for key in keys if key != 'fill')
    return keys


def stored_property(item, key):
    if key == netgroups.SIDE_FIELD:
        return item.get(key)
    return item.get(key, True) if key in schematic_masks.PART_FIELDS else item[key]


def batch_edit(document, data, catalog):
    view, sheet = data.get('view', 'schematic'), data.get('sheet')
    section = fragments.section_for(document, view, sheet)
    targets = fragments.targets(section, view, data['objects'])
    kinds = {kind for kind, _ in targets}
    if len(kinds) != 1:
        raise ProjectError('批量属性需要选中同一种对象')
    kind, = kinds
    values = mapping(data['fields'], '批量属性', (), editable_fields(kind, targets.values()))
    if not values:
        raise ProjectError('请指定要修改的属性')
    values = {key: property_value(key, value) for key, value in values.items()}
    changes = [(identity, item) for (_, identity), item in targets.items()
               if any(stored_property(item, key) != value for key, value in values.items())]
    if view == 'schematic':
        field = 'ref' if kind == 'part' else 'id'
        for identity, _ in changes:
            project.change_sheet(document['schematic'], kind + '.update', {'sheet': section['id'], field: identity, **values}, catalog)
        return
    for identity, item in changes:
        if kind in project.SILK_FIELDS:
            project.change_silk(section, kind, 'update', {'id': identity, **values})
        elif kind in ('pour', 'keepout'):
            project.change_copper_region(section, kind, 'update', {'id': identity, **values})
        else:
            item.update(values)
    project.validate(document, catalog)
    arrange.verify_keepouts(section, ((kind, identity) for identity, _ in changes), catalog)
