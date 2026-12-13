from PySide6.QtCore import QObject, QPointF, Property, QRectF, Qt, Signal, Slot
from PySide6.QtGui import QColor, QPainter
from PySide6.QtQuick import QQuickPaintedItem

from . import board, fragments, library, paint, profile
from .geometry import distance, point_segment_distance, snap
from .library_editor import LibraryEditor, TERMINALS
from .pad_outline_tool import DRAW_OUTLINE, EDIT_OUTLINE, PadOutlineTool
from .validation import ProjectError
from .workspace import library_tab


def fit_entry(entry, pcb, width, height, copper):
    bounds = [library.graphic_bounds(graphic) for graphic in entry['graphics']]
    if pcb:
        bounds.extend(board.pad_bounds(item['at'], library.make_pad(item), copper) for item in entry['pads'])
    else:
        for item in entry['pins']:
            pin = library.Pin(**item)
            bounds.append(profile.edge_bounds(pin.at, pin.end))
    span, minimum = (12, 2) if pcb else (120, 30)
    left, top, right, bottom = library.extent(bounds, (-span, -span, span, span))
    scale = min(width * 0.76 / max(minimum, right - left), height * 0.72 / max(minimum, bottom - top), 90 if pcb else 4.5)
    return scale, (left + right) / 2, (top + bottom) / 2


def drawing_origin(frame, width, height):
    scale, center_x, center_y = frame
    return width / 2 - center_x * scale, height / 2 - center_y * scale


class LibraryDrawing(QQuickPaintedItem):
    rulerChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setOpaquePainting(True)
        self.setAntialiasing(True)
        self._ruler = {}
        self.snapshot = None

    @Property('QVariantMap', notify=rulerChanged)
    def rulerViewport(self):
        return self._ruler

    def present(self, kind, frame, grid, show_grid, graphics, terminals, cursor=None, marquee=None, outline_overlay=None,
                *, copper, pad_layer):
        pcb = kind == 'footprint'
        width, height = self.width(), self.height()
        origin = drawing_origin(frame, width, height)
        scale = frame[0]
        ruler = {'scale': scale, 'x': origin[0], 'y': origin[1], 'unit': 'mm' if pcb else 'u'}
        if ruler != self._ruler:
            self._ruler = ruler
            self.rulerChanged.emit()
        self.snapshot = {'mode': 'pcb' if pcb else 'schematic', 'scale': scale, 'origin': origin,
                         'width': width, 'height': height, 'grid': grid, 'show_grid': show_grid,
                         'graphics': graphics, 'terminals': terminals, 'cursor': cursor, 'marquee': marquee,
                         'pad_outline': outline_overlay, 'copper': copper, 'pad_layer': pad_layer}
        self.update()

    def paint(self, painter):
        scene = self.snapshot
        if scene is None:
            return
        pcb = scene['mode'] == 'pcb'
        painter.fillRect(QRectF(0, 0, scene['width'] + 1, scene['height'] + 1), QColor(paint.BACKGROUND if pcb else paint.SHEET))
        if scene['show_grid']:
            paint.draw_grid(painter, scene)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(*scene['origin'])
        painter.scale(scene['scale'], scene['scale'])
        pixel = 1 / scene['scale']
        paint.line(painter, (-12 * pixel, 0), (12 * pixel, 0), '#6792b9', pixel)
        paint.line(painter, (0, -12 * pixel), (0, 12 * pixel), '#6792b9', pixel)
        for graphic, selected in scene['graphics']:
            paint.draw_graphic(painter, graphic, paint.ACCENT if pcb and selected else paint.MUTED if pcb else paint.SELECT_BLUE if selected else paint.INK,
                               pixel, selected)
        for record, selected in scene['terminals']:
            if pcb:
                pad = library.make_pad(record).at_layer(scene['pad_layer'], scene['copper'])
                paint.draw_pad(painter, pad.at, pad, pixel, selected)
            else:
                paint.draw_custom_pin(painter, library.Pin(**record), paint.SELECT_BLUE if selected else paint.INK, pixel)
        if scene['cursor'] is not None:
            paint.circle(painter, scene['cursor'], 5 * pixel, None, paint.ACCENT if pcb else paint.SELECT_BLUE, pixel)
        if scene['pad_outline'] is not None:
            paint.draw_pad_outline(painter, scene['pad_outline'], pixel)
        if scene['marquee'] is not None:
            bounds, crossing = scene['marquee']
            color = paint.ACCENT if pcb else paint.SELECT_BLUE
            shade = QColor(color)
            shade.setAlpha(34)
            area = paint.area_rect(bounds)
            painter.fillRect(area, shade)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(paint.pen(color, pixel, dashed=crossing))
            painter.drawRect(area)


class LibraryCanvas(LibraryDrawing):
    editorChanged = Signal()
    pointerChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._controller = None
        self._pad_outline = PadOutlineTool(self, lambda: self._controller)
        self._pad_outline.changed.connect(self.redraw)
        self._frames = {}
        self._fit_sizes = {}
        self._tool_key = None
        self._pointer = ''
        self._cursor = self._anchor = self._press = self._shift = None
        self.widthChanged.connect(self.redraw)
        self.heightChanged.connect(self.redraw)
        self.visibleChanged.connect(self.redraw)

    @Property(QObject, constant=True)
    def padOutline(self):
        return self._pad_outline

    @Property(LibraryEditor, notify=editorChanged)
    def editor(self):
        return self._controller

    @editor.setter
    def editor(self, controller):
        if controller is self._controller:
            return
        self._controller = controller
        if controller is not None:
            controller.changed.connect(self.redraw)
            controller.fitDrawing.connect(self.fit)
            controller.focusDrawing.connect(self.center)
        self.editorChanged.emit()
        self.redraw()

    @Property(str, notify=pointerChanged)
    def coordinates(self):
        return self._pointer

    def frame(self):
        return self._frames[self.editor.active]

    def origin(self):
        return drawing_origin(self.frame(), self.width(), self.height())

    def world(self, at):
        origin_x, origin_y = self.origin()
        scale = self.frame()[0]
        return (at[0] - origin_x) / scale, (at[1] - origin_y) / scale

    def screen(self, at):
        origin_x, origin_y = self.origin()
        scale = self.frame()[0]
        return origin_x + at[0] * scale, origin_y + at[1] * scale

    def set_fit(self):
        active = self.editor.active
        self._fit_sizes[active] = size = self.width(), self.height()
        self._frames[active] = fit_entry(self.editor.entry(), active[0] == 'footprint', *size, self.editor.editor.copper)

    def camera_for(self, tab, entry, width, height):
        size = width, height
        if tab not in self._frames or self._fit_sizes.get(tab, size) != size:
            return fit_entry(entry, tab[0] == 'footprint', *size, self.editor.editor.copper)
        return self._frames[tab]

    def set_camera(self, frame):
        self._frames[self.editor.active] = frame
        self._fit_sizes.pop(self.editor.active, None)

    @Slot()
    def reset(self):
        self._frames.clear()
        self._fit_sizes.clear()
        self._tool_key = None
        self.redraw()

    @Slot()
    def fit(self):
        if self.editor and self.editor.active and min(self.width(), self.height()) > 40:
            self.set_fit()
            self.redraw()

    @Slot(float, float)
    def center(self, x, y):
        if self.editor and self.editor.active in self._frames:
            self.set_camera((self.frame()[0], x, y))
            self.redraw()

    @Slot(float, float, float)
    def wheelZoom(self, x, y, delta):
        if not self.editor or self.editor.active not in self._frames:
            return
        pcb = self.editor.kind == 'footprint'
        minimum, maximum = (0.4, 360) if pcb else (0.08, 14)
        scale = max(minimum, min(maximum, self.frame()[0] * 1.2 ** max(-8, min(8, delta / 120))))
        world_x, world_y = self.world((x, y))
        self.set_camera((scale, world_x - (x - self.width() / 2) / scale, world_y - (y - self.height() / 2) / scale))
        self.redraw()

    @Slot(float)
    def zoom(self, delta):
        self.wheelZoom(self.width() / 2, self.height() / 2, delta)

    def pick(self, at):
        entry = self.editor.entry()
        group = TERMINALS[self.editor.kind]
        margin = 6 / self.frame()[0]
        for terminal in reversed(entry[group]):
            if group == 'pads':
                pad = library.make_pad(terminal).at_layer(self.editor.pad_layer_for(self.editor.active), self.editor.editor.copper)
                close = board.hit_pad(at, terminal['at'], pad, margin)
            else:
                pin = library.Pin(**terminal)
                close = point_segment_distance(at, pin.at, pin.end) <= margin
            if close:
                return group, terminal['number']
        for graphic in reversed(entry['graphics']):
            record = {**graphic, 'points': library.graphic_points(graphic), 'fill': graphic.get('fill')}
            if paint.graphic_area(record, margin).contains(QPointF(*at)):
                return 'graphics', graphic['id']
        return None

    @Slot(float, float, result=bool)
    def editContext(self, x, y):
        editor = self.editor
        if editor is None or editor.active not in self._frames or editor.tool != 'select':
            return False
        target = self.pick(self.world((x, y)))
        if target not in editor.selection:
            editor.select(target)
        return target is not None or editor.canPaste

    @Slot()
    def paste(self):
        if self.editor is not None:
            self.releaseGrab()
            self.editor.begin_paste()

    @Slot(float, float, int)
    @Slot(float, float, int, int)
    def press(self, x, y, button, modifiers=0):
        if not self.editor or self.editor.active not in self._frames:
            return
        self._cursor = x, y
        tool = self.editor.tool
        at = self.world(self._cursor)
        if button == 4 or (button == 1 and tool == 'pan'):
            self._press = ('pan', button, self._cursor, self.frame())
        elif button == 2:
            if tool == DRAW_OUTLINE and self._pad_outline.sections:
                self.finish()
            else:
                self.cancel()
        elif button == 1:
            if tool == 'select':
                target = self.pick(at)
                additive = bool(modifiers & Qt.KeyboardModifier.ShiftModifier.value)
                if target is None:
                    if not additive:
                        self.editor.select(None)
                    self._press = ('marquee', button, self._cursor, additive)
                elif additive:
                    self.editor.toggle(target)
                else:
                    if target not in self.editor.selection:
                        self.editor.select(target)
                    self._press = ('drag', button, self._cursor, None)
            elif tool == 'paste':
                self.editor.finish_paste(snap(at, self.editor.grid))
            elif tool == DRAW_OUTLINE:
                self._pad_outline.add(at, snap(at, self.editor.grid), 6 / self.frame()[0])
            elif tool == EDIT_OUTLINE:
                if self._pad_outline.press_vertex(at, 8 / self.frame()[0]):
                    self._press = ('pad-vertex', button, self._cursor, None)
            elif tool in ('pin', 'pad'):
                self.editor.add_terminal(snap(at, self.editor.grid))
            elif tool in library.DRAW_GRAPHICS:
                point = snap(at, self.editor.grid)
                if self._anchor is None:
                    self._anchor = point
                elif self.editor.add_graphic(self._anchor, point):
                    self._anchor = None
        self.redraw()

    @Slot(float, float)
    def move(self, x, y):
        self._cursor = x, y
        if self._press is not None:
            kind, _, start, value = self._press
            if kind == 'pan':
                scale, center_x, center_y = value
                self.set_camera((scale, center_x - (x - start[0]) / scale, center_y - (y - start[1]) / scale))
            elif kind == 'pad-vertex':
                self._pad_outline.preview_vertex(snap(self.world(self._cursor), self.editor.grid) if distance(start, self._cursor) > 3 else None)
            elif kind == 'drag' and distance(self._cursor, start) >= 4:
                scale = self.frame()[0]
                self._shift = snap(((x - start[0]) / scale, (y - start[1]) / scale), self.editor.grid)
            else:
                self._shift = None
        self.redraw()

    @Slot(float, float, int)
    def release(self, x, y, button):
        if self._press is not None and self._press[1] == button:
            self.move(x, y)
            kind, _, start, value = self._press
            shift = self._shift
            self._press = self._shift = None
            if kind == 'pad-vertex':
                self._pad_outline.release_vertex()
            elif kind == 'drag' and shift and any(shift):
                self.editor.move_selection(shift)
            elif kind == 'marquee' and distance(self._cursor, start) >= 4:
                self.select_area(profile.edge_bounds(self.world(start), self.world(self._cursor)), x < start[0], value)
            self.redraw()

    @Slot()
    def leave(self):
        if self._press is None:
            self._cursor = None
            self.redraw()

    @Slot()
    def releaseGrab(self):
        self._press = self._shift = None
        self._pad_outline.preview_vertex(None)
        self.redraw()

    @Slot(float, float)
    def editOutlineAt(self, x, y):
        self._press = self._shift = None
        self._pad_outline.double(self.world((x, y)), 8 / self.frame()[0])

    @Slot()
    def finish(self):
        if self.editor.tool == DRAW_OUTLINE:
            self._pad_outline.finish()
        elif self.editor.tool == EDIT_OUTLINE:
            self.editor.togglePadOutline()

    @Slot()
    def backPoint(self):
        if self.editor.tool == DRAW_OUTLINE:
            self._pad_outline.back()

    @Slot()
    def cancel(self):
        if self._anchor is not None:
            self._anchor = None
            self.redraw()
        elif self.editor is not None:
            self.editor.setTool('select')

    def select_area(self, bounds, crossing, additive):
        editor = self.editor
        selected = list(editor.selection) if additive else []
        for (group, key), item in fragments.library_entries(editor.entry(), editor.kind):
            if group == 'graphics':
                limits = library.graphic_bounds(item)
            elif group == 'pins':
                pin = library.Pin(**item)
                limits = profile.edge_bounds(pin.at, pin.end)
            else:
                pad = library.make_pad(item).at_layer(editor.pad_layer_for(editor.active), editor.editor.copper)
                limits = pad.bounds(pad.at)
            if profile.bounds_overlap(bounds, limits) if crossing else (
                    bounds[0] <= limits[0] <= limits[2] <= bounds[2] and bounds[1] <= limits[1] <= limits[3] <= bounds[3]):
                selected.append((group, key))
        editor.select_many(selected)

    @Slot()
    def redraw(self):
        editor = self.editor
        if editor is None:
            return
        opened = editor.open_tabs
        self._frames = {key: frame for key, frame in self._frames.items() if key in opened}
        self._fit_sizes = {key: size for key, size in self._fit_sizes.items() if key in opened}
        key = editor.active, editor.tool
        if key != self._tool_key:
            self._anchor = self._press = self._shift = None
            self._pad_outline.reset()
            if self._tool_key is None or self._tool_key[0] != editor.active:
                self._cursor = None
            self._tool_key = key
        entry = editor.entry()
        if entry is None or min(self.width(), self.height()) < 40 or not self.isVisible():
            self.snapshot = None
            return
        size = self.width(), self.height()
        if editor.active not in self._frames or self._fit_sizes.get(editor.active, size) != size:
            self.set_fit()
        scale = self.frame()[0]
        at = snap(self.world(self._cursor), editor.grid) if self._cursor is not None else snap(self.frame()[1:], editor.grid)
        unit = 'mm' if editor.kind == 'footprint' else 'u'
        pointer = f'X {at[0]:g}   Y {at[1]:g} {unit}   ·   {scale:g} px/{unit}'
        if pointer != self._pointer:
            self._pointer = pointer
            self.pointerChanged.emit()
        group = TERMINALS[editor.kind]
        graphics = [(self._preview('graphics', graphic, 'id'), ('graphics', graphic['id']) in editor.selection) for graphic in entry['graphics']]
        terminals = [(self._preview(group, item, 'number'), (group, item['number']) in editor.selection) for item in entry[group]]
        if editor.tool == 'paste' and editor.paste_data:
            try:
                preview = fragments.translate_library(editor.paste_data, editor.paste_offset(at))
            except ProjectError:
                preview = None
            if preview:
                graphics.extend((item, True) for item in preview['graphics'])
                terminals.extend((item, True) for item in preview[group])
        if self._cursor is not None:
            if editor.tool in ('pin', 'pad'):
                terminals.append((editor.terminal_draft(at), True))
            elif self._anchor is not None and editor.tool in library.DRAW_GRAPHICS:
                graphics.append((editor.new_graphic(self._anchor, at), True))
        cursor = at if (self._cursor is not None or editor.tool == 'paste') and editor.tool not in ('select', 'pan') else None
        marquee = None
        if self._press and self._press[0] == 'marquee' and self._cursor is not None:
            start = self._press[2]
            if distance(start, self._cursor) >= 4:
                marquee = profile.edge_bounds(self.world(start), self.world(self._cursor)), self._cursor[0] < start[0]
        outline = self._pad_outline.overlay(editor.tool, at if self._cursor is not None else None)
        self.present(editor.kind, self.frame(), editor.grid, editor.grid_visible, graphics, terminals, cursor, marquee, outline,
                     copper=editor.editor.copper, pad_layer=editor.pad_layer_for(editor.active))

    def _preview(self, group, item, key):
        if self._shift and (group, item[key]) in self.editor.selection:
            try:
                return fragments.shift_library(item, self._shift)
            except ProjectError:
                pass
        return item


class LibraryReferenceCanvas(LibraryDrawing):
    sourceChanged = Signal()
    documentChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._source, self._document = None, ''
        for signal in (self.widthChanged, self.heightChanged, self.visibleChanged):
            signal.connect(self.redraw)

    @Property(LibraryCanvas, notify=sourceChanged)
    def source(self):
        return self._source

    @source.setter
    def source(self, source):
        self._source = source
        self.sourceChanged.emit()
        self.redraw()

    @Property(str, notify=documentChanged)
    def document(self):
        return self._document

    @document.setter
    def document(self, document):
        self._document = document
        self.documentChanged.emit()
        self.redraw()

    @Slot()
    def redraw(self):
        tab = library_tab(self._document)
        editor = self._source.editor if self._source is not None else None
        if editor is None or tab is None or not self.isVisible() or min(self.width(), self.height()) < 40:
            return
        entry = editor.entry(tab)
        if entry is None:
            self.snapshot = None
            self.update()
            return
        kind = tab[0]
        frame = self._source.camera_for(tab, entry, self.width(), self.height())
        self.present(kind, frame, editor.grid_for(kind), editor.grid_visible, [(item, False) for item in entry['graphics']],
                     [(item, False) for item in entry[TERMINALS[kind]]],
                     copper=editor.editor.copper, pad_layer=editor.pad_layer_for(tab))
