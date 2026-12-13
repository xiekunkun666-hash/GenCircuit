from . import board, library, project, schematic
from .validation import ProjectError, angle, array, identifier, lookup, mapping, number, point, title


FORMAT = 1
MIME = 'application/x-gencircuit-selection+json'
CLIPBOARD_LIMIT = 32 * 1024 * 1024
SHEET_OBJECTS = {'part': ('parts', 'ref', ''), 'wire': ('wires', 'id', 'W'), 'label': ('labels', 'id', 'L'),
                 'connector': ('connectors', 'id', 'Link'), 'port': ('ports', 'id', 'Port'),
                 'noconnect': ('no_connects', None, ''), 'text': ('texts', 'id', 'Text'),
                 'bus': ('buses', 'id', 'Bus'), 'busentry': ('bus_entries', 'id', 'Entry'),
                 'block': ('blocks', 'id', 'Block'), 'graphic': ('graphics', 'id', 'Graphic'), 'table': ('tables', 'id', 'Table'),
                 'short': ('shorts', 'id', 'Short'), 'power': ('power_flags', 'id', 'Power'),
                 'diffmarker': ('diff_markers', 'id', 'Diff'),
                 'mask': ('mask_regions', 'id', 'Mask')}
BOARD_OBJECTS = {'placement': ('placements', 'ref', ''), 'track': ('tracks', 'id', 'T'), 'via': ('vias', 'id', 'V'),
                 'pad': ('pads', 'id', 'Pad'),
                 'cutout': ('cutouts', 'id', 'Cut'), 'pour': ('pours', 'id', 'Pour'), 'keepout': ('keepouts', 'id', 'Keepout'),
                 **{kind: (field, 'id', prefix) for kind, (field, prefix, _, _) in project.SILK_FIELDS.items()}}
BOARD_RECORDS = {'track': (('net', 'points', 'layer', 'width'), ()), 'via': (('net', 'at', 'diameter', 'drill', 'span'), ()),
                 'pad': (('net', 'connection', *library.PAD_GEOMETRY), (*library.PAD_EXTRAS, 'testpoint')),
                 'cutout': (('shape',), ()), 'pour': (('name', 'shape', 'layer', *project.POUR_CORE_DEFAULTS), project.pours.FILL_DEFAULTS),
                 'keepout': (('name', 'shape', *project.KEEPOUT_DEFAULTS), ()),
                 **{kind: (('layer', *fields, *defaults), ()) for kind, (_, _, fields, defaults) in project.SILK_FIELDS.items()}}
VIEWS = {'schematic': SHEET_OBJECTS, 'pcb': BOARD_OBJECTS}
LIBRARY_OBJECTS = {kind: {'graphics': 'id', terminal: 'number'} for kind, terminal in library.TERMINALS.items()}
CLIPBOARD_VIEWS = (*VIEWS, *LIBRARY_OBJECTS)
DESIGN_LIBRARY_PAIRS = {'schematic': 'symbol', 'pcb': 'footprint'}


def upgrade_sheet(sheet):
    return {'tables': [], 'shorts': [], 'power_flags': [], 'diff_markers': [], 'mask_regions': [], **sheet} if isinstance(sheet, dict) else sheet


def read(fragment):
    mapping(fragment, '对象剪贴板', ('format', 'view', 'origin'), ('root', 'sheets', 'library', 'objects'))
    if type(fragment['format']) is not int or fragment['format'] != FORMAT:
        raise ProjectError('不支持的对象剪贴板格式')
    view = fragment['view']
    lookup(view, dict.fromkeys(CLIPBOARD_VIEWS), '剪贴板类型')
    point(fragment['origin'], '粘贴基准点')
    base = ('format', 'view', 'origin')
    if view in LIBRARY_OBJECTS:
        mapping(fragment, '库对象剪贴板', (*base, 'objects'))
        content = mapping(fragment['objects'], '库对象', LIBRARY_OBJECTS[view])
        normalized = library.normalized(view, {'id': 'Fragment', 'name': 'Clipboard', **content})
        if not any(content.values()) or any(content[key] != normalized[key] for key in content):
            raise ProjectError('剪贴板需要一组规范的库对象')
        return None, {}
    if view == 'pcb':
        mapping(fragment, 'PCB 剪贴板', (*base, 'objects'))
        optional_kinds = ('silkshape', 'pad')
        objects = mapping(fragment['objects'], 'PCB 对象', BOARD_RECORDS.keys() - set(optional_kinds), optional_kinds)
        layers = board.copper_layers({'stackup': board.preset_stackup(32)})
        for kind, items in objects.items():
            required, optional = BOARD_RECORDS[kind]
            for item in array(items, 'PCB 对象列表'):
                mapping(item, 'PCB 对象', ('id', *required), optional)
                identifier(item['id'], 'PCB 对象 ID')
                if kind == 'pad':
                    if project.normalize_pad(item) != item:
                        raise ProjectError('剪贴板需要规范的焊盘属性')
                    continue
                if 'net' in item and (kind != 'pour' or item['net'] is not None):
                    title(item['net'], 'PCB 网络名')
                if kind == 'silkshape':
                    project.validate_silk_shape(item)
                elif 'shape' in item:
                    if project.shape(item['shape'], '轮廓', 0.1) != item['shape']:
                        raise ProjectError('PCB 轮廓须使用规范坐标')
                if 'at' in item:
                    point(item['at'], 'PCB 坐标')
                if 'points' in item:
                    project.track_points(item['points'])
                    number(item['width'], '线宽', 0.01, 20)
                if kind in project.SILK_FIELDS:
                    lookup(item['layer'], board.SILK_LAYERS, '丝印层')
                elif kind in ('track', 'pour') and item['layer'] not in layers:
                    raise ProjectError(f'未知的铜层：{item["layer"]}')
                if kind == 'silktext':
                    title(item['text'], '丝印文本')
                    number(item['size'], '丝印字高', 0.1, 50)
                    angle(item['rotation'])
                if kind == 'via':
                    project.via_span(item['span'], layers)
                    if number(item['drill'], '过孔孔径', 0.05, 10) >= number(item['diameter'], '过孔外径', 0.1, 20):
                        raise ProjectError('过孔外径必须大于孔径')
        if not any(objects.values()):
            raise ProjectError('剪贴板没有可粘贴的 PCB 对象')
        return None, {}
    mapping(fragment, '原理图剪贴板', (*base, 'root', 'sheets', 'library'))
    root = upgrade_sheet(fragment['root'])
    sheets = [root, *(upgrade_sheet(page) for page in array(fragment['sheets'], '子图页'))]
    catalog = library.validate(fragment['library'])
    pages = project.validate_diagram({'sheets': sheets, 'global_labels': True}, catalog, fragment=True)
    standalone = pages.keys() - schematic.sheet_owners(sheets).keys()
    if standalone != {root['id']} or not any(root[name] for name in schematic.SHEET_CONTENTS):
        raise ProjectError('需要一组完整的原理图对象和子图页')
    return catalog, pages
