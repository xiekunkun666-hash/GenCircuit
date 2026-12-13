from functools import lru_cache
import math

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPen, QPolygonF

from .library import SYMBOL_INK

BACKGROUND = '#090c13'
BOARD_BACKGROUND = '#151b27'
SHEET = '#fffefa'
WIRE = '#275ba8'
BUS = '#23447d'
INK = SYMBOL_INK
SHEET_TEXT = '#26457b'
SELECT_BLUE = '#1873f1'
TEXT = '#e5edf7'
MUTED = '#9bb0c7'
ACCENT = '#a2ccff'
EDGE = '#ca91fc'
KEEPOUT = '#e1a96c'
BLOCKED = '#ff8793'
ROUTING_COLORS = ('#73ceff', '#598aff')


def pen(color, width, dashed=False):
    return QPen(QColor(color), width, Qt.PenStyle.DashLine if dashed else Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)


def line(painter, first, second, color, width):
    painter.setPen(pen(color, width))
    painter.drawLine(QPointF(*first), QPointF(*second))


def path(painter, points, color, width, dashed=False):
    if len(points) < 2:
        return
    painter.setPen(pen(color, width, dashed))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPolyline(QPolygonF([QPointF(*point) for point in points]))


def box(painter, limits, fill=None, border=None, width=1.0):
    left, top, right, bottom = limits
    painter.setBrush(QColor(fill) if fill else Qt.BrushStyle.NoBrush)
    painter.setPen(pen(border, width) if border else Qt.PenStyle.NoPen)
    painter.drawRect(QRectF(left, top, right - left, bottom - top))


def circle(painter, at, radius, fill, border=None, width=1.0):
    painter.setBrush(QColor(fill) if fill else Qt.BrushStyle.NoBrush)
    painter.setPen(pen(border, width) if border else Qt.PenStyle.NoPen)
    painter.drawEllipse(QPointF(*at), radius, radius)


def drawing_font(size, bold):
    font = QFont('Segoe UI')
    font.setPixelSize(max(1, int(size * 10)))
    font.setBold(bold)
    return font


@lru_cache(maxsize=1024)
def text_width(value, size, bold=False):
    return QFontMetricsF(drawing_font(size, bold)).horizontalAdvance(value) / 10


def text(painter, at, value, size, color=TEXT, bold=False, alignment=None, x_direction=1):
    painter.save()
    painter.translate(*at)
    painter.scale(0.1 * x_direction, 0.1)
    painter.setFont(drawing_font(size, bold))
    painter.setPen(QColor(color))
    length = painter.fontMetrics().horizontalAdvance(value)
    offset = -length / 2 if alignment == 'center' else (-length if alignment == 'right' else 0)
    painter.drawText(QPointF(offset, 0), value)
    painter.restore()
    return length / 10


def draw_grid(painter, view):
    scale = view['scale']
    origin_x, origin_y = view['origin']
    step = view['grid']
    while step * scale < 6:
        step *= 5
    interval = step * scale
    first_x = math.ceil(-origin_x / interval)
    first_y = math.ceil(-origin_y / interval)
    last_x = math.floor((view['width'] - origin_x) / interval)
    last_y = math.floor((view['height'] - origin_y) / interval)
    if view['mode'] == 'schematic':
        minor, major = [], []
        for index in range(first_x, last_x + 1):
            at = round(origin_x + index * interval)
            (major if index % 5 == 0 else minor).append(QLineF(at, 0, at, view['height']))
        for index in range(first_y, last_y + 1):
            at = round(origin_y + index * interval)
            (major if index % 5 == 0 else minor).append(QLineF(0, at, view['width'], at))
        for lines, color in ((minor, '#f3f1eb'), (major, '#e7e4db')):
            painter.setPen(pen(color, 1))
            if lines:
                painter.drawLines(lines)
        return
    dots, major = [], []
    for grid_x in range(first_x, last_x + 1):
        screen_x = round(origin_x + grid_x * interval)
        for grid_y in range(first_y, last_y + 1):
            entry = QPointF(screen_x, round(origin_y + grid_y * interval))
            (major if grid_x % 5 == grid_y % 5 == 0 else dots).append(entry)
    painter.setPen(pen('#3c4455', 1.1))
    painter.drawPoints(QPolygonF(dots))
    painter.setPen(pen('#626e85', 1.6))
    painter.drawPoints(QPolygonF(major))


def point_handles(painter, points, pixel):
    for point_x, point_y in points:
        radius = pixel * 3.8
        box(painter, (point_x - radius, point_y - radius, point_x + radius, point_y + radius), BACKGROUND, ACCENT, pixel * 1.2)


def handles(painter, outline, pixel):
    if outline['type'] == 'polygon':
        point_handles(painter, outline['points'], pixel)
