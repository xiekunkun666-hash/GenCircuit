"""Legacy import surface for the Qt board preview."""

import math

from PySide6.QtCore import Property, Signal, Slot
from PySide6.QtGui import QColor, QMatrix4x4, QOpenGLContext, QQuaternion, QSurfaceFormat, QVector3D
from PySide6.QtOpenGL import (QOpenGLBuffer, QOpenGLFramebufferObject, QOpenGLFramebufferObjectFormat,
                             QOpenGLShader, QOpenGLShaderProgram, QOpenGLVertexArrayObject)
from PySide6.QtQuick import QQuickFramebufferObject, QQuickOpenGLUtils, QQuickPaintedItem

from .editor import Workbench
from .preview import SIDES, draw_face, fit_scale, surface_paths, view_colors
from .preview_camera import rotation_for, zoom_value
from .preview_face import BoardFace
from .preview_gl import (GL_BLEND, GL_COLOR_BUFFER_BIT, GL_CULL_FACE, GL_DEPTH_BUFFER_BIT, GL_DEPTH_TEST,
                         GL_FLOAT, GL_LESS, GL_SCISSOR_TEST, GL_STENCIL_TEST, GL_TRIANGLES, OrbitRenderer, shader_program)
from .preview_mesh import board_mesh
from .preview_orbit import BoardOrbit
