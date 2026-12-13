from math import dist

from . import board, library, profile, project, schematic, schematic_graphics
from .fragment_format import BOARD_RECORDS, CLIPBOARD_VIEWS, DESIGN_LIBRARY_PAIRS, FORMAT, read
from .validation import ProjectError, lookup


def _symbol_graphic(item, index):
    kind = item['type']
    points = item['points']
    geometry = ({'center': points[0], 'radius': dist(*points)} if kind == 'circle' else
                {'start': points[0], 'end': points[1]} if kind == 'rect' else {'points': points})
    return library.validate_graphic({'id': item['id'], 'type': kind, 'width': item['width'], **geometry,
                                     **{key: item[key] for key in library.GRAPHIC_STYLE}}, index, 'symbol')


def _library_fragment(header, view, graphics, terminals=()):
    return {**header, 'view': view, 'objects': {'graphics': graphics, library.TERMINALS[view]: list(terminals)}}


def _convert(fragment, target, layer):
    source = fragment['view']
    header = {'format': FORMAT, 'origin': fragment['origin']}
    if DESIGN_LIBRARY_PAIRS.get(source) != target and DESIGN_LIBRARY_PAIRS.get(target) != source:
        raise ProjectError('请切到同类编辑器，或在原理图与符号、PCB 与封装之间粘贴')
    if source == 'schematic':
        root = fragment['root']
        if fragment['sheets'] or any(root[key] for key in schematic.SHEET_CONTENTS if key != 'graphics'):
            raise ProjectError('粘贴到符号时，请只复制非电气图形')
        if any(item['type'] == 'image' for item in root['graphics']):
            raise ProjectError('符号暂不支持粘贴图片')
        if any(set(item).intersection(schematic_graphics.SIGNAL_FIELDS) for item in root['graphics']):
            raise ProjectError('带文字、关联、圆角或方向的信号框图只能粘贴到原理图')
        return _library_fragment(header, target, [_symbol_graphic(item, index) for index, item in enumerate(root['graphics'], 1)])
    if source == 'symbol':
        if fragment['objects']['pins']:
            raise ProjectError('粘贴到原理图时，请只复制图形；引脚可粘贴到另一个符号')
        root = schematic.new_sheet('P1', '符号图形')
        for item in fragment['objects']['graphics']:
            root['graphics'].append(schematic_graphics.normalized({
                'id': item['id'], 'type': 'polyline' if item['type'] == 'line' else item['type'], 'points': library.graphic_points(item),
                'width': item['width'], 'color': item.get('color', library.SYMBOL_INK),
                **{key: item[key] for key in ('style', 'fill') if key in item}}))
        return {**header, 'view': target, 'root': root, 'sheets': [], 'library': library.empty()}
    if source == 'pcb':
        items = fragment['objects']
        if any(rows for kind, rows in items.items() if kind not in ('silkline', 'silkshape', 'pad')):
            raise ProjectError('粘贴到封装时，请只复制独立焊盘或丝印线条、矩形、圆形')
        data = [*items['silkline'], *items.get('silkshape', ())]
        if len({item['layer'] for item in data}) > 1:
            raise ProjectError('封装丝印一次只能接收同一层的图形')
        graphics = []
        for index, item in enumerate(data, 1):
            if 'points' in item:
                geometry = {'type': 'polyline', 'points': item['points']}
            elif item['shape']['type'] == 'circle':
                geometry = dict(item['shape'])
            else:
                bounds = item['shape']['bounds']
                geometry = {'type': 'rect', 'start': bounds[:2], 'end': bounds[2:]}
            graphics.append(library.validate_graphic({'width': item['width'], **geometry}, index, 'footprint'))
        pads = [library.validate_pad({key: item[key] for key in (*library.PAD_GEOMETRY, *library.PAD_EXTRAS) if key in item})
                for item in items.get('pad', ())]
        used = {pad['number'] for pad in pads}
        assigned = set()
        index = 1
        for pad in pads:
            if pad['number'] in assigned:
                while str(index) in used:
                    index += 1
                pad['number'] = str(index)
                used.add(pad['number'])
            assigned.add(pad['number'])
        return _library_fragment(header, target, graphics, pads)
    content = {kind: [] for kind in BOARD_RECORDS}
    content['pad'] = [project.normalize_pad({'id': f'Pad{index}', 'net': None, 'connection': 'inherit', **item})
                      for index, item in enumerate(fragment['objects']['pads'], 1)]
    for item in fragment['objects']['graphics']:
        common = {'id': item['id'], 'layer': layer or 'F.SilkS', 'width': item['width']}
        kind = item['type']
        if kind in ('line', 'polyline'):
            content['silkline'].append({**common, 'points': library.graphic_points(item)})
        else:
            shape = ({'type': kind, 'center': item['center'], 'radius': item['radius']} if kind == 'circle' else
                     {'type': kind, 'bounds': list(profile.edge_bounds(item['start'], item['end']))})
            content['silkshape'].append({**common, 'shape': project.silk_shape(shape)})
    return {**header, 'view': target, 'objects': content}


def prepare(fragment, target=None, layer=None):
    catalog, pages = read(fragment)
    source = fragment['view']
    if source == 'schematic':
        fragment = {**fragment, 'root': pages[fragment['root']['id']], 'sheets': [pages[sheet['id']] for sheet in fragment['sheets']]}
    view = source if target is None else target
    lookup(view, dict.fromkeys(CLIPBOARD_VIEWS), '目标编辑器')
    if layer is not None and source == 'footprint' and view == 'pcb':
        lookup(layer, board.SILK_LAYERS, '目标丝印层')
    elif layer is not None:
        raise ProjectError('只有从封装向 PCB 粘贴时才指定丝印层')
    if view != source:
        fragment = _convert(fragment, view, layer)
        catalog, pages = read(fragment)
    return fragment, catalog, pages
