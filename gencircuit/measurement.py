from dataclasses import dataclass
import math

from shapely.geometry import box
from shapely.strtree import STRtree

from . import board, profile
from .geometry import distance, project_point
from .placement import UNITS
from .validation import ProjectError


HISTORY_LIMIT = 64
OPTIONS = {'preferObjects': True, 'retain': False, 'showAngle': True, 'showConversion': False}
NAMES = {'pad': '焊盘', 'via': '过孔', 'track': '走线', 'silkline': '丝印', 'outline': '板框', 'cutout': '挖槽'}


def coordinate(at):
    return tuple(round(value, 6) or 0.0 for value in at)


def report(start, end, unit='mm'):
    if unit not in UNITS:
        raise ProjectError('测量单位必须是 mm 或 mil')
    start, end = coordinate(start), coordinate(end)
    delta_x, delta_y = end[0] - start[0], end[1] - start[1]
    length = math.hypot(delta_x, delta_y)
    return {'start_mm': list(start), 'end_mm': list(end), 'unit': unit,
            'distance': round(length / UNITS[unit], 6), 'dx': round(delta_x / UNITS[unit], 6) or 0.0,
            'dy': round(delta_y / UNITS[unit], 6) or 0.0,
            'angle_deg': (round(math.degrees(math.atan2(delta_y, delta_x)), 6) or 0.0) if length else None}


def format_value(value, unit):
    precision = 4 if unit == 'mm' else 2
    number = f'{round(value, precision) or 0:.{precision}f}'.rstrip('0').rstrip('.')
    return number + ('°' if unit == '°' else f' {unit}')


def display(info):
    return {**{key: format_value(info[key], info['unit']) for key in ('distance', 'dx', 'dy')},
            'angle': format_value(info['angle_deg'], '°') if info['angle_deg'] is not None else '—'}


@dataclass(frozen=True)
class Candidate:
    at: tuple[float, float]
    label: str


def radial(center, at, radius, fallback=(1, 0)):
    length = distance(center, at)
    direction = ((at[0] - center[0]) / length, (at[1] - center[1]) / length) if length else fallback
    return center[0] + radius * direction[0], center[1] + radius * direction[1]


def rect_edge(limits, at):
    return min((project_point(at, start, end) for start, end in profile.edges(profile.vertices(profile.rectangle(limits)))),
               key=lambda candidate: distance(at, candidate))


def profile_targets(layout):
    for kind, identity, shape in [('outline', '', layout['outline']),
                                  *(('cutout', item['id'], item['shape']) for item in layout['cutouts'])]:
        if shape['type'] == 'circle':
            center = tuple(shape['center'])
            yield board.Copper((kind, identity), None, ('Edge.Cuts',), center, center, shape['radius'])
        else:
            for start, end in profile.edges(profile.vertices(shape)):
                yield board.Copper((kind, identity), None, ('Edge.Cuts',), start, end, 0)


def targets(layout, catalog):
    yield from board.copper_shapes(layout, catalog)
    yield from profile_targets(layout)
    for item in layout['silk_lines']:
        for start, end in zip(item['points'], item['points'][1:]):
            yield board.Copper(('silkline', item['id']), None, (item['layer'],), tuple(start), tuple(end), item['width'] / 2)


def target_options(shape, at, margin):
    kind = shape.key[0]
    axis = project_point(at, shape.start, shape.end)
    gap = distance(at, axis)
    if kind in ('outline', 'cutout'):
        edge = radial(axis, at, shape.radius) if shape.radius else axis
        options = [('边缘', edge)]
        if not shape.radius:
            for endpoint in (shape.start, shape.end):
                if distance(at, endpoint) <= margin:
                    options.insert(0, ('顶点', endpoint))
            options[:-1] = sorted(options[:-1], key=lambda entry: distance(at, entry[1]))
        return distance(at, edge), options
    if shape.rectangle is not None:
        left, top, right, bottom = shape.limits
        gap = distance(at, (max(left, min(right, at[0])), max(top, min(bottom, at[1]))))
        edge = rect_edge(shape.limits, at)
    else:
        gap = max(0, gap - shape.radius)
        length = distance(shape.start, shape.end)
        normal = ((shape.start[1] - shape.end[1]) / length, (shape.end[0] - shape.start[0]) / length) if length else (1, 0)
        edge = radial(axis, at, shape.radius, normal)
    if kind in ('pad', 'via'):
        options = [('中心', shape.center), ('铜边', edge)]
    else:
        options = [('中心线', axis), ('边缘', edge)]
        vertices = sorted({shape.start, shape.end}, key=lambda candidate: (distance(at, candidate), candidate))
        options[:0] = [('端点', candidate) for candidate in vertices if distance(at, candidate) <= margin / 2]
    if shape.drill:
        options.append(('孔边', radial(shape.center, at, shape.drill / 2)))
    return gap, options


class SnapIndex:
    def __init__(self, layout, catalog):
        self.targets = tuple(targets(layout, catalog))
        self.index = STRtree([box(*target.limits) for target in self.targets])

    def candidates(self, at, grid_at, margin, shown, active_layer):
        at_x, at_y = at
        nearby = self.index.query(box(at_x - margin, at_y - margin, at_x + margin, at_y + margin))
        matches = []
        for index in nearby:
            target = self.targets[index]
            kind, identity = target.key
            if kind in ('pad', 'via') and not shown['Pads']:
                continue
            layers = [layer for layer in target.layers if shown.get(layer, False)]
            if not layers:
                continue
            gap, locations = target_options(target, at, margin)
            if gap <= margin:
                layer = active_layer if active_layer in layers else layers[0]
                name = f'{NAMES[kind]} {identity}'.rstrip()
                priority = 0 if kind in ('pad', 'via') else 1
                first = (gap, priority, layer != active_layer, distance(at, locations[0][1]), int(index))
                matches.append((first, name, layer, locations))
        choices = []
        for _, name, layer, locations in sorted(matches):
            for description, position in locations:
                choice = Candidate(coordinate(position), f'{name} · {description} · {layer}')
                if choice not in choices:
                    choices.append(choice)
                if len(choices) >= 18:
                    break
            if len(choices) >= 18:
                break
        return (*choices, Candidate(coordinate(grid_at), '网格点'))


class Session:
    def __init__(self):
        self.options = dict(OPTIONS)
        self.picks = []
        self.history = []

    def points(self):
        return tuple(choices[index].at for choices, index in self.picks)

    def settle(self):
        if len(self.picks) == 2 and self.options['retain']:
            self.history = [*self.history[-(HISTORY_LIMIT - 1):], self.points()]
        self.picks.clear()

    def pick(self, choices):
        if len(self.picks) == 2:
            self.settle()
        self.picks.append((choices, 0))

    def choose(self, endpoint, index):
        if 0 <= endpoint < len(self.picks):
            choices, current = self.picks[endpoint]
            if 0 <= index < len(choices) and index != current:
                self.picks[endpoint] = choices, index
                return True
        return False

    def clear(self):
        self.picks.clear()
        self.history.clear()
