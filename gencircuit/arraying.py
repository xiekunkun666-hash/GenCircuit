from dataclasses import dataclass
import math

from .geometry import transform
from .validation import ProjectError, angle, lookup, mapping, number, point


MAX_CELLS = 144
MAX_OBJECTS = 4096
MODES = ('rect', 'circle')
ORDERS = ('rows', 'columns')
DIRECTIONS = {'clockwise': 1, 'counterclockwise': -1}


@dataclass(frozen=True)
class Replica:
    origin: tuple[float, float]
    at: tuple[float, float]
    rotation: int

    def map(self, at):
        local = at[0] - self.origin[0], at[1] - self.origin[1]
        return point(transform(local, self.at, self.rotation), '阵列对象坐标')


@dataclass(frozen=True)
class Pattern:
    copies: tuple[Replica, ...]
    center: tuple[float, float] | None = None
    radius: float = 0.0


def count(value, field, minimum=1):
    if type(value) is not int or not minimum <= value <= MAX_CELLS:
        raise ProjectError(f'{field}须为 {minimum}–{MAX_CELLS} 的整数')
    return value


def rectangular(raw, origin, rotation):
    mapping(raw, '矩形阵列', ('type', 'rows', 'columns', 'pitch_x', 'pitch_y'), ('order', 'rotation'))
    rows, columns = count(raw['rows'], '行数'), count(raw['columns'], '列数')
    count(rows * columns, '阵列总数', 2)
    order = raw.get('order', 'rows')
    if order not in ORDERS:
        raise ProjectError('阵列顺序须为先行或先列')
    pitch_x = round(number(raw['pitch_x'], '列距'), 6)
    pitch_y = round(number(raw['pitch_y'], '行距'), 6)
    if (columns > 1 and pitch_x == 0) or (rows > 1 and pitch_y == 0):
        raise ProjectError('多行或多列的阵列间距不能为零')
    cells = ((row, column) for row in range(rows) for column in range(columns)) if order == 'rows' else (
        (row, column) for column in range(columns) for row in range(rows))
    return Pattern(tuple(Replica(origin, tuple(point((origin[0] + column * pitch_x, origin[1] + row * pitch_y), '阵列位置')), rotation)
                         for row, column in cells if row or column))


def circular(raw, origin, rotation):
    mapping(raw, '圆形阵列', ('type', 'count', 'center'), ('angle_step', 'direction', 'rotation', 'follow'))
    total = count(raw['count'], '阵列总数', 2)
    center = tuple(point(raw['center'], '圆心坐标'))
    radius = math.dist(center, origin)
    if radius <= 1e-6:
        raise ProjectError('圆心不能和第一个对象的基准点重合')
    direction = lookup(raw.get('direction', 'clockwise'), DIRECTIONS, '阵列方向')
    step = number(raw.get('angle_step', 360 / total), '间隔角度', 0.000001, 359.999999)
    follow = raw.get('follow', False)
    if type(follow) is not bool or (follow and step % 90):
        raise ProjectError('跟随圆周旋转需要 90°、180° 或 270° 的间隔')
    vector_x, vector_y = origin[0] - center[0], origin[1] - center[1]
    sites = {origin}
    copies = []
    for index in range(1, total):
        degrees = index * step * direction
        radians = math.radians(degrees % 360)
        cosine, sine = math.cos(radians), math.sin(radians)
        at = tuple(point((center[0] + vector_x * cosine - vector_y * sine,
                          center[1] + vector_x * sine + vector_y * cosine), '阵列位置'))
        if at in sites:
            raise ProjectError('圆形阵列有重合位置，请调整数量或间隔角度')
        sites.add(at)
        copies.append(Replica(origin, at, (int(degrees) + rotation) % 360 if follow else rotation))
    return Pattern(tuple(copies), center, radius)


def plan(raw, origin):
    if not isinstance(raw, dict) or raw.get('type') not in MODES:
        raise ProjectError('阵列类型须为 rect 或 circle')
    origin = tuple(point(origin, '阵列基准点'))
    rotation = angle(raw.get('rotation', 0))
    return rectangular(raw, origin, rotation) if raw['type'] == 'rect' else circular(raw, origin, rotation)
