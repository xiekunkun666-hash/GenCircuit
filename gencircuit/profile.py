from .geometry import distance, point_segment_distance, segment_distance

EPS = 1e-8
KINDS = ('rect', 'circle', 'polygon')


def rectangle(limits):
    return {'type': 'rect', 'bounds': list(limits)}


def vertices(shape):
    if shape['type'] == 'polygon':
        return [tuple(at) for at in shape['points']]
    left, top, right, bottom = shape['bounds']
    return [(left, top), (right, top), (right, bottom), (left, bottom)]


def edges(points):
    return tuple(zip(points, (*points[1:], points[0])))


def bounds(shape):
    if shape['type'] == 'rect':
        return tuple(shape['bounds'])
    if shape['type'] == 'circle':
        center_x, center_y = shape['center']
        radius = shape['radius']
        return center_x - radius, center_y - radius, center_x + radius, center_y + radius
    xs, ys = zip(*shape['points'])
    return min(xs), min(ys), max(xs), max(ys)


def edge_bounds(start, end):
    return min(start[0], end[0]), min(start[1], end[1]), max(start[0], end[0]), max(start[1], end[1])


def bounds_overlap(first, second):
    return (first[2] + EPS >= second[0] and second[2] + EPS >= first[0]
            and first[3] + EPS >= second[1] and second[3] + EPS >= first[1])


def simple_polygon(points, min_area):
    if len(set(map(tuple, points))) != len(points):
        return False
    ref_x, ref_y = points[0]
    contour = edges(points)
    area = sum((start[0] - ref_x) * (end[1] - ref_y) - (start[1] - ref_y) * (end[0] - ref_x)
               for start, end in contour) / 2
    if abs(area) + EPS < min_area:
        return False
    limits = [edge_bounds(start, end) for start, end in contour]
    for index, (start, end) in enumerate(contour):
        previous = contour[index - 1][0]
        if point_segment_distance(end, previous, start) <= EPS or point_segment_distance(previous, start, end) <= EPS:
            return False
        for other in range(index + 2, len(contour)):
            if index == 0 and other == len(contour) - 1:
                continue
            if bounds_overlap(limits[index], limits[other]) and segment_distance(start, end, *contour[other]) <= EPS:
                return False
    return True


class Boundary:
    def __init__(self, shape):
        self.kind = shape['type']
        self.bounds = bounds(shape)
        if self.kind == 'circle':
            self.center = tuple(shape['center'])
            self.radius = shape['radius']
            self.first = (self.center[0] + self.radius, self.center[1])
            self.edges = ()
        else:
            points = vertices(shape)
            self.first = points[0]
            self.edges = edges(points)
        self.edge_bounds = tuple(edge_bounds(*edge) for edge in self.edges)

    def contains(self, at):
        left, top, right, bottom = self.bounds
        point_x, point_y = at
        if not (left < point_x < right and top < point_y < bottom):
            return False
        if self.kind == 'rect':
            return True
        if self.kind == 'circle':
            return distance(self.center, at) < self.radius
        inside = False
        for (start_x, start_y), (end_x, end_y) in self.edges:
            if (start_y > point_y) != (end_y > point_y):
                crossing_x = start_x + (end_x - start_x) * (point_y - start_y) / (end_y - start_y)
                if point_x < crossing_x:
                    inside = not inside
        return inside

    def inner_gap(self, start, end):
        if self.kind == 'circle':
            return self.radius - max(distance(start, self.center), distance(end, self.center))
        if self.kind == 'rect':
            left, top, right, bottom = self.bounds
            start_x, start_y, end_x, end_y = edge_bounds(start, end)
            return min(start_x - left, start_y - top, right - end_x, bottom - end_y)
        if not (self.contains(start) and self.contains(end)):
            return 0
        return min(segment_distance(start, end, *edge) for edge in self.edges)

    def outer_gap(self, start, end):
        if self.kind == 'circle':
            return point_segment_distance(self.center, start, end) - self.radius
        if self.contains(start) or self.contains(end):
            return 0
        return min(segment_distance(start, end, *edge) for edge in self.edges)

    def boundary_distance(self, at):
        if self.kind == 'circle':
            return abs(distance(self.center, at) - self.radius)
        return min(point_segment_distance(at, *edge) for edge in self.edges)

    def touches(self, other):
        if not bounds_overlap(self.bounds, other.bounds):
            return False
        if self.kind == other.kind == 'circle':
            offset = distance(self.center, other.center)
            return abs(self.radius - other.radius) - EPS <= offset <= self.radius + other.radius + EPS
        if self.kind == 'circle':
            return any(point_segment_distance(self.center, start, end) <= self.radius + EPS
                       and max(distance(start, self.center), distance(end, self.center)) + EPS >= self.radius
                       for start, end in other.edges)
        if other.kind == 'circle':
            return other.touches(self)
        return any(bounds_overlap(first_bounds, second_bounds) and segment_distance(*first, *second) <= EPS
                   for first, first_bounds in zip(self.edges, self.edge_bounds)
                   for second, second_bounds in zip(other.edges, other.edge_bounds))

    def encloses(self, other):
        left, top, right, bottom = self.bounds
        inner_left, inner_top, inner_right, inner_bottom = other.bounds
        if min(inner_left - left, inner_top - top, right - inner_right, bottom - inner_bottom) <= EPS:
            return False
        return self.kind == 'rect' or (self.contains(other.first) and not self.touches(other))

    def overlaps(self, other):
        return bounds_overlap(self.bounds, other.bounds) and (self.touches(other) or self.contains(other.first) or other.contains(self.first))
