from PySide6.QtCore import Property, Signal, Slot
from PySide6.QtGui import QPainter
from PySide6.QtQuick import QQuickPaintedItem

from . import paint, silk
from .canvas import DesignCanvas
from .canvas_geometry import ruler_for
from .workspace import BOARD, SHEET


class ReferenceCanvas(QQuickPaintedItem):
    sourceChanged = Signal()
    documentChanged = Signal()
    rulerChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setRenderTarget(QQuickPaintedItem.RenderTarget.FramebufferObject)
        self.setAntialiasing(True)
        self._source, self._document = None, ''
        self._ruler = {}
        self.snapshot = None
        self.widthChanged.connect(self.redraw)
        self.heightChanged.connect(self.redraw)
        self.visibleChanged.connect(self.redraw)

    @Property(DesignCanvas, notify=sourceChanged)
    def source(self):
        return self._source

    @source.setter
    def source(self, value):
        self._source = value
        self.sourceChanged.emit()
        self.redraw()

    @Property(str, notify=documentChanged)
    def document(self):
        return self._document

    @document.setter
    def document(self, value):
        self._document = value
        self.documentChanged.emit()
        self.redraw()

    @Property('QVariantMap', notify=rulerChanged)
    def rulerViewport(self):
        return self._ruler

    def paint(self, painter):
        if self.snapshot is not None:
            paint.draw(painter, self.snapshot)

    @Slot()
    def redraw(self):
        source = self._source
        if source is None or not self.isVisible() or min(self.width(), self.height()) < 40:
            return
        editor = source.workbench
        if editor is None or not self._document:
            return
        if self._document == BOARD:
            key = 'pcb', ''
            silk_data = editor.doc['pcb']['silk_lines'], [(item, silk.text_path(item))
                                                           for item in editor.doc['pcb']['silk_texts']]
        elif self._document.startswith(SHEET) and self._document[len(SHEET):] in editor.pages:
            key = 'schematic', self._document[len(SHEET):]
            silk_data = (), ()
        else:
            self.snapshot = None
            self.update()
            return
        direction = -1 if key[0] == 'pcb' and editor.boardFlipped else 1
        size = self.width(), self.height()
        camera = source.camera_for(key, *size)
        scene = source.document_scene(key, *size, camera, direction)
        self.snapshot = {**scene, 'selection': None, 'selections': (), 'target': None, 'shape_drag': None,
                         'drag': {}, 'via_drag': {}, 'outline': None, 'shape_tool': 'select',
                         'silk': silk_data, 'silk_ghost': None}
        ruler = ruler_for(editor, key[0], camera[0], scene['origin'], direction)
        if ruler != self._ruler:
            self._ruler = ruler
            self.rulerChanged.emit()
        self.update()
