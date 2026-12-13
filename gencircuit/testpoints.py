from collections import defaultdict
import csv
import io
from itertools import count
from math import ceil, dist
from pathlib import Path
import re

from shapely import STRtree
from shapely.geometry import Point, box

from . import board, library, pours, profile
from .validation import ProjectError, identifier, lookup, mapping

DEFAULTS = {'size': [0.61, 0.61], 'shape': 'circle', 'drill': 0, 'side': 'F.Cu', 'connection': 'inherit'}
GEOMETRY = ('size', 'shape', 'drill', 'rotation', 'corner', 'mask', 'paste')
LAYERS = {'both': board.OUTER_LAYERS, 'top': ('F.Cu',), 'bottom': ('B.Cu',)}
REQUIRED = ('nets',)
OPTIONAL = ('action', 'layers', 'allow_component', 'replace', 'ignore_drc', 'prefix', *GEOMETRY)
MAX_PER_NET = 100
MAX_BATCH = 1000
COLUMNS = ('Number', 'Net', 'Center X', 'Center Y', 'Layer')
FILE_TYPES = ('xlsx', 'csv')
REPORT_LAYERS = {'F.Cu': 'Top Layer', 'B.Cu': 'Bottom Layer', 'all': 'Multi-Layer'}
EPS = profile.EPS


def entries(layout):
    return [item for item in layout['pads'] if item.get('testpoint')]


def numbers(pads, prefix='TP'):
    if len(identifier(prefix, '测试点编号前缀')) > 20:
        raise ProjectError('测试点编号前缀最多 20 位')
    used = {item['number'].casefold() for item in pads if item.get('testpoint')}
    return (f'{prefix}{serial}' for serial in count(1) if f'{prefix}{serial}'.casefold() not in used)


def pasted_number(number, pads):
    if all(not item.get('testpoint') or item['number'].casefold() != number.casefold() for item in pads):
        return number
    prefix = re.match(r'[A-Za-z][A-Za-z0-9_-]*?(?=\d*$)', number)
    return next(numbers(pads, prefix[0][:20] if prefix else 'TP'))


def layer_of(item):
    return 'all' if item['drill'] else item['side']


def in_scope(item, faces):
    return item['drill'] or item['side'] in faces


def selection(layout, query):
    mapping(query, '自动测试点', REQUIRED, OPTIONAL)
    action = query.get('action', 'add')
    if action not in ('add', 'remove'):
        raise ProjectError('测试点操作只能是 add 或 remove')
    faces = lookup(query.get('layers', 'both'), LAYERS, '测试点范围')
    for key in ('allow_component', 'replace', 'ignore_drc'):
        if key in query and type(query[key]) is not bool:
            raise ProjectError(f'{key} 必须是 true 或 false')
    requested = query['nets']
    if not isinstance(requested, dict) or not requested:
        raise ProjectError('请选择至少一个 PCB 网络，并设置数量')
    names = board.net_names(layout)
    for net, amount in requested.items():
        if not isinstance(net, str) or net not in names:
            raise ProjectError(f'PCB 中找不到网络 {net}')
        if type(amount) is not int or not 1 <= amount <= MAX_PER_NET:
            raise ProjectError(f'{net} 的测试点数量必须是 1–{MAX_PER_NET} 的整数')
    if action == 'add' and sum(requested.values()) > MAX_BATCH:
        raise ProjectError(f'一次可生成最多 {MAX_BATCH} 个测试点')
    return action, faces, requested


def collect_points(area, pitch):
    if area.is_empty:
        return
    center = area.representative_point()
    yield center.x, center.y
    left, top, right, bottom = area.bounds
    columns = max(1, min(24, ceil((right - left) / pitch)))
    rows = max(1, min(24, ceil((bottom - top) / pitch)))
    positions = sorted(((row, column) for row in range(rows) for column in range(columns)),
                       key=lambda cell: (abs(cell[0] + 0.5 - rows / 2) + abs(cell[1] + 0.5 - columns / 2), *cell))
    for row, column in positions:
        at = left + (right - left) * (column + 0.5) / columns, top + (bottom - top) * (row + 0.5) / rows
        if area.covers(Point(at)):
            yield at


def trace_points(shape, pitch):
    start, end = shape.start, shape.end
    length = dist(start, end)
    yield shape.center
    if length <= EPS:
        return
    yield start
    yield end
    divisions = 2
    while length / divisions > pitch / 2 and divisions <= 128:
        divisions *= 2
        for index in range(1, divisions, 2):
            fraction = index / divisions
            yield tuple(first + (last - first) * fraction for first, last in zip(start, end))


class PlacementSearch:
    def __init__(self, layout, catalog, faces, allow_component, ignore_drc):
        self.copper = board.copper_layers(layout)
        self.faces = faces
        self.rules = board.CopperRules(layout)
        self.ignore_drc = ignore_drc
        self.outline = profile.Boundary(layout['outline'])
        self.outer_area = pours.contour(layout['outline'], inward=True) if ignore_drc and self.outline.kind == 'polygon' else None
        self.cutouts = [profile.Boundary(cutout['shape']) for cutout in layout['cutouts']]
        self.keepouts = board.Keepouts(layout, catalog)
        self.conductors = tuple(board.copper_shapes(layout, catalog))
        self.index = STRtree([box(*shape.limits) for shape in self.conductors])
        self.probes = {item['id'] for item in entries(layout)}
        self.added = []
        self.by_net = defaultdict(list)
        for shape in self.conductors:
            if shape.key[1] not in self.probes or shape.key[0] != 'pad':
                self.by_net[shape.net].append(shape)
        self.planes = []
        self.by_plane_net = defaultdict(list)
        fills = board.fill_pours(layout, self.conductors, catalog)
        for zone in layout['pours']:
            for island in fills[zone['id']]:
                self.planes.append((zone['layer'], zone['net'], island.polygon))
                if island.anchored:
                    self.by_plane_net[zone['net']].append((zone['layer'], island.polygon))
        self.plane_index = STRtree([item[2] for item in self.planes])
        bodies = defaultdict(list)
        if not allow_component:
            for place in layout['placements']:
                footprint = catalog.footprints[place['footprint']]
                bodies[board.component_layer(place)].append(box(*board.body_bounds(place, footprint)))
        self.bodies = {layer: STRtree(areas) for layer, areas in bodies.items()}

    def candidates(self, net, pad):
        pitch = min(pad.size) * 0.7
        for source in sorted(self.by_net[net], key=lambda shape: shape.key[0] != 'track'):
            faces = [layer for layer in self.faces if layer in source.layers]
            if not faces:
                continue
            area = pours.copper_area(source) if source.key[0] != 'track' or pad.drill else None
            if source.drill:
                area = area.difference(pours.rounded(source.bore, source.drill / 2, conservative=True))
            positions = trace_points(source, pitch) if source.key[0] == 'track' else collect_points(area, pitch)
            for at in positions:
                for face in faces[:1] if pad.drill else faces:
                    yield face, at, area
        for face, area in self.by_plane_net[net]:
            if face in self.faces:
                for at in collect_points(area, pitch):
                    yield face, at, area

    def fits(self, shape, at, source):
        margin = 0 if self.ignore_drc else self.rules.default['edge_clearance']
        if not self.outline.contains(at) or shape.inside_gap(self.outline) < margin - EPS:
            return False
        if self.outer_area is not None and not self.outer_area.covers(pours.copper_area(shape, conservative=True)):
            return False
        if any(shape.outside_gap(cutout) <= max(EPS, margin - EPS) for cutout in self.cutouts):
            return False
        for layer in shape.layers:
            if layer in self.bodies and len(self.bodies[layer].query(box(*shape.limits), predicate='intersects')):
                return False
        if not self.ignore_drc and next(self.keepouts.copper(shape), None):
            return False
        if shape.drill and source is not None:
            annulus = pours.copper_area(shape).difference(pours.rounded(shape.bore, shape.drill / 2, conservative=True))
            if not pours.shares_copper(source, annulus):
                return False
        spacing = max(0.05, 0 if self.ignore_drc else self.rules.default['clearance'])
        window = box(*pours.expanded(shape.limits, max(spacing, self.rules.maximum_clearance)))
        for index in self.index.query(window):
            other = self.conductors[index]
            if not set(shape.layers).intersection(other.layers):
                continue
            if other.drill and (shape.core.distance(other.bore) <= shape.radius + other.drill / 2 + EPS
                                or (shape.drill and shape.bore.distance(other.bore) <= (shape.drill + other.drill) / 2 + EPS)):
                return False
            if other.key[0] == 'pad' and other.key[1] in self.probes:
                if shape.distance_to(other) < spacing - EPS:
                    return False
            if not self.ignore_drc and shape.net != other.net and shape.distance_to(other) < self.rules.clearance(shape.net, other.net) - EPS:
                return False
        for other in self.added:
            if not set(shape.layers).intersection(other.layers):
                continue
            gap = max(spacing, self.rules.clearance(shape.net, other.net) if not self.ignore_drc and shape.net != other.net else 0)
            if shape.distance_to(other) < gap - EPS:
                return False
        if not self.ignore_drc:
            for index in self.plane_index.query(window):
                layer, net, area = self.planes[index]
                if layer in shape.layers and net != shape.net and shape.core.distance(area) - shape.radius < self.rules.clearance(shape.net, net) - EPS:
                    return False
        return True

    def place(self, net, pad, needed):
        tried = set()
        for face, candidate, source in self.candidates(net, library.make_pad(pad)):
            at = tuple(round(value, 6) for value in candidate)
            key = (face if not pad['drill'] else 'all', at)
            if key in tried:
                continue
            tried.add(key)
            original = library.make_pad({**pad, 'side': face if not pad['drill'] else 'F.Cu', 'at': at})
            shape = board.pad_shape(at, original, ('pad', ''), net, self.copper)
            if self.fits(shape, at, source):
                self.added.append(shape)
                yield {'at': list(at), 'side': original.side}
                needed -= 1
                if not needed:
                    return


def plan(layout, query, catalog=library.BUILTIN):
    action, faces, requested = selection(layout, query)
    existing = [item for item in entries(layout) if item['net'] in requested and in_scope(item, faces)]
    clearing = action == 'remove' or query.get('replace')
    removed = [item for item in existing if clearing and not item.get('locked', False)]
    locked = [item for item in existing if clearing and item.get('locked', False)]
    result = {'added': [], 'removed': removed, 'missing': [], 'locked': locked}
    if action == 'remove':
        return result
    prefix = query.get('prefix', 'TP')
    pads = layout['pads']
    taken = {item['id'] for item in pads}
    removed_ids = {item['id'] for item in removed}
    retained = [item for item in pads if item['id'] not in removed_ids]
    labels = numbers(retained, prefix)
    ids = (f'TPad{serial}' for serial in count(1) if f'TPad{serial}' not in taken)
    geometry = library.validate_pad({'number': 'TP', 'at': [0, 0], **{key: DEFAULTS[key] for key in ('size', 'shape', 'side', 'drill')},
                                     **{key: query[key] for key in GEOMETRY if key in query}})
    ignore_drc = query.get('ignore_drc', False)
    if geometry['drill'] and not ignore_drc and (min(geometry['size']) - geometry['drill']) / 2 + EPS < layout['rules']['via_ring']:
        raise ProjectError('测试点环宽低于设计规则，请增大外径或减小孔径')
    found = defaultdict(int)
    for item in existing:
        if item['id'] not in removed_ids:
            found[item['net']] += 1
    if all(found[net] >= amount for net, amount in requested.items()):
        return result
    engine = PlacementSearch({**layout, 'pads': retained}, catalog, faces, query.get('allow_component', False), ignore_drc)
    for net, amount in sorted(requested.items()):
        needed = amount - found[net]
        if needed <= 0:
            continue
        for position in engine.place(net, geometry, needed):
            result['added'].append({**geometry, **position, 'id': next(ids), 'number': next(labels), 'net': net,
                                    'connection': DEFAULTS['connection'], 'testpoint': True})
            found[net] += 1
        if found[net] < amount:
            result['missing'].append({'net': net, 'requested': amount, 'placed': found[net], 'missing': amount - found[net]})
    return result


def report_table(layout, unit='mil'):
    from .placement import UNITS

    divisor = lookup(unit, UNITS, '坐标单位')
    left, bottom = board.origin(layout)
    table = [COLUMNS]

    def coordinate(offset):
        return f'{round(offset / divisor, 6) or 0:.6f}'.rstrip('0').rstrip('.') + f' {unit}'

    def order(item):
        return tuple(int(piece) if index % 2 else piece.casefold() for index, piece in enumerate(re.split(r'(\d+)', item['number'])))

    for item in sorted(entries(layout), key=order):
        at_x, at_y = item['at']
        table.append((item['number'], item['net'] or '', coordinate(at_x - left), coordinate(bottom - at_y), REPORT_LAYERS[layer_of(item)]))
    return table


def write_report(layout, target, file_type=None, unit='mil'):
    from .placement import spreadsheet
    from .storage import atomic_write

    target = Path(target)
    file_type = file_type or target.suffix.lower().removeprefix('.') or 'xlsx'
    if file_type not in FILE_TYPES:
        raise ProjectError('测试点报告格式只能是 XLSX 或 CSV')
    table = report_table(layout, unit)
    if len(table) == 1:
        raise ProjectError('PCB 上没有测试点，请先在「放置 → 测试点」中添加')
    if file_type == 'xlsx':
        payload = spreadsheet(table, sheet_name='Test Points')
    else:
        output = io.StringIO(newline='')
        csv.writer(output).writerows(table)
        payload = output.getvalue().encode('utf-8-sig')
    atomic_write(target, payload)
    return len(table) - 1
