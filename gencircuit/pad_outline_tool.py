from PySide6.QtCore import QObject, Property, Signal, Slot

from . import library, pad_outline, profile
from .geometry import bend, distance, point_segment_distance, project_point
from .validation import ProjectError, point

DRAW_OUTLINE = 'shapedpad'
EDIT_OUTLINE = 'padoutline'
ANGLES = (45, 90, 0)


class PadOutlineTool(QObject):
    changed = Signal()
    configureRequested = Signal('QVariantMap')
    vertexRequested = Signal(int, float, float)
    infoChanged = Signal()

    def __init__(self, parent, controller):
        super().__init__(parent)
        self.controller = controller
        self.angle = 0
        self.error = ''
        self.reset()

    def reset(self):
        self.sections = []
        self.pending = None
        self.selected = None
        self.drag = None
        self.vertex_source = None

    @Property(str, notify=infoChanged)
    def cornerLabel(self):
        return f'{ANGLES[self.angle]}°' if ANGLES[self.angle] else '任意角度'

    @Property(str, notify=infoChanged)
    def errorText(self):
        return self.error

    def inform(self, message, error=False):
        self.error = message if error else ''
        self.infoChanged.emit()
        if message:
            self.controller().outline_notice(message, error)

    @Slot()
    def cycleCorner(self):
        self.angle = (self.angle + 1) % len(ANGLES)
        self.infoChanged.emit()
        self.changed.emit()

    def assembled(self):
        return [vertex for section in self.sections for vertex in section]

    def extension(self, start, end):
        return [*map(tuple, bend(start, end, ANGLES[self.angle])), tuple(end)] if start != end else []

    def add(self, at, snapped, tolerance):
        if self.pending is not None:
            return
        points = self.assembled()
        if len(points) >= 2 and distance(at, points[0]) <= tolerance:
            self.finish()
            return
        segment = self.extension(points[-1], snapped) if points else [snapped]
        if segment:
            if len(points) + len(segment) > pad_outline.MAX_VERTICES:
                self.inform(f'异形焊盘最多 {pad_outline.MAX_VERTICES} 个顶点', True)
                return
            self.sections.append(segment)
            self.changed.emit()

    def back(self):
        if self.sections and self.pending is None:
            self.sections.pop()
            self.changed.emit()

    def finish(self):
        if not self.sections or self.pending is not None:
            return
        points = self.assembled()
        if len(points) > 1:
            points.extend(self.extension(points[-1], points[0]))
        try:
            draft = pad_outline.centered(points)
        except ProjectError as error:
            self.inform(str(error), True)
            return
        self.pending = self.controller().outline_seed(draft)
        self.inform('')
        self.changed.emit()
        self.configureRequested.emit(self.pending)

    @Slot()
    def discardPlacement(self):
        if self.pending is not None:
            self.reset()
            self.changed.emit()

    @Slot('QVariantMap', result=bool)
    def place(self, options):
        if self.pending is None or self.controller().tool != DRAW_OUTLINE:
            return False
        try:
            side = options['side']
            at = point((float(options['x']), float(options['y'])), '焊盘中心')
            drill = float(options['drill']) if side == 'all' else 0
            if side == 'all' and drill <= 0:
                raise ProjectError('多层异形焊盘需要设置孔宽')
            geometry = library.validate_pad({**{key: self.pending[key] for key in ('outline', 'shape')}, 'number': options['number'].strip(),
                                            'at': at, 'side': 'F.Cu' if side == 'all' else side,
                                            'drill': drill, 'slot': float(options['slot'] or '0') if drill else 0,
                                            'rotation': float(options['rotation']), 'locked': options['locked'],
                                            **{key: float(options[key]) for key in ('mask', 'paste') if options[key].strip()}})
            settings = {key: options[key] for key in ('connection', 'netMode', 'net') if key in options}
            return self.controller().outline_place(self.pending.get('id', ''), geometry, settings)
        except (ProjectError, TypeError, KeyError, ValueError) as error:
            self.inform(str(error) if isinstance(error, ProjectError) else '请填写有效的焊盘编号和数字', True)
            return False

    def record(self):
        return self.controller().outline_record() if self.controller().tool == EDIT_OUTLINE else None

    def vertices(self, item):
        pad = library.make_pad(item)
        return pad.core_points(pad.at)

    @staticmethod
    def nearest(vertices, at, tolerance):
        index = min(range(len(vertices)), key=lambda rank: distance(at, vertices[rank]))
        return index if distance(at, vertices[index]) <= tolerance else None

    def press_vertex(self, at, tolerance):
        item = self.record()
        self.selected = self.nearest(self.vertices(item), at, tolerance) if item is not None else None
        self.drag = None
        self.changed.emit()
        return self.selected is not None

    def preview_vertex(self, at):
        self.drag = at if self.selected is not None else None

    def release_vertex(self):
        at, self.drag = self.drag, None
        if at is not None:
            self.set_vertex(self.selected, at)

    def set_vertex(self, index, at):
        item = self.record()
        if item is None or index is None:
            return False
        vertices = list(self.vertices(item))
        if not 0 <= index < len(vertices):
            return False
        if tuple(at) == tuple(round(value, 6) for value in vertices[index]):
            return True
        outline = list(item['outline'])
        outline[index] = pad_outline.local_points([at], item['at'], item.get('rotation', 0))[0]
        return self.commit_outline(item, outline)

    def commit_outline(self, item, outline):
        try:
            changed = library.validate_pad({key: outline if key == 'outline' else item[key]
                                            for key in (*library.PAD_GEOMETRY, *library.PAD_EXTRAS) if key in item})
            if self.controller().outline_update(item, changed):
                self.inform('')
                self.changed.emit()
                return True
        except ProjectError as error:
            self.inform(str(error), True)
        return False

    def double(self, at, tolerance):
        item = self.record()
        if item is None:
            return
        vertices = list(self.vertices(item))
        self.drag = None
        index = self.nearest(vertices, at, tolerance)
        if index is not None:
            self.selected = index
            self.vertex_source = item
            self.inform('')
            self.changed.emit()
            self.vertexRequested.emit(index, *(round(value, 6) for value in vertices[index]))
            return
        edges = profile.edges(vertices)
        index = min(range(len(edges)), key=lambda rank: point_segment_distance(at, *edges[rank]))
        if point_segment_distance(at, *edges[index]) <= tolerance:
            local = pad_outline.local_points([project_point(at, *edges[index])], item['at'], item.get('rotation', 0))[0]
            outline = [*item['outline'][:index + 1], local, *item['outline'][index + 1:]]
            self.selected = index + 1
            if not self.commit_outline(item, outline):
                self.selected = None

    @Slot(int, str, str, result=bool)
    def editVertex(self, index, at_x, at_y):
        try:
            if self.vertex_source is None or self.record() != self.vertex_source:
                raise ProjectError('已切换或修改焊盘，请重新选取顶点')
            at = point((float(at_x), float(at_y)), '顶点坐标')
            return self.set_vertex(index, at)
        except (ProjectError, TypeError, ValueError) as error:
            self.inform(str(error) if isinstance(error, ProjectError) else '请输入有效的顶点坐标', True)
            return False

    @Slot()
    def deleteVertex(self):
        item, index = self.record(), self.selected
        if item is not None and index is not None and index < len(item['outline']):
            self.selected = None
            if not self.commit_outline(item, [*item['outline'][:index], *item['outline'][index + 1:]]):
                self.selected = index

    def overlay(self, tool, cursor):
        if tool == DRAW_OUTLINE and self.sections:
            points = self.assembled()
            cursor_points = self.extension(points[-1], cursor) if cursor is not None and not self.pending else []
            if self.pending is not None:
                points = list(library.make_pad(self.pending).core_points(self.pending['at']))
            return (points, cursor_points, bool(self.pending), self.pending and self.pending['at'], None)
        if tool == EDIT_OUTLINE and (item := self.record()) is not None:
            points = list(self.vertices(item))
            if self.drag is not None and self.selected is not None and self.selected < len(points):
                points[self.selected] = self.drag
            return (points, [], True, item['at'], self.selected)
        return None
