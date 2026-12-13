from shapely.geometry import LineString

from . import board
from .geometry import bend, distance
from .validation import ProjectError, point


TOLERANCE = board.COPPER_TOLERANCE


def vector(start, end):
    return end[0] - start[0], end[1] - start[1]


def dot(first, second):
    return first[0] * second[0] + first[1] * second[1]


def normal(direction):
    return -direction[1], direction[0]


def advance(at, direction, length):
    return at[0] + direction[0] * length, at[1] + direction[1] * length


def midpoint(first, second):
    return (first[0] + second[0]) / 2, (first[1] + second[1]) / 2


def unit(start, end):
    length = distance(start, end)
    if length < TOLERANCE:
        raise ProjectError('走线顶点太靠近')
    return tuple(value / length for value in vector(start, end))


def length(points):
    return sum(distance(start, end) for start, end in zip(points, points[1:]))


def clean_points(values):
    result = []
    for at in values:
        at = point(at, '走线坐标')
        if not result or at != result[-1]:
            result.append(at)
    return result


def checked_path(points):
    points = clean_points(points)
    if len(points) < 2 or not LineString(points).is_simple:
        raise ProjectError('生成的走线重合或相交，请拉开路径')
    return points


def centerline(start, waypoints, angle):
    path = [start]
    for at, reverse in waypoints:
        if distance(path[-1], at) < TOLERANCE:
            continue
        turn = bend(at, path[-1], angle) if reverse else bend(path[-1], at, angle)
        path.extend((*turn, at))
    return clean_points(path)


def parallel(path, offset):
    directions = [unit(start, end) for start, end in zip(path, path[1:])]
    normals = list(map(normal, directions))
    result = [advance(path[0], normals[0], offset)]
    for at, first, second in zip(path[1:], normals, normals[1:]):
        scale = 1 + dot(first, second)
        if scale < 0.05:
            raise ProjectError('平行走线无法在这里折返，请拉开拐角')
        result.append(advance(at, (first[0] + second[0], first[1] + second[1]), offset / scale))
    result.append(advance(path[-1], normals[-1], offset))
    if any(dot(vector(start, end), direction) < TOLERANCE for start, end, direction in zip(result, result[1:], directions)):
        raise ProjectError('拐角处空间不足，请拉开顶点或缩小间距')
    return result


def track_shapes(track, key):
    return [board.Copper(key, track['net'], (track['layer'],), tuple(start), tuple(end), track['width'] / 2)
            for start, end in zip(track['points'], track['points'][1:])]


def track_segment(context, identity, index):
    track = context.tracks.get(identity) if isinstance(identity, str) else None
    if not track or type(index) is not int or not 0 <= index < len(track['points']) - 1:
        raise ProjectError(f'找不到走线 {identity} 的第 {index} 段')
    return track, track['points'][index], track['points'][index + 1]
