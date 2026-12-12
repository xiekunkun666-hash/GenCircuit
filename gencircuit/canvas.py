import math

from PySide6.QtCore import QPointF, Property, QRectF, Qt, Signal, Slot
from PySide6.QtGui import QColor, QPainter
from PySide6.QtQuick import QQuickPaintedItem
from shapely.geometry import Point

from . import arrange, arraying, board, bus, fragments, measurement, paint, profile, project, region_layout, schematic, schematic_graphics, selection_area, silk
from .editor import GRAPHIC_TOOLS, MM_PER_MIL, PROFILE_OBJECTS, SHAPE_TOOLS, Workbench
from .geometry import distance, point_segment_distance, project_point, snap, transform
from .library import BUILTIN
from .workspace import BOARD, SHEET


SHIFT = Qt.KeyboardModifier.ShiftModifier.value
CONTROL = Qt.KeyboardModifier.ControlModifier.value
POLYGON_SELECTION = ('polygon', 'polygon-outside', 'fence')


def limits_between(first, second):
    return [min(first[0], second[0]), min(first[1], second[1]), max(first[0], second[0]), max(first[1], second[1])]


def bounds_hit(at, item_at, rotation, limits, padding):
    local = transform((at[0] - item_at[0], at[1] - item_at[1]), (0, 0), (360 - rotation) % 360)
    return limits[0] - padding <= local[0] <= limits[2] + padding and limits[1] - padding <= local[1] <= limits[3] + padding


def hit_path(at, points, radius):
    return any(point_segment_distance(at, first, second) <= radius for first, second in zip(points, points[1:]))


def move_path(points, at):
    offset = (at[0] - points[0][0], at[1] - points[0][1])
    return [transform(point, offset) for point in points]


def bend(start, end, angle):
    delta_x, delta_y = end[0] - start[0], end[1] - start[1]
    if angle == 0 or abs(delta_x) < 1e-6 or abs(delta_y) < 1e-6:
        return []
    if angle == 90:
        elbow = (end[0], start[1]) if abs(delta_x) >= abs(delta_y) else (start[0], end[1])
    elif abs(abs(delta_x) - abs(delta_y)) < 1e-6:
        return []
    elif abs(delta_x) >= abs(delta_y):
        elbow = (end[0] - math.copysign(abs(delta_y), delta_x), start[1])
    else:
        elbow = (start[0], end[1] - math.copysign(abs(delta_x), delta_y))
    return [[round(value, 6) for value in elbow]]


def fit_bounds(bounds, width, height, padding, maximum):
    left, top, right, bottom = bounds
    scale = min(max(80, width - padding) / max(right - left, 0.001),
                max(80, height - padding - 22) / max(bottom - top, 0.001), maximum)
    return (scale, (left + right) / 2, (top + bottom) / 2)


def fit_document(editor, key, width, height):
    mode, identity = key
    if mode == 'schematic':
        bounds = paint.schematic_bounds(editor.pages[identity], editor.catalog, editor.pages)
        return fit_bounds(bounds, width, height, 70, 2.4)
    content = editor.doc['pcb']
    left, top, right, bottom = profile.bounds(content['outline'])
    positions = [at for at, _ in board.pad_positions(content, catalog=editor.catalog).values()]
    positions.extend(point for track in content['tracks'] for point in track['points'])
    positions.extend(via['at'] for via in content['vias'])
    positions.extend(at for item in content['silk_lines'] for at in item['points'])
    for item in content['silk_shapes']:
        shape_left, shape_top, shape_right, shape_bottom = arrange.bounds(mode, 'silkshape', item, editor.catalog, editor.pages)
        positions.extend(((shape_left, shape_top), (shape_right, shape_bottom)))
    for item in content['silk_texts']:
        rect = silk.text_path(item).boundingRect()
        positions.extend(((rect.left(), rect.top()), (rect.right(), rect.bottom())))
    if positions:
        left = min(left, min(at[0] for at in positions))
        top = min(top, min(at[1] for at in positions))
        right = max(right, max(at[0] for at in positions))
        bottom = max(bottom, max(at[1] for at in positions))
    return fit_bounds((left, top, right, bottom), width, height, 86, 48)


def drawing_origin(camera, width, height, direction):
    scale, center_x, center_y = camera
    return width / 2 - center_x * scale * direction, height / 2 - center_y * scale


def ruler_for(editor, mode, scale, origin, direction):
    unit = editor.units if mode == 'pcb' else ''
    return {'scale': scale * MM_PER_MIL if unit == 'mil' else scale, 'x': origin[0], 'y': origin[1],
            'unit': unit, 'xDirection': direction}


class DesignCanvas(QQuickPaintedItem):
    workbenchChanged = Signal()
    rulerChanged = Signal()
    measurementChanged = Signal()
    measurementOptionsChanged = Signal()
    measurementAnchorsChanged = Signal()
    arrayPickChanged = Signal()
    arrayPointPicked = Signal(str, float, float)
    arraySourceInvalidated = Signal()
    regionChanged = Signal()
    transferChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._editor = None
        self.setRenderTarget(QQuickPaintedItem.RenderTarget.FramebufferObject)
        self.setOpaquePainting(True)
        self.setAntialiasing(True)
        self._viewports = {}
        self._fit_sizes = {}
        self._jump_target = None
        self._key = None
        self._cursor = None
        self._press = None
        self._drag = {}
        self._shape_drag = None
        self._draft = []
        self._offset_drag = None
        self._copy_drag = None
        self._bus_start = None
        self._entry_draft = None
        self._fanout_context = None
        self._fanout_ghosts = ()
        self._route_net = None
        self._route_layer = None
        self._fill = None
        self._fill_paths = {}
        self._measure = measurement.Session()
        self._measure_view = {'stage': 0, 'count': 0, 'result': {}, 'display': {}, 'conversion': ''}
        self._measure_anchors = []
        self._measure_geometry = None
        self._measure_index = None
        self._array_base = None
        self._array_preview = None
        self._array_geometry = None
        self._array_pick = ''
        self._region_base = self._region_bounds = self._region_preview = None
        self._region_spacing = ''
        self._region_info = {}
        self._transfer_info = {}
        self._ruler = {}
        self._direction = 1
        self.snapshot = None
        self.widthChanged.connect(self.redraw)
        self.heightChanged.connect(self.redraw)

    def paint(self, painter):
        if self.snapshot is not None:
            paint.draw(painter, self.snapshot)

    @Property(Workbench, notify=workbenchChanged)
    def workbench(self):
        return self._editor

    @workbench.setter
    def workbench(self, value):
        if value is self._editor:
            return
        self._editor = value
        if value is not None:
            value.documentChanged.connect(self.document_changed)
            value.settingsChanged.connect(self.settings_changed)
            value.selectionChanged.connect(self.selection_changed)
            value.fitRequested.connect(self.fit)
            value.centerRequested.connect(self.center)
            value.resetViewport.connect(self.reset)
        self.workbenchChanged.emit()
        self.settings_changed()

    def document_changed(self):
        valid = {('pcb', ''), *(('schematic', sheet['id']) for sheet in self._editor.sheets)}
        self._viewports = {key: frame for key, frame in self._viewports.items() if key in valid}
        self._fit_sizes = {key: size for key, size in self._fit_sizes.items() if key in valid}
        self._check_array_source()
        self._check_region_source()
        self.redraw()

    def selection_changed(self):
        self._check_array_source()
        self._check_region_source()
        self.redraw()

    def settings_changed(self):
        if not self._editor:
            return
        tool = self._editor.tool
        option = self._editor.active_shape_kind if tool in PROFILE_OBJECTS else None
        if tool in ('silkline', 'silkshape'):
            option = (option, self._editor.silk_layer)
        key = (self._editor.view_key(), tool, option, self._editor.selection_mode)
        if key != self._key or (self._route_layer and self._route_layer != self._editor.active_layer):
            if self._key and self._key[1] == 'measure' and tool != 'measure':
                self._measure.settle()
            self._clear()
            self._key = key
        direction = -1 if self._editor.view == 'pcb' and self._editor.boardFlipped else 1
        if direction != self._direction:
            self._reset_press()
            self._direction = direction
        self.redraw()

    def _reset_press(self):
        self._press, self._drag = None, {}
        self._shape_drag = None
        self._offset_drag = self._copy_drag = None

    def _clear(self):
        self._reset_press()
        self._draft = []
        self._route_net, self._route_layer = None, None
        self._bus_start = self._entry_draft = None
        self._clear_array()
        self._clear_region()

    def reset(self):
        self._clear()
        self._measure.clear()
        self._viewports.clear()
        self._fit_sizes.clear()
        self._jump_target = None
        self.redraw()

    def viewport(self):
        return self._viewports[self._editor.view_key()]

    @Property('QVariantMap', notify=rulerChanged)
    def rulerViewport(self):
        return self._ruler

    def offset(self):
        return drawing_origin(self.viewport(), self.width(), self.height(), self._direction)

    def world(self, at):
        offset_x, offset_y = self.offset()
        scale = self.viewport()[0]
        return (at[0] - offset_x) / scale * self._direction, (at[1] - offset_y) / scale

    def screen(self, at):
        offset_x, offset_y = self.offset()
        scale = self.viewport()[0]
        return offset_x + at[0] * scale * self._direction, offset_y + at[1] * scale

    def _calculate_fit(self):
        key = self._editor.view_key()
        self._fit_sizes[key] = size = (self.width(), self.height())
        self._viewports[key] = fit_document(self._editor, key, *size)

    def camera_for(self, key, width, height):
        size = width, height
        if key not in self._viewports or self._fit_sizes.get(key, size) != size:
            return fit_document(self._editor, key, width, height)
        return self._viewports[key]

    def _set_camera(self, camera):
        key = self._editor.view_key()
        self._viewports[key] = camera
        self._fit_sizes.pop(key, None)

    def _fit_bounds(self, bounds, padding, maximum):
        self._set_camera(fit_bounds(bounds, self.width(), self.height(), padding, maximum))

    @Slot()
    def fitSelection(self):
        bounds = QRectF()
        for key, area in self._areas():
            if key in self._editor.selection:
                bounds = bounds.united(area.boundingRect())
        if not bounds.isEmpty():
            self._fit_bounds(bounds.getCoords(), 65, 120 if self._editor.view == 'pcb' else 4.0)
            self.redraw()

    @Slot()
    def fit(self):
        if self._editor and self.width() >= 80 and self.height() >= 80:
            self._calculate_fit()
            self.redraw()

    @Slot(float, float)
    def center(self, x, y):
        self.jumpTo(x, y, False)

    @Slot(float, float, bool)
    def jumpTo(self, x, y, mark):
        self._jump_target = (self._editor.view_key(), (x, y)) if mark else None
        if self._editor.view_key() not in self._viewports:
            self._calculate_fit()
        self._set_camera((self.viewport()[0], x, y))
        self.redraw()

    @Slot()
    def clearJumpMarker(self):
        if self._jump_target is not None:
            self._jump_target = None
            self.redraw()

    def _snapped(self, at):
        return snap(at, self._editor.grids[self._editor.view])

    def _clear_array(self):
        self._array_base = self._array_preview = self._array_geometry = None
        if self._array_pick:
            self._array_pick = ''
            self.arrayPickChanged.emit()

    def _check_array_source(self):
        if self._array_base is not None:
            document, keys, _ = self._array_base
            if document is not self._editor.doc or keys != self._editor.selection:
                self._clear_array()
                self.arraySourceInvalidated.emit()

    @Property(str, notify=arrayPickChanged)
    def arrayPick(self):
        return self._array_pick

    @Slot(str)
    def pickArrayPoint(self, purpose):
        if self._editor.tool == 'array' and purpose in ('', 'pitch', 'center') and self._array_base is not None:
            self._array_pick = purpose
            self.arrayPickChanged.emit()
            self.redraw()

    @Slot(result='QVariantMap')
    def arrayDefaults(self):
        editor = self._editor
        if editor.tool != 'array' or not editor.canArray:
            return {'error': '请先选择可以复制的对象'}
        sheet = editor.sheet_id if editor.view == 'schematic' else None
        try:
            selected, _, pivot = fragments.array_source(editor.doc, editor.view, editor.selection, sheet, editor.catalog)
        except project.ProjectError as error:
            return {'error': str(error)}
        self._array_base = editor.doc, editor.selection, tuple(pivot)
        grid = editor.grids[editor.view]
        bounds = QRectF()
        for key, area in self._areas():
            if key in selected:
                bounds = bounds.united(area.boundingRect())
                if key[0] == 'part':
                    part = selected[key]
                    for label in paint.symbol_label_bounds(part, editor.catalog.symbols[part['symbol']]):
                        bounds = bounds.united(label)
        pitch = [round(max(3, math.ceil(span / grid) + 2) * grid, 6) for span in (bounds.width(), bounds.height())]
        return {'anchor': list(pivot), 'pitch': pitch, 'linked': any(kind == 'placement' for kind, _ in selected),
                'turn': all(kind != 'block' for kind, _ in selected), 'count': len(selected)}

    @Slot('QVariantMap', result='QVariantMap')
    def previewArray(self, options):
        editor = self._editor
        self._array_preview = self._array_geometry = None
        self._check_array_source()
        if editor.tool != 'array' or self._array_base is None:
            self.redraw()
            return {'error': '选择或工程已变化，请重新打开阵列'}
        pattern_data = dict(options)
        for key in ('rows', 'columns', 'count', 'rotation'):
            value = pattern_data.get(key)
            if type(value) is float and value.is_integer():
                pattern_data[key] = int(value)
        operation = editor.selection_operation('array', objects=editor.selection, pattern=pattern_data)
        try:
            pattern = arraying.plan(pattern_data, self._array_base[2])
            updated = project.apply(editor.doc, [operation])
        except project.ProjectError as error:
            self.redraw()
            return {'error': str(error)}
        sheet = editor.sheet_id if editor.view == 'schematic' else None
        self._array_preview = operation, fragments.added_preview(editor.doc, updated, editor.view, sheet, editor.catalog)
        self._array_geometry = pattern
        self.redraw()
        return {'groups': len(pattern.copies), 'objects': len(self._array_preview[1][4]), 'radius': round(pattern.radius, 6)}

    @Slot(result=bool)
    def applyArray(self):
        self._check_array_source()
        if self._editor.tool == 'array' and self._array_preview is not None:
            operation, preview = self._array_preview
            return self._editor.select_added(operation, f'已阵列生成 {len(preview[4])} 个对象')
        return False

    @Slot()
    def fitArray(self):
        if self._array_preview is None or self._array_base is None:
            return
        fragment, _, catalog, pages, _ = self._array_preview[1]
        if fragment['view'] == 'schematic':
            bounds = paint.schematic_bounds(fragment['root'], catalog, pages)
            extent = QRectF(bounds[0], bounds[1], bounds[2] - bounds[0], bounds[3] - bounds[1])
        else:
            extent = QRectF()
            for kind, objects in fragment['objects'].items():
                for item in objects:
                    left, top, right, bottom = arrange.bounds('pcb', kind, item, catalog, pages)
                    extent = extent.united(QRectF(left, top, right - left, bottom - top))
        for key, area in self._areas():
            if key in self._array_base[1]:
                extent = extent.united(area.boundingRect())
        if not extent.isEmpty():
            self._fit_bounds(extent.getCoords(), 90, 70 if self._editor.view == 'pcb' else 4)
            self.redraw()

    def _array_overlay(self, cursor):
        if self._array_base is None:
            return None
        pivot = self._array_base[2]
        guide = self._snapped(cursor) if self._array_pick and self._cursor is not None else None
        pattern = self._array_geometry
        return pivot, guide, pattern.center if pattern else None, pattern.radius if pattern else 0

    def _region_refs(self):
        return tuple(identity for kind, identity in self._editor.selection if kind == 'placement')

    def _set_region_info(self, **fields):
        if fields != self._region_info:
            self._region_info = fields
            self.regionChanged.emit()

    def _clear_region(self):
        self._region_base = self._region_bounds = self._region_preview = None
        self._set_region_info()

    def _check_region_source(self):
        if self._region_base is not None:
            document, refs = self._region_base
            if document is not self._editor.doc or refs != self._region_refs():
                if self._press and self._press[0] == 'region':
                    self._reset_press()
                self._clear_region()
                self._set_region_info(error='选择或工程已变化，请重新打开区域分布')

    @Property('QVariantMap', notify=regionChanged)
    def regionInfo(self):
        return self._region_info

    @Slot(result=str)
    def beginRegion(self):
        self._clear_region()
        refs = self._region_refs()
        if self._editor.tool != 'region' or not 2 <= len(refs) <= region_layout.MAX_PARTS:
            self._set_region_info(error=f'请选择 2–{region_layout.MAX_PARTS} 个 PCB 元件')
            self.redraw()
            return ''
        self._region_base = self._editor.doc, refs
        self._region_spacing = f"{region_layout.default_spacing(self._editor.doc['pcb']):g}"
        self._set_region_info(count=len(refs))
        self.redraw()
        return self._region_spacing

    @Slot(str)
    def previewRegion(self, spacing):
        self._check_region_source()
        if self._editor.tool != 'region' or self._region_base is None:
            return
        self._region_spacing = spacing
        self._region_preview = None
        _, refs = self._region_base
        info = {'count': len(refs)}
        if self._region_bounds is not None:
            editor = self._editor
            left, top, right, bottom = self._region_bounds
            info['size'] = [round(right - left, 6), round(bottom - top, 6)]
            try:
                gap = float(spacing)
            except ValueError:
                info['error'] = '请输入有效的元件间距 (mm)'
            else:
                operation = {'op': 'pcb.place_region', 'refs': list(refs), 'bounds': self._region_bounds,
                             'spacing': gap, 'grid': editor.grids['pcb']}
                try:
                    moves = region_layout.plan(editor.doc['pcb'], operation, editor.catalog)
                except project.ProjectError as error:
                    info['error'] = str(error)
                else:
                    self._region_preview = operation, moves
                    info['ready'] = True
        self._set_region_info(**info)
        self.redraw()

    @Slot(result=bool)
    def applyRegion(self):
        self._check_region_source()
        if (self._editor.tool != 'region' or self._region_preview is None
                or (self._press and self._press[0] == 'region')):
            return False
        operation, moves = self._region_preview
        if self._editor.commit([operation], f'已在区域内摆放 {len(moves)} 个元件'):
            self._editor.setTool('select')
            return True
        return False

    @Property('QVariantMap', notify=measurementOptionsChanged)
    def measurementOptions(self):
        return dict(self._measure.options)

    @Property('QVariantMap', notify=measurementChanged)
    def measurementInfo(self):
        return self._measure_view

    @Property('QVariantList', notify=measurementAnchorsChanged)
    def measurementAnchors(self):
        return self._measure_anchors

    @Slot(str, bool)
    def setMeasurementOption(self, key, enabled):
        session = self._measure
        if key not in session.options or session.options[key] == enabled:
            return
        session.options[key] = enabled
        if key == 'retain' and not enabled:
            session.clear()
        self.measurementOptionsChanged.emit()
        self.redraw()

    @Slot()
    def clearMeasurements(self):
        self._measure.clear()
        self.redraw()

    @Slot(int, int)
    def chooseMeasurementAnchor(self, endpoint, index):
        if self._editor.tool == 'measure' and self._measure.choose(endpoint, index):
            self._log_measurement('测量更新')
            self.redraw()

    def _log_measurement(self, label):
        selected = self._measure.points()
        if len(selected) == 2:
            values = measurement.display(measurement.report(*selected, self._editor.units))
            self._editor._announce(f'{label} · {values["distance"]}   ΔX {values["dx"]}   ΔY {values["dy"]}   ∠ {values["angle"]}')

    def _measurement_candidates(self, at):
        editor = self._editor
        snapped = self._snapped(at)
        if not self._measure.options['preferObjects']:
            return (measurement.Candidate(measurement.coordinate(snapped), '网格点'),)
        current = editor.doc['pcb'], editor.catalog
        if self._measure_geometry is None or any(old is not new for old, new in zip(self._measure_geometry, current)):
            self._measure_index = measurement.SnapIndex(*current)
            self._measure_geometry = current
        return self._measure_index.candidates(at, snapped, min(2.0, 8 / self.viewport()[0]), editor.shown_layers, editor.active_layer)

    def _measurement_overlay(self, active, cursor):
        session = self._measure
        points = session.points() if active else ()
        hover = self._measurement_candidates(cursor)[0] if active and cursor is not None and len(points) < 2 else None
        end = points[1] if len(points) == 2 else hover.at if hover and points else None
        unit = self._editor.units
        result = measurement.report(points[0], end, unit) if end is not None else {}
        readings = measurement.display(result) if result else {}
        conversion = ''
        if result and session.options['showConversion']:
            other = 'mil' if unit == 'mm' else 'mm'
            conversion = measurement.display(measurement.report(points[0], end, other))['distance']
        view = {'stage': len(points), 'count': len(session.history) + int(len(points) == 2), 'result': result,
                'display': readings, 'conversion': conversion}
        if view != self._measure_view:
            self._measure_view = view
            self.measurementChanged.emit()
        anchors = [{'choices': [choice.label for choice in choices], 'index': index}
                   for choices, index in session.picks] if active else []
        if anchors != self._measure_anchors:
            self._measure_anchors = anchors
            self.measurementAnchorsChanged.emit()
        return {'history': tuple(session.history), 'points': points, 'hover': hover.at if hover else None,
                'unit': unit, 'display': readings, 'conversion': conversion, 'show_angle': session.options['showAngle']}

    def _wire_target(self, at, ignored_port=None):
        sheet = self._editor.get_sheet()
        pins = self._editor.schematic_pins()
        margin = min(17, 9 / self.viewport()[0])
        pin = min(pins, key=lambda pin: distance(at, pins[pin]), default=None)
        if pin is not None and distance(at, pins[pin]) <= margin:
            return schematic.pin_anchor(pin), pins[pin], True
        for entry in reversed(sheet['bus_entries']):
            if distance(at, entry['anchor']) <= margin:
                return entry['anchor'], tuple(entry['anchor']), True
        nearest, best = None, margin
        for wire in sheet['wires']:
            points = schematic.wire_points(pins, wire)
            for start, end in zip(points, points[1:]):
                on_line = project_point(at, start, end)
                if (gap := distance(at, on_line)) <= best:
                    step = self._snapped(on_line)
                    nearest = project_point(step, start, end)
                    best = gap
        if nearest is not None:
            position = [round(value, 6) for value in nearest]
            return position, tuple(position), True
        position = self._snapped(at)
        marks = (*sheet['labels'], *sheet['connectors'], *(port for port in sheet['ports'] if port['id'] != ignored_port))
        for label in marks:
            anchor = schematic.anchor_at(pins, label['anchor'])
            if distance(anchor, at) <= margin:
                return label['anchor'], anchor, True
        return list(position), position, False

    def _bus_hit(self, at):
        if hit := bus.nearest(self._editor.get_sheet()['buses'], at, 7 / self.viewport()[0]):
            item, index, position = hit
            start, end = item['points'][index:index + 2]
            tap = project_point(self._snapped(position), start, end)
            return item, index, tuple(round(value, 6) for value in tap)
        return None

    def _wire_path(self, at):
        endpoint, position, terminal = self._wire_target(at)
        hit = None if terminal else self._bus_hit(at)
        entries = self._editor.get_sheet()['bus_entries']
        pins = self._editor.schematic_pins()
        if self._bus_start:
            item, index, tap = self._bus_start
            current = self._editor.item('bus', item['id'])
            if not current or current['points'] != item['points']:
                return [], self._entry_draft, False, None
            if distance(position, tap) < 1e-6 or hit:
                return [], None, False, tap
            entry = bus.wire_entry((current, index, tap), position, entries)
            start = entry['anchor']
            points = [start] if distance(start, position) < 1e-6 else [start, *bend(start, position, 90), endpoint]
            return points, entry, terminal, position if terminal else None
        if self._draft and hit and not self._entry_draft:
            last = schematic.anchor_at(pins, self._draft[-1])
            entry = bus.wire_entry(hit, last, entries)
            position = entry['anchor']
            return self._extend(position, position), entry, True, hit[2]
        if self._draft:
            return self._extend(endpoint, position), self._entry_draft, terminal and not hit, position if terminal else None
        return [], None, False, hit[2] if hit else position if terminal else None

    def _copper_target(self, at):
        pcb, layer = self._editor.doc['pcb'], self._editor.active_layer
        layers = self._editor.copper
        pads, nets = board.pad_positions(pcb, catalog=self._editor.catalog), board.pin_nets(pcb)
        margin = min(1.5, 8 / self.viewport()[0])
        nearby = []
        if self._editor.shown_layers['Pads']:
            for pin, (center, pad) in pads.items():
                separation = distance(at, center)
                if layer in board.pad_layers(pad, layers) and board.hit_pad(at, center, pad, margin):
                    nearby.append((separation, center, nets.get(pin)))
            for via in pcb['vias']:
                separation = distance(at, via['at'])
                if layer in board.via_layers(via, layers) and separation <= max(margin, via['diameter'] / 2):
                    nearby.append((separation, tuple(via['at']), via['net']))
        if not nearby:
            for track in pcb['tracks']:
                if track['layer'] != layer:
                    continue
                for start, end in zip(track['points'], track['points'][1:]):
                    center = project_point(at, start, end)
                    separation = distance(at, center)
                    if separation <= max(margin, track['width'] / 2):
                        nearby.append((separation, project_point(self._snapped(center), start, end), track['net']))
        if nearby:
            _, position, net = min(nearby, key=lambda entry: entry[0])
            return tuple(round(value, 6) for value in position), net, True
        if self._editor.shown_layers['Pours'] and self._editor.shown_layers[layer]:
            point = Point(at)
            for zone in sorted(pcb['pours'], key=lambda item: -item['priority']):
                net = zone['net']
                if zone['layer'] == layer and net is not None and self._route_net in (None, net):
                    for island in self._editor.fill.get(zone['id'], ()):
                        if island.polygon.covers(point):
                            snapped = self._snapped(at)
                            position = snapped if island.polygon.covers(Point(snapped)) else tuple(round(value, 6) for value in at)
                            return position, net, True
        return self._snapped(at), None, False

    def _pick(self, at):
        editor = self._editor
        doc = editor.view_section()
        tolerance = 6 / self.viewport()[0]
        if editor.view == 'schematic':
            pins = editor.schematic_pins(doc)
            if editor.can_pick('noconnect'):
                for mark in doc['no_connects']:
                    pin = (mark['ref'], mark['pin'])
                    if distance(at, pins[pin]) <= max(tolerance, 4):
                        return 'noconnect', editor.object_identity('noconnect', mark)
            if editor.can_pick('connector') and (connector := self._connector_at(doc, pins, at, tolerance)):
                return 'connector', connector['id']
            if editor.can_pick('port') and (port := self._connector_at(doc, pins, at, tolerance, 'ports')):
                return 'port', port['id']
            if editor.can_pick('part'):
                for part in reversed(doc['parts']):
                    if bounds_hit(at, part['at'], part['rotation'], editor.catalog.symbols[part['symbol']].body, tolerance):
                        return 'part', part['ref']
            if editor.can_pick('label'):
                for label in reversed(doc['labels']):
                    origin = schematic.anchor_at(pins, label['anchor'])
                    if bounds_hit(at, origin, 0, (0, -23, max(20, 6.5 * len(label['name'])), -1), tolerance * 0.6):
                        return 'label', label['id']
            if editor.can_pick('text'):
                for item in reversed(doc['texts']):
                    if bounds_hit(at, item['at'], item['rotation'], paint.annotation_limits(item), tolerance / 2):
                        return 'text', item['id']
            if editor.can_pick('busentry'):
                for entry in reversed(doc['bus_entries']):
                    if (distance(at, entry['at']) > tolerance / 2
                            and hit_path(at, (entry['at'], entry['anchor']), tolerance / 2)):
                        return 'busentry', entry['id']
            if editor.can_pick('wire'):
                for wire in reversed(doc['wires']):
                    if hit_path(at, schematic.wire_points(pins, wire), tolerance):
                        return 'wire', wire['id']
            if editor.can_pick('bus') and (hit := self._bus_hit(at)):
                return 'bus', hit[0]['id']
            if editor.can_pick('block'):
                for item in reversed(doc['blocks']):
                    if bounds_hit(at, item['at'], 0, schematic.block_geometry(editor.pages[item['child']])[0], tolerance):
                        return 'block', item['id']
            for key, center in pins.items():
                kind, identity = ('part', key[0]) if len(key) == 2 else ('block', key[1])
                if editor.can_pick(kind) and distance(at, center) <= tolerance:
                    return kind, identity
            if editor.can_pick('graphic'):
                for item in sorted(reversed(doc['graphics']), key=lambda graphic: graphic['type'] == 'image'):
                    if paint.graphic_area(item, tolerance * 0.65).contains(QPointF(*at)):
                        return 'graphic', item['id']
        else:
            active_silk = editor.drawingLayer in board.SILK_LAYERS
            if active_silk and (target := self._pick_silk(doc, at, tolerance)):
                return target
            if editor.shown_layers['Pads'] and editor.can_pick('via'):
                for via in reversed(doc['vias']):
                    if (any(editor.shown_layers[layer] for layer in board.via_layers(via, editor.copper))
                            and distance(at, via['at']) <= max(tolerance, via['diameter'] / 2)):
                        return 'via', via['id']
            if editor.shown_layers['Pads'] and editor.can_pick('placement'):
                for (ref, _), (center, pad) in reversed(list(board.pad_positions(doc, catalog=editor.catalog).items())):
                    if (any(editor.shown_layers[layer] for layer in board.pad_layers(pad, editor.copper))
                            and board.hit_pad(at, center, pad, tolerance)):
                        return 'placement', ref
            if editor.can_pick('placement'):
                for place in reversed(doc['placements']):
                    footprint = editor.catalog.footprints[place['footprint']]
                    body_on = editor.shown_layers['Bodies'] and editor.shown_layers[board.component_layer(place)]
                    silk_on = footprint.graphics and editor.shown_layers[board.component_layer(place, 'SilkS')]
                    if (body_on or silk_on) and bounds_hit(at, (0, 0), 0, board.body_bounds(place, footprint), tolerance):
                        return 'placement', place['ref']
            if editor.can_pick('track'):
                tracks = sorted(doc['tracks'], key=lambda track: track['layer'] != editor.active_layer)
                for track in tracks:
                    if editor.shown_layers[track['layer']] and hit_path(at, track['points'], max(tolerance, track['width'] / 2)):
                        return 'track', track['id']
            if not active_silk and (target := self._pick_silk(doc, at, tolerance)):
                return target
            if editor.shown_layers['Edge.Cuts']:
                candidates = [('cutout', cutout['id'], cutout['shape']) for cutout in reversed(doc['cutouts'])]
                candidates.append(('outline', 'Edge.Cuts', doc['outline']))
                for kind, identity, outline in candidates:
                    if editor.can_pick(kind) and profile.Boundary(outline).boundary_distance(at) <= tolerance:
                        return kind, identity
            if editor.can_pick('keepout'):
                for region in reversed(doc['keepouts']):
                    target = ('keepout', region['id'])
                    if editor.profile_visible(target):
                        boundary = profile.Boundary(region['shape'])
                        if boundary.contains(at) or boundary.boundary_distance(at) <= tolerance:
                            return target
            if doc['pours'] and editor.can_pick('pour'):
                point = Point(at)
                for zone in sorted(doc['pours'], key=lambda item: (item['layer'] != editor.active_layer, -item['priority'])):
                    target = ('pour', zone['id'])
                    if editor.profile_visible(target):
                        if (profile.Boundary(zone['shape']).boundary_distance(at) <= tolerance
                                or any(island.polygon.covers(point) for island in editor.fill[zone['id']])):
                            return target
        return None

    def _pick_silk(self, doc, at, tolerance):
        editor = self._editor
        for layer in sorted(board.SILK_LAYERS, key=lambda key: key != editor.drawingLayer):
            if not editor.shown_layers[layer]:
                continue
            if editor.can_pick('silktext'):
                for item in reversed(doc['silk_texts']):
                    if item['layer'] == layer:
                        rect = silk.text_path(item).boundingRect().adjusted(-tolerance, -tolerance, tolerance, tolerance)
                        if rect.contains(QPointF(*at)):
                            return 'silktext', item['id']
            if editor.can_pick('silkshape'):
                for item in reversed(doc['silk_shapes']):
                    if (item['layer'] == layer and profile.Boundary(item['shape']).boundary_distance(at)
                            <= max(tolerance, item['width'] / 2)):
                        return 'silkshape', item['id']
            if editor.can_pick('silkline'):
                for item in reversed(doc['silk_lines']):
                    if item['layer'] == layer and hit_path(at, item['points'], max(tolerance, item['width'] / 2)):
                        return 'silkline', item['id']
        return None

    @staticmethod
    def _connector_at(sheet, pins, at, tolerance, collection='connectors'):
        return next((mark for mark in reversed(sheet[collection])
                     if bounds_hit(at, schematic.anchor_at(pins, mark['anchor']), mark['rotation'], paint.connector_limits(mark), tolerance / 2)), None)

    @Slot(float, float, result=bool)
    def selectConnectorAt(self, x, y):
        editor = self._editor
        if editor.view != 'schematic' or editor.tool != 'select' or not editor.can_pick('connector'):
            return False
        sheet = editor.get_sheet()
        mark = self._connector_at(sheet, editor.schematic_pins(), self.world((x, y)), 6 / self.viewport()[0])
        if mark is None:
            return False
        editor.select(('connector', mark['id']))
        return True

    @Slot(str, float, float, result=bool)
    def alignToAt(self, mode, x, y):
        target = self._pick(self.world((x, y)))
        if not target or target[0] not in arrange.KINDS[self._editor.view]:
            self._editor._announce('请点击一个可用于对齐的参考对象', True)
            return False
        self._editor.alignSelection(mode, list(target))
        return True

    @Slot(float, float, result=str)
    def schematicContext(self, x, y):
        editor = self._editor
        if editor.tool != 'select' or editor.selection_mode not in ('rect', 'toggle'):
            return ''
        self._cursor = (x, y)
        at = self.world((x, y))
        target = self._pick(at)
        if len(editor.selection) > 1 and target in editor.selection:
            return 'edit'
        if editor.view == 'schematic' and self.selectConnectorAt(x, y):
            return 'connector'
        self._fanout_context = None
        if editor.view == 'schematic' and editor.can_pick('bus') and (hit := self._bus_hit(at)):
            item, index, position = hit
            self._fanout_context = (editor.sheet_id, item['id'], index, position)
            editor.select(('bus', item['id']))
            return 'bus'
        if target:
            editor.select(target)
            return 'block' if target[0] == 'block' else 'edit'
        if editor.canPaste:
            editor.select(None)
            return 'edit'
        return ''

    def _areas(self):
        return selection_area.objects(self._editor, 1 / self.viewport()[0])

    def _select_area(self, outline, *, crossing=False, outside=False, additive=False):
        previous = self._editor.selection if additive else ()
        match = outline.intersects if crossing else outline.contains
        self._editor.select_many([*previous, *(key for key, area in self._areas() if match(area) != outside)])

    @Slot()
    def selectAll(self):
        self._editor.setTool('select')
        self._editor.setSelectionMode('rect')
        self._editor.select_many(key for key, _ in self._areas())

    def _finish_select_path(self, mode):
        if mode == 'fence':
            if len(self._draft) < 2:
                return False
            outline = selection_area.line(self._draft, 4 / self.viewport()[0])
        else:
            if len(self._draft) < 3 or not profile.simple_polygon(self._draft, 1e-6):
                self._editor._announce('请选择至少三个不交叉的顶点', True)
                return False
            outline = paint.trace_path(self._draft)
            outline.closeSubpath()
        self._select_area(outline, crossing=mode == 'fence', outside=mode == 'polygon-outside')
        self._editor.setSelectionMode('rect')
        return True

    @Slot()
    def paste(self):
        if (data := self._editor.read_clipboard()) is not None:
            self._clear()
            self._editor.start_paste(self._paste_preview(data))
            self.redraw()

    @staticmethod
    def _paste_preview(data):
        fragment, catalog, pages = data
        keys = frozenset(key for key, _ in fragments.entries(fragment['root'], 'schematic')) if fragment['view'] == 'schematic' else ()
        return fragment, catalog, pages, keys

    def _paste_offset(self, at):
        origin = self._editor.paste_data[0]['origin']
        position = self._snapped(at)
        return tuple(at - reference for at, reference in zip(position, origin))

    @Slot(result=str)
    def fanoutName(self):
        if self._fanout_context and self._fanout_context[0] == self._editor.sheet_id:
            item = self._editor.item('bus', self._fanout_context[1])
            if item:
                return item['name']
        return ''

    @Slot(str, result='QVariantMap')
    def fanoutOptions(self, name):
        editor = self._editor
        try:
            if not self.fanoutName():
                raise project.ProjectError('请先右键选择一段总线')
            _, identity, segment, _ = self._fanout_context
            item = editor.item('bus', identity)
            indices = bus.members(name)
            used = {entry['member'] for entry in editor.get_sheet()['bus_entries'] if entry['bus'] == identity}
            _, unit_x, unit_y, _ = bus.frame(*item['points'][segment:segment + 2])
            if abs(unit_x) >= abs(unit_y):
                sides = ['下边', '上边']
                orders = ['从左到右', '从右到左']
            else:
                sides = ['左边', '右边'] if unit_y > 0 else ['右边', '左边']
                orders = ['从上到下', '从下到上'] if unit_y > 0 else ['从下到上', '从上到下']
            return {'members': [{'id': index, 'name': label, 'used': index in used} for index, label in indices.items()],
                    'sides': sides, 'orders': orders, 'error': ''}
        except (project.ProjectError, TypeError, ValueError) as error:
            return {'members': [], 'sides': [], 'orders': [], 'error': str(error)}

    def _fanout_operation(self, options):
        if not self.fanoutName():
            raise project.ProjectError('这段总线已经不存在')
        sheet, identity, segment, at = self._fanout_context
        return {**options, 'op': 'bus.fanout', 'sheet': sheet, 'id': identity, 'segment': segment, 'at': at}

    @Slot('QVariantMap', result='QVariantMap')
    def previewFanout(self, options):
        self._fanout_ghosts = ()
        try:
            operation = self._fanout_operation(options)
            editor = self._editor
            updated = project.apply(editor.doc, [operation])
            section = project.find(updated['schematic']['sheets'], 'id', operation['sheet'])
            before = editor.get_sheet()
            names = bus.members(project.find(section['buses'], 'id', operation['id'])['name'])
            new_entries = section['bus_entries'][len(before['bus_entries']):]
            new_wires = section['wires'][len(before['wires']):]
            self._fanout_ghosts = tuple((entry, names[entry['member']], wire['points']) for entry, wire in zip(new_entries, new_wires))
            self.redraw()
            return {'error': '', 'count': len(new_entries), 'branches': [{'at': entry['at'], 'points': wire['points'],
                    'name': names[entry['member']]} for entry, wire in zip(new_entries, new_wires)]}
        except project.ProjectError as error:
            self.redraw()
            return {'error': str(error), 'count': 0, 'branches': []}

    @Slot('QVariantMap', result=bool)
    def applyFanout(self, options):
        try:
            return self._editor.commit([self._fanout_operation(options)], '已扇出总线分支')
        except project.ProjectError as error:
            self._editor._announce(str(error), True)
            return False

    @Slot()
    def clearFanoutPreview(self):
        self._fanout_ghosts = ()
        self.redraw()

    def _make_shape(self, at=None):
        kind = self._editor.active_shape_kind
        if kind == 'polygon':
            points = self._draft + ([at] if at is not None and at != self._draft[-1] else [])
            return {'type': 'polygon', 'points': points}
        first = self._draft[0]
        if kind == 'circle':
            return {'type': 'circle', 'center': first, 'radius': round(distance(first, at), 6)}
        return profile.rectangle(limits_between(first, at))

    def _finish_shape(self, at=None):
        if self._editor.set_profile(self._editor.tool, None, self._make_shape(at)):
            self._clear()
            self.redraw()

    def _extend(self, endpoint, current_at, is_pcb=False):
        start = self._draft[-1]
        if not is_pcb:
            start = schematic.anchor_at(self._editor.schematic_pins(), start)
        if distance(start, current_at) < 1e-6:
            return self._draft
        return self._draft + bend(start, current_at, self._editor.route_angle if is_pcb else 90) + [endpoint]

    def _route_operation(self, points):
        return {'op': 'track.add', 'net': self._route_net, 'layer': self._route_layer,
                'points': points, 'width': self._editor.width_for(self._route_net)}

    def _route_block(self, points):
        keepouts = self._editor.keepouts
        if not keepouts.regions.get('track'):
            return None
        radius = self._editor.width_for(self._route_net) / 2
        for start, end in zip(points, points[1:]):
            shape = board.Copper(('track', ''), self._route_net, (self._route_layer,), tuple(start), tuple(end), radius)
            if (blocked := next(keepouts.copper(shape), None)) is not None:
                return blocked
        return None

    def _graphic(self, points):
        editor = self._editor
        kind = editor.tool.removeprefix('graphic-')
        style = {**editor.graphic_options, 'fill': editor.graphic_options['fill'] if kind in schematic_graphics.CLOSED else None}
        if kind == 'image':
            style = {'data': editor.image_draft[0]}
        return schematic_graphics.normalized({'id': 'Draft', 'type': kind, 'points': points, **style})

    def _image_points(self, at):
        _, width, height = self._editor.image_draft
        span = max(80, min(200, 200 / self.viewport()[0]))
        scale = span / max(width, height)
        return [at, (at[0] + width * scale, at[1] + height * scale)]

    def _finish_graphic(self, points):
        editor = self._editor
        try:
            item = self._graphic(points)
        except project.ProjectError as error:
            editor._announce(str(error), True)
            return False
        identity = project.next_id(editor.get_sheet()['graphics'], 'Graphic')
        name = schematic_graphics.TYPES[item['type']]
        if not editor.commit([{'op': 'graphic.add', **item, 'id': identity}], f'已放置{name}'):
            return False
        self._clear()
        if item['type'] == 'image':
            editor.setTool('select')
        editor.select(('graphic', identity))
        self.redraw()
        return True

    def _graphic_preview(self, snapped):
        editor = self._editor
        kind = editor.tool.removeprefix('graphic-')
        points = self._draft
        if kind == 'image':
            if self._cursor is None or editor.image_draft is None:
                return None, ()
            try:
                return self._graphic(self._image_points(snapped)), ()
            except project.ProjectError:
                return None, ()
        if not points:
            return None, ()
        if self._cursor is not None and (snapped != points[-1] or kind == 'bezier') and len(points) < schematic_graphics.POINT_LIMIT:
            points = [*points, snapped]
        preview_points = points
        guide = ()
        if kind == 'bezier':
            length = 1 + (len(points) - 1) // 3 * 3
            preview_points = points[:length]
            if length < len(points):
                guide = points[length - 1:]
        try:
            return self._graphic(preview_points), guide
        except project.ProjectError:
            return None, points

    @Slot()
    def backPoint(self):
        if self._draft and (self._editor.tool in GRAPHIC_TOOLS or self._editor.selection_mode in POLYGON_SELECTION):
            self._draft.pop()
            self.redraw()

    @Slot()
    def finish(self):
        kind = self._editor.tool
        if kind in ('array', 'region'):
            return
        if kind == 'select' and self._editor.selection_mode in POLYGON_SELECTION:
            self._finish_select_path(self._editor.selection_mode)
            return
        if kind == 'graphic-polyline':
            if len(self._draft) >= 2:
                self._finish_graphic(self._draft)
            return
        if kind == 'graphic-bezier':
            if len(self._draft) >= 4:
                self._finish_graphic(self._draft[:1 + (len(self._draft) - 1) // 3 * 3])
            return
        if kind in PROFILE_OBJECTS:
            if self._editor.active_shape_kind == 'polygon' and self._draft:
                self._finish_shape()
            return
        if len(self._draft) < 2 and not (kind == 'wire' and self._entry_draft):
            return
        if kind == 'wire':
            operations = [{'op': 'busentry.add', **self._entry_draft}] if self._entry_draft else []
            if len(self._draft) >= 2:
                operations.append({'op': 'wire.add', 'points': self._draft})
            done = self._editor.commit(operations, '已放置总线分支' if self._entry_draft else '已画导线')
        elif kind == 'bus':
            done = self._editor.commit([{'op': 'bus.add', 'name': self._editor.bus_name, 'points': self._draft}], '已画总线')
        elif kind == 'route':
            done = self._editor.commit([self._route_operation(self._draft)], '已完成走线')
        elif kind == 'silkline':
            done = self._editor.commit([{'op': 'silkline.add', 'points': self._draft, 'layer': self._editor.silk_layer,
                                         'width': self._editor.silk_width}], '已放置丝印折线')
        else:
            return
        if done:
            self._clear()
            self.redraw()

    @Slot()
    def cancel(self):
        if self._editor.tool == 'array' and self._array_pick:
            self.pickArrayPoint('')
        elif self._editor.tool == 'region':
            self._editor.setTool('select')
        elif self._editor.tool == 'graphic-bezier' and len(self._draft) >= 4:
            self.finish()
        elif self._draft or self._press:
            self._clear()
            self.redraw()
        elif self._editor.tool != 'select':
            self._editor.setTool('select')
        elif self._editor.selection_mode != 'rect':
            self._editor.setSelectionMode('rect')
        else:
            self._editor.select(None)
            self._editor.focusNet('')

    @Slot()
    def insertVia(self):
        editor = self._editor
        if editor.view != 'pcb':
            return
        if editor.tool != 'route' or not self._draft or not self._cursor:
            editor.setTool('via')
            return
        position = self._snapped(self.world(self._cursor))
        points = self._extend(list(position), position, True)
        operations = [self._route_operation(points)] if len(points) >= 2 else []
        operations.append({'op': 'via.add', 'at': position, 'net': self._route_net, 'span': editor.new_via_span()})
        if editor.commit(operations, f'已添加过孔，继续在 {editor.next_layer} 布线'):
            self._draft = [list(position)]
            self._route_layer = editor.next_layer
            editor.setLayer(self._route_layer)
            self.redraw()

    def _click(self, at):
        editor = self._editor
        tool = editor.tool
        if tool == 'measure':
            self._measure.pick(self._measurement_candidates(at))
            self._log_measurement('测量距离')
        elif tool == 'paste' and editor.paste_data:
            operation = editor.selection_operation('paste', fragment=editor.paste_data[0], offset=self._paste_offset(at))
            editor.select_added(operation, '已粘贴对象')
        elif tool == 'transfer' and editor.transfer_data:
            editor.finish_transfer(self._snapped(at))
        elif tool in GRAPHIC_TOOLS:
            point = self._snapped(at)
            kind = tool.removeprefix('graphic-')
            if kind == 'image':
                if editor.image_draft is not None:
                    self._finish_graphic(self._image_points(point))
            elif kind in ('polyline', 'bezier'):
                if (kind != 'polyline' or not self._draft or self._draft[-1] != point) and len(self._draft) < schematic_graphics.POINT_LIMIT:
                    self._draft.append(point)
            else:
                needed = 3 if kind == 'arc' else 2
                if len(self._draft) + 1 == needed:
                    self._finish_graphic([*self._draft, point])
                elif point not in self._draft:
                    self._draft.append(point)
        elif tool == 'part':
            editor.commit([{'op': 'part.add', 'symbol': editor.symbol_key, 'at': self._snapped(at),
                            'rotation': editor.place_rotation}], '已放置元件')
        elif tool == 'wire':
            if not self._draft:
                endpoint, _, terminal = self._wire_target(at)
                self._bus_start = None if terminal else self._bus_hit(at)
                self._draft = [self._bus_start[2] if self._bus_start else endpoint]
            else:
                points, entry, terminal, _ = self._wire_path(at)
                if points:
                    self._draft, self._entry_draft, self._bus_start = points, entry, None
                    if terminal:
                        self.finish()
        elif tool == 'bus':
            position = self._snapped(at)
            if not self._draft or (position != self._draft[-1] and len(self._draft) <= 510):
                self._draft = self._extend(position, position) if self._draft else [position]
        elif tool == 'label':
            endpoint, _, _ = self._wire_target(at)
            editor.commit([{'op': 'label.add', 'name': editor.label_text, 'anchor': endpoint}], f'已放置标签 {editor.label_text}')
        elif tool == 'connector':
            endpoint, _, _ = self._wire_target(at)
            editor.commit([{'op': 'connector.add', 'name': editor.connector_name, 'anchor': endpoint,
                            'direction': editor.connector_direction, 'rotation': editor.connector_rotation}], '已放置跨页连接标识')
        elif tool == 'port':
            endpoint, _, _ = self._wire_target(at)
            editor.place_port(endpoint)
        elif tool == 'block':
            editor.place_block(self._snapped(at))
        elif tool == 'noconnect':
            endpoint, _, _ = self._wire_target(at)
            if isinstance(endpoint, dict) and 'pin' in endpoint:
                ref, pin = endpoint['pin']
                editor.commit([{'op': 'noconnect.set', 'ref': ref, 'pin': pin, 'enabled': True}], f'已标记非连接 {ref}.{pin}')
            else:
                editor._announce('非连接标识只能放在引脚端点上', True)
        elif tool == 'text':
            editor.commit([{'op': 'text.add', 'text': editor.text_value, 'at': self._snapped(at),
                            'size': editor.text_size, 'rotation': editor.text_rotation}], '已放置文本')
        elif tool == 'silkline':
            position = self._snapped(at)
            if not self._draft or position != self._draft[-1]:
                if len(self._draft) < 512:
                    self._draft.append(position)
                else:
                    editor._announce('已到 512 个顶点，按 Enter 结束折线', True)
        elif tool == 'silktext':
            editor.commit([{'op': 'silktext.add', **self._silk_text(self._snapped(at))}], '已放置丝印文本')
        elif tool == 'route':
            if not editor.shown_layers[editor.active_layer]:
                editor.setLayer(editor.active_layer)
            position, net, terminal = self._copper_target(at)
            if not self._draft:
                if net is None or net not in {item['name'] for item in editor.doc['pcb']['nets']}:
                    editor._announce('请从带网络的焊盘或走线开始；刚改完原理图要先更新 PCB', True)
                    return
                self._route_net, self._route_layer, self._draft = net, editor.active_layer, [list(position)]
                editor._announce(f'正在布线：{net} · {editor.active_layer} · {editor.width_for(net):g} mm')
            elif terminal and net != self._route_net:
                editor._announce('目标不属于当前网络；请改选焊盘', True)
            else:
                draft = self._extend(list(position), position, True)
                if blocked := self._route_block(draft):
                    editor._announce(f'走线碰到禁止区域 {blocked}，请绕开', True)
                    return
                self._draft = draft
                if terminal:
                    self.finish()
        elif tool == 'via':
            position, net, _ = self._copper_target(at)
            if net is None:
                editor._announce('请点一个带网络的焊盘或走线，或在走线时按 V', True)
            else:
                editor.commit([{'op': 'via.add', 'at': position, 'net': net, 'span': editor.new_via_span()}], '已放置过孔')
        elif tool in PROFILE_OBJECTS:
            position = self._snapped(at)
            if not self._draft:
                self._draft = [position]
            elif editor.active_shape_kind != 'polygon':
                self._finish_shape(position)
            elif len(self._draft) >= 3 and (position == self._draft[0] or distance(at, self._draft[0]) * self.viewport()[0] < 9):
                self._finish_shape()
            elif position not in self._draft:
                self._draft = [*self._draft, position]
            else:
                editor._announce('顶点不能重复，请选另一个位置', True)

    def _resize_graphic(self, item, index, at, keep_ratio):
        handles = paint.graphic_handles(item)
        if item['type'] not in ('rect', 'ellipse', 'image'):
            points = list(handles)
            points[index] = at
        else:
            opposite = handles[(index + 2) % 4]
            if keep_ratio and item['type'] == 'image':
                left, top, right, bottom = schematic_graphics.limits(item['points'])
                span_x, span_y = right - left, bottom - top
                delta_x, delta_y = at[0] - opposite[0], at[1] - opposite[1]
                factor = max(abs(delta_x) / span_x, abs(delta_y) / span_y)
                at = (opposite[0] + math.copysign(span_x * factor, delta_x),
                      opposite[1] + math.copysign(span_y * factor, delta_y))
            points = [opposite, at]
        return schematic_graphics.normalized({**item, 'points': points})

    @Slot(float, float, int)
    @Slot(float, float, int, int)
    def press(self, x, y, button, modifiers=0):
        self._cursor = (x, y)
        editor = self._editor
        if button == 2:
            if ((editor.tool == 'graphic-polyline' and len(self._draft) >= 2)
                    or (editor.tool == 'select' and editor.selection_mode in POLYGON_SELECTION and self._draft)):
                self.finish()
            else:
                self.cancel()
        elif button == 4 or (button == 1 and editor.tool == 'pan'):
            self._press = ('pan', self._cursor, self.viewport())
        elif button == 1 and editor.tool == 'array':
            if self._array_pick:
                self._press = ('array-point', self._cursor)
        elif button == 1 and editor.tool == 'region':
            if self._region_base is not None:
                self._region_bounds = self._region_preview = None
                self._press = ('region', self._cursor, self._snapped(self.world(self._cursor)))
                self._set_region_info(count=len(self._region_base[1]))
        elif button == 1 and editor.tool == 'select':
            at = self.world(self._cursor)
            mode = editor.selection_mode
            if mode in POLYGON_SELECTION:
                if len(self._draft) < 128 and (not self._draft or self._draft[-1] != at):
                    self._draft.append(at)
                self.redraw()
                return
            selected = editor.selected
            if mode == 'rect' and selected and selected[0] == 'graphic' and editor.can_pick('graphic') and not modifiers & CONTROL:
                item = editor.item(*selected)
                points = paint.graphic_handles(item)
                index = min(range(len(points)), key=lambda rank: distance(at, points[rank]))
                if distance(at, points[index]) * self.viewport()[0] <= 8:
                    self._press = ('graphic-vertex', self._cursor, selected, index, item)
                    return
            target = self._pick(at) if mode not in ('inside', 'outside', 'zoom') else None
            if (mode == 'toggle' or modifiers & SHIFT) and target:
                editor.toggle_selection(target)
                self.redraw()
                return
            if modifiers & CONTROL and target:
                keys = editor.selection if target in editor.selection else (target,)
                if fragments.copyable(editor.view, (key for key in keys if key[0] != 'outline')):
                    self._press = ('drag-copy', self._cursor, target, keys)
                else:
                    editor.toggle_selection(target)
                self.redraw()
                return
            if (mode == 'rect' and selected and selected[0] in SHAPE_TOOLS and editor.can_pick(selected[0])
                    and not editor.profile_locked(selected) and editor.profile_visible(selected)
                    and (outline := editor.profile_item(selected)) is not None and outline['type'] == 'polygon'):
                index = min(range(len(outline['points'])), key=lambda item: distance(at, outline['points'][item]))
                if distance(at, outline['points'][index]) * self.viewport()[0] <= 8:
                    self._press = ('shape-vertex', self._cursor, selected, index, outline)
                    return
            if mode == 'rect' and selected and selected[0] == 'silkline' and editor.can_pick('silkline'):
                item = editor.item(*selected)
                index = min(range(len(item['points'])), key=lambda item_index: distance(at, item['points'][item_index]))
                if editor.shown_layers[item['layer']] and distance(at, item['points'][index]) * self.viewport()[0] <= 8:
                    self._press = ('shape-vertex', self._cursor, selected, index, item)
                    return
            if target is None:
                self._press = ('marquee', self._cursor, bool(modifiers & (SHIFT | CONTROL)) or mode == 'toggle', mode)
                self.redraw()
                return
            if len(editor.selection) > 1 and target in editor.selection:
                keys = tuple(key for key in editor.selection if key[0] != 'outline')
                if fragments.movable(editor.view, keys):
                    areas = [area for key, area in self._areas() if key in keys]
                    self._press = ('group-move', self._cursor, target, keys, areas)
                    self.redraw()
                    return
            editor.select(target)
            if target[0] in ('graphic', 'track', 'silkshape', 'cutout', 'pour', 'keepout') and not editor.profile_locked(target):
                areas = [area for key, area in self._areas() if key == target]
                self._press = ('group-move', self._cursor, target, (target,), areas)
            if target and target[0] in ('part', 'placement', 'via', 'text', 'silktext', 'silkline', 'block', 'port'):
                item = editor.item(*target)
                if target[0] == 'port':
                    at = schematic.anchor_at(editor.schematic_pins(), item['anchor'])
                else:
                    at = item['points'][0] if target[0] == 'silkline' else item['at']
                self._press = ('drag', self._cursor, target, at, self.world(self._cursor))
        elif button == 1:
            self._press = ('click', self._cursor)
        self.redraw()

    @Slot(float, float)
    @Slot(float, float, int)
    def move(self, x, y, modifiers=0):
        self._cursor = (x, y)
        if self._press and self._press[0] == 'pan':
            _, start, (scale, center_x, center_y) = self._press
            self._set_camera((scale, center_x - (x - start[0]) / scale * self._direction, center_y - (y - start[1]) / scale))
        elif self._press and self._press[0] == 'drag':
            _, start, target, old_at, origin = self._press
            if self._drag or distance(start, self._cursor) > 3:
                at_x, at_y = self.world(self._cursor)
                self._drag = {target[1]: self._snapped((old_at[0] + at_x - origin[0], old_at[1] + at_y - origin[1]))}
        elif self._press and self._press[0] == 'shape-vertex':
            _, start, target, index, outline = self._press
            if self._shape_drag or distance(start, self._cursor) > 3:
                points = list(outline['points'])
                points[index] = self._snapped(self.world(self._cursor))
                self._shape_drag = (target, {**outline, 'points': points})
        elif self._press and self._press[0] == 'graphic-vertex':
            _, start, target, index, item = self._press
            if distance(start, self._cursor) > 3:
                try:
                    changed = self._resize_graphic(item, index, self._snapped(self.world(self._cursor)), bool(modifiers & SHIFT))
                    self._shape_drag = (target, changed)
                except project.ProjectError:
                    self._shape_drag = None
            else:
                self._shape_drag = None
        elif self._press and self._press[0] in ('group-move', 'drag-copy'):
            kind, start, _, keys, *_ = self._press
            if distance(start, self._cursor) > 3:
                first = self.world(start)
                last = self.world(self._cursor)
                self._offset_drag = self._snapped((last[0] - first[0], last[1] - first[1]))
                if kind == 'drag-copy' and self._copy_drag is None:
                    try:
                        fragment = self._editor.capture_selection(keys)
                        self._copy_drag = self._paste_preview((fragment, *fragments.read(fragment)))
                    except project.ProjectError as error:
                        self._reset_press()
                        self._editor._announce(str(error), True)
            else:
                self._offset_drag = None
        self.redraw()

    @Slot(float, float, int)
    @Slot(float, float, int, int)
    def release(self, x, y, button, modifiers=0):
        if button not in (1, 4):
            return
        self.move(x, y, modifiers)
        pressed, drag, shape_drag = self._press, self._drag, self._shape_drag
        offset, copy_drag = self._offset_drag, self._copy_drag
        self._reset_press()
        editor = self._editor
        if pressed and pressed[0] == 'drag' and drag:
            kind, identity = pressed[2]
            if kind == 'silkline':
                points = move_path(self._editor.item(kind, identity)['points'], drag[identity])
                self._editor.commit([{'op': 'silkline.update', 'id': identity, 'points': points}], '已移动丝印折线')
            elif kind == 'port':
                anchor, _, _ = self._wire_target(drag[identity], ignored_port=identity)
                self._editor.commit([{'op': 'port.update', 'id': identity, 'anchor': anchor}], '已移动网络端口')
            else:
                operation, field = {'part': ('part.update', 'ref'), 'placement': ('pcb.place', 'ref'),
                                    'via': ('via.update', 'id'), 'text': ('text.update', 'id'),
                                    'silktext': ('silktext.update', 'id'), 'block': ('block.update', 'id')}[kind]
                self._editor.commit([{'op': operation, field: identity, 'at': drag[identity]}], '已移动对象')
        elif pressed and pressed[0] == 'shape-vertex' and shape_drag and self._editor.selected == shape_drag[0]:
            target, outline = shape_drag
            if target[0] == 'silkline':
                self._editor.commit([{'op': 'silkline.update', 'id': target[1], 'points': outline['points']}], '已调整丝印顶点')
            else:
                self._editor.set_profile(*target, outline)
        elif pressed and pressed[0] == 'graphic-vertex' and shape_drag and editor.selected == shape_drag[0]:
            target, changed = shape_drag
            editor.commit([{'op': 'graphic.update', 'id': target[1], 'points': changed['points']}], '已调整图形控制点')
        elif pressed and pressed[0] in ('group-move', 'drag-copy'):
            drag_kind, start, target, keys, *_ = pressed
            if offset and any(offset):
                if drag_kind == 'group-move':
                    editor.commit([editor.selection_operation('move', objects=keys, offset=offset)], '已移动对象')
                elif copy_drag is not None:
                    editor.select_added(editor.selection_operation('paste', fragment=copy_drag[0], offset=offset), '已拖动复制')
            elif distance(start, (x, y)) <= 3:
                if drag_kind == 'drag-copy':
                    editor.toggle_selection(target)
                else:
                    editor.select(target)
        elif pressed and pressed[0] == 'marquee':
            _, start, additive, mode = pressed
            if distance(start, (x, y)) > 5:
                bounds = limits_between(self.world(start), self.world((x, y)))
                if mode == 'zoom':
                    self._fit_bounds(bounds, 46, 250 if editor.view == 'pcb' else 10)
                    editor.setSelectionMode('rect')
                else:
                    self._select_area(selection_area.rect(bounds), crossing=x < start[0] and mode in ('rect', 'toggle'),
                                      outside=mode == 'outside', additive=additive)
            elif not additive and mode != 'zoom':
                editor.select(None)
        elif pressed and pressed[0] == 'click':
            self._click(self.world((x, y)))
        elif pressed and pressed[0] == 'array-point' and self._array_pick:
            purpose = self._array_pick
            self.pickArrayPoint('')
            self.arrayPointPicked.emit(purpose, *self._snapped(self.world((x, y))))
        elif pressed and pressed[0] == 'region' and self._region_base is not None and distance(pressed[1], (x, y)) > 4:
            self._region_bounds = limits_between(pressed[2], self._snapped(self.world((x, y))))
            self.previewRegion(self._region_spacing)
        self.redraw()

    @Slot()
    def leave(self):
        self._cursor = None
        self.redraw()

    @Slot()
    def releaseGrab(self):
        self._reset_press()
        self.redraw()

    @Slot(float, float, float)
    def wheelZoom(self, x, y, delta):
        scale = self.viewport()[0]
        world_x, world_y = self.world((x, y))
        minimum, maximum = (0.4, 250) if self._editor.view == 'pcb' else (0.12, 10)
        zoomed = max(minimum, min(maximum, scale * (1.2 ** max(-8, min(8, delta / 120)))))
        self._set_camera((zoomed, world_x - (x - self.width() / 2) / zoomed * self._direction, world_y - (y - self.height() / 2) / zoomed))
        self.redraw()

    @Slot(float)
    def zoom(self, delta):
        self.wheelZoom(self.width() / 2, self.height() / 2, delta)

    def _silk_text(self, at):
        editor = self._editor
        return {'at': at, 'layer': editor.silk_layer, 'text': editor.silk_value, 'size': editor.silk_size, 'rotation': editor.silk_rotation}

    def _silk_preview(self, drag_kind):
        pcb = self._editor.doc['pcb']
        lines = []
        target, preview = self._shape_drag or (None, None)
        for item in pcb['silk_lines']:
            identity = item['id']
            if target == ('silkline', identity):
                item = preview
            elif drag_kind == 'silkline' and identity in self._drag:
                item = {**item, 'points': move_path(item['points'], self._drag[identity])}
            lines.append(item)
        texts = []
        for item in pcb['silk_texts']:
            if drag_kind == 'silktext' and item['id'] in self._drag:
                item = {**item, 'at': self._drag[item['id']]}
            texts.append((item, silk.text_path(item)))
        return lines, texts

    def document_scene(self, key, width, height, camera, direction):
        editor = self._editor
        mode, identity = key
        sheet = identity or editor.sheet_id
        if mode == 'pcb' and editor.fill is not self._fill:
            self._fill = editor.fill
            self._fill_paths = paint.pour_paths(editor.doc['pcb']['pours'], self._fill)
        return {'doc': editor.doc, 'sheet': editor.pages[sheet], 'mode': mode, 'width': width, 'height': height,
                'catalog': editor.catalog, 'pages': editor.pages, 'scale': camera[0], 'x_direction': direction,
                'origin': drawing_origin(camera, width, height, direction), 'grid': editor.grids[mode], 'show_grid': editor.grid_visible,
                'layers': dict(editor.shown_layers), 'copper': editor.copper, 'active_layer': editor.active_layer,
                'airwires': editor.airwires, 'junctions': editor.junctions[sheet], 'highlighted_net': editor.highlighted_net,
                'net_membership': editor.net_membership[sheet], 'net_pins': next((net['pins'] for net in editor.nets if net['name'] == editor.highlighted_net), ()),
                'fill_paths': self._fill_paths, 'filled_ids': self._fill, 'silk_width': editor.silk_width, 'drawing_layer': editor.drawingLayer}

    @Property('QVariantMap', notify=transferChanged)
    def transferInfo(self):
        return self._transfer_info

    @Slot()
    def redraw(self):
        editor = self._editor
        if editor is None or min(self.width(), self.height()) < 40:
            return
        mode, tool = editor.view, editor.tool
        key = editor.view_key()
        size = self.width(), self.height()
        if key not in self._viewports or self._fit_sizes.get(key, size) != size:
            self._calculate_fit()
        ruler = ruler_for(editor, mode, self.viewport()[0], self.offset(), self._direction)
        if ruler != self._ruler:
            self._ruler = ruler
            self.rulerChanged.emit()
        cursor = self.world(self._cursor) if self._cursor else self.viewport()[1:]
        snapped = self._snapped(cursor)
        measurements = self._measurement_overlay(tool == 'measure', cursor if self._cursor is not None else None) if mode == 'pcb' else None
        if measurements and measurements['hover'] is not None:
            snapped = measurements['hover']
        editor.write_pointer(snapped, self.viewport()[0] / (12 if mode == 'pcb' else 1))
        draft, target, ghost, label, outline = self._draft, None, None, None, None
        connector, annotation, nc = None, None, None
        port_ghost, bus_ghost, block_ghost, entry_ghosts = None, None, None, []
        silk_ghost = None
        graphic_ghost, graphic_guide, graphic_drag = None, (), {}
        if self._shape_drag and self._shape_drag[0][0] == 'graphic':
            target_key, changed = self._shape_drag
            graphic_drag[target_key[1]] = changed
        marquee, moving, paste_preview, select_path = None, None, None, None
        region_overlay = None
        floating, transfer_info = frozenset(), {}
        if tool == 'paste' and editor.paste_data and self._cursor is not None:
            fragment, catalog, pages, keys = editor.paste_data
            paste_preview = fragment, self._paste_offset(cursor), catalog, pages, keys
        elif tool == 'transfer' and editor.transfer_data:
            placements, error = editor.preview_transfer(snapped)
            transfer_info = {'count': len(editor.transfer_data[1]), 'error': error}
            if placements:
                floating = frozenset(item['ref'] for item in placements)
                paste_preview = {'view': 'pcb', 'objects': {'placement': placements}}, (0, 0), editor.catalog, {}, ()
        elif tool == 'array' and self._array_preview is not None:
            paste_preview = self._array_preview[1]
        elif tool == 'region':
            if self._region_bounds is not None:
                region_overlay = self._region_bounds, bool(self._region_info.get('error'))
            if self._region_preview is not None:
                _, moves = self._region_preview
                moved = [{**editor.item('placement', ref), 'at': at} for ref, at in moves.items()]
                paste_preview = {'view': 'pcb', 'objects': {'placement': moved}}, (0, 0), editor.catalog, {}, ()
        if self._press and self._cursor is not None:
            action, start, *_ = self._press
            if action == 'marquee' and distance(start, self._cursor) > 5:
                mode_name = self._press[3]
                marquee = limits_between(self.world(start), cursor), self._cursor[0] < start[0] or mode_name == 'outside'
            elif action == 'region' and distance(start, self._cursor) > 4:
                region_overlay = limits_between(self._press[2], snapped), False
            elif action == 'group-move' and self._offset_drag and any(self._offset_drag):
                moving = self._press[4], self._offset_drag
            elif action == 'drag-copy' and self._copy_drag and self._offset_drag and any(self._offset_drag):
                fragment, catalog, pages, keys = self._copy_drag
                paste_preview = fragment, self._offset_drag, catalog, pages, keys
        if tool == 'part' and self._cursor is not None:
            glyph = editor.catalog.symbols[editor.symbol_key]
            ghost = {'symbol': editor.symbol_key, 'rotation': editor.place_rotation, 'ref': glyph.prefix + '?', 'value': glyph.value, 'at': snapped}
        elif tool in ('wire', 'label', 'connector', 'port', 'noconnect'):
            pins = editor.schematic_pins()
            if draft and (any(isinstance(entry, dict) and schematic.pin_key(entry) not in pins for entry in draft)
                          or (self._entry_draft and not editor.item('bus', self._entry_draft['bus']))):
                self._clear()
                draft = []
            if tool == 'wire':
                entry = self._entry_draft
                if self._cursor is not None:
                    draft, entry, _, target = self._wire_path(cursor)
                if entry and (item := editor.item('bus', entry['bus'])):
                    name = bus.members(item['name']).get(entry['member'])
                    if name is not None:
                        entry_ghosts.append((entry, name))
            elif self._cursor is not None:
                endpoint, position, terminal = self._wire_target(cursor)
                target = position if terminal else None
                if tool == 'label':
                    label = (position, editor.label_text)
                elif tool == 'connector':
                    connector = (position, {'name': editor.connector_name, 'direction': editor.connector_direction, 'rotation': editor.connector_rotation})
                elif tool == 'port':
                    port_ghost = (position, dict(editor.port_options))
                elif tool == 'noconnect':
                    nc = position if isinstance(endpoint, dict) and 'pin' in endpoint else None
                    target = None
            draft = [schematic.anchor_at(pins, item) for item in draft]
        elif tool == 'bus':
            if draft:
                points = self._extend(snapped, snapped) if self._cursor is not None else draft
                bus_ghost = {'points': points, 'name': editor.bus_name}
            draft = []
        elif tool == 'block' and self._cursor is not None and (source := editor.block_source()):
            block_ghost = {'at': snapped, 'child': source['id']}
        elif tool == 'text' and self._cursor is not None:
            annotation = {'at': snapped, 'text': editor.text_value, 'size': editor.text_size, 'rotation': editor.text_rotation}
        elif tool in GRAPHIC_TOOLS:
            graphic_ghost, graphic_guide = self._graphic_preview(snapped)
            draft = []
        elif tool == 'select' and editor.selection_mode in POLYGON_SELECTION and draft:
            points = [*draft, cursor] if self._cursor is not None else draft
            select_path = points, editor.selection_mode != 'fence'
            draft = []
        elif tool == 'silktext' and self._cursor is not None:
            silk_ghost = silk.text_path(self._silk_text(snapped))
        elif tool == 'silkline' and draft and self._cursor is not None and snapped != draft[-1]:
            draft = [*draft, snapped]
        elif tool in ('route', 'via') and self._cursor is not None:
            position, net, terminal = self._copper_target(cursor)
            target = position if terminal and net else None
            if tool == 'route' and draft:
                draft = self._extend(list(position), position, True)
        elif tool in PROFILE_OBJECTS:
            if draft and self._cursor is not None:
                outline = self._make_shape(snapped)
            elif draft and editor.active_shape_kind == 'polygon':
                outline = self._make_shape()
            draft = []
        drag_kind = self._press[2][0] if self._press and self._press[0] == 'drag' else None
        pin_drag = {}
        if drag_kind in ('part', 'placement'):
            pin_drag = self._drag
        elif drag_kind == 'block':
            pin_drag = {('block', identity): at for identity, at in self._drag.items()}
        silk_display = self._silk_preview(drag_kind) if mode == 'pcb' else ((), ())
        jump_point = self.screen(self._jump_target[1]) if self._jump_target and self._jump_target[0] == key else None
        self.snapshot = {**self.document_scene(key, *size, self.viewport(), self._direction), 'selection': editor.selected,
                         'selections': frozenset(editor.selection), 'marquee': marquee, 'select_path': select_path, 'moving': moving,
                         'paste_preview': paste_preview, 'floating': floating,
                         'graphic_ghost': graphic_ghost, 'graphic_guide': graphic_guide, 'graphic_drag': graphic_drag,
                         'array_overlay': self._array_overlay(cursor) if tool == 'array' else None,
                         'region_overlay': region_overlay, 'jump_point': jump_point,
                         'drag': pin_drag, 'port_drag': self._drag if drag_kind == 'port' else {},
                         'via_drag': self._drag if drag_kind == 'via' else {}, 'text_drag': self._drag if drag_kind == 'text' else {}, 'draft': draft,
                         'target': target, 'ghost': ghost, 'label': label, 'connector_ghost': connector, 'annotation_ghost': annotation,
                         'port_ghost': port_ghost, 'bus_ghost': bus_ghost, 'block_ghost': block_ghost, 'entry_ghosts': entry_ghosts,
                         'fanout_ghosts': self._fanout_ghosts,
                         'nc_ghost': nc, 'outline': outline, 'measurements': measurements,
                         'shape_drag': self._shape_drag, 'route_width': editor.width_for(self._route_net),
                         'route_blocked': tool == 'route' and bool(self._route_block(draft)),
                         'shape_tool': tool, 'silk': silk_display, 'silk_ghost': silk_ghost}
        if transfer_info != self._transfer_info:
            self._transfer_info = transfer_info
            self.transferChanged.emit()
        self.update()


class ReferenceCanvas(QQuickPaintedItem):
    sourceChanged = Signal()
    documentChanged = Signal()
    rulerChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setRenderTarget(QQuickPaintedItem.RenderTarget.FramebufferObject)
        self.setAntialiasing(True)
        self._source, self._document = None, ''
        self._ruler = {}
        self.snapshot = None
        self.widthChanged.connect(self.redraw)
        self.heightChanged.connect(self.redraw)
        self.visibleChanged.connect(self.redraw)

    @Property(DesignCanvas, notify=sourceChanged)
    def source(self):
        return self._source

    @source.setter
    def source(self, value):
        self._source = value
        self.sourceChanged.emit()
        self.redraw()

    @Property(str, notify=documentChanged)
    def document(self):
        return self._document

    @document.setter
    def document(self, value):
        self._document = value
        self.documentChanged.emit()
        self.redraw()

    @Property('QVariantMap', notify=rulerChanged)
    def rulerViewport(self):
        return self._ruler

    def paint(self, painter):
        if self.snapshot is not None:
            paint.draw(painter, self.snapshot)

    @Slot()
    def redraw(self):
        source = self._source
        if source is None or not self.isVisible() or min(self.width(), self.height()) < 40:
            return
        editor = source.workbench
        if editor is None or not self._document:
            return
        if self._document == BOARD:
            key = 'pcb', ''
            silk_data = editor.doc['pcb']['silk_lines'], [(item, silk.text_path(item)) for item in editor.doc['pcb']['silk_texts']]
        elif self._document.startswith(SHEET) and self._document[len(SHEET):] in editor.pages:
            key = 'schematic', self._document[len(SHEET):]
            silk_data = (), ()
        else:
            self.snapshot = None
            self.update()
            return
        direction = -1 if key[0] == 'pcb' and editor.boardFlipped else 1
        size = self.width(), self.height()
        camera = source.camera_for(key, *size)
        scene = source.document_scene(key, *size, camera, direction)
        self.snapshot = {**scene, 'selection': None, 'selections': (), 'target': None, 'shape_drag': None,
                         'drag': {}, 'via_drag': {}, 'outline': None, 'shape_tool': 'select', 'silk': silk_data, 'silk_ghost': None}
        ruler = ruler_for(editor, key[0], camera[0], scene['origin'], direction)
        if ruler != self._ruler:
            self._ruler = ruler
            self.rulerChanged.emit()
        self.update()


class LibraryPreview(QQuickPaintedItem):
    symbolChanged = Signal()
    footprintChanged = Signal()
    templateChanged = Signal()
    workbenchChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._symbol = ''
        self._footprint = ''
        self._template = ''
        self._workbench = None
        self.setAntialiasing(True)

    @Property(Workbench, notify=workbenchChanged)
    def workbench(self):
        return self._workbench

    @workbench.setter
    def workbench(self, value):
        if value is self._workbench:
            return
        if self._workbench is not None:
            self._workbench.documentChanged.disconnect(self.update)
        self._workbench = value
        if value is not None:
            value.documentChanged.connect(self.update)
        self.workbenchChanged.emit()
        self.update()

    @Property(str, notify=templateChanged)
    def template(self):
        return self._template

    @template.setter
    def template(self, value):
        if value != self._template:
            self._template = value
            self.templateChanged.emit()
            self.update()

    @Property(str, notify=symbolChanged)
    def symbol(self):
        return self._symbol

    @symbol.setter
    def symbol(self, value):
        if value != self._symbol:
            self._symbol = value
            self.symbolChanged.emit()
            self.update()

    @Property(str, notify=footprintChanged)
    def footprint(self):
        return self._footprint

    @footprint.setter
    def footprint(self, value):
        if value != self._footprint:
            self._footprint = value
            self.footprintChanged.emit()
            self.update()

    def paint(self, painter):
        is_pcb = bool(self._footprint)
        width, height = self.width(), self.height()
        painter.fillRect(QRectF(0, 0, width, height), QColor(paint.BACKGROUND if is_pcb else paint.SHEET))
        catalog = self._workbench.catalog if self._workbench is not None else BUILTIN
        item = (catalog.footprints.get(self._footprint) if is_pcb else
                catalog.templates.get(self._template) if self._template else catalog.symbols.get(self._symbol))
        if item is None or min(width, height) <= 20:
            return
        left, top, right, bottom = item.body
        limits = [(left, top), (right, bottom)]
        if is_pcb:
            for pad in item.pads:
                outline = pad.bounds(pad.at)
                limits.extend((outline[:2], outline[2:]))
        else:
            limits.extend(pin.at for pin in item.pins)
            if item.drawing == 'led':
                limits.append((0, -24))
        x_values, y_values = zip(*limits)
        scale = min((width - 18) / (max(x_values) - min(x_values)), (height - 18) / (max(y_values) - min(y_values)))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(width / 2, height / 2)
        painter.scale(scale, scale)
        painter.translate(-(min(x_values) + max(x_values)) / 2, -(min(y_values) + max(y_values)) / 2)
        if is_pcb:
            if item.graphics:
                for graphic in item.graphics:
                    paint.draw_graphic(painter, graphic, paint.MUTED, 1 / scale)
            else:
                paint.box(painter, item.body, border=paint.MUTED, width=1 / scale)
            for pad in item.pads:
                paint.draw_pad(painter, pad.at, pad, 1 / scale, show_number=False)
        else:
            paint.draw_symbol(painter, {'rotation': 0, 'ref': '', 'value': ''}, (0, 0), 1 / scale, symbol=item)
