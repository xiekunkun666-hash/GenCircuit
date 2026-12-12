from collections import Counter, defaultdict

from . import bom, library, references, schematic
from .validation import ProjectError, array, identifier, lookup, mapping, unique


SCOPES = {'schematic': {'project': '当前原理图', 'sheet': '当前图页', 'selection': '当前图页选中元件'},
          'pcb': {'board': '全部元件', 'top': '顶层元件', 'bottom': '底层元件', 'selection': '选中的元件'}}
ACTIONS = {'keep': '分配位号但保留已有位号', 'renumber': '全部重新分配位号', 'clear': '清除位号'}
ORDERS = {'rows-down': '先左而右，后上而下', 'rows-up': '先左而右，后下而上',
          'columns-down': '先上而下，后左而右', 'columns-up': '先下而上，后左而右'}
REQUIRED = ('action',)
OPTIONAL = ('view', 'scope', 'sheet', 'refs', 'include_hierarchy', 'order', 'start', 'page_prefix', 'template_prefix', 'group_by', 'local')
MAX_START = 999999


def bool_option(options, key, default):
    value = options.get(key, default)
    if type(value) is not bool:
        raise ProjectError(f'{key} 必须是布尔值')
    return value


def selected_refs(options, scope):
    if scope != 'selection':
        if 'refs' in options:
            raise ProjectError('只在选中元件范围中传入 refs')
        return None
    if 'refs' not in options:
        raise ProjectError('选中元件范围需要 refs 位号数组')
    refs = [identifier(value, '元件位号') for value in array(options['refs'], '选中位号')]
    unique(refs, '选中位号')
    return set(refs)


def page_ids(pages, scope, origin, hierarchy):
    if scope == 'project':
        return pages.keys() if hierarchy else pages.keys() - schematic.sheet_owners(pages.values()).keys()
    included, queue = {origin}, [origin]
    if scope == 'sheet' and hierarchy:
        for identity in queue:
            for block in pages[identity]['blocks']:
                included.add(block['child'])
                queue.append(block['child'])
    return included


def position_key(order, item):
    at_x, at_y = item['at']
    coordinate = {'rows-down': (at_y, at_x), 'rows-up': (-at_y, at_x),
                  'columns-down': (at_x, at_y), 'columns-up': (at_x, -at_y)}[order]
    return (*coordinate, item['ref'])


def reserve_run(series, length, counters, reserved):
    key = series.casefold()
    serial, found = counters[key], 0
    while found < length:
        found = 0 if f'{key}{serial}' in reserved else found + 1
        serial += 1
    counters[key] = serial
    names = [identifier(f'{series}{index}', '新位号（前缀或编号过长）') for index in range(serial - length, serial)]
    reserved.update(name.casefold() for name in names)
    return iter(names)


def plan(document, options, catalog=None):
    mapping(options, '位号分配', REQUIRED, OPTIONAL)
    action = options['action']
    lookup(action, ACTIONS, '位号操作')
    view = options.get('view', 'schematic')
    scopes = lookup(view, SCOPES, '编辑器')
    scope = options.get('scope', 'sheet' if view == 'schematic' else 'board')
    lookup(scope, scopes, '分配范围')
    order = options.get('order', 'rows-down')
    lookup(order, ORDERS, '分配顺序')
    start = options.get('start', 1)
    if type(start) is not int or not 1 <= start <= MAX_START:
        raise ProjectError(f'起始编号须为 1–{MAX_START} 的整数')
    diagram, layout = document['schematic'], document['pcb']
    pages = {page['id']: page for page in diagram['sheets']}
    uid = references.UID
    sheets = {part[uid]: (page, index) for index, page in enumerate(pages.values(), 1) for part in page['parts']}
    parts = {part[uid]: part for part in schematic.all_parts(diagram)}
    places = {place[uid]: place for place in layout['placements']}
    local = bool_option(options, 'local', False)
    page_prefix = template_prefix = False
    group_fields = ()
    if view == 'schematic':
        origin = options.get('sheet', next(iter(pages)))
        lookup(origin, pages, '图页')
        included = page_ids(pages, scope, origin, bool_option(options, 'include_hierarchy', True))
        source = [item for page in pages.values() if page['id'] in included for item in page['parts']]
        page_prefix = bool_option(options, 'page_prefix', False)
        template_prefix = bool_option(options, 'template_prefix', False)
        if 'group_by' in options:
            group_fields = bom.grouping(options['group_by'])
    else:
        if options.keys() & {'sheet', 'include_hierarchy', 'page_prefix', 'template_prefix', 'group_by'}:
            raise ProjectError('图页、层次图和 BOM 分组选项仅用于原理图位号分配')
        source = [item for item in layout['placements'] if scope not in ('top', 'bottom') or item['side'] == scope]
    if (refs := selected_refs(options, scope)) is not None:
        source = [item for item in source if item['ref'] in refs]
        if missing := refs - {item['ref'] for item in source}:
            raise ProjectError(f'在分配范围内找不到元件 {min(missing)}')
    source.sort(key=lambda item: ((sheets[item[uid]][1],) if view == 'schematic' else ()) + position_key(order, item))
    if catalog is None:
        catalog = library.Catalog(document['library'])
    changed_refs = {item['ref'] for item in source if action == 'renumber' or (action == 'keep' and references.PENDING in item)}
    changing = {item[uid] for item in source if item['ref'] in changed_refs}
    reserved = set()
    if view == 'schematic' or not local:
        reserved.update(part['ref'].casefold() for identity, part in parts.items() if identity not in changing)
    if view == 'pcb' or not local:
        free_refs = {place['ref'] for identity, place in places.items() if identity in changing}
        reserved.update(place['ref'].casefold() for identity, place in places.items() if identity not in changing)
        reserved.update(ref.casefold() for net in layout['nets'] for ref, _ in net['pins'] if ref not in free_refs)
    counters = defaultdict(lambda: start)
    groups = defaultdict(list)
    for item in source:
        ref = item['ref']
        part = parts.get(item[uid])
        symbol = item.get('symbol') or (part['symbol'] if part else '')
        template = catalog.symbols[symbol].prefix if symbol else ''
        base = references.prefix(item, template)
        page_number = sheets[item[uid]][1] if page_prefix else None
        series = f'P{page_number}_{base}' if page_prefix else base
        group = (page_number, bom.key_for(part, group_fields)) if group_fields and action != 'clear' else ref
        groups[group].append((item, part, template, base, series))
    rows = []
    for members in groups.values():
        quantities = Counter(series.casefold() for item, _, _, _, series in members if item['ref'] in changed_refs)
        runs = {}
        for item, part, template, base, series in members:
            ref = item['ref']
            next_ref, pending = ref, item.get(references.PENDING)
            if action == 'clear':
                pending = template if template_prefix and template else base
            elif ref in changed_refs:
                key = series.casefold()
                if key not in runs:
                    runs[key] = reserve_run(series, quantities[key], counters, reserved)
                next_ref, pending = next(runs[key]), None
            page = sheets[item[uid]][0] if item[uid] in sheets else None
            changed = next_ref != ref or pending != item.get(references.PENDING)
            rows.append({'ref': ref, 'new_ref': next_ref, 'pending_prefix': pending, 'changed': changed,
                         'from': references.display(item), 'to': pending + '?' if pending else next_ref,
                         'location': ('顶层' if item['side'] == 'top' else '底层') if view == 'pcb' else page['name'],
                         'sheet': page['id'] if page else '', 'value': item.get('value', ''), 'footprint': item['footprint']})
    return {'view': view, 'count': len(rows), 'changed': sum(row['changed'] for row in rows), 'rows': rows}
