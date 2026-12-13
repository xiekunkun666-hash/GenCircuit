from collections import defaultdict
from dataclasses import dataclass

from shapely.geometry import Point, box
from shapely.ops import nearest_points
from shapely.strtree import STRtree

from . import board, routing
from .geometry import Groups, distance, point_segment_distance, project_point
from .validation import ProjectError, array, identifier, lookup, point, title


CLEAR_SCOPES = {'connection': '连接', 'network': '网络', 'all': '全部'}
CLEAR_FIELDS = (('scope',), ('objects', 'nets', 'at'))
EPS = routing.TOLERANCE


@dataclass(frozen=True)
class Section:
    track: str
    start: tuple
    end: tuple
    first: tuple
    last: tuple

    def other(self, node):
        return self.last if node == self.first else self.first


class Connections:
    def __init__(self, context, nets, anchors=(), excluded=()):
        self.context = context
        self.shapes = shapes = [shape for shape in context.shapes if shape.net in nets and shape.key not in excluded]
        self.cores = cores = [shape.core for shape in shapes]
        self.index = STRtree([box(*shape.limits) for shape in shapes])
        self.groups = Groups()
        self.splits = [{shape.start, shape.end} if shape.key[0] == 'track' else None for shape in shapes]
        for index, shape in enumerate(shapes):
            for neighbor in self.around(shape.limits):
                if neighbor <= index:
                    continue
                other = shapes[neighbor]
                if other.net != shape.net or not set(shape.layers).intersection(other.layers) or shape.distance_to(other) > EPS:
                    continue
                first, last = self.contact(index, neighbor)
                self.groups.join(first, last)
        self.anchors = [self.at(net, layers, at) for net, layers, at in anchors]
        self.sections = []
        self.by_track, self.incident, self.pads, self.vias = (defaultdict(list) for _ in range(4))
        for index, shape in enumerate(shapes):
            kind, identity = shape.key
            if kind != 'track':
                group = self.pads if kind == 'pad' else self.vias
                objects = group[self.node(shape.key)]
                if shape.key not in objects:
                    objects.append(shape.key)
                continue
            points = sorted(self.splits[index], key=lambda at: distance(at, shape.start))
            for start, end in zip(points, points[1:]):
                edge = len(self.sections)
                first, last = (self.node((index, at)) for at in (start, end))
                self.sections.append(Section(identity, start, end, first, last))
                self.by_track[identity].append(edge)
                self.incident[first].append(edge)
                if first != last:
                    self.incident[last].append(edge)
        self.anchors = [tuple(dict.fromkeys(map(self.node, matches))) for matches in self.anchors]

    def around(self, bounds):
        left, top, right, bottom = bounds
        return sorted(map(int, self.index.query(box(left - EPS, top - EPS, right + EPS, bottom + EPS))))

    def node(self, key):
        return self.groups.root(key)

    def split(self, index, at):
        at = tuple(round(value, 6) for value in at)
        self.splits[index].add(at)
        return index, at

    def contact(self, index, neighbor):
        shape, other = self.shapes[index], self.shapes[neighbor]
        core, other_core = self.cores[index], self.cores[neighbor]
        track, other_track = self.splits[index] is not None, self.splits[neighbor] is not None
        if track and other_track:
            common = next((at for at in (shape.start, shape.end) if at in (other.start, other.end)), None)
            if common is not None:
                return self.split(index, common), self.split(neighbor, common)
            left, right = nearest_points(core, other_core)
            return self.split(index, left.coords[0]), self.split(neighbor, right.coords[0])
        if not track and not other_track:
            return shape.key, other.key
        if not track:
            last, first = self.contact(neighbor, index)
            return first, last
        at = project_point(other.center, shape.start, shape.end)
        if other_core.distance(Point(at)) > other.radius + shape.radius + EPS:
            at = nearest_points(core, other_core)[0].coords[0]
        return self.split(index, at), other.key

    def at(self, net, layers, at):
        probe = Point(at)
        hits = []
        for index in self.around((*at, *at)):
            shape = self.shapes[index]
            if shape.net == net and set(layers).intersection(shape.layers) and self.cores[index].distance(probe) <= shape.radius + EPS:
                hits.append(self.split(index, project_point(at, shape.start, shape.end)) if self.splits[index] is not None else shape.key)
        return hits

    def neighbors(self, node):
        return self.incident.get(node, ())

    def follows(self, node):
        return not self.pads.get(node) and len(self.neighbors(node)) == 2

    def trace(self, node, edge, goal=None):
        edges, nodes, seen = [], [node], set()
        while edge not in seen:
            edges.append(edge)
            seen.add(edge)
            node = self.sections[edge].other(node)
            nodes.append(node)
            if node == goal or not self.follows(node):
                break
            edge = next(index for index in self.neighbors(node) if index != edge)
        return edges, nodes

    def cuts(self, plan, removed):
        for identity in self.context.tracks:
            edges = self.by_track.get(identity, ())
            if not removed.intersection(edges):
                continue
            kept, deleted = [], []
            last_removed = None
            for edge in edges:
                section = self.sections[edge]
                is_removed = edge in removed
                paths = deleted if is_removed else kept
                if last_removed == is_removed:
                    paths[-1].append(list(section.end))
                else:
                    paths.append([list(section.start), list(section.end)])
                last_removed = is_removed
            plan.cuts[identity] = kept
            track = self.context.tracks[identity]
            plan.removed_sections.extend({**track, 'points': path} for path in deleted)


def plane_contacts(context, nets):
    if not any(zone['net'] in nets for zone in context.layout['pours']):
        return set()
    fills = board.fill_pours(context.layout, context.shapes, context.catalog)
    return {contact for zone in context.layout['pours'] if zone['net'] in nets
            for island in fills[zone['id']] for contact in island.contacts}


def cleanup(data, context):
    scope = lookup(data['scope'], {key: key for key in CLEAR_SCOPES}, '清除布线范围')
    plan = routing.Plan([], [], [], details={'scope': scope})
    if scope == 'all' and data.keys() - {'scope'}:
        raise ProjectError('清除全部布线不需要指定走线、网络或坐标')
    vias = {via['id']: via for via in context.layout['vias']}
    collections = {'track': context.tracks, 'via': vias}
    picked = {}
    for value in array(data.get('objects', ()), '清除布线对象'):
        kind, identity = array(value, '清除布线对象（类型、ID）', 2)
        items = lookup(kind, collections, '铜对象类型')
        identity = identifier(identity, '铜对象 ID')
        picked[kind, identity] = lookup(identity, items, '铜对象')
    if scope != 'network' and 'nets' in data:
        raise ProjectError('仅按网络清除时可指定 nets')
    nets = {record['net'] for record in picked.values()}
    for value in array(data.get('nets', ()), '清除布线网络'):
        name = title(value, '网络名')
        if name not in context.rules.net_names:
            raise ProjectError(f'PCB 中找不到网络 {name}')
        nets.add(name)
    if scope != 'all' and not (picked or nets):
        raise ProjectError('请先选中要清除的走线或过孔')
    at = point(data['at'], '走线拾取坐标') if 'at' in data else None
    if at is not None and (scope != 'connection' or len(picked) != 1):
        raise ProjectError('仅按连接清除一个对象时可指定拾取坐标')
    if scope == 'all':
        nets = {item['net'] for track_or_via in collections.values() for item in track_or_via.values()}
    planes = plane_contacts(context, nets)
    if scope != 'connection':
        for track in context.tracks.values():
            if track['net'] in nets:
                plan.cuts[track['id']] = []
                plan.removed_sections.append(track)
        for shape in context.shapes:
            if shape.key[0] != 'via' or shape.net not in nets or shape.key in planes:
                continue
            contacts = {other.key for other in context.contacts(shape)}
            if (shape.key in picked or any(key == 'track' and identity in plan.cuts for key, identity in contacts)) and not any(
                    key == 'pad' for key, _ in contacts):
                plan.removed_vias.append(shape.key[1])
        return plan
    graph = Connections(context, nets)
    removed = set()
    for kind, identity in picked:
        if kind == 'track':
            seeds = graph.by_track.get(identity, ())
            if at is not None and seeds:
                seeds = [min(seeds, key=lambda edge: point_segment_distance(at, graph.sections[edge].start, graph.sections[edge].end))]
        else:
            seeds = graph.neighbors(graph.node((kind, identity)))
        for edge in seeds:
            section = graph.sections[edge]
            if edge not in removed:
                removed.update(graph.trace(section.first, edge)[0])
                removed.update(graph.trace(section.last, edge)[0])
    graph.cuts(plan, removed)
    for node, keys in graph.vias.items():
        nearby = graph.neighbors(node)
        if not graph.pads.get(node) and set(nearby) <= removed:
            plan.removed_vias.extend(identity for kind, identity in keys if (kind, identity) not in planes and (nearby or (kind, identity) in picked))
    return plan


def remove_loops(context, plan):
    routes = defaultdict(list)
    for track in plan.tracks:
        if 'id' not in track:
            routes[track['net']].append(track)
    modified = {track['net'] for track in plan.tracks if 'id' in track}
    anchors, nets = [], []
    for net, tracks in routes.items():
        if net in modified:
            continue
        ends = []
        for track, at in ((tracks[0], tracks[0]['points'][0]), (tracks[-1], tracks[-1]['points'][-1])):
            layers = {track['layer']}
            for via in plan.vias:
                if via['net'] == net and via['at'] == at:
                    layers.update(board.via_layers(via, context.stack))
            if any(context.terminal(at, net, layer) for layer in layers):
                ends.append((net, layers, at))
        if len(ends) == 2 and any(track['net'] == net for track in context.tracks.values()):
            anchors.extend(ends)
            nets.append(net)
    if not nets:
        return
    graph = Connections(context, set(nets), anchors)
    planes = plane_contacts(context, set(nets))
    removed = set()
    for first, last in zip(graph.anchors[::2], graph.anchors[1::2]):
        if len(first) != 1 or len(last) != 1 or first == last:
            continue
        start, end = first[0], last[0]
        paths = [graph.trace(start, index, end) for index in graph.neighbors(start)]
        matches = [(edges, nodes) for edges, nodes in paths if nodes[-1] == end]
        if len(matches) != 1:
            continue
        edges, nodes = matches[0]
        vias = [key for node in nodes[1:-1] for key in graph.vias.get(node, ())]
        if any(('track', graph.sections[index].track) in planes for index in edges) or planes.intersection(vias):
            continue
        removed.update(edges)
        plan.removed_vias.extend(identity for _, identity in vias)
    graph.cuts(plan, removed)
