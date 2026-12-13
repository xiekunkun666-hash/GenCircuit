from dataclasses import dataclass, replace
import re

from shapely.geometry import Point

from . import pad_outline, schematic_graphics
from .geometry import transform
from .validation import ProjectError, angle, array, identifier, lookup, mapping, number, point, title, unique

KINDS = {'symbol': '符号', 'footprint': '封装', 'device': '器件'}
DRAW_GRAPHICS = {'line': '直线', 'rect': '矩形', 'circle': '圆形'}
GRAPHIC_TYPES = {'footprint': {**DRAW_GRAPHICS, 'polyline': '折线'},
                 'symbol': {**DRAW_GRAPHICS, **{key: name for key, name in schematic_graphics.TYPES.items() if key != 'image'}}}
GRAPHICS = GRAPHIC_TYPES['symbol']
PATH_GRAPHICS = ('polyline', 'arc', 'bezier', 'ellipse')
GRAPHIC_STYLE = ('color', 'style', 'fill')
STROKE_RANGE = {'symbol': schematic_graphics.STROKE_RANGE, 'footprint': (0.01, 20)}
SYMBOL_INK = '#ad342b'
TERMINALS = {'symbol': 'pins', 'footprint': 'pads'}
BASIC_PAD_SHAPES = {'circle': '圆形', 'rect': '矩形', 'oval': '长圆形'}
PAD_SHAPES = {**BASIC_PAD_SHAPES, pad_outline.SHAPE: '异形焊盘'}
PAD_SIDES = {'F.Cu': '顶层', 'B.Cu': '底层'}
PAD_LAYERS = {**PAD_SIDES, 'all': '多层'}
PAD_STACK_LAYERS = ('F.Cu', *(f'In{index}.Cu' for index in range(1, 31)), 'B.Cu')
PAD_EXTRA_DEFAULTS = {'rotation': 0, 'corner': 0, 'slot': 0, 'mask': None, 'paste': None}
PAD_EXTRAS = (*PAD_EXTRA_DEFAULTS, 'outline', 'locked', 'layer_shapes')
PAD_GEOMETRY = ('number', 'at', 'size', 'drill', 'shape', 'side')
PAD_DIMENSIONS = ('shape', 'size', 'corner')
PAD_LOCKED_FIELDS = ('at', 'size', 'shape', 'drill', 'side', 'corner', 'rotation', 'slot', 'outline', 'layer_shapes')
PIN_TYPES = {'passive': '无源', 'input': '输入', 'output': '输出', 'bidirectional': '双向',
             'power_in': '电源输入', 'power_out': '电源输出', 'open_drain': '开漏', 'no_connect': '不可连接'}
TERMINAL_ID = re.compile(r'[A-Za-z0-9_-]{1,24}\Z')
FIELDS = {'symbol': (('name',), ('prefix', 'pins', 'graphics')),
          'footprint': (('name',), ('pads', 'graphics')),
          'device': (('name', 'symbol', 'footprint'), ('category', 'value', 'alternates'))}
OPERATIONS = {
    f'library.{kind}.{action}': (required, optional)
    for kind, (fields, defaults) in FIELDS.items()
    for action, required, optional in (('add', ('id', *fields), defaults), ('update', ('id',), (*fields, *defaults)), ('remove', ('id',), ()))
}


@dataclass(frozen=True)
class Pin:
    number: str
    name: str
    at: tuple[float, float]
    rotation: int = 0
    length: float = 20
    electrical: str = 'passive'

    @property
    def end(self):
        return transform((self.length, 0), self.at, self.rotation)


@dataclass(frozen=True)
class Symbol:
    name: str
    category: str
    prefix: str
    value: str
    footprint: str
    pins: tuple[Pin, ...]
    body: tuple[float, float, float, float]
    graphics: tuple = ()
    custom: bool = False
    drawing: str = ''


@dataclass(frozen=True)
class Pad:
    number: str
    at: tuple[float, float]
    diameter: float
    drill: float = 0.0
    shape: str = 'circle'
    height: float | None = None
    side: str = 'F.Cu'
    rotation: float = 0
    corner: float = 0
    slot: float = 0
    mask: float | None = None
    paste: float | None = None
    testpoint: bool = False
    outline: tuple = ()
    layer_shapes: dict | None = None
    layers_reversed: bool = False

    @property
    def size(self):
        return self.diameter, self.diameter if self.height is None else self.height

    @property
    def layers(self):
        return tuple(PAD_SIDES) if self.drill else (self.side,)

    def at_layer(self, layer, stack):
        if self.layer_shapes is None:
            return self
        if self.layers_reversed:
            layer = stack[-1 - stack.index(layer)]
        profile = self.layer_shapes.get(layer)
        if profile is None:
            return replace(self, layer_shapes=None, layers_reversed=False)
        shape, width, height, corner = profile
        return replace(self, shape=shape, diameter=width, height=height, corner=corner,
                       layer_shapes=None, layers_reversed=False)

    def oriented(self, rotation, mirrored=False):
        heading = (rotation + (-self.rotation if mirrored else self.rotation)) % 360
        if self.outline:
            return replace(self, rotation=heading,
                           outline=tuple((-at_x, at_y) for at_x, at_y in self.outline) if mirrored else self.outline)
        if self.layer_shapes is not None:
            return replace(self, rotation=heading, layers_reversed=self.layers_reversed != mirrored)
        if not self.slot and heading % 90 == 0:
            width, height = (self.height, self.diameter) if heading % 180 and self.height is not None else (self.diameter, self.height)
            return replace(self, diameter=width, height=height, rotation=0)
        return replace(self, rotation=heading)

    @property
    def radius(self):
        return 0 if self.outline else min(self.size) * (self.corner / 100 if self.shape == 'rect' else 0.5)

    def core_points(self, at):
        if self.outline:
            precision = None if self.rotation % 90 else 6
            return tuple(transform(vertex, at, self.rotation, precision=precision) for vertex in self.outline)
        radius = self.radius
        half_x, half_y = (max(0, span / 2 - radius) for span in self.size)
        diagonal = ((-half_x, -half_y), (half_x, half_y))
        local = ((-half_x, -half_y), (half_x, -half_y), (half_x, half_y), (-half_x, half_y)) if min(half_x, half_y) >= 0.000001 else diagonal
        return tuple(transform(item, at, self.rotation) for item in local)

    def drill_points(self, at):
        half_length = max(0, (self.slot - self.drill) / 2)
        return (transform((-half_length, 0), at, self.rotation), transform((half_length, 0), at, self.rotation))

    def bounds(self, at):
        xs, ys = zip(*self.core_points(at))
        radius = self.radius
        return min(xs) - radius, min(ys) - radius, max(xs) + radius, max(ys) + radius


@dataclass(frozen=True)
class Footprint:
    name: str
    pads: tuple[Pad, ...]
    body: tuple[float, float, float, float]
    graphics: tuple = ()


def pair(pitch, diameter, drill=0.0):
    return (Pad('1', (-pitch / 2, 0), diameter, drill), Pad('2', (pitch / 2, 0), diameter, drill))


def header(count):
    half = (count - 1) * 1.27
    return Footprint(
        f'排针 1×{count} / 2.54 mm',
        tuple(Pad(str(index + 1), (0, index * 2.54 - half), 1.8, 1.0) for index in range(count)),
        (-1.6, -half - 1.55, 1.6, half + 1.55),
    )


FOOTPRINTS = {
    'R_AXIAL_7.62': Footprint('轴向电阻 / 7.62 mm', pair(7.62, 1.8, 0.8), (-2.5, -1.1, 2.5, 1.1)),
    'R_0603': Footprint('电阻 / 0603', pair(1.6, 0.95), (-1.38, -0.66, 1.38, 0.66)),
    'C_RADIAL_2.50': Footprint('径向电容 / 2.50 mm', pair(2.5, 1.6, 0.8), (-2.5, -2.5, 2.5, 2.5)),
    'C_0603': Footprint('电容 / 0603', pair(1.6, 0.95), (-1.38, -0.66, 1.38, 0.66)),
    'LED_D3.0': Footprint('圆头 LED / Ø3 mm', pair(2.54, 1.8, 0.8), (-1.9, -1.9, 1.9, 1.9)),
    'D_DO35_7.62': Footprint('二极管 DO-35 / 7.62 mm', pair(7.62, 1.8, 0.8), (-2.15, -0.95, 2.15, 0.95)),
    'HDR_1x02': header(2),
    'HDR_1x03': header(3),
    'DIP_8_W7.62': Footprint(
        'DIP-8 / 7.62 mm',
        tuple(Pad(str(index + 1), (-3.81, (index - 1.5) * 2.54), 1.8, 0.8) for index in range(4))
        + tuple(Pad(str(index + 5), (3.81, (1.5 - index) * 2.54), 1.8, 0.8) for index in range(4)),
        (-2.8, -5.1, 2.8, 5.1),
    ),
    'TP_1.8': Footprint('测试点 / Ø1.8 mm', (Pad('1', (0, 0), 1.8),), (-1.2, -1.2, 1.2, 1.2)),
}


def two_pin(left='1', right='2', left_name='1', right_name='2'):
    return (Pin(left, left_name, (-40, 0)), Pin(right, right_name, (40, 0)))


SYMBOLS = {
    'resistor': Symbol('电阻', '无源器件', 'R', '1k', 'R_AXIAL_7.62', two_pin(), (-20, -9, 20, 9)),
    'capacitor': Symbol('电容', '无源器件', 'C', '100n', 'C_RADIAL_2.50', two_pin(), (-6, -14, 6, 14)),
    'led': Symbol('发光二极管', '二极管', 'D', 'LED', 'LED_D3.0', two_pin('2', '1', 'A', 'K'), (-13, -12, 13, 12)),
    'diode': Symbol('二极管', '二极管', 'D', '1N4148', 'D_DO35_7.62', two_pin('2', '1', 'A', 'K'), (-13, -12, 13, 12)),
    'header2': Symbol('双针排针', '连接器', 'J', '1×2', 'HDR_1x02', (Pin('1', '1', (40, -10)), Pin('2', '2', (40, 10))), (-14, -22, 20, 22)),
    'header3': Symbol('三针排针', '连接器', 'J', '1×3', 'HDR_1x03', tuple(Pin(str(index + 2), str(index + 2), (40, index * 20)) for index in (-1, 0, 1)), (-14, -32, 20, 32)),
    'ne555': Symbol('NE555 定时器', '集成电路', 'U', 'NE555', 'DIP_8_W7.62', (
        Pin('1', 'GND', (-80, 30)), Pin('2', 'TRIG', (-80, -30)), Pin('3', 'OUT', (80, -10)), Pin('4', 'RST', (-80, -10)),
        Pin('5', 'CTRL', (-80, 10)), Pin('6', 'THR', (80, 10)), Pin('7', 'DIS', (80, 30)), Pin('8', 'VCC', (80, -30)),
    ), (-60, -46, 60, 46)),
    'testpoint': Symbol('测试点', '其他', 'TP', 'TP', 'TP_1.8', (Pin('1', '1', (0, 20)),), (0, -12, 37, 18)),
}

FOOTPRINT_CHOICES = {
    key: (symbol.footprint,) + {'resistor': ('R_0603',), 'capacitor': ('C_0603',)}.get(key, ())
    for key, symbol in SYMBOLS.items()
}


def empty():
    return {kind: [] for kind in KINDS}


def extent(bounds, fallback):
    if not bounds:
        return fallback
    left = min(limits[0] for limits in bounds)
    top = min(limits[1] for limits in bounds)
    right = max(limits[2] for limits in bounds)
    bottom = max(limits[3] for limits in bounds)
    return left, top, right, bottom


def graphic_points(graphic):
    if 'points' in graphic:
        return graphic['points']
    if graphic['type'] == 'circle':
        center_x, center_y = graphic['center']
        radius = graphic['radius']
        return [graphic['center'], [center_x + radius if center_x + radius <= 100000 else center_x - radius, center_y]]
    return [graphic['start'], graphic['end']]


def graphic_bounds(graphic):
    half = graphic['width'] / 2
    kind = graphic['type']
    points = graphic_points(graphic)
    if kind == 'circle':
        center_x, center_y = graphic['center']
        radius = graphic['radius']
        points = [(center_x - radius, center_y - radius), (center_x + radius, center_y + radius)]
    elif kind == 'arc':
        (center_x, center_y), radius, start, sweep = schematic_graphics.arc_geometry(points)
        points = [*points, *((at_x, at_y) for quadrant, (at_x, at_y) in enumerate((
            (center_x + radius, center_y), (center_x, center_y - radius),
            (center_x - radius, center_y), (center_x, center_y + radius)))
            if ((quadrant * 90 - start) * (1 if sweep > 0 else -1)) % 360 <= abs(sweep))]
    left, top, right, bottom = schematic_graphics.limits(points)
    return left - half, top - half, right + half, bottom + half


def make_symbol(item):
    pins = tuple(Pin(**{**pin, 'at': tuple(pin['at'])}) for pin in item['pins'])
    graphics = tuple(item['graphics'])
    fallback = extent([(pin.end[0] - 4, pin.end[1] - 4, pin.end[0] + 4, pin.end[1] + 4) for pin in pins], (-10, -10, 10, 10))
    body = extent([graphic_bounds(graphic) for graphic in graphics], fallback)
    return Symbol(item['name'], '', item['prefix'], '', '', pins, body, graphics, True)


def make_pad(item):
    layers = item.get('layer_shapes')
    return Pad(item['number'], tuple(item['at']), item['size'][0], item['drill'], item['shape'], item['size'][1], item['side'],
               testpoint=item.get('testpoint', False), outline=tuple(map(tuple, item.get('outline', ()))),
               layer_shapes=None if layers is None else {layer: (row['shape'], *row['size'], row.get('corner', 0))
                                                        for layer, row in layers.items()},
               **{key: item[key] for key in PAD_EXTRA_DEFAULTS if key in item})


def make_footprint(item):
    pads = tuple(make_pad(pad) for pad in item['pads'])
    graphics = tuple(item['graphics'])
    body = extent([graphic_bounds(graphic) for graphic in graphics], extent([pad.bounds(pad.at) for pad in pads], (-1, -1, 1, 1)))
    return Footprint(item['name'], pads, body, graphics)


def builtin_symbol(key, symbol):
    left, top, right, bottom = symbol.body
    pins = []
    for pin in symbol.pins:
        at_x, at_y = pin.at
        delta_x = min(max(at_x, left), right) - at_x
        delta_y = min(max(at_y, top), bottom) - at_y
        rotation = 0 if delta_x > 0 else 180 if delta_x < 0 else 90 if delta_y > 0 else 270
        pins.append(replace(pin, length=abs(delta_x) + abs(delta_y), rotation=rotation))
    return replace(symbol, drawing=key, pins=tuple(pins))


BUILTIN_TEMPLATES = {key: builtin_symbol(key, symbol) for key, symbol in SYMBOLS.items()}


class Catalog:
    def __init__(self, data=None):
        data = empty() if data is None else data
        self.templates = {**BUILTIN_TEMPLATES,
                          **{item['id']: make_symbol(item) for item in data['symbol']}}
        self.footprints = {**FOOTPRINTS, **{item['id']: make_footprint(item) for item in data['footprint']}}
        self.symbols = {key: self.templates[key] for key in SYMBOLS}
        self.choices = dict(FOOTPRINT_CHOICES)
        for item in data['device']:
            identity = item['id']
            template = self.templates[item['symbol']]
            self.symbols[identity] = replace(template, name=item['name'], category=item['category'],
                                             value=item['value'], footprint=item['footprint'])
            self.choices[identity] = (item['footprint'], *item['alternates'])


BUILTIN = Catalog()


def validate_terminal_id(value):
    if not isinstance(value, str) or not TERMINAL_ID.fullmatch(value):
        raise ProjectError('引脚或焊盘编号只能含字母、数字、横线或下划线（最长 24 位）')
    return value


def validate_pin(item):
    mapping(item, '库引脚', ('number', 'at'), ('name', 'rotation', 'length', 'electrical'))
    identity = validate_terminal_id(item['number'])
    electrical = item.get('electrical', 'passive')
    lookup(electrical, PIN_TYPES, '引脚电气类型')
    return {'number': identity, 'name': title(item.get('name', identity), '引脚名称', 48), 'at': point(item['at'], '引脚坐标'),
            'rotation': angle(item.get('rotation', 0)), 'length': round(number(item.get('length', 20), '引脚长度', 1, 1000), 6),
            'electrical': electrical}


def pad_dimensions(fields):
    shape = fields.get('shape', 'circle')
    lookup(shape, BASIC_PAD_SHAPES, '焊盘形状')
    size = [round(number(span, '焊盘尺寸', 0.1, 60), 6) for span in array(fields.get('size'), '焊盘尺寸', 2)]
    if shape == 'circle' and size[0] != size[1]:
        raise ProjectError('圆形焊盘的宽和高必须相同')
    corner = round(number(fields.get('corner', 0), '圆角半径占短边 (%)', 0, 50), 6)
    if corner and shape != 'rect':
        raise ProjectError('只有矩形焊盘可设置圆角')
    return {'shape': shape, 'size': size, **({'corner': corner} if corner else {})}


def validate_pad_bore(size, drill, slot):
    if drill and (drill < 0.05 or min(size) - drill < 0.02 - 1e-8):
        raise ProjectError('焊盘孔径至少 0.05 mm，且须比焊盘的较短边小至少 0.02 mm')
    if slot and (not drill or slot <= drill or size[0] - slot < 0.02 - 1e-8):
        raise ProjectError('槽孔总长须大于孔宽，且比焊盘局部宽度小至少 0.02 mm')


def pad_layer_name(layer):
    return PAD_SIDES.get(layer) or f'内层 {layer[2:-3]}'


def validate_pad(item):
    mapping(item, '焊盘', ('number', 'at'), ('size', 'shape', 'drill', 'side', *PAD_EXTRAS))
    shape, side = item.get('shape', 'circle'), item.get('side', 'F.Cu')
    lookup(shape, PAD_SHAPES, '焊盘形状')
    lookup(side, PAD_SIDES, '贴片焊盘铜层')
    drill = round(number(item.get('drill', 0), '焊盘孔径', 0, 30), 6)
    slot = round(number(item.get('slot', 0), '槽孔总长 (mm)', 0, 60), 6)
    layers = item.get('layer_shapes')
    if layers is not None:
        if not drill or shape == pad_outline.SHAPE:
            raise ProjectError('只有圆形、矩形或长圆形的多层焊盘可设置分层尺寸')
        normalized = {}
        for layer, row in mapping(layers, '焊盘分层尺寸', (), PAD_STACK_LAYERS).items():
            try:
                dimensions = pad_dimensions(mapping(row, '分层尺寸', ('shape', 'size'), ('corner',)))
                validate_pad_bore(dimensions['size'], drill, slot)
            except ProjectError as error:
                raise ProjectError(f'{pad_layer_name(layer)}：{error}') from error
            normalized[layer] = dimensions
        layers = normalized
    result = {'number': validate_terminal_id(item['number']), 'at': point(item['at'], '焊盘坐标'),
              'drill': drill, 'side': 'F.Cu' if drill else side}
    if shape == pad_outline.SHAPE:
        points, area, size = pad_outline.contour(item.get('outline'))
        if not area.contains(Point(0, 0)):
            raise ProjectError('焊盘中心必须位于异形轮廓内部')
        if number(item.get('corner', 0), '焊盘圆角', 0, 50):
            raise ProjectError('只有矩形焊盘可设置圆角')
        validate_pad_bore(size, drill, slot)
        if drill and pad_outline.drill_ring(area, drill, slot) < 0.01 - 1e-8:
            raise ProjectError('异形焊盘的钻孔或槽孔须完全落在铜箔内，并留至少 0.01 mm 铜环')
        result.update(shape=shape, size=size, outline=points)
    else:
        dimensions = layers.get('F.Cu') if layers is not None else None
        if dimensions is None:
            dimensions = pad_dimensions(item)
            validate_pad_bore(dimensions['size'], drill, slot)
        result.update(dimensions)
        if layers is not None:
            result['layer_shapes'] = layers
    rotation = round(number(item.get('rotation', 0), '焊盘角度', -360, 360) % 360, 6) % 360
    result.update({key: value for key, value in (('rotation', rotation), ('slot', slot)) if value})
    for key, label in (('mask', '阻焊扩展'), ('paste', '助焊扩展')):
        if item.get(key) is not None:
            result[key] = round(number(item[key], f'{label} (mm)', -30, 30), 6)
    locked = item.get('locked', False)
    if type(locked) is not bool:
        raise ProjectError('焊盘锁定须为 true 或 false')
    if locked:
        result['locked'] = True
    return result


def edit_pad_geometry(item, key, value):
    result = dict(item)
    if key in ('size-x', 'size-y'):
        if item['shape'] == pad_outline.SHAPE:
            raise ProjectError('异形焊盘的尺寸由轮廓决定，请编辑焊盘形状')
        result['size'] = list(item['size'])
        result['size'][key == 'size-y'] = float(value)
        if item['shape'] == 'circle':
            result['size'] = [float(value)] * 2
    elif key == 'side':
        lookup(value, PAD_LAYERS, '焊盘层')
        if value == 'all':
            result['drill'] = item['drill'] or min(0.8, min(item['size']) * 0.6)
            if not item['drill'] and item['shape'] == pad_outline.SHAPE:
                _, area, _ = pad_outline.contour(item['outline'])
                result['drill'] = max(0.05, min(result['drill'], pad_outline.drill_ring(area, 0) * 1.2))
        else:
            result.update(side=value, drill=0, slot=0)
            result.pop('layer_shapes', None)
    elif key == 'shape':
        lookup(value, BASIC_PAD_SHAPES, '焊盘形状')
        result['shape'] = value
        if value == 'circle':
            result['size'] = [item['size'][0]] * 2
        if value != 'rect':
            result.pop('corner', None)
    elif key in PAD_EXTRA_DEFAULTS or key == 'drill':
        result[key] = None if key in ('mask', 'paste') and not value.strip() else float(value)
        if key == 'drill' and not result[key]:
            result.pop('slot', None)
            result.pop('layer_shapes', None)
    elif key == 'number':
        result[key] = value.strip()
    elif key == 'locked':
        result[key] = value == 'yes'
    else:
        raise ProjectError(f'未知的焊盘属性：{key}')
    return result


def pad_layer_profiles(item, stack):
    profiles = item.get('layer_shapes') or {}
    top = {key: item[key] for key in PAD_DIMENSIONS if key in item}
    return {**profiles, **{layer: dict(top) for layer in stack if layer not in profiles}}


def has_pad_layer_table(item):
    return bool(item and item['drill'] and item['shape'] in BASIC_PAD_SHAPES and not item.get('testpoint'))


def pad_layer_table(item, stack, active):
    if not has_pad_layer_table(item):
        return {}
    custom = 'layer_shapes' in item
    profiles = pad_layer_profiles(item, stack) if custom else {'all': item}
    order = (*stack, *(layer for layer in PAD_STACK_LAYERS if layer not in stack)) if custom else ('all',)
    rows = [{'id': layer, 'name': '所有' if layer == 'all' else pad_layer_name(layer), 'removed': custom and layer not in stack,
             'shape': row['shape'], 'width': f'{row["size"][0]:.9g}', 'height': f'{row["size"][1]:.9g}',
             'corner': f'{2 * row.get("corner", 0):.9g}'} for layer in order if (row := profiles.get(layer)) is not None]
    return {'custom': custom, 'locked': item.get('locked', False), 'active': active, 'rows': rows,
            'shapes': [{'id': key, 'label': name} for key, name in BASIC_PAD_SHAPES.items()]}


def edit_pad_layer(item, stack, layer, key, text):
    if not has_pad_layer_table(item) or item.get('locked'):
        raise ProjectError('请选择未锁定的多层焊盘')
    custom = 'layer_shapes' in item
    if key == 'mode':
        lookup(text, {'common': False, 'custom': True}, '焊盘尺寸模式')
        if custom == (text == 'custom'):
            return {}
        return {'layer_shapes': pad_layer_profiles(item, stack) if text == 'custom' else None}
    if key not in ('shape', 'size-x', 'size-y', 'corner'):
        raise ProjectError('未知的焊盘尺寸属性')
    if (custom and layer not in stack) or (not custom and layer != 'all'):
        raise ProjectError('该行不在当前焊盘尺寸表中')
    profiles = pad_layer_profiles(item, stack) if custom else None
    source = profiles[layer] if custom else item
    if key == 'corner':
        ratio = number(float(text), '圆角比例 (%)', 0, 100)
        if ratio != int(ratio):
            raise ProjectError('圆角比例须为 0 到 100 的整数')
        text = str(ratio / 2)
    edited = edit_pad_geometry(source, key, text)
    changes = {field: edited.get(field, 0) for field in PAD_DIMENSIONS}
    if custom:
        return {'layer_shapes': {**profiles, layer: changes}}
    return changes


def validate_graphic(item, index, kind):
    if not isinstance(item, dict):
        raise ProjectError('库图形必须是对象')
    shape = item.get('type')
    lookup(shape, GRAPHIC_TYPES[kind], '库图形类型')
    coordinates = ('center', 'radius') if shape == 'circle' else ('points',) if shape in PATH_GRAPHICS else ('start', 'end')
    pcb = kind == 'footprint'
    mapping(item, '库图形', ('type', *coordinates), ('id', 'width', *(() if pcb else GRAPHIC_STYLE)))
    width = number(item.get('width', 0.15 if pcb else 1.25), '图形线宽', *STROKE_RANGE[kind])
    result = {'id': identifier(item.get('id', f'G{index}'), '图形 ID'), 'type': shape, 'width': round(width, 6) if pcb else width}
    if shape == 'circle':
        result.update(center=point(item['center'], '圆心'), radius=round(number(item['radius'], '半径', 0.000001, 100000), 6))
    elif shape in PATH_GRAPHICS:
        validated = schematic_graphics.normalized({'id': result['id'], 'type': shape, 'points': item['points']})
        result['points'] = validated['points']
    else:
        start, end = (point(item[key], '图形坐标') for key in coordinates)
        if start == end or (shape == 'rect' and (start[0] == end[0] or start[1] == end[1])):
            raise ProjectError('图形需要两个不同的点，矩形宽和高都不能为零')
        result.update(start=start, end=end)
    if 'color' in item:
        result['color'] = schematic_graphics.color(item['color'])
    if 'style' in item:
        lookup(item['style'], schematic_graphics.STYLES, '线型')
        result['style'] = item['style']
    if 'fill' in item:
        if item['fill'] is not None and shape not in schematic_graphics.CLOSED:
            raise ProjectError('只可填充矩形、圆形或椭形')
        result['fill'] = None if item['fill'] is None else schematic_graphics.color(item['fill'])
    return result


def bounded_items(items, field, maximum=512):
    result = array(items, field)
    if len(result) > maximum:
        raise ProjectError(f'{field}最多 {maximum} 项')
    return result


def normalized(kind, item):
    required, optional = FIELDS[kind]
    mapping(item, KINDS[kind], ('id', *required), optional)
    result = {'id': identifier(item['id'], f'{KINDS[kind]} ID'), 'name': title(item['name'], f'{KINDS[kind]}名称')}
    if kind == 'device':
        def footprint_key(value):
            return value if isinstance(value, str) and value in FOOTPRINTS else identifier(value, '封装 ID')

        references = {'symbol': identifier(item['symbol'], '符号 ID'), 'footprint': footprint_key(item['footprint'])}
        alternates = [footprint_key(value) for value in bounded_items(item.get('alternates', []), '兼容封装', 30)]
        unique([references['footprint'], *alternates], '器件封装')
        return {**result, **references, 'alternates': alternates,
                'category': title(item.get('category', '工程器件'), '器件分类', 48),
                'value': title(item.get('value', result['name']), '默认元件值')}
    terminal, label, normalize = ('pins', '引脚', validate_pin) if kind == 'symbol' else ('pads', '焊盘', validate_pad)
    result[terminal] = [normalize(entry) for entry in bounded_items(item.get(terminal, []), label)]
    unique([entry['number'] for entry in result[terminal]], f'{label}编号')
    result['graphics'] = [validate_graphic(entry, index, kind) for index, entry in enumerate(bounded_items(item.get('graphics', []), '库图形'), 1)]
    unique([entry['id'] for entry in result['graphics']], '库图形 ID')
    if kind == 'symbol':
        result['prefix'] = identifier(item.get('prefix', 'U'), '位号前缀')
        if len(result['prefix']) > 16:
            raise ProjectError('位号前缀最长 16 位')
        unique([tuple(pin['at']) for pin in result['pins']], '引脚电气端坐标')
    return result


def validate(data):
    mapping(data, '工程库', KINDS)
    reserved = {'symbol': SYMBOLS, 'footprint': FOOTPRINTS, 'device': SYMBOLS}
    for kind, label in KINDS.items():
        identities = {key.casefold() for key in reserved[kind]}
        for item in bounded_items(data[kind], f'工程{label}', 2000):
            canonical = normalized(kind, item)
            identity = canonical['id'].casefold()
            if identity in identities:
                raise ProjectError(f'{label} ID {canonical["id"]} 已存在或与内置库冲突')
            if canonical != item:
                raise ProjectError(f'{label} {canonical["id"]} 的工程库数据未规范化，请通过库编辑器或 library 操作保存')
            identities.add(identity)
    templates = {**{key: {pin.number for pin in symbol.pins} for key, symbol in SYMBOLS.items()},
                 **{item['id']: {pin['number'] for pin in item['pins']} for item in data['symbol']}}
    footprints = {**{key: {pad.number for pad in footprint.pads} for key, footprint in FOOTPRINTS.items()},
                  **{item['id']: {pad['number'] for pad in item['pads']} for item in data['footprint']}}
    for device in data['device']:
        pins = lookup(device['symbol'], templates, '器件符号')
        if not pins:
            raise ProjectError(f'{device["name"]} 的符号至少需要一个引脚')
        for key in (device['footprint'], *device['alternates']):
            missing = pins - lookup(key, footprints, '器件封装')
            if missing:
                raise ProjectError(f'{device["name"]} 的封装 {key} 缺少焊盘：{"、".join(sorted(missing))}')
    return Catalog(data) if any(data.values()) else BUILTIN


def change(data, operation, fields):
    _, kind, action = operation.split('.')
    identity = identifier(fields['id'], '库对象 ID')
    entries = data[kind]
    existing = next((item for item in entries if item['id'] == identity), None)
    if action == 'add':
        entries.append(normalized(kind, fields))
    elif existing is None:
        raise ProjectError(f'找不到可编辑的{KINDS[kind]} {identity}')
    elif action == 'remove':
        entries.remove(existing)
    else:
        entries[entries.index(existing)] = normalized(kind, {**existing, **fields})


def pin_record(pin):
    return {'number': pin.number, 'name': pin.name, 'at': list(pin.at), 'rotation': pin.rotation,
            'length': pin.length, 'electrical': pin.electrical}


def catalog(index=BUILTIN):
    return [
        {
            'id': key, 'name': symbol.name, 'category': symbol.category, 'prefix': symbol.prefix,
            'value': symbol.value, 'footprint': symbol.footprint,
            'footprints': list(index.choices[key]), 'project': key not in SYMBOLS,
            'pins': [pin_record(pin) for pin in symbol.pins],
        }
        for key, symbol in index.symbols.items()
    ]
