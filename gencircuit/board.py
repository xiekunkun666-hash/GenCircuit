from collections import defaultdict
from dataclasses import dataclass, replace

from shapely.geometry import LineString, Point, Polygon, box
from shapely.strtree import STRtree

from . import netgroups, network_marks, pours, profile
from .geometry import Groups, distance, point_segment_distance, segment_distance, transform
from .library import BUILTIN, PAD_STACK_LAYERS, extent, make_pad
from .profile import Boundary
from .validation import ProjectError

OUTER_LAYERS = ('F.Cu', 'B.Cu')
PLACEMENT_SIDES = {'top': '顶面', 'bottom': '底面'}
SILK_LAYERS = {'F.SilkS': ('顶层丝印', '#d4ddee'), 'B.SilkS': ('底层丝印', '#8db8ea')}
LAYER_COUNTS = tuple(range(2, 33, 2))
COPPER_COLORS = {'F.Cu': '#ff6478', 'B.Cu': '#57a6ff'}
INNER_COLORS = ('#bc8dff', '#eeb064', '#8ca5ff', '#e994cc', '#e5ce72', '#ec967f', '#9a97ef', '#83c3ff')
DEFAULT_RULES = {'clearance': 0.2, 'edge_clearance': 0.25, 'track_width': 0.2, 'via_ring': 0.15}
OPTIONAL_RULES = ('route_width', 'max_track_width', 'diff_width', 'diff_gap')
COPPER_TOLERANCE = 0.000003
DEFAULT_VIA = {'diameter': 0.65, 'drill': 0.3}
KEEPOUT_BLOCKS = {'track': '走线', 'via': '过孔', 'pour': '铺铜', 'placement': '元件', 'pad': '焊盘'}


def validate_width_limits(rules):
    minimum = rules['track_width']
    maximum = rules.get('max_track_width', 20)
    if not minimum <= rules.get('route_width', minimum) <= maximum:
        raise ProjectError('线宽必须满足：最小值 ≤ 默认值 ≤ 最大值')
    if not minimum <= rules.get('diff_width', minimum) <= maximum:
        raise ProjectError('差分线宽必须在最小线宽与最大线宽之间')


class CopperRules:
    def __init__(self, layout):
        self.default = layout['rules']
        self.net_names = net_names(layout)
        self.classes = {net: group for group in layout['net_classes'] for net in group['nets']}
        self.diff_gap = self.default.get('diff_gap', 0)
        self.pairs = {frozenset(network_marks.pair_nets(pair)) for pair in layout.get('diff_pairs', ())} if self.diff_gap else set()
        self.maximum_clearance = max([self.default['clearance'], self.diff_gap, *(group['clearance'] for group in layout['net_classes'])])

    def clearance(self, first, second):
        return max(self.default['clearance'], self.classes.get(first, {}).get('clearance', 0),
                   self.classes.get(second, {}).get('clearance', 0))

    def between(self, first, second):
        return max(self.clearance(first.net, second.net), self.diff_gap if self.pairs and first.key[0] == second.key[0] == 'track'
                   and frozenset((first.net, second.net)) in self.pairs else 0)

    def minimum_width(self, net):
        return max(self.default['track_width'], self.classes.get(net, {}).get('track_width', 0))

    def route_width(self, net):
        width = self.minimum_width(net)
        return max(width, self.default.get('route_width', min(0.3, self.maximum_width()))) if net not in self.classes else width

    def maximum_width(self):
        return self.default.get('max_track_width', 20)

    def via_size(self, net, drill=None):
        group = self.classes.get(net, {})
        hole = group.get('via_drill', DEFAULT_VIA['drill']) if drill is None else drill
        diameter = max(group.get('via_diameter', DEFAULT_VIA['diameter']), hole + 2 * self.default['via_ring'])
        return {'diameter': round(diameter, 6), 'drill': hole}


def preset_stackup(count=2, thickness=1.6):
    copper = 0.035
    remainder = round(thickness - copper * count, 6)
    dielectric = round(remainder / (count - 1), 6)
    return {'copper': [copper] * count,
            'dielectric': [dielectric] * (count - 2) + [round(remainder - (count - 2) * dielectric, 6)]}


def total_thickness(stackup):
    return round(sum(stackup['copper']) + sum(stackup['dielectric']), 6)


def copper_layers(layout):
    return (OUTER_LAYERS[0], *(f'In{index}.Cu' for index in range(1, len(layout['stackup']['copper']) - 1)), OUTER_LAYERS[1])


def layer_color(layer):
    if layer in COPPER_COLORS:
        return COPPER_COLORS[layer]
    return INNER_COLORS[(int(layer[2:].split('.')[0]) - 1) % len(INNER_COLORS)]


def opposite(layer):
    return ('B' if layer.startswith('F.') else 'F') + layer[1:]


def component_layer(place, suffix='Cu'):
    return ('B.' if place['side'] == 'bottom' else 'F.') + suffix


def side_transform(point, origin, rotation, mirrored):
    local_x, local_y = point
    return transform((-local_x if mirrored else local_x, local_y), origin, rotation)


def placed_point(place, point):
    return side_transform(point, place['at'], place['rotation'], place['side'] == 'bottom')


def placed_pads(place, footprint):
    for pad in footprint.pads:
        mirrored = place['side'] == 'bottom'
        oriented = pad.oriented(place['rotation'], mirrored)
        if mirrored and not pad.drill:
            oriented = replace(oriented, side=opposite(oriented.side))
        yield placed_point(place, pad.at), oriented


def origin(layout):
    left, _, _, bottom = profile.bounds(layout['outline'])
    return left, bottom


def pad_layers(pad, layers):
    return layers if pad.drill else pad.layers


def visible_copper_layer(layers, shown, active):
    if active in layers and shown.get(active):
        return active
    return next((layer for layer in layers if shown.get(layer)), None)


def visible_pad(pad, stack, shown, active):
    layer = visible_copper_layer(pad_layers(pad, stack), shown, active)
    return None if layer is None else pad.at_layer(layer, stack)


def via_layers(via, layers):
    start, end = sorted(layers.index(layer) for layer in via['span'])
    return layers[start:end + 1]


@dataclass(frozen=True)
class Copper:
    key: tuple[str, str]
    net: str | None
    layers: tuple[str, ...]
    start: tuple[float, float]
    end: tuple[float, float]
    radius: float
    drill: float = 0
    corners: tuple = ()
    drill_path: tuple | None = None
    connection: str = 'inherit'

    @property
    def limits(self):
        xs, ys = zip(*(self.corners or (self.start, self.end)))
        return min(xs) - self.radius, min(ys) - self.radius, max(xs) + self.radius, max(ys) + self.radius

    @property
    def center(self):
        return (self.start[0] + self.end[0]) / 2, (self.start[1] + self.end[1]) / 2

    @property
    def core(self):
        if self.corners:
            return Polygon(self.corners)
        return Point(self.start) if self.start == self.end else LineString((self.start, self.end))

    @property
    def bore(self):
        if not self.drill_path or self.drill_path[0] == self.drill_path[1]:
            return Point(self.center)
        return LineString(self.drill_path)

    def distance_to(self, other):
        gap = (segment_distance(self.start, self.end, other.start, other.end)
               if not self.corners and not other.corners else self.core.distance(other.core))
        return gap - self.radius - other.radius

    def outside_gap(self, boundary):
        if not self.corners:
            return boundary.outer_gap(self.start, self.end) - self.radius
        if self.core.covers(Point(boundary.first)):
            return -self.radius
        return min(boundary.outer_gap(start, end) for start, end in profile.edges(self.corners)) - self.radius

    def inside_gap(self, boundary):
        if not self.corners:
            return boundary.inner_gap(self.start, self.end) - self.radius
        return min(boundary.inner_gap(start, end) for start, end in profile.edges(self.corners)) - self.radius


def pad_shape(at, pad, key=('', ''), net=None, layers=OUTER_LAYERS, connection='inherit'):
    points = pad.core_points(at)
    corners = points if len(points) >= 3 else ()
    start, end = (tuple(at), tuple(at)) if corners else (points[0], points[-1])
    return Copper(key, net, pad_layers(pad, layers), start, end, pad.radius, pad.drill, corners,
                  pad.drill_points(at) if pad.slot else None, connection)


def pad_shapes(at, pad, key=('', ''), net=None, layers=OUTER_LAYERS, connection='inherit'):
    if pad.layer_shapes is None:
        yield pad_shape(at, pad, key, net, layers, connection)
        return
    grouped = {}
    for layer in layers:
        geometry = pad.at_layer(layer, layers)
        _, matching = grouped.setdefault((geometry.shape, geometry.size, geometry.corner), (geometry, []))
        matching.append(layer)
    for geometry, matching in grouped.values():
        yield pad_shape(at, geometry, key, net, tuple(matching), connection)


def pad_bounds(at, pad, layers=PAD_STACK_LAYERS):
    if pad.layer_shapes is None:
        return pad.bounds(at)
    return extent([shape.limits for shape in pad_shapes(at, pad, layers=layers)], pad.bounds(at))


def hit_pad(point, at, pad, tolerance):
    shape = pad_shape(at, pad)
    if not shape.corners:
        return point_segment_distance(point, shape.start, shape.end) <= max(tolerance, shape.radius)
    return shape.core.distance(Point(point)) <= shape.radius + tolerance


def pad_positions(board, preview=None, catalog=BUILTIN):
    pads = {}
    for place in board['placements']:
        ref = place['ref']
        if preview and ref in preview:
            place = {**place, 'at': preview[ref]}
        for at, pad in placed_pads(place, catalog.footprints[place['footprint']]):
            pads[ref, pad.number] = (at, pad)
    return pads


def body_bounds(place, footprint):
    return profile.edge_bounds(placed_point(place, footprint.body[:2]), placed_point(place, footprint.body[2:]))


def footprint_bounds(place, catalog=BUILTIN, layers=PAD_STACK_LAYERS):
    footprint = catalog.footprints[place['footprint']]
    left, top, right, bottom = body_bounds(place, footprint)
    for at, pad in placed_pads(place, footprint):
        pad_left, pad_top, pad_right, pad_bottom = pad_bounds(at, pad, layers)
        left, top = min(left, pad_left), min(top, pad_top)
        right, bottom = max(right, pad_right), max(bottom, pad_bottom)
    return left, top, right, bottom


def pin_nets(board):
    return {tuple(pin): net['name'] for net in board['nets'] for pin in net['pins']}


def networks(layout):
    synced = {net['name'] for net in layout['nets']}
    return [*layout['nets'], *({'name': name, 'pins': []} for name in layout.get('local_nets', ()) if name not in synced)]


def net_names(layout):
    return {*(net['name'] for net in layout['nets']), *layout.get('local_nets', ())}


def pad_targets(layout, catalog=BUILTIN, placements=None, independent=None):
    nets = pin_nets(layout)
    targets = {pin: (at, pad, nets.get(pin)) for pin, (at, pad) in pad_positions(layout, placements, catalog).items()}
    targets.update({(item['id'],): (tuple(independent.get(item['id'], item['at']) if independent else item['at']),
                                  make_pad(item), item['net']) for item in layout.get('pads', ())})
    return targets


def independent_pad_bounds(layout):
    stack = copper_layers(layout)
    for item in layout['pads']:
        pad = make_pad(item)
        yield pad_bounds(pad.at, pad, stack)


def pad_key(endpoint):
    return 'pad', '.'.join(endpoint)


def object_ref(key):
    if key[0] == 'pad' and '.' in key[1]:
        return 'placement', key[1].rsplit('.', 1)[0]
    return key


def copper_shapes(board, catalog=BUILTIN):
    layers = copper_layers(board)
    connections = {item['id']: item['connection'] for item in board.get('pads', ())}
    for endpoint, (at, pad, net) in pad_targets(board, catalog).items():
        yield from pad_shapes(at, pad, pad_key(endpoint), net, layers,
                              connections[endpoint[0]] if len(endpoint) == 1 else 'inherit')
    for via in board['vias']:
        at = tuple(via['at'])
        yield Copper(('via', via['id']), via['net'], via_layers(via, layers), at, at, via['diameter'] / 2, via['drill'])
    for track in board['tracks']:
        for start, end in zip(track['points'], track['points'][1:]):
            yield Copper(('track', track['id']), track['net'], (track['layer'],), tuple(start), tuple(end), track['width'] / 2)


def nets_at(layout, at, layers, catalog=BUILTIN, conductors=None, fills=None):
    names = net_names(layout)
    if not names:
        return set()
    point = Point(at)
    hits = set()
    for shape in copper_shapes(layout, catalog) if conductors is None else conductors:
        if shape.net not in names or not any(layer in layers for layer in shape.layers):
            continue
        left, top, right, bottom = shape.limits
        if left <= at[0] <= right and top <= at[1] <= bottom and shape.core.distance(point) <= shape.radius + profile.EPS:
            hits.add(shape.net)
    zones = [zone for zone in layout['pours'] if zone['layer'] in layers and zone['net'] in names
             and profile.Boundary(zone['shape']).contains(at)]
    if zones:
        fills = fill_pours(layout, conductors, catalog) if fills is None else fills
        hits.update(zone['net'] for zone in zones if any(island.polygon.covers(point) for island in fills[zone['id']]))
    return hits


class Keepouts:
    def __init__(self, layout, catalog=BUILTIN):
        self.catalog = catalog
        self.regions = defaultdict(list)
        for region in layout['keepouts']:
            geometry = Boundary(region['shape'])
            for kind in region['blocks']:
                self.regions[kind].append((region, geometry))

    def for_layers(self, kind, layers):
        for region, geometry in self.regions.get(kind, ()):
            if region['layers'] == 'all' or any(layer in region['layers'] for layer in layers):
                yield region['id'], geometry

    def copper(self, shape):
        if object_ref(shape.key)[0] == 'placement':
            return
        bounds = shape.limits
        for identity, boundary in self.for_layers(shape.key[0], shape.layers):
            if profile.bounds_overlap(bounds, boundary.bounds) and shape.outside_gap(boundary) <= profile.EPS:
                yield identity

    def placement(self, place, layers):
        if not self.regions.get('placement'):
            return []
        footprint = self.catalog.footprints[place['footprint']]
        body = Boundary(profile.rectangle(body_bounds(place, footprint)))
        hits = {identity for identity, geometry in self.for_layers('placement', (component_layer(place),)) if geometry.overlaps(body)}
        for at, pad in placed_pads(place, footprint):
            for copper in pad_shapes(at, pad, layers=layers):
                hits.update(identity for identity, geometry in self.for_layers('placement', copper.layers)
                            if copper.outside_gap(geometry) <= profile.EPS)
        return sorted(hits)


def fill_pours(layout, shapes=None, catalog=BUILTIN):
    return pours.solve(layout, copper_shapes(layout, catalog) if shapes is None else shapes, CopperRules(layout))


def connect_pours(board, fills, connected):
    by_layer = defaultdict(list)
    for zone in board['pours']:
        for index, island in enumerate(fills[zone['id']]):
            key = ('pour', zone['id'], index)
            for contact in island.contacts:
                connected.join(key, contact)
            if zone['net'] is not None:
                by_layer[zone['layer']].append((key, zone['net'], island.polygon))
    for islands in by_layer.values():
        index = STRtree([polygon for _, _, polygon in islands])
        for order, (key, net, polygon) in enumerate(islands):
            for neighbor in index.query(polygon, predicate='intersects'):
                other_key, other_net, other_polygon = islands[neighbor]
                if neighbor > order and net == other_net and pours.shares_copper(polygon, other_polygon):
                    connected.join(key, other_key)


def analyze(board, current_nets=None, fills=None, catalog=BUILTIN):
    rules = CopperRules(board)
    issues = []
    recorded = set()

    def report(code, message, at=None, key=None, severity='error', other=None):
        signature = (code, key, other, None if key else message)
        if signature in recorded:
            return
        recorded.add(signature)
        finding = {'severity': severity, 'code': code, 'message': message}
        if at is not None:
            finding['at'] = list(at)
        if key is not None:
            finding['object'] = list(object_ref(key))
        issues.append(finding)

    if current_nets is not None and current_nets != board['nets']:
        report('netlist-outdated', '原理图网络有变化，请先更新 PCB')
    valid_nets = rules.net_names
    boundary = Boundary(board['outline'])
    cutouts = [(cutout['id'], Boundary(cutout['shape'])) for cutout in board['cutouts']]
    for track in board['tracks']:
        track_min = rules.minimum_width(track['net'])
        if track['width'] + profile.EPS < track_min:
            report('track-width', f"{track['id']} 线宽小于 {track_min:g} mm", track['points'][0], ('track', track['id']))
        if track['width'] - profile.EPS > rules.maximum_width():
            report('track-width-max', f"{track['id']} 线宽大于 {rules.maximum_width():g} mm", track['points'][0], ('track', track['id']))
    for via in board['vias']:
        if (via['diameter'] - via['drill']) / 2 + 1e-8 < rules.default['via_ring']:
            report('via-ring', f"{via['id']} 过孔环宽不足", via['at'], ('via', via['id']))
    for pad in board['pads']:
        if pad.get('testpoint') and pad['drill'] and (min(pad['size']) - pad['drill']) / 2 + 1e-8 < rules.default['via_ring']:
            report('testpoint-ring', f"{pad['number']} 测试点环宽不足", pad['at'], ('pad', pad['id']))

    conductors = list(copper_shapes(board, catalog))
    shapes = sorted(((shape.limits, shape) for shape in conductors), key=lambda item: item[0][0])
    connected = Groups(shape.key for _, shape in shapes)
    keepouts = Keepouts(board, catalog)
    layers = copper_layers(board)
    for place in board['placements']:
        for identity in keepouts.placement(place, layers):
            report('keepout-placement', f'{place["ref"]} 进入禁止放置元件的区域 {identity}', place['at'],
                   ('placement', place['ref']), other=identity)
    edge = rules.default['edge_clearance']
    for index, (bounds, first) in enumerate(shapes):
        if first.net is not None and first.net not in valid_nets:
            report('unknown-net', f'{first.key[1]} 使用了已不存在的网络 {first.net}', first.center, first.key)
        if first.inside_gap(boundary) + COPPER_TOLERANCE < edge:
            report('board-edge', f'{first.key[1]} 超出板框或距板边不足 {edge:g} mm', first.center, first.key)
        for identity, cutout in cutouts:
            if first.outside_gap(cutout) + COPPER_TOLERANCE < edge:
                report('board-cutout', f'{first.key[1]} 与挖槽 {identity} 的距离不足 {edge:g} mm', first.center, first.key, other=identity)
        for identity in keepouts.copper(first):
            kind, name = first.key
            report(f'keepout-{kind}', f'{name} 进入禁止{KEEPOUT_BLOCKS[kind]}的区域 {identity}', first.start, first.key, other=identity)
        for other_index in range(index + 1, len(shapes)):
            other_bounds, second = shapes[other_index]
            if other_bounds[0] > bounds[2] + rules.maximum_clearance + 1e-8:
                break
            clearance = rules.between(first, second)
            if first.key == second.key or other_bounds[1] > bounds[3] + clearance or bounds[1] > other_bounds[3] + clearance:
                continue
            if not any(layer in second.layers for layer in first.layers):
                continue
            gap = first.distance_to(second)
            if first.net is not None and first.net == second.net:
                if gap <= 1e-8:
                    connected.join(first.key, second.key)
                continue
            names = f'{first.key[1]} 与 {second.key[1]}'
            first_key, second_key = sorted((first.key, second.key))
            if gap <= 1e-8:
                report('short', f'{names} 铜箔相接，网络不同', first.center, first_key, other=second_key)
            elif gap + COPPER_TOLERANCE < clearance:
                report('clearance', f'{names} 间距 {gap:.3f} mm，小于 {clearance:g} mm', first.center, first_key, other=second_key)

    fills = fill_pours(board, conductors) if fills is None else fills
    connect_pours(board, fills, connected)
    conductor_roots = {connected.root(shape.key) for shape in conductors}
    for zone in board['pours']:
        identity, net, name = zone['id'], zone['net'], zone['name']
        key = ('pour', identity)
        at = Boundary(zone['shape']).first
        if net is not None and net not in valid_nets:
            report('unknown-net', f'{name} 使用了已不存在的网络 {net}', at, key)
        elif not fills[identity]:
            report('pour-empty', f'{name} 没有铺出铜皮，请检查区域、网络和孤岛设置', at, key, severity='warning')
        else:
            floating = sum(connected.root(('pour', identity, index)) not in conductor_roots for index in range(len(fills[identity])))
            if floating:
                report('pour-island', f'{name} 保留了 {floating} 片未连到焊盘、走线或过孔的铜皮', at, key, severity='warning')

    pads = pad_targets(board, catalog)
    independent = defaultdict(list)
    for endpoint, (_, _, net) in pads.items():
        if len(endpoint) == 1 and net in valid_nets:
            independent[net].append(endpoint)
    airwires, unrouted = [], set()
    for net in networks(board):
        members = defaultdict(list)
        for pin in (*map(tuple, net['pins']), *independent[net['name']]):
            if pin not in pads:
                unrouted.add(net['name'])
                report('missing-pad', f'{net["name"]} 网络缺少焊盘 {".".join(pin)}')
                continue
            members[connected.root(pad_key(pin))].append(pin)
        if len(members) < 2:
            continue
        unrouted.add(net['name'])
        root_keys = list(members)
        candidates = []
        for index, first_root in enumerate(root_keys):
            for second_root in root_keys[index + 1:]:
                length, first_pin, second_pin = min(
                    (distance(pads[first_pin][0], pads[second_pin][0]), first_pin, second_pin)
                    for first_pin in members[first_root] for second_pin in members[second_root]
                )
                candidates.append((length, first_pin, second_pin, first_root, second_root))
        spanning = Groups(root_keys)
        for _, first_pin, second_pin, first_root, second_root in sorted(candidates):
            if spanning.join(first_root, second_root):
                airwires.append((first_pin, second_pin))
        pin = next(iter(members.values()))[0]
        report('unrouted', f'{net["name"]} 网络还有 {len(members) - 1} 处未布线', pads[pin][0], pad_key(pin))
    for message, track in netgroups.length_violations(board, unrouted):
        report('length-group-delta', message, track['points'][0], ('track', track['id']))
    return issues, airwires
