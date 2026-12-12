from collections import defaultdict
from dataclasses import dataclass, replace

from shapely.geometry import LineString, Point, box
from shapely.strtree import STRtree

from . import pours, profile
from .geometry import Groups, distance, point_segment_distance, segment_distance, transform
from .library import BUILTIN
from .profile import Boundary

OUTER_LAYERS = ('F.Cu', 'B.Cu')
PLACEMENT_SIDES = {'top': '顶面', 'bottom': '底面'}
SILK_LAYERS = {'F.SilkS': ('顶层丝印', '#d4ddee'), 'B.SilkS': ('底层丝印', '#8db8ea')}
LAYER_COUNTS = tuple(range(2, 33, 2))
COPPER_COLORS = {'F.Cu': '#ff6478', 'B.Cu': '#57a6ff'}
INNER_COLORS = ('#bc8dff', '#eeb064', '#8ca5ff', '#e994cc', '#e5ce72', '#ec967f', '#9a97ef', '#83c3ff')
DEFAULT_RULES = {'clearance': 0.2, 'edge_clearance': 0.25, 'track_width': 0.2, 'via_ring': 0.15}
DEFAULT_VIA = {'diameter': 0.65, 'drill': 0.3}
KEEPOUT_BLOCKS = {'track': '走线', 'via': '过孔', 'pour': '铺铜', 'placement': '元件'}


class CopperRules:
    def __init__(self, layout):
        self.default = layout['rules']
        self.classes = {net: group for group in layout['net_classes'] for net in group['nets']}
        self.maximum_clearance = max([self.default['clearance'], *(group['clearance'] for group in layout['net_classes'])])

    def clearance(self, first, second):
        return max(self.default['clearance'], self.classes.get(first, {}).get('clearance', 0),
                   self.classes.get(second, {}).get('clearance', 0))

    def minimum_width(self, net):
        return max(self.default['track_width'], self.classes.get(net, {}).get('track_width', 0))

    def route_width(self, net):
        width = self.minimum_width(net)
        return width if net in self.classes else max(0.3, width)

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
        oriented = pad.oriented(place['rotation'])
        if place['side'] == 'bottom' and not pad.drill:
            oriented = replace(oriented, side=opposite(oriented.side))
        yield placed_point(place, pad.at), oriented


def origin(layout):
    left, _, _, bottom = profile.bounds(layout['outline'])
    return left, bottom


def pad_layers(pad, layers):
    return layers if pad.drill else pad.layers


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
    rectangle: tuple[float, float] | None = None

    @property
    def limits(self):
        if self.rectangle is not None:
            half_x, half_y = (span / 2 for span in self.rectangle)
            return self.start[0] - half_x, self.start[1] - half_y, self.start[0] + half_x, self.start[1] + half_y
        return (min(self.start[0], self.end[0]) - self.radius, min(self.start[1], self.end[1]) - self.radius,
                max(self.start[0], self.end[0]) + self.radius, max(self.start[1], self.end[1]) + self.radius)

    @property
    def center(self):
        return (self.start[0] + self.end[0]) / 2, (self.start[1] + self.end[1]) / 2

    @property
    def core(self):
        if self.rectangle is not None:
            return box(*self.limits)
        return Point(self.start) if self.start == self.end else LineString((self.start, self.end))

    def distance_to(self, other):
        gap = (segment_distance(self.start, self.end, other.start, other.end)
               if self.rectangle is None and other.rectangle is None else self.core.distance(other.core))
        return gap - self.radius - other.radius

    def outside_gap(self, boundary):
        if self.rectangle is None:
            return boundary.outer_gap(self.start, self.end) - self.radius
        left, top, right, bottom = self.limits
        edge_x, edge_y = boundary.first
        if left <= edge_x <= right and top <= edge_y <= bottom:
            return 0
        return min(boundary.outer_gap(start, end) for start, end in profile.edges(profile.vertices(profile.rectangle(self.limits))))

    def inside_gap(self, boundary):
        if self.rectangle is None:
            return boundary.inner_gap(self.start, self.end) - self.radius
        return min(boundary.inner_gap(start, end) for start, end in profile.edges(profile.vertices(profile.rectangle(self.limits))))


def pad_shape(at, pad, key=('', ''), net=None, layers=OUTER_LAYERS):
    at = tuple(at)
    width, height = pad.size
    surface = pad_layers(pad, layers)
    if pad.shape == 'rect':
        return Copper(key, net, surface, at, at, 0, pad.drill, pad.size)
    half_x, half_y = max(0, (width - height) / 2), max(0, (height - width) / 2)
    start, end = (at[0] - half_x, at[1] - half_y), (at[0] + half_x, at[1] + half_y)
    return Copper(key, net, surface, start, end, min(width, height) / 2, pad.drill)


def hit_pad(point, at, pad, tolerance):
    shape = pad_shape(at, pad)
    if shape.rectangle is None:
        return point_segment_distance(point, shape.start, shape.end) <= max(tolerance, shape.radius)
    left, top, right, bottom = shape.limits
    return left - tolerance <= point[0] <= right + tolerance and top - tolerance <= point[1] <= bottom + tolerance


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


def footprint_bounds(place, catalog=BUILTIN):
    footprint = catalog.footprints[place['footprint']]
    left, top, right, bottom = body_bounds(place, footprint)
    for at, pad in placed_pads(place, footprint):
        pad_left, pad_top, pad_right, pad_bottom = pad.bounds(at)
        left, top = min(left, pad_left), min(top, pad_top)
        right, bottom = max(right, pad_right), max(bottom, pad_bottom)
    return left, top, right, bottom


def pin_nets(board):
    return {tuple(pin): net['name'] for net in board['nets'] for pin in net['pins']}


def object_ref(key):
    if key[0] == 'pad':
        return 'placement', key[1].rsplit('.', 1)[0]
    return key


def copper_shapes(board, catalog=BUILTIN):
    nets_by_pin = pin_nets(board)
    layers = copper_layers(board)
    for pin, (at, pad) in pad_positions(board, catalog=catalog).items():
        yield pad_shape(at, pad, ('pad', '.'.join(pin)), nets_by_pin.get(pin), layers)
    for via in board['vias']:
        at = tuple(via['at'])
        yield Copper(('via', via['id']), via['net'], via_layers(via, layers), at, at, via['diameter'] / 2, via['drill'])
    for track in board['tracks']:
        for start, end in zip(track['points'], track['points'][1:]):
            yield Copper(('track', track['id']), track['net'], (track['layer'],), tuple(start), tuple(end), track['width'] / 2)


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
            copper = pad_shape(at, pad, layers=layers)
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
    net_names = {net['name'] for net in board['nets']}
    boundary = Boundary(board['outline'])
    cutouts = [(cutout['id'], Boundary(cutout['shape'])) for cutout in board['cutouts']]
    for track in board['tracks']:
        track_min = rules.minimum_width(track['net'])
        if track['width'] + profile.EPS < track_min:
            report('track-width', f"{track['id']} 线宽小于 {track_min:g} mm", track['points'][0], ('track', track['id']))
    for via in board['vias']:
        if (via['diameter'] - via['drill']) / 2 + 1e-8 < rules.default['via_ring']:
            report('via-ring', f"{via['id']} 过孔环宽不足", via['at'], ('via', via['id']))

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
        if first.net is not None and first.net not in net_names:
            report('unknown-net', f'{first.key[1]} 使用了已不存在的网络 {first.net}', first.center, first.key)
        if first.inside_gap(boundary) + 1e-8 < edge:
            report('board-edge', f'{first.key[1]} 超出板框或距板边不足 {edge:g} mm', first.center, first.key)
        for identity, cutout in cutouts:
            if first.outside_gap(cutout) + 1e-8 < edge:
                report('board-cutout', f'{first.key[1]} 与挖槽 {identity} 的距离不足 {edge:g} mm', first.center, first.key, other=identity)
        for identity in keepouts.copper(first):
            kind, name = first.key
            report(f'keepout-{kind}', f'{name} 进入禁止{KEEPOUT_BLOCKS[kind]}的区域 {identity}', first.start, first.key, other=identity)
        for other_index in range(index + 1, len(shapes)):
            other_bounds, second = shapes[other_index]
            if other_bounds[0] > bounds[2] + rules.maximum_clearance + 1e-8:
                break
            clearance = rules.clearance(first.net, second.net)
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
            elif gap + 1e-8 < clearance:
                report('clearance', f'{names} 间距 {gap:.3f} mm，小于 {clearance:g} mm', first.center, first_key, other=second_key)

    fills = fill_pours(board, conductors) if fills is None else fills
    connect_pours(board, fills, connected)
    conductor_roots = {connected.root(shape.key) for shape in conductors}
    for zone in board['pours']:
        identity, net, name = zone['id'], zone['net'], zone['name']
        key = ('pour', identity)
        at = Boundary(zone['shape']).first
        if net is not None and net not in net_names:
            report('unknown-net', f'{name} 使用了已不存在的网络 {net}', at, key)
        elif not fills[identity]:
            report('pour-empty', f'{name} 没有铺出铜皮，请检查区域、网络和孤岛设置', at, key, severity='warning')
        else:
            floating = sum(connected.root(('pour', identity, index)) not in conductor_roots for index in range(len(fills[identity])))
            if floating:
                report('pour-island', f'{name} 保留了 {floating} 片未连到焊盘、走线或过孔的铜皮', at, key, severity='warning')

    pads = pad_positions(board, catalog=catalog)
    airwires = []
    for net in board['nets']:
        members = defaultdict(list)
        for pin in map(tuple, net['pins']):
            if pin not in pads:
                report('missing-pad', f'{net["name"]} 网络缺少焊盘 {".".join(pin)}')
                continue
            members[connected.root(('pad', '.'.join(pin)))].append(pin)
        if len(members) < 2:
            continue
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
        report('unrouted', f'{net["name"]} 网络还有 {len(members) - 1} 处未布线', pads[pin][0], ('pad', '.'.join(pin)))
    return issues, airwires
