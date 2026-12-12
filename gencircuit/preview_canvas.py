import math

from PySide6.QtCore import Property, Signal, Slot
from PySide6.QtGui import QColor, QMatrix4x4, QOpenGLContext, QQuaternion, QSurfaceFormat, QVector3D
from PySide6.QtOpenGL import (QOpenGLBuffer, QOpenGLFramebufferObject, QOpenGLFramebufferObjectFormat,
                             QOpenGLShader, QOpenGLShaderProgram, QOpenGLVertexArrayObject)
from PySide6.QtQuick import QQuickFramebufferObject, QQuickOpenGLUtils, QQuickPaintedItem

from .editor import Workbench
from .preview import SIDES, draw_face, fit_scale, surface_paths, view_colors
from .preview_mesh import board_mesh

GL_COLOR_BUFFER_BIT, GL_DEPTH_BUFFER_BIT = 0x4000, 0x0100
GL_DEPTH_TEST, GL_LESS, GL_FLOAT, GL_TRIANGLES = 0x0B71, 0x0201, 0x1406, 4
GL_SCISSOR_TEST, GL_CULL_FACE, GL_BLEND, GL_STENCIL_TEST = 0x0C11, 0x0B44, 0x0BE2, 0x0B90


def zoom_value(value, delta):
    return max(0.15, min(48.0, value * 1.2 ** max(-8, min(8, delta / 120))))


class BoardFace(QQuickPaintedItem):
    workbenchChanged = Signal()
    optionsChanged = Signal()
    rulerChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setRenderTarget(QQuickPaintedItem.RenderTarget.FramebufferObject)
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


def rotation_for(name):
    if name == 'top':
        return QQuaternion()
    if name == 'bottom':
        return QQuaternion.fromAxisAndAngle(0, 1, 0, 180)
    if name == 'iso':
        return QQuaternion.fromAxisAndAngle(1, 0, 0, -38) * QQuaternion.fromAxisAndAngle(0, 0, 1, -18)
    azimuth = {'front': 0, 'right': -90, 'back': 180, 'left': 90}[name]
    return QQuaternion.fromAxisAndAngle(1, 0, 0, -90) * QQuaternion.fromAxisAndAngle(0, 0, 1, azimuth)


def shader_program(context):
    core = context.format().profile() == QSurfaceFormat.OpenGLContextProfile.CoreProfile
    version = '#version 150\n' if core else ''
    attributes = 'in' if core else 'attribute'
    color_in, color_out = ('in', 'out') if core else ('varying', 'varying')
    precision = 'precision mediump float;\n' if context.isOpenGLES() else ''
    program = QOpenGLShaderProgram()
    vertex = f'''{version}
{attributes} vec3 position;
{attributes} vec3 normal;
uniform mat4 rotation;
uniform mat4 projection;
uniform vec3 layerOffset;
{color_out} float light;
void main() {{
    gl_Position = projection * rotation * vec4(position + layerOffset, 1.0);
    vec3 viewNormal = (rotation * vec4(normal, 0.0)).xyz;
    light = 0.66 + 0.34 * max(dot(viewNormal, normalize(vec3(-0.28, 0.52, 1.0))), 0.0);
}}'''
    output = 'pixel' if core else 'gl_FragColor'
    declaration = 'out vec4 pixel;' if core else ''
    fragment = f'''{version}{precision}
{color_in} float light;
uniform vec3 color;
{declaration}
void main() {{ {output} = vec4(color * light, 1.0); }}'''
    if not (program.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Vertex, vertex)
            and program.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Fragment, fragment)):
        raise RuntimeError(program.log())
    program.bindAttributeLocation('position', 0)
    program.bindAttributeLocation('normal', 1)
    if not program.link():
        raise RuntimeError(program.log())
    return program


class OrbitRenderer(QQuickFramebufferObject.Renderer):
    def __init__(self):
        super().__init__()
        self._state = None
        self._uploaded = None
        self._program = None
        self._failure = None
        self._frame = None
        self._failed = False

    def createFramebufferObject(self, size):
        fmt = QOpenGLFramebufferObjectFormat()
        fmt.setAttachment(QOpenGLFramebufferObject.Attachment.Depth)
        fmt.setSamples(4)
        frame = QOpenGLFramebufferObject(size, fmt)
        if not frame.isValid():
            frame = QOpenGLFramebufferObject(size, QOpenGLFramebufferObject.Attachment.Depth)
        self._frame = frame
        return frame

    def synchronize(self, item):
        self._state = item.render_state
        self._failure = item.renderFailed

    def setup(self, context):
        self._program = shader_program(context)
        self._uniforms = {name: self._program.uniformLocation(name) for name in ('projection', 'rotation', 'layerOffset', 'color')}
        self._buffer = QOpenGLBuffer(QOpenGLBuffer.Type.VertexBuffer)
        if not self._buffer.create():
            raise RuntimeError('不能创建 OpenGL 顶点缓冲区')
        self._vao = QOpenGLVertexArrayObject()
        if not self._vao.create() and context.format().profile() == QSurfaceFormat.OpenGLContextProfile.CoreProfile:
            raise RuntimeError('不能创建 OpenGL 顶点数组')

    def draw(self, context, gl):
        mesh, projection, rotation, colors, gap, show_mask, show_silk = self._state
        if not mesh.vertices:
            return
        if self._program is None:
            self.setup(context)
        if not self._buffer.bind():
            raise RuntimeError('不能绑定 OpenGL 顶点缓冲区')
        if mesh is not self._uploaded:
            self._buffer.allocate(mesh.vertices, len(mesh.vertices))
            self._uploaded = mesh
        vao = self._vao.isCreated()
        if vao:
            self._vao.bind()
        program = self._program
        if not program.bind():
            raise RuntimeError(program.log())
        program.enableAttributeArray(0)
        program.enableAttributeArray(1)
        program.setAttributeBuffer(0, GL_FLOAT, 0, 3, 24)
        program.setAttributeBuffer(1, GL_FLOAT, 12, 3, 24)
        program.setUniformValue(self._uniforms['projection'], projection)
        program.setUniformValue(self._uniforms['rotation'], rotation)
        for batch in mesh.ranges:
            material = batch.material
            if (material == 'legend' and not show_silk) or (material in ('opening', 'pads') and not show_mask):
                continue
            color = colors[material]
            program.setUniformValue(self._uniforms['color'], color)
            program.setUniformValue(self._uniforms['layerOffset'], QVector3D(0, 0, gap * batch.level))
            gl.glDrawArrays(GL_TRIANGLES, batch.first, batch.count)
        program.disableAttributeArray(0)
        program.disableAttributeArray(1)
        program.release()
        if vao:
            self._vao.release()
        self._buffer.release()

    def render(self):
        context = QOpenGLContext.currentContext()
        gl = context.functions()
        gl.initializeOpenGLFunctions()
        try:
            for flag in (GL_SCISSOR_TEST, GL_CULL_FACE, GL_BLEND, GL_STENCIL_TEST):
                gl.glDisable(flag)
            gl.glViewport(0, 0, self._frame.width(), self._frame.height())
            gl.glEnable(GL_DEPTH_TEST)
            gl.glDepthMask(True)
            gl.glDepthFunc(GL_LESS)
            gl.glClearDepthf(1.0)
            gl.glColorMask(True, True, True, True)
            gl.glClearColor(0, 0, 0, 0)
            gl.glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
            if self._state is not None and not self._failed:
                self.draw(context, gl)
        except (RuntimeError, TypeError, ValueError, OverflowError) as error:
            self._failed = True
            if self._failure is not None:
                self._failure.emit(str(error))
        finally:
            QQuickOpenGLUtils.resetOpenGLState()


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
