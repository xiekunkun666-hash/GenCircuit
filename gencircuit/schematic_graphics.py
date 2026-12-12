import base64
import binascii
from functools import lru_cache
import math
import re
import struct

from .validation import ProjectError, array, identifier, lookup, mapping, number, point


TYPES = {'polyline': '折线', 'arc': '圆弧', 'bezier': '贝塞尔曲线', 'circle': '圆形',
         'ellipse': '椭形', 'rect': '矩形', 'image': '图片'}
STYLES = {'solid': '实线', 'dash': '虚线', 'dot': '点线'}
CLOSED = ('rect', 'circle', 'ellipse')
DEFAULTS = {'width': 1.6, 'color': '#344a70', 'style': 'solid', 'fill': None}
STROKE_RANGE = (0.05, 80)
POINT_LIMIT = 512
IMAGE_BYTE_LIMIT = 6 * 1024 * 1024
IMAGE_SIDE_LIMIT = 4096
IMAGE_PIXEL_LIMIT = 8 * 1024 * 1024


def color(value):
    if not isinstance(value, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', value):
        raise ProjectError('颜色请用 #RRGGBB 格式')
    return value.lower()


def arc_geometry(points):
    start, end, through = points
    end_x, end_y = end[0] - start[0], end[1] - start[1]
    mid_x, mid_y = through[0] - start[0], through[1] - start[1]
    end_square, mid_square = end_x ** 2 + end_y ** 2, mid_x ** 2 + mid_y ** 2
    determinant = 2 * (end_x * mid_y - end_y * mid_x)
    if abs(determinant) <= 1e-10 * max(end_square, mid_square, 1):
        raise ProjectError('圆弧需要三个不共线的点')
    center_x = start[0] + (mid_y * end_square - end_y * mid_square) / determinant
    center_y = start[1] + (end_x * mid_square - mid_x * end_square) / determinant
    radius = math.hypot(center_x - start[0], center_y - start[1])
    if radius > 1_000_000:
        raise ProjectError('圆弧半径太大，请拉开第三点')

    def heading(at):
        return math.degrees(math.atan2(center_y - at[1], at[0] - center_x))

    start_angle = heading(start)
    sweep = (heading(end) - start_angle) % 360
    if (heading(through) - start_angle) % 360 > sweep:
        sweep -= 360
    return (center_x, center_y), radius, start_angle, sweep


def limits(points):
    x_coords, y_coords = zip(*points)
    return min(x_coords), min(y_coords), max(x_coords), max(y_coords)


def check_image_size(width, height):
    if not (0 < width <= IMAGE_SIDE_LIMIT and 0 < height <= IMAGE_SIDE_LIMIT and width * height <= IMAGE_PIXEL_LIMIT):
        raise ProjectError('图片边长不能超过 4096 像素，总像素不能超过 8 Mi')


@lru_cache(maxsize=8)
def image_data(encoded):
    from PySide6.QtGui import QImage

    if len(encoded) > ((IMAGE_BYTE_LIMIT + 2) // 3) * 4:
        raise ProjectError('嵌入的 PNG 不能超过 6 MiB')
    try:
        payload = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as error:
        raise ProjectError('图片数据必须是 Base64 编码的 PNG') from error
    if len(payload) > IMAGE_BYTE_LIMIT:
        raise ProjectError('嵌入的 PNG 不能超过 6 MiB')
    if not payload.startswith(b'\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR') or len(payload) < 33:
        raise ProjectError('图片数据必须是 Base64 编码的 PNG')
    check_image_size(*struct.unpack_from('>II', payload, 16))
    image = QImage.fromData(payload, 'PNG')
    if image.isNull():
        raise ProjectError('读不出 PNG 图片')
    return image


def normalized(graphic):
    mapping(graphic, '原理图图形', ('id', 'type', 'points'), ('data', *DEFAULTS))
    kind = graphic['type']
    lookup(kind, TYPES, '原理图图形类型')
    raw = array(graphic['points'], '图形控制点')
    count = len(raw)
    if kind == 'polyline':
        valid_count = 2 <= count <= POINT_LIMIT
    elif kind == 'bezier':
        valid_count = 4 <= count <= POINT_LIMIT and (count - 1) % 3 == 0
    else:
        valid_count = count == (3 if kind == 'arc' else 2)
    if not valid_count:
        raise ProjectError(f'{TYPES[kind]}的控制点数量不正确')
    points = [point(at, '图形坐标') for at in raw]
    if kind in ('rect', 'ellipse', 'image'):
        left, top, right, bottom = limits(points)
        if left == right or top == bottom:
            raise ProjectError(f'{TYPES[kind]}的宽和高都必须大于零')
    elif kind == 'arc':
        arc_geometry(points)
    elif kind == 'bezier':
        if any(all(at == points[index] for at in points[index + 1:index + 4]) for index in range(0, count - 1, 3)):
            raise ProjectError('贝塞尔曲线不能有四点重合的线段')
    elif any(first == second for first, second in zip(points, points[1:])):
        raise ProjectError(f'{TYPES[kind]}的相邻控制点不能重合')
    result = {'id': identifier(graphic['id'], '图形 ID'), 'type': kind, 'points': points}
    if kind == 'image':
        encoded = graphic.get('data')
        if set(graphic) & DEFAULTS.keys() or not isinstance(encoded, str):
            raise ProjectError('图片只接受坐标和 PNG 数据')
        image_data(encoded)
        return {**result, 'data': encoded}
    if 'data' in graphic:
        raise ProjectError('只有图片能设置 PNG 数据')
    values = {**DEFAULTS, **graphic}
    lookup(values['style'], STYLES, '线型')
    fill = values['fill']
    if fill is not None and kind not in CLOSED:
        raise ProjectError('只可填充矩形、圆形或椭形')
    return {**result, 'width': number(values['width'], '图形线宽', *STROKE_RANGE), 'color': color(values['color']),
            'style': values['style'], 'fill': None if fill is None else color(fill)}
