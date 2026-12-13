from . import board, library, netgroups, network_marks, pours, profile, references, schematic
from .validation import ProjectError, array, lookup, point, title

FORMAT = 22
READABLE_FORMATS = tuple(range(1, FORMAT + 1))
PCB_V2_FIELDS = ('outline', 'cutouts', 'stackup', 'placements', 'nets', 'tracks', 'vias', 'rules')
PCB_REGION_FIELDS = ('pours', 'keepouts', 'net_classes')
PCB_PAD_FIELDS = ('pads', 'local_nets')
PAD_DEFAULTS = {'size': (1.8, 1.8), 'shape': 'circle', 'side': 'F.Cu', 'drill': 0.8, 'number': '1',
                'net': None, 'connection': 'inherit'}
PAD_CONNECTIONS = {'inherit': '跟随铺铜', 'solid': '直连', 'thermal': '热焊', 'none': '不连接'}
SILK_FIELDS = {'silkline': ('silk_lines', 'SL', ('points',), {'width': 0.2}),
               'silktext': ('silk_texts', 'ST', ('at', 'text'), {'size': 1.5, 'rotation': 0}),
               'silkshape': ('silk_shapes', 'SS', ('shape',), {'width': 0.2})}
PCB_SILK_FIELDS = tuple(config[0] for config in SILK_FIELDS.values())
PCB_V6_SILK_FIELDS = ('silk_lines', 'silk_texts')
SILK_SHAPE_TYPES = ('rect', 'circle')
POUR_CORE_DEFAULTS = {'net': None, 'priority': 0, 'keep_islands': False, 'connection': 'solid', 'thermal_gap': 0.3, 'spoke_width': 0.3}
POUR_DEFAULTS = {**POUR_CORE_DEFAULTS, **pours.FILL_DEFAULTS}
POUR_CONNECTIONS = {'solid': '直连', 'thermal': '热焊盘'}
KEEPOUT_DEFAULTS = {'layers': 'all', 'blocks': tuple(board.KEEPOUT_BLOCKS)}
NET_CLASS_FIELDS = ('name', 'nets', *netgroups.CLASS_RULES)
PORT_SLOT_LIMIT = 3000
DIAGRAM_NET_FIELDS = ('wire_mode', 'diff_pairs', 'resolved_nets', 'pcb_widths', 'shield_style')


def blank(name='未命名工程', *, wire_mode=None):
    settings = {} if wire_mode is None else {'wire_mode': wire_mode}
    if settings:
        lookup(wire_mode, network_marks.WIRE_MODES, '导线多网络模式')
    return {'format': FORMAT, 'name': title(name, '工程名称'), 'revision': 0,
            'library': library.empty(),
            'schematic': {'sheets': [schematic.new_sheet()], 'global_labels': True, references.COUNTER: 1, **settings},
            'pcb': {'outline': profile.rectangle([0, 0, 50, 35]), 'cutouts': [], 'stackup': board.preset_stackup(),
                    'placements': [], 'nets': [], 'tracks': [], 'vias': [], 'rules': dict(board.DEFAULT_RULES),
                    **{field: [] for field in (*PCB_REGION_FIELDS, *PCB_SILK_FIELDS, *PCB_PAD_FIELDS)}}}


def label_name(value):
    result = title(value, '网络标签', 64)
    if result.startswith('N$'):
        raise ProjectError('N$ 前缀留给自动生成的网络名')
    return result


def track_points(value, field='走线', limit=None):
    points = array(value, f'{field}路径')
    if limit and len(points) > limit:
        raise ProjectError(f'{field}不能超过 {limit} 个顶点')
    result = [point(item, f'{field}坐标') for item in points]
    if len(result) < 2 or any(first == second for first, second in zip(result, result[1:])):
        raise ProjectError(f'{field}至少需要两个不同的点，相邻的点不能重合')
    return result


def component_value(value):
    if not isinstance(value, str) or len(value) > 120 or any(not char.isprintable() for char in value):
        raise ProjectError('元件值必须是最长 120 字符的单行文字')
    return value


def next_id(items, prefix, key='id'):
    in_use = {item[key] for item in items}
    index = 1
    while f'{prefix}{index}' in in_use:
        index += 1
    return f'{prefix}{index}'


def find(items, key, value):
    for item in items:
        if item[key] == value:
            return item
    raise ProjectError(f'找不到对象 {value}')
