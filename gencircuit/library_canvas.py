from PySide6.QtCore import Property, QRectF, Signal, Slot
from PySide6.QtGui import QColor, QPainter
from PySide6.QtQuick import QQuickPaintedItem

from . import board, library, paint, profile
from .geometry import distance, point_segment_distance, snap
from .library_editor import LibraryEditor, TERMINALS, translate


class LibraryCanvas(QQuickPaintedItem):
    editorChanged = Signal()
    rulerChanged = Signal()
    pointerChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setRenderTarget(QQuickPaintedItem.RenderTarget.FramebufferObject)
        self.setOpaquePainting(True)
        self.setAntialiasing(True)
        self._controller = None
        self._frames = {}
        self._tool_key = None
        self._ruler = {}
        self._pointer = ''
        self._cursor = self._anchor = self._press = self._shift = None
        self.snapshot = None
        self.widthChanged.connect(self.redraw)
        self.heightChanged.connect(self.redraw)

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

    @Property('QVariantMap', notify=rulerChanged)
    def rulerViewport(self):
        return self._ruler

    @Property(str, notify=pointerChanged)
    def coordinates(self):
        return self._pointer

    def frame(self):
        return self._frames[self.editor.active]

    def origin(self):
        scale, center_x, center_y = self.frame()
        return self.width() / 2 - center_x * scale, self.height() / 2 - center_y * scale

    def world(self, at):
        origin_x, origin_y = self.origin()
        scale = self.frame()[0]
        return (at[0] - origin_x) / scale, (at[1] - origin_y) / scale

    def screen(self, at):
        origin_x, origin_y = self.origin()
        scale = self.frame()[0]
        return origin_x + at[0] * scale, origin_y + at[1] * scale

    def set_fit(self):
        entry = self.editor.entry()
        pcb = self.editor.kind == 'footprint'
        bounds = [library.graphic_bounds(graphic) for graphic in entry['graphics']]
        if pcb:
            bounds.extend(library.make_pad(item).bounds(item['at']) for item in entry['pads'])
        else:
            for item in entry['pins']:
                pin = library.Pin(**item)
                bounds.append(profile.edge_bounds(pin.at, pin.end))
        default_span = 12 if pcb else 120
        left, top, right, bottom = library.extent(bounds, (-default_span, -default_span, default_span, default_span))
        minimum = 2 if pcb else 30
        scale = min(self.width() * 0.76 / max(minimum, right - left), self.height() * 0.72 / max(minimum, bottom - top), 90 if pcb else 4.5)
        self._frames[self.editor.active] = scale, (left + right) / 2, (top + bottom) / 2

    @Slot()
    def fit(self):
        if self.editor and self.editor.active and min(self.width(), self.height()) > 40:
            self.set_fit()
            self.redraw()

    @Slot(float, float)
    def center(self, x, y):
        if self.editor and self.editor.active in self._frames:
            self._frames[self.editor.active] = self.frame()[0], x, y
            self.redraw()

    @Slot(float, float, float)
    def wheelZoom(self, x, y, delta):
        if not self.editor or self.editor.active not in self._frames:
            return
        pcb = self.editor.kind == 'footprint'
        minimum, maximum = (0.4, 360) if pcb else (0.08, 14)
        scale = max(minimum, min(maximum, self.frame()[0] * 1.2 ** max(-8, min(8, delta / 120))))
        world_x, world_y = self.world((x, y))
        self._frames[self.editor.active] = scale, world_x - (x - self.width() / 2) / scale, world_y - (y - self.height() / 2) / scale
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
                close = board.hit_pad(at, terminal['at'], library.make_pad(terminal), margin)
            else:
                pin = library.Pin(**terminal)
                close = point_segment_distance(at, pin.at, pin.end) <= margin
            if close:
                return group, terminal['number']
        for graphic in reversed(entry['graphics']):
            tolerance = max(margin, graphic['width'] / 2)
            if graphic['type'] == 'circle':
                close = abs(distance(at, graphic['center']) - graphic['radius']) <= tolerance
            elif graphic['type'] == 'rect':
                outline = profile.vertices(profile.rectangle(profile.edge_bounds(graphic['start'], graphic['end'])))
                close = any(point_segment_distance(at, start, end) <= tolerance for start, end in profile.edges(outline))
            else:
                close = point_segment_distance(at, graphic['start'], graphic['end']) <= tolerance
            if close:
                return 'graphics', graphic['id']
        return None

    @Slot(float, float, int)
    def press(self, x, y, button):
        if not self.editor or self.editor.active not in self._frames:
            return
        self._cursor = x, y
        tool = self.editor.tool
        at = self.world(self._cursor)
        if button == 4 or (button == 1 and tool == 'pan'):
            self._press = ('pan', button, self._cursor, self.frame())
        elif button == 2:
            self.cancel()
        elif button == 1:
            if tool == 'select':
                target = self.pick(at)
                self.editor.select(target)
                self._press = ('drag', button, self._cursor, target) if target else None
            elif tool in ('pin', 'pad'):
                self.editor.add_terminal(snap(at, self.editor.grid))
            elif tool in library.GRAPHICS:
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
                self._frames[self.editor.active] = scale, center_x - (x - start[0]) / scale, center_y - (y - start[1]) / scale
            elif distance(self._cursor, start) >= 4:
                scale = self.frame()[0]
                self._shift = snap(((x - start[0]) / scale, (y - start[1]) / scale), self.editor.grid)
            else:
                self._shift = None
        self.redraw()

    @Slot(float, float, int)
    def release(self, x, y, button):
        if self._press is not None and self._press[1] == button:
            self.move(x, y)
            kind, _, _, value = self._press
            shift = self._shift
            self._press = self._shift = None
            if kind == 'drag' and shift and any(shift):
                self.editor.move_object(value, shift)
            self.redraw()

    @Slot()
    def leave(self):
        if self._press is None:
            self._cursor = None
            self.redraw()

    @Slot()
    def releaseGrab(self):
        self._press = self._shift = None
        self.redraw()

    @Slot()
    def cancel(self):
        if self._anchor is not None:
            self._anchor = None
            self.redraw()
        elif self.editor is not None:
            self.editor.setTool('select')

    @Slot()
    def redraw(self):
        editor = self.editor
        if editor is None or min(self.width(), self.height()) < 40:
            return
        self._frames = {key: frame for key, frame in self._frames.items() if key in editor.open_tabs}
        key = editor.active, editor.tool
        if key != self._tool_key:
            self._anchor = self._press = self._shift = self._cursor = None
            self._tool_key = key
        if not editor.active:
            self.snapshot = None
            return
        if editor.active not in self._frames:
            self.set_fit()
        scale = self.frame()[0]
        origin_x, origin_y = self.origin()
        pcb = editor.kind == 'footprint'
        ruler = {'scale': scale, 'x': origin_x, 'y': origin_y, 'unit': 'mm' if pcb else 'u'}
        if ruler != self._ruler:
            self._ruler = ruler
            self.rulerChanged.emit()
        at = snap(self.world(self._cursor), editor.grid) if self._cursor is not None else (0, 0)
        pointer = f'X {at[0]:g}   Y {at[1]:g} {ruler["unit"]}   ·   {scale:g} px/{ruler["unit"]}'
        if pointer != self._pointer:
            self._pointer = pointer
            self.pointerChanged.emit()
        group = TERMINALS[editor.kind]
        entry = editor.entry()
        graphics = [(self._preview('graphics', graphic, 'id'), editor.selected == ('graphics', graphic['id'])) for graphic in entry['graphics']]
        terminals = [(self._preview(group, item, 'number'), editor.selected == (group, item['number'])) for item in entry[group]]
        if self._cursor is not None:
            if editor.tool in ('pin', 'pad'):
                terminals.append((editor.terminal_draft(at), True))
            elif self._anchor is not None and editor.tool in library.GRAPHICS:
                graphics.append((editor.new_graphic(self._anchor, at), True))
        self.snapshot = {'mode': 'pcb' if pcb else 'schematic', 'scale': scale, 'origin': (origin_x, origin_y),
                         'width': self.width(), 'height': self.height(), 'grid': editor.grid, 'show_grid': editor.grid_visible,
                         'graphics': graphics, 'terminals': terminals, 'cursor': at if self._cursor is not None and editor.tool not in ('select', 'pan') else None}
        self.update()

    def _preview(self, group, item, key):
        if self._shift and self.editor.selected == (group, item[key]):
            return translate(item, self._shift)
        return item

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
                pad = library.make_pad(record)
                paint.draw_pad(painter, pad.at, pad, pixel, selected)
            else:
                paint.draw_custom_pin(painter, library.Pin(**record), paint.SELECT_BLUE if selected else paint.INK, pixel)
        if scene['cursor'] is not None:
            paint.circle(painter, scene['cursor'], 5 * pixel, None, paint.ACCENT if pcb else paint.SELECT_BLUE, pixel)
