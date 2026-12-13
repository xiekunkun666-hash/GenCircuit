import math

from PySide6.QtCore import Property, Signal, Slot
from PySide6.QtGui import QMatrix4x4, QQuaternion, QVector3D
from PySide6.QtQuick import QQuickFramebufferObject

from .editor import Workbench
from .preview import view_colors
from .preview_camera import rotation_for, zoom_value
from .preview_gl import OrbitRenderer
from .preview_mesh import board_mesh


class BoardOrbit(QQuickFramebufferObject):
    workbenchChanged = Signal()
    optionsChanged = Signal()
    cameraChanged = Signal()
    renderFailed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMirrorVertically(True)
        self._editor, self._board = None, None
        self._options, self._meshes = {}, {}
        self._view, self._rotation = 'iso', rotation_for('iso')
        self._zoom, self._pan = 1.0, (0.0, 0.0)
        self._fit_size = (1.0, 1.0)
        self._renderer = None
        self.render_state = None
        for signal in (self.visibleChanged, self.widthChanged, self.heightChanged):
            signal.connect(self.refresh)

    def createRenderer(self):
        self._renderer = OrbitRenderer()
        return self._renderer

    @Property(Workbench, notify=workbenchChanged)
    def workbench(self):
        return self._editor

    @workbench.setter
    def workbench(self, value):
        if value is self._editor:
            return
        if self._editor is not None:
            self._editor.documentChanged.disconnect(self.refresh)
            self._editor.resetViewport.disconnect(self.reset)
        self._editor = value
        if value is not None:
            value.documentChanged.connect(self.refresh)
            value.resetViewport.connect(self.reset)
        self.workbenchChanged.emit()
        self.refresh()

    @Property('QVariantMap', notify=optionsChanged)
    def options(self):
        return self._options

    @options.setter
    def options(self, value):
        if value == self._options:
            return
        gap_changed = self._options.get('gap', 0) != value.get('gap', 0)
        self._options = value
        self.optionsChanged.emit()
        if gap_changed:
            self.fit()
        else:
            self.refresh()

    @Property(str, notify=cameraChanged)
    def viewName(self):
        return self._view

    @Slot(str)
    def setView(self, name):
        self._view, self._rotation = name, rotation_for(name)
        self.cameraChanged.emit()
        self.fit()

    @Slot()
    def reset(self):
        self.setView('iso')

    def _measure(self):
        left, top, right, bottom = self._board.limits
        gap = self._options.get('gap', 0)
        half_z = self._board.thickness / 2 + gap * (len(self._board.copper_planes) - 1)
        projected = [self._rotation.rotatedVector(QVector3D(x * (right - left) / 2, y * (bottom - top) / 2, z * half_z))
                     for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
        self._fit_size = (2 * max(abs(point.x()) for point in projected), 2 * max(abs(point.y()) for point in projected))

    @Slot()
    def fit(self):
        if self._board is not None:
            self._measure()
        self._zoom, self._pan = 1.0, (0.0, 0.0)
        self.refresh()

    @Slot(float, float)
    def orbitBy(self, dx, dy):
        twist = QQuaternion.fromAxisAndAngle(0, 1, 0, dx * 0.48) * QQuaternion.fromAxisAndAngle(1, 0, 0, dy * 0.48)
        self._rotation = (twist * self._rotation).normalized()
        if self._view != 'free':
            self._view = 'free'
            self.cameraChanged.emit()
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
        width, height = self.width(), self.height()
        if self._editor is None or not self.isVisible() or min(width, height) < 2:
            return
        snapshot = self._editor.preview_board()
        if snapshot is not self._board:
            self._board, self._meshes = snapshot, {}
            self._measure()
        gap = float(self._options.get('gap', 0))
        spread = gap > 0
        if spread not in self._meshes:
            self._meshes[spread] = board_mesh(snapshot, spread)
        scale = max(self._fit_size[0] / width, self._fit_size[1] / height) / (0.79 * self._zoom)
        left, top, right, bottom = snapshot.limits
        depth = math.hypot(right - left, bottom - top, snapshot.thickness + 2 * gap * len(snapshot.copper_planes)) + 1
        projection = QMatrix4x4()
        projection.ortho(-width * scale / 2, width * scale / 2, -height * scale / 2, height * scale / 2, -depth, depth)
        projection.translate(self._pan[0] * scale, -self._pan[1] * scale, 0)
        rotation = QMatrix4x4()
        rotation.rotate(self._rotation)
        colors = {name: QVector3D(color.redF(), color.greenF(), color.blueF()) for name, color in view_colors(self._options).items()}
        self.render_state = (self._meshes[spread], projection, rotation, colors, gap,
                             self._options.get('show_mask', True), self._options.get('show_silk', True))
        self.update()
