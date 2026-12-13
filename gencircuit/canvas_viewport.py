from PySide6.QtCore import Property, QRectF, Signal, Slot

from .canvas_geometry import drawing_origin, fit_bounds, fit_document
from .geometry import snap


class CanvasViewport:
    rulerChanged = Signal()

    def _init_viewport(self):
        self._viewports = {}
        self._fit_sizes = {}
        self._jump_target = None
        self._ruler = {}
        self._direction = 1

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
        if (area := self._table.fit_area()) is not None:
            self._fit_bounds(area, 76, 7.0)
            self.redraw()
            return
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
