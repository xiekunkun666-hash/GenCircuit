from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
import math

from shapely import constrained_delaunay_triangles, set_precision, union_all
from shapely.affinity import rotate
from shapely.geometry import Point, Polygon, box
from shapely.strtree import STRtree

from . import profile

GRID = 0.000001
GUARD = 4 * GRID
ARC_TOLERANCE = 0.002
CONTACT_AREA = GRID ** 2
FILL_STYLES = {'solid': '全填充', 'grid90': '90° 网格', 'grid45': '45° 网格'}
FILL_DEFAULTS = {'fill_style': 'solid', 'grid_pitch': 1.5, 'grid_width': 0.3, 'locked': False}
MAX_GRID_CELLS = 25000


@dataclass(frozen=True)
class Island:
    polygon: Polygon
    contacts: tuple[tuple[str, str], ...]
    anchored: bool


@lru_cache(maxsize=256)
def arc_segments(radius):
    return max(12, math.ceil(math.pi / (4 * math.acos(radius / (radius + ARC_TOLERANCE)))))


def rounded(geometry, radius, conservative=False, inward=False):
    if not radius:
        return set_precision(geometry, GRID)
    segments = arc_segments(radius)
    extent = radius / math.cos(math.pi / (4 * segments)) + GUARD if conservative else radius
    return set_precision(geometry.buffer(-extent if inward else extent, quad_segs=segments), GRID)


def contour(shape, offset=0, inward=False):
    if shape['type'] == 'circle':
        radius = shape['radius'] - offset - GUARD if inward else shape['radius'] + offset
        return rounded(Point(shape['center']), radius, not inward) if radius > 0 else Polygon()
    polygon = Polygon(profile.vertices(shape))
    return rounded(polygon, offset if inward else max(offset, GRID), True, inward)


def copper_area(shape, expansion=0, conservative=False):
    return rounded(shape.core, shape.radius + expansion, conservative)


def polygons(geometry):
    if geometry.geom_type == 'Polygon':
        if not geometry.is_empty and geometry.area > CONTACT_AREA:
            yield geometry
    elif geometry.geom_type in ('MultiPolygon', 'GeometryCollection'):
        for part in geometry.geoms:
            yield from polygons(part)


def filled_rings(island):
    yield from region_rings(island.polygon)


def region_rings(polygon):
    polygon = polygon.simplify(0)
    pieces = polygons(constrained_delaunay_triangles(polygon)) if polygon.interiors else (polygon,)
    for piece in pieces:
        yield tuple(piece.exterior.coords)


def shares_copper(first, second):
    return first.intersects(second) and first.intersection(second).length > GRID


def expanded(bounds, margin):
    left, top, right, bottom = bounds
    return left - margin, top - margin, right + margin, bottom + margin


def grid_layout(bounds, style, pitch, width):
    limits = rotate(box(*bounds), -45, (0, 0)).bounds if style == 'grid45' else bounds
    left, top, right, bottom = limits
    half_width = width / 2
    columns = range(math.ceil((left - half_width) / pitch), math.floor((right + half_width) / pitch) + 1)
    rows = range(math.ceil((top - half_width) / pitch), math.floor((bottom + half_width) / pitch) + 1)
    return limits, columns, rows


def grid_fill(copper, zone, contact_shapes):
    style, pitch, width = (zone.get(key, FILL_DEFAULTS[key]) for key in ('fill_style', 'grid_pitch', 'grid_width'))
    (left, top, right, bottom), columns, rows = grid_layout(copper.bounds, style, pitch, width)
    half_width = width / 2
    bars = [box(column * pitch - half_width, top - width, column * pitch + half_width, bottom + width) for column in columns]
    bars.extend(box(left - width, row * pitch - half_width, right + width, row * pitch + half_width) for row in rows)
    lattice = union_all(bars, grid_size=GRID)
    if style == 'grid45' and not lattice.is_empty:
        lattice = set_precision(rotate(lattice, 45, (0, 0)), GRID)
    rim = copper.difference(rounded(copper, width, inward=True))
    landings = [rounded(geometry, pitch / 2) for _, geometry in contact_shapes]
    return rim.union(copper.intersection(union_all([lattice, *landings], grid_size=GRID)))


def thermal_relief(available, thermal, zone):
    gaps = [gap for _, _, gap in thermal]
    core = available.difference(union_all(gaps))
    if core.is_empty:
        return core
    gap_index = STRtree(gaps)
    spokes = []
    for index, (shape, pad, gap) in enumerate(thermal):
        left, top, right, bottom = shape.limits
        margin = zone['thermal_gap'] + ARC_TOLERANCE + 0.03
        half_width = min(zone['spoke_width'] / 2, min(right - left, bottom - top) * 0.4)
        center_x, center_y = shape.center
        arms = (box(center_x, center_y - half_width, right + margin, center_y + half_width),
                box(left - margin, center_y - half_width, center_x, center_y + half_width),
                box(center_x - half_width, center_y, center_x + half_width, bottom + margin),
                box(center_x - half_width, top - margin, center_x + half_width, center_y))
        for arm in arms:
            if not core.intersects(arm):
                continue
            foreign_gaps = [gaps[neighbor] for neighbor in gap_index.query(arm) if neighbor != index]
            clipped = available.intersection(set_precision(arm, GRID)).difference(union_all(foreign_gaps))
            for spoke in polygons(clipped):
                if spoke.intersection(pad).area > CONTACT_AREA and spoke.intersection(core).area > CONTACT_AREA:
                    spokes.append(spoke)
    return core.union(union_all(spokes))


def solve(layout, conductors, rules):
    if not layout['pours']:
        return {}
    edge = layout['rules']['edge_clearance']
    inside = contour(layout['outline'], edge, inward=True).difference(
        union_all([contour(cutout['shape'], edge) for cutout in layout['cutouts']]))
    blocked = [(region['layers'], contour(region['shape'])) for region in layout['keepouts'] if 'pour' in region['blocks']]
    nets = rules.net_names
    by_layer = defaultdict(list)
    for shape in conductors:
        for layer in shape.layers:
            by_layer[layer].append(shape)
    layers = {}
    earlier = defaultdict(list)
    fills = {}
    for zone in sorted(layout['pours'], key=lambda item: -item['priority']):
        identity, layer, net = zone['id'], zone['layer'], zone['net']
        fills[identity] = ()
        if net is not None and net not in nets:
            continue
        if layer not in layers:
            shapes = by_layer[layer]
            index = STRtree([box(*shape.limits) for shape in shapes])
            layer_area = inside.difference(union_all([area for targets, area in blocked if targets == 'all' or layer in targets]))
            layers[layer] = shapes, index, layer_area
        shapes, index, layer_area = layers[layer]
        boundary = contour(zone['shape'], inward=True).intersection(layer_area)
        if boundary.is_empty:
            continue
        margin = max(rules.maximum_clearance, zone['thermal_gap']) + ARC_TOLERANCE + GUARD
        window = expanded(boundary.bounds, margin)
        overlaps = [(other_net, island) for other_net, island in earlier[layer]
                    if profile.bounds_overlap(island.polygon.bounds, window)]
        obstacles = [rounded(island.polygon, rules.clearance(net, other_net), conservative=True)
                     for other_net, island in overlaps if net is None or net != other_net]
        contact_shapes = []
        thermal_pads = []
        for shape_index in sorted(index.query(box(*window))):
            shape = shapes[shape_index]
            if net is None or net != shape.net or shape.connection == 'none':
                obstacles.append(copper_area(shape, rules.clearance(net, shape.net), conservative=True))
                continue
            copper = copper_area(shape)
            if shape.drill:
                hole = rounded(shape.bore, shape.drill / 2, conservative=True)
                obstacles.append(hole)
                copper = copper.difference(hole)
            contact_shapes.append((shape.key, copper))
            connection = zone['connection'] if shape.connection == 'inherit' else shape.connection
            if connection == 'thermal' and shape.key[0] == 'pad':
                gap = copper_area(shape, zone['thermal_gap'], conservative=True)
                if gap.intersects(boundary):
                    thermal_pads.append((shape, copper, gap))
        copper = boundary.difference(union_all(obstacles))
        if thermal_pads and not copper.is_empty:
            copper = thermal_relief(copper, thermal_pads, zone)
        if copper.is_empty:
            continue
        if zone.get('fill_style', 'solid') != 'solid':
            copper = grid_fill(copper, zone, contact_shapes)
        contacts_index = STRtree([geometry for _, geometry in contact_shapes])
        retained = []
        for polygon in sorted(polygons(copper), key=lambda item: item.bounds):
            contacts = tuple(sorted({contact_shapes[item][0] for item in contacts_index.query(polygon, predicate='intersects')
                                     if polygon.intersection(contact_shapes[item][1]).area > CONTACT_AREA}))
            anchored = bool(contacts) or (net is not None and any(other_net == net and island.anchored
                            and shares_copper(polygon, island.polygon) for other_net, island in overlaps))
            if anchored or zone['keep_islands']:
                retained.append(Island(polygon, contacts, anchored))
        fills[identity] = tuple(retained)
        earlier[layer].extend((net, island) for island in retained)
    return fills
