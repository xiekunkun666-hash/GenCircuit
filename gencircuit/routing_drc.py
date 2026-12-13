from shapely.geometry import Point, box
from shapely.strtree import STRtree

from . import board, network_marks, profile
from .routing_geometry import TOLERANCE, track_shapes
from .validation import ProjectError


class CopperCheck:
    def __init__(self, layout, catalog):
        self.layout, self.catalog = layout, catalog
        self.rules = board.CopperRules(layout)
        self.stack = board.copper_layers(layout)
        self.tracks = {track['id']: track for track in layout['tracks']}
        self.totals = network_marks.lengths(layout)
        self.edge = profile.Boundary(layout['outline'])
        self.cutouts = [(item['id'], profile.Boundary(item['shape'])) for item in layout['cutouts']]
        self.keepouts = board.Keepouts(layout, catalog)
        self.shapes = list(board.copper_shapes(layout, catalog))
        self.index = STRtree([box(*shape.limits) for shape in self.shapes])

    def neighbors(self, bounds, gap=0):
        left, top, right, bottom = bounds
        return (self.shapes[index] for index in self.index.query(box(left - gap, top - gap, right + gap, bottom + gap)))

    def terminal(self, at, net, layer):
        probe = Point(at)
        return any(shape.net == net and layer in shape.layers and shape.core.distance(probe) <= shape.radius + TOLERANCE
                   for shape in self.neighbors((*at, *at), TOLERANCE))

    def contacts(self, shape):
        return (other for other in self.neighbors(shape.limits, TOLERANCE)
                if other.key != shape.key and other.net == shape.net and set(shape.layers) & set(other.layers)
                and shape.distance_to(other) <= TOLERANCE)

    def fixed_problem(self, shape):
        edge_gap = self.rules.default['edge_clearance']
        if shape.inside_gap(self.edge) + TOLERANCE < edge_gap:
            return f'{shape.net} 超出板框或离板边太近', None, 0
        for identity, boundary in self.cutouts:
            if shape.outside_gap(boundary) + TOLERANCE < edge_gap:
                return f'{shape.net} 离挖槽 {identity} 太近', boundary.bounds, edge_gap
        for identity, boundary in self.keepouts.for_layers(shape.key[0], shape.layers):
            if profile.bounds_overlap(shape.limits, boundary.bounds) and shape.outside_gap(boundary) <= profile.EPS:
                return f'{shape.net} 碰到禁止区域 {identity}', boundary.bounds, 0
        return None

    def via_shape(self, via, index):
        at = tuple(via['at'])
        return board.Copper(('via', f'@{index}'), via['net'], board.via_layers(via, self.stack), at, at,
                            via['diameter'] / 2, via['drill'])

    def verify(self, plan):
        shapes, replaced = [], {('track', track['id']) for track in plan.tracks if 'id' in track}
        updated_shapes = {}
        for index, track in enumerate(plan.tracks):
            key = ('track', track.get('id', f'@{index}'))
            if not self.rules.minimum_width(track['net']) <= track['width'] <= self.rules.maximum_width():
                raise ProjectError(f'{track["net"]} 的线宽超出设计规则')
            segments = track_shapes(track, key)
            owner = ('track', plan.attachments.get(index, key[1]))
            updated_shapes.setdefault(owner, []).extend(segments)
            shapes.extend(segments)
        for index, via in enumerate(plan.vias):
            at = tuple(via['at'])
            shapes.append(board.Copper(('via', f'@{index}'), via['net'], board.via_layers(via, self.stack), at, at,
                                       via['diameter'] / 2, via['drill']))
        extent = max(self.rules.maximum_clearance, plan.pair_gap) + TOLERANCE
        new_index = STRtree([box(*shape.limits) for shape in shapes])
        for index, shape in enumerate(shapes):
            if problem := self.fixed_problem(shape):
                raise ProjectError(problem[0])
            if plan.mode != 'ignore':
                for other in self.neighbors(shape.limits, extent):
                    if other.key not in replaced and (problem := self.gap_problem(shape, other)):
                        raise ProjectError(problem[0])
            left, top, right, bottom = shape.limits
            for neighbor in new_index.query(box(left - extent, top - extent, right + extent, bottom + extent)):
                if neighbor <= index:
                    continue
                other = shapes[neighbor]
                paired = shape.net != other.net and shape.net in plan.pair_nets and other.net in plan.pair_nets
                if (paired or plan.mode != 'ignore') and (problem := self.gap_problem(shape, other, plan.pair_gap if paired else 0)):
                    raise ProjectError(problem[0])
        for original in plan.removals:
            for other in self.contacts(original):
                targets = updated_shapes.get(other.key, (other,))
                if not any(shape.distance_to(target) <= TOLERANCE for shape in updated_shapes[original.key] for target in targets):
                    raise ProjectError(f'走线修改会断开 {other.key[1]}，请避开焊盘、过孔或分支')
        return plan

    def gap_problem(self, first, second, pair_gap=0):
        if first.net == second.net or not set(first.layers) & set(second.layers):
            return None
        minimum = max(self.rules.between(first, second), pair_gap if first.key[0] == second.key[0] == 'track' else 0)
        if first.distance_to(second) + TOLERANCE < minimum:
            label = second.net if second.key[1].startswith('@') else second.key[1]
            return f'{first.net} 与 {label} 的铜间距不足 {minimum:g} mm', second.limits, minimum
        return None
