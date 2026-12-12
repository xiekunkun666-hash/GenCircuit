from array import array
from dataclasses import dataclass
import math

from shapely import constrained_delaunay_triangles, union_all
from shapely.geometry.polygon import orient

from .pours import polygons


@dataclass(frozen=True)
class DrawRange:
    material: str
    first: int
    count: int
    level: int


@dataclass(frozen=True)
class Mesh:
    vertices: bytes
    ranges: tuple[DrawRange, ...]


class MeshBuilder:
    def __init__(self, center):
        self.center = center
        self.data = array('f')
        self.ranges = []

    def append(self, kind, points, normal, level):
        first = len(self.data) // 6
        center_x, center_y = self.center
        for point_x, point_y, height in points:
            self.data.extend((point_x - center_x, center_y - point_y, height, *normal))
        count = len(self.data) // 6 - first
        if not count:
            return
        if self.ranges:
            last = self.ranges[-1]
            if (last.material, last.level) == (kind, level):
                self.ranges[-1] = DrawRange(kind, last.first, last.count + count, level)
                return
        self.ranges.append(DrawRange(kind, first, count, level))

    def face(self, area, height, normal, kind, level=0):
        triangles = constrained_delaunay_triangles(area.simplify(0))
        points = ((at[0], at[1], height) for triangle in polygons(triangles) for at in list(triangle.exterior.coords)[:3])
        self.append(kind, points, (0, 0, normal), level)

    def wall(self, area, high, low, kind, level=0, inward=False):
        if high <= low:
            return
        sign = -1 if inward else 1
        for polygon in polygons(area):
            polygon = orient(polygon, sign=1)
            for ring in (polygon.exterior, *polygon.interiors):
                points = list(ring.coords)
                for start, end in zip(points, points[1:]):
                    delta_x, delta_y = end[0] - start[0], end[1] - start[1]
                    length = math.hypot(delta_x, delta_y)
                    if length:
                        normal = (sign * delta_y / length, sign * delta_x / length, 0)
                        self.append(kind, ((*start, high), (*end, high), (*end, low),
                                           (*start, high), (*end, low), (*start, low)), normal, level)

    def mesh(self):
        return Mesh(self.data.tobytes(), tuple(self.ranges))


def board_mesh(preview, spread=False):
    builder = MeshBuilder(preview.center)
    planes = preview.copper_planes
    high, low = planes[0][0], planes[-1][1]
    top_level = len(planes) - 1
    if spread:
        for index in range(top_level):
            level = top_level - 2 * index - 1
            holes = union_all([area for (start, end), area in preview.drills.items() if start <= index < end])
            high_z, low_z = planes[index][1], planes[index + 1][0]
            slab = preview.outline.difference(holes)
            builder.wall(preview.outline, high_z, low_z, 'edge', level)
            builder.wall(holes, high_z, low_z, 'barrel', level, inward=True)
            builder.face(slab, high_z, 1, 'edge', level)
            builder.face(slab, low_z, -1, 'edge', level)
        for index, copper in enumerate(preview.inner_copper, 1):
            level = top_level - 2 * index
            builder.wall(copper, *planes[index], 'foil', level)
            builder.face(copper, planes[index][0], 1, 'foil', level)
            builder.face(copper, planes[index][1], -1, 'foil', level)
    else:
        builder.wall(preview.outline, high, low, 'edge')
        span_areas = [(planes[start][0], planes[end][1], area) for (start, end), area in preview.drills.items()]
        levels = sorted({high, low, *(height for upper, lower, _ in span_areas for height in (upper, lower))}, reverse=True)
        before = None
        for upper, lower in zip(levels, levels[1:]):
            holes = union_all([area for start, end, area in span_areas if start >= upper and end <= lower])
            if before is not None:
                builder.face(before.difference(holes), upper, 1, 'barrel')
                builder.face(holes.difference(before), upper, -1, 'barrel')
            builder.wall(holes, upper, lower, 'barrel', inward=True)
            before = holes

    separation = min(0.012, preview.thickness / 80)
    for surface, z, normal in zip(preview.surfaces, (high, low), (1, -1)):
        level = top_level * normal
        if spread:
            builder.face(surface.substrate, z - normal * separation, -normal, 'substrate', level)
        for index, name in enumerate(('substrate', 'copper', 'opening', 'pads', 'legend')):
            builder.face(getattr(surface, name), z + index * separation * normal, normal, name, level)
    return builder.mesh()
