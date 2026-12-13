import math


def transform(point, origin, rotation=0, *, precision=6):
    point_x, point_y = point
    if rotation == 90:
        point_x, point_y = -point_y, point_x
    elif rotation == 180:
        point_x, point_y = -point_x, -point_y
    elif rotation == 270:
        point_x, point_y = point_y, -point_x
    elif rotation:
        radians = math.radians(rotation)
        cosine, sine = math.cos(radians), math.sin(radians)
        point_x, point_y = point_x * cosine - point_y * sine, point_x * sine + point_y * cosine
    position = origin[0] + point_x, origin[1] + point_y
    return position if precision is None else tuple(round(value, precision) for value in position)


def distance(first, second):
    return math.hypot(first[0] - second[0], first[1] - second[1])


def project_point(point, start, end):
    delta_x, delta_y = end[0] - start[0], end[1] - start[1]
    length = delta_x * delta_x + delta_y * delta_y
    if length == 0:
        return tuple(start)
    fraction = ((point[0] - start[0]) * delta_x + (point[1] - start[1]) * delta_y) / length
    fraction = min(1.0, max(0.0, fraction))
    return start[0] + fraction * delta_x, start[1] + fraction * delta_y


def point_segment_distance(point, start, end):
    return distance(point, project_point(point, start, end))


def segment_distance(start, end, other_start, other_end):
    delta_x, delta_y = end[0] - start[0], end[1] - start[1]
    other_x, other_y = other_end[0] - other_start[0], other_end[1] - other_start[1]
    cross = delta_x * other_y - delta_y * other_x
    if abs(cross) > 1e-12:
        offset_x, offset_y = other_start[0] - start[0], other_start[1] - start[1]
        first_pos = (offset_x * other_y - offset_y * other_x) / cross
        second_pos = (offset_x * delta_y - offset_y * delta_x) / cross
        if 0 <= first_pos <= 1 and 0 <= second_pos <= 1:
            return 0.0
    return min(
        point_segment_distance(start, other_start, other_end), point_segment_distance(end, other_start, other_end),
        point_segment_distance(other_start, start, end), point_segment_distance(other_end, start, end),
    )


def snap(point, grid):
    return tuple(round(round(value / grid) * grid, 6) for value in point)


def bend(start, end, angle):
    delta_x, delta_y = end[0] - start[0], end[1] - start[1]
    if angle == 0 or abs(delta_x) < 1e-6 or abs(delta_y) < 1e-6:
        return []
    if angle == 90:
        elbow = (end[0], start[1]) if abs(delta_x) >= abs(delta_y) else (start[0], end[1])
    elif abs(abs(delta_x) - abs(delta_y)) < 1e-6:
        return []
    elif abs(delta_x) >= abs(delta_y):
        elbow = (end[0] - math.copysign(abs(delta_y), delta_x), start[1])
    else:
        elbow = (start[0], end[1] - math.copysign(abs(delta_x), delta_y))
    return [[round(value, 6) for value in elbow]]


class Groups:
    def __init__(self, keys=()):
        self.parent = {key: key for key in keys}
        self.size = dict.fromkeys(self.parent, 1)

    def root(self, key):
        self.parent.setdefault(key, key)
        self.size.setdefault(key, 1)
        while self.parent[key] != key:
            self.parent[key] = self.parent[self.parent[key]]
            key = self.parent[key]
        return key

    def join(self, first, second):
        first_root, second_root = self.root(first), self.root(second)
        if first_root == second_root:
            return False
        if self.size[first_root] < self.size[second_root]:
            first_root, second_root = second_root, first_root
        self.parent[second_root] = first_root
        self.size[first_root] += self.size[second_root]
        return True
