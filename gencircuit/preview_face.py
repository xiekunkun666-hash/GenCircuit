from PySide6.QtCore import Property, Signal, Slot
from PySide6.QtGui import QColor
from PySide6.QtQuick import QQuickPaintedItem

from .editor import Workbench
from .preview import SIDES, draw_face, fit_scale, surface_paths, view_colors
from .preview_camera import zoom_value


class BoardFace(QQuickPaintedItem):
    workbenchChanged = Signal()
    optionsChanged = Signal()
    rulerChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAntialiasing(True)
        self.setFillColor(QColor(0, 0, 0, 0))
        self._editor, self._board = None, None
        self._options, self._paths, self._ruler = {}, {}, {}
        self._zoom, self._pan = 1.0, (0.0, 0.0)
        self._scene = None
        for signal in (self.visibleChanged, self.widthChanged, self.heightChanged):
            signal.connect(self.refresh)

    @Property(Workbench, notify=workbenchChanged)
    def workbench(self):
        return self._editor

    @workbench.setter
    def workbench(self, value):
        if value is self._editor:
            return
        if self._editor is not None:
            self._editor.documentChanged.disconnect(self.refresh)
            self._editor.settingsChanged.disconnect(self.refresh)
            self._editor.resetViewport.disconnect(self.fit)
        self._editor = value
        if value is not None:
            value.documentChanged.connect(self.refresh)
            value.settingsChanged.connect(self.refresh)
            value.resetViewport.connect(self.fit)
        self.workbenchChanged.emit()
        self.refresh()

    @Property('QVariantMap', notify=optionsChanged)
    def options(self):
        return self._options

    @options.setter
    def options(self, value):
        if value == self._options:
            return
        if value.get('side', 'top') != self._options.get('side', 'top'):
            self._pan = -self._pan[0], self._pan[1]
        self._options = value
        self.optionsChanged.emit()
        self.refresh()

    @Property('QVariantMap', notify=rulerChanged)
    def rulerViewport(self):
        return self._ruler

    @Slot()
    def fit(self):
        self._zoom, self._pan = 1.0, (0.0, 0.0)
        self.refresh()

    @Slot(float, float)
    def panBy(self, dx, dy):
        self._pan = self._pan[0] + dx, self._pan[1] + dy
        self.refresh()

    @Slot(float, float, float)
    def wheelZoom(self, x, y, delta):
        zoom = zoom_value(self._zoom, delta)
        ratio = zoom / self._zoom
        center_x, center_y = x - self.width() / 2, y - self.height() / 2
        self._pan = center_x - (center_x - self._pan[0]) * ratio, center_y - (center_y - self._pan[1]) * ratio
        self._zoom = zoom
        self.refresh()

    def refresh(self):
        if self._editor is None or not self.isVisible() or min(self.width(), self.height()) < 2:
            return
        snapshot = self._editor.preview_board()
        if snapshot is not self._board:
            self._board, self._paths = snapshot, {}
        side = self._options.get('side', 'top')
        if side not in self._paths:
            self._paths[side] = surface_paths(snapshot.surfaces[SIDES.index(side)])
        scale = fit_scale(snapshot.limits, self.width(), self.height()) * self._zoom
        center_x, center_y = snapshot.center
        direction = -1 if side == 'bottom' else 1
        origin = (self.width() / 2 + self._pan[0] - center_x * scale * direction,
                  self.height() / 2 + self._pan[1] - center_y * scale)
        ruler = {'scale': scale / self._editor.display_factor, 'x': origin[0], 'y': origin[1],
                 'xDirection': direction, 'unit': self._editor.displayUnit}
        if ruler != self._ruler:
            self._ruler = ruler
            self.rulerChanged.emit()
        self._scene = (self._paths[side], view_colors(self._options), origin, scale, side, self._options.get('show_silk', True))
        self.update()

    def paint(self, painter):
        if self._scene is not None:
            draw_face(painter, *self._scene)
