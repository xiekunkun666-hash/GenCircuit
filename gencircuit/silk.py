from functools import lru_cache
import os
import sys

from PySide6.QtCore import QPointF
from PySide6.QtGui import QFont, QGuiApplication, QPainterPath, QTextLayout, QTransform
from shapely import union_all
from shapely.geometry import LineString
from shapely.ops import polygonize

from .validation import ProjectError

RESOLUTION = 100
_application = None


def ensure_gui():
    global _application
    app = QGuiApplication.instance()
    if app is None:
        if sys.platform.startswith('linux') and not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
            os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        _application = QGuiApplication([sys.argv[0]])
    elif not isinstance(app, QGuiApplication):
        raise ProjectError('导出丝印文字需要 Qt GUI 字体环境')


@lru_cache(maxsize=256)
def glyph_path(value):
    ensure_gui()
    font = QFont('Segoe UI')
    font.setStyleHint(QFont.StyleHint.SansSerif)
    font.setWeight(QFont.Weight.DemiBold)
    font.setPixelSize(160)
    layout = QTextLayout(value, font)
    layout.beginLayout()
    line = layout.createLine()
    if line.isValid():
        line.setLineWidth(100000)
    layout.endLayout()
    path = QPainterPath()
    path.addText(QPointF(0, 0), font, value)
    missing = path.isEmpty() or any(0 in run.glyphIndexes() for run in layout.glyphRuns())
    return path, missing


def text_path(item, for_export=False):
    path, missing = glyph_path(item['text'])
    if missing and for_export:
        raise ProjectError(f'丝印 {item["id"]} 里的文字缺少字体字形，请换文字或安装对应字体')
    bounds = path.boundingRect()
    if not bounds.height():
        return QPainterPath()
    size = item['size'] / bounds.height()
    transform = QTransform().translate(*item['at']).rotate(item['rotation'])
    transform.scale(-size if item['layer'] == 'B.SilkS' else size, size)
    transform.translate(-bounds.left(), -bounds.bottom())
    return transform.map(path)


def text_regions(item, for_export=True):
    path = text_path(item, for_export=for_export)
    outline = []
    for ring in path.toSubpathPolygons(QTransform.fromScale(RESOLUTION, RESOLUTION)):
        points = [(at.x() / RESOLUTION, at.y() / RESOLUTION) for at in ring]
        if len(set(points)) >= 3:
            outline.append(LineString(points if points[0] == points[-1] else [*points, points[0]]))
    for region in polygonize(union_all(outline, grid_size=1e-6)):
        inside = region.representative_point()
        if path.contains(QPointF(inside.x, inside.y)):
            yield region
