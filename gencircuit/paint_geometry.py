from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainterPath, QPainterPathStroker, QPolygonF, QTransform

from .geometry import transform


def area_rect(limits):
    left, top, right, bottom = limits
    return QRectF(left, top, right - left, bottom - top)


def stroke_area(outline, width):
    stroker = QPainterPathStroker()
    stroker.setWidth(width)
    stroker.setCapStyle(Qt.PenCapStyle.RoundCap)
    stroker.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return stroker.createStroke(outline)


def trace_path(points):
    outline = QPainterPath()
    if points:
        outline.moveTo(*points[0])
        for at in points[1:]:
            outline.lineTo(*at)
    return outline


def rotated_corners(limits, at, rotation):
    left, top, right, bottom = limits
    return [transform((x_coord, y_coord), at, rotation) for x_coord in (left, right) for y_coord in (top, bottom)]


def pad_path(at, pad):
    path = QPainterPath()
    if pad.outline:
        path.addPolygon(QPolygonF([QPointF(*point) for point in pad.core_points(at)]))
        path.closeSubpath()
        return path
    width, height = pad.size
    rect = QRectF(-width / 2, -height / 2, width, height)
    if pad.shape == 'circle':
        path.addEllipse(rect)
    elif pad.radius:
        path.addRoundedRect(rect, pad.radius, pad.radius, Qt.SizeMode.AbsoluteSize)
    else:
        path.addRect(rect)
    return QTransform().translate(*at).rotate(pad.rotation).map(path)


def profile_path(outline):
    contour = QPainterPath()
    kind = outline['type']
    if kind == 'rect':
        left, top, right, bottom = outline['bounds']
        contour.addRect(QRectF(left, top, right - left, bottom - top))
    elif kind == 'circle':
        contour.addEllipse(QPointF(*outline['center']), outline['radius'], outline['radius'])
    else:
        contour.addPolygon(QPolygonF([QPointF(*at) for at in outline['points']]))
        if len(outline['points']) >= 3:
            contour.closeSubpath()
    return contour
