import ast
import fnmatch
import math
import operator
import re

from . import library, placement, references, schematic, schematic_graphics, search
from .validation import ProjectError, array, lookup, mapping, number


KINDS = {'origin': (), 'point': ('at',), 'object': ('field', 'text'), 'sheet': ('sheet',), 'association': ('sheet', 'id')}
FIELDS = {'ref': '位号', 'name': '名称', 'footprint': '封装', 'net': '网络'}
VIEW_FIELDS = {'schematic': tuple(FIELDS), 'pcb': ('ref', 'name', 'footprint')}
UNITS = {'schematic': {'drawing': 1}, 'pcb': placement.UNITS}
OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}
EXPRESSION = re.compile(r'[0-9.eE ()+*/-]{1,128}\Z')


def evaluate(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        value = float(node.value)
    elif isinstance(node, ast.UnaryOp) and type(node.op) in (ast.UAdd, ast.USub):
        value = evaluate(node.operand) * (-1 if isinstance(node.op, ast.USub) else 1)
    elif isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
        value = OPERATORS[type(node.op)](evaluate(node.left), evaluate(node.right))
    else:
        raise ValueError
    if not math.isfinite(value):
        raise ValueError
    return value


def coordinate(raw, factor):
    if type(raw) not in (int, float):
        try:
            if not isinstance(raw, str) or not EXPRESSION.fullmatch(raw.strip()):
                raise ValueError
            raw = evaluate(ast.parse(raw.strip(), mode='eval').body)
        except (SyntaxError, ArithmeticError, ValueError):
            raise ProjectError('请输入数值或四则运算式，例如 (100+50)/2') from None
    limit = 100000 / factor
    return number(raw, '跳转坐标', -limit, limit) or 0


def matcher(text):
    text = search.as_text(text, '跳转内容').strip().casefold()
    if '*' in text or '?' in text:
        pattern = re.compile(fnmatch.translate(text.replace('[', '[[]')))
        return lambda value: bool(pattern.fullmatch(value.casefold()))
    return lambda value: text in value.casefold()


def component_targets(document, catalog, view, field, matches):
    sheets = document['schematic']['sheets']
    groups = [(page['id'], page['name'], page['parts']) for page in sheets] if view == 'schematic' else [('', 'PCB1', document['pcb']['placements'])]
    for sheet, sheet_name, components in groups:
        for item in components:
            ref = item['ref']
            symbol = catalog.symbols.get(item.get('symbol'))
            footprint = catalog.footprints[item['footprint']]
            name = item.get('value') or (symbol.name if symbol else footprint.name)
            label = references.display(item)
            values = {'ref': (ref, label), 'name': (name, symbol.name, item['symbol']) if symbol else (name,),
                      'footprint': (item['footprint'], footprint.name)}[field]
            if any(matches(value) for value in values):
                yield {'kind': 'part', 'sheet': sheet, 'sheet_name': sheet_name, 'id': ref, 'label': label, 'detail': name, 'at': item['at']}


def net_targets(document, catalog, matches, membership):
    diagram = document['schematic']
    if membership is None:
        membership = {}
        schematic.analyze(diagram, membership, catalog)
    pages = {page['id']: page for page in diagram['sheets']}
    for identity, page in pages.items():
        members = membership[identity]
        names = {name for entries in members.values() for name in entries.values() if name and matches(name)}
        aliases = {name for kind, collection in schematic.MARK_COLLECTIONS.items() for mark in page[collection]
                   if (name := members[kind].get(mark['id'])) and matches(mark['name'])}
        if not (names or aliases or page['bus_entries']):
            continue
        pins, wires, marks = schematic.sheet_geometry(page, catalog, pages)
        preferred, positions = {}, {}
        for kind, mark, at in marks:
            name = members[kind].get(mark['id'])
            if name and matches(mark['name']):
                names.add(name)
                preferred.setdefault(name, (mark['name'], at))
            positions.setdefault(name, at)
        for wire_id, points in wires.items():
            first, second = points[:2]
            positions.setdefault(members['wire'].get(wire_id), tuple((start + end) / 2 for start, end in zip(first, second)))
        for item in page['shorts']:
            positions.setdefault(members['short'].get(item['id']), item['at'])
        for key, at in pins.items():
            pin = '.'.join(key if len(key) == 2 else key[1:])
            positions.setdefault(members['pin' if len(key) == 2 else 'block_pin'].get(pin), at)
        for item in page['diff_markers']:
            positions.setdefault(members['diffmarker'].get(item['id']), schematic.anchor_at(pins, item['anchor']))
        for name in sorted(names, key=lambda value: (value.casefold(), value)):
            label, at = preferred.get(name, (name, positions[name]))
            yield {'kind': 'net', 'sheet': identity, 'sheet_name': page['name'], 'id': name,
                   'detail': label if label != name else '', 'at': list(at)}


def association_target(diagram, item):
    if item.get('link') == 'pcb':
        return {'view': 'pcb', 'kind': 'document', 'document': 'pcb', 'sheet': '', 'id': 'PCB1', 'sheet_name': 'PCB'}
    sheets = diagram['sheets']
    if item.get('link') == 'schematic':
        owners = schematic.sheet_owners(sheets)
        page = next(page for page in sheets if page['id'] not in owners)
    else:
        identity = schematic_graphics.sheet_link(item)
        page = next((page for page in sheets if page['id'] == identity), None)
    if page is None:
        return None
    return {'view': 'schematic', 'kind': 'sheet', 'document': schematic_graphics.SHEET_LINK + page['id'],
            'sheet': page['id'], 'id': page['id'], 'sheet_name': page['name']}


def report(document, query, catalog=None, membership=None):
    mapping(query, '跳转查询', ('kind',), ('view', 'at', 'unit', 'field', 'text', 'sheet', 'id'))
    view, kind = query.get('view', 'schematic'), query['kind']
    units = lookup(view, UNITS, '编辑器')
    required = lookup(kind, KINDS, '跳转类型')
    mapping(query, '跳转查询', ('kind', *required), ('view', 'unit') if kind == 'point' else ('view',))
    if kind == 'object':
        field = query['field']
        if field not in VIEW_FIELDS[view]:
            raise ProjectError(f'当前编辑器不支持跳转筛选项：{field}')
        matches = matcher(query['text'])
        catalog = catalog or library.Catalog(document['library'])
        rows = list(net_targets(document, catalog, matches, membership) if field == 'net' else
                    component_targets(document, catalog, view, field, matches))
    elif kind in ('sheet', 'association'):
        if view != 'schematic':
            raise ProjectError('请从原理图图页查找跳转目标')
        page = next((page for page in document['schematic']['sheets'] if page['id'] == query['sheet']), None)
        if page is None:
            raise ProjectError(f'找不到图页 {query["sheet"]}')
        if kind == 'association':
            item = next((graphic for graphic in page['graphics'] if graphic['id'] == query['id']), None)
            if item is None or item['type'] not in schematic_graphics.CLOSED:
                raise ProjectError(f'图页 {page["id"]} 找不到信号框图 {query["id"]}')
            target = association_target(document['schematic'], item)
            rows = [target] if target else []
        else:
            rows = [{'kind': kind, 'id': page['id'], 'sheet': page['id'], 'sheet_name': page['name']}]
    else:
        unit = query.get('unit', next(iter(units)))
        factor = lookup(unit, units, '跳转坐标单位')
        at = [round(coordinate(value, factor) * factor, 6) for value in array(query['at'], '跳转坐标', 2)] if kind == 'point' else [0, 0]
        rows = [{'kind': kind, 'sheet': '', 'at': at}]
    return {'view': view, 'count': len(rows), 'rows': rows}
