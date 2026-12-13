from shapely.geometry import LineString, Point, Polygon

from . import profile
from .geometry import transform
from .validation import ProjectError, array, point

SHAPE = 'polygon'
MAX_VERTICES = 512
MIN_SIZE = 0.1
MAX_SIZE = 60


def contour(value):
    raw = array(value, '异形焊盘轮廓')
    if not 3 <= len(raw) <= MAX_VERTICES + 1:
        raise ProjectError(f'异形焊盘需要 3–{MAX_VERTICES} 个顶点')
    points = [point(at, '异形焊盘顶点') for at in raw]
    if points[0] == points[-1]:
        points.pop()
    if not 3 <= len(points) <= MAX_VERTICES:
        raise ProjectError(f'异形焊盘需要 3–{MAX_VERTICES} 个顶点')
    if len(set(map(tuple, points))) != len(points):
        raise ProjectError('异形焊盘的顶点不能重合')
    area = Polygon(points)
    if not area.is_valid or area.area + profile.EPS < MIN_SIZE ** 2 / 2:
        raise ProjectError('异形焊盘需要足够大的闭合轮廓，边不能重叠或交叉')
    left, top, right, bottom = area.bounds
    size = [round(right - left, 6), round(bottom - top, 6)]
    if not all(MIN_SIZE <= span <= MAX_SIZE for span in size):
        raise ProjectError(f'异形焊盘的宽和高须为 {MIN_SIZE:g}–{MAX_SIZE:g} mm')
    return points, area, size


def centered(value):
    points, area, size = contour(value)
    for center in (area.centroid, area.representative_point()):
        at = point((center.x, center.y), '焊盘中心')
        if area.contains(Point(at)):
            return {'at': at, 'shape': SHAPE, 'size': size,
                    'outline': [[round(pos - origin, 6) for pos, origin in zip(vertex, at)] for vertex in points]}
    raise ProjectError('轮廓太窄，找不到可用的焊盘中心')


def local_points(points, at, rotation):
    return [list(transform((vertex[0] - at[0], vertex[1] - at[1]), (0, 0), -rotation % 360)) for vertex in points]


def drill_ring(area, drill, slot=0):
    half = (slot - drill) / 2 if slot else 0
    axis = LineString(((-half, 0), (half, 0))) if half else Point(0, 0)
    return area.boundary.distance(axis) - drill / 2 if area.contains(axis) else -drill / 2
