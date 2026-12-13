from PySide6.QtCore import Property, QRectF, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtQuick import QQuickPaintedItem

from . import paint
from .editor import Workbench
from .library import BUILTIN


class LibraryPreview(QQuickPaintedItem):
    symbolChanged = Signal()
    footprintChanged = Signal()
    templateChanged = Signal()
    workbenchChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._symbol = ''
        self._footprint = ''
        self._template = ''
        self._workbench = None
        self.setAntialiasing(True)

    @Property(Workbench, notify=workbenchChanged)
    def workbench(self):
        return self._workbench

    @workbench.setter
    def workbench(self, value):
        if value is self._workbench:
            return
        if self._workbench is not None:
            self._workbench.documentChanged.disconnect(self.update)
        self._workbench = value
        if value is not None:
            value.documentChanged.connect(self.update)
        self.workbenchChanged.emit()
        self.update()

    @Property(str, notify=templateChanged)
    def template(self):
        return self._template

    @template.setter
    def template(self, value):
        if value != self._template:
            self._template = value
            self.templateChanged.emit()
            self.update()

    @Property(str, notify=symbolChanged)
    def symbol(self):
        return self._symbol

    @symbol.setter
    def symbol(self, value):
        if value != self._symbol:
            self._symbol = value
            self.symbolChanged.emit()
            self.update()

    @Property(str, notify=footprintChanged)
    def footprint(self):
        return self._footprint

    @footprint.setter
    def footprint(self, value):
        if value != self._footprint:
            self._footprint = value
            self.footprintChanged.emit()
            self.update()

    def paint(self, painter):
        is_pcb = bool(self._footprint)
        width, height = self.width(), self.height()
        painter.fillRect(QRectF(0, 0, width, height), QColor(paint.BACKGROUND if is_pcb else paint.SHEET))
        catalog = self._workbench.catalog if self._workbench is not None else BUILTIN
        item = (catalog.footprints.get(self._footprint) if is_pcb else
                catalog.templates.get(self._template) if self._template else catalog.symbols.get(self._symbol))
        if item is None or min(width, height) <= 20:
            return
        left, top, right, bottom = item.body
        limits = [(left, top), (right, bottom)]
        if is_pcb:
            for pad in item.pads:
                outline = pad.bounds(pad.at)
                limits.extend((outline[:2], outline[2:]))
        else:
            limits.extend(pin.at for pin in item.pins)
            if item.drawing == 'led':
                limits.append((0, -24))
        x_values, y_values = zip(*limits)
        scale = min((width - 18) / (max(x_values) - min(x_values)), (height - 18) / (max(y_values) - min(y_values)))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(width / 2, height / 2)
        painter.scale(scale, scale)
        painter.translate(-(min(x_values) + max(x_values)) / 2, -(min(y_values) + max(y_values)) / 2)
        if is_pcb:
            if item.graphics:
                for graphic in item.graphics:
                    paint.draw_graphic(painter, graphic, paint.MUTED, 1 / scale)
            else:
                paint.box(painter, item.body, border=paint.MUTED, width=1 / scale)
            for pad in item.pads:
                paint.draw_pad(painter, pad.at, pad, 1 / scale, show_number=False)
        else:
            paint.draw_symbol(painter, {'rotation': 0, 'ref': '', 'value': ''}, (0, 0), 1 / scale, symbol=item)
