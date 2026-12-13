from PySide6.QtGui import QOpenGLContext, QSurfaceFormat, QVector3D
from PySide6.QtOpenGL import (QOpenGLBuffer, QOpenGLFramebufferObject, QOpenGLFramebufferObjectFormat,
                             QOpenGLShader, QOpenGLShaderProgram, QOpenGLVertexArrayObject)
from PySide6.QtQuick import QQuickFramebufferObject, QQuickOpenGLUtils

GL_COLOR_BUFFER_BIT, GL_DEPTH_BUFFER_BIT = 0x4000, 0x0100
GL_DEPTH_TEST, GL_LESS, GL_FLOAT, GL_TRIANGLES = 0x0B71, 0x0201, 0x1406, 4
GL_SCISSOR_TEST, GL_CULL_FACE, GL_BLEND, GL_STENCIL_TEST = 0x0C11, 0x0B44, 0x0BE2, 0x0B90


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
