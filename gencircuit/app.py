import os
from pathlib import Path
import sys

from PySide6.QtCore import QSettings, QUrl
from PySide6.QtGui import QColor, QFont, QGuiApplication, QIcon, QPalette
from PySide6.QtQml import QQmlApplicationEngine, qmlRegisterType, qmlRegisterUncreatableType
from PySide6.QtQuick import QQuickWindow, QSGRendererInterface
from PySide6.QtQuickControls2 import QQuickStyle

from .canvas import DesignCanvas, LibraryPreview
from .editor import Workbench
from .library_canvas import LibraryCanvas, LibraryReferenceCanvas
from .library_editor import LibraryEditor
from .panel_layout import PanelLayout
from .preview_canvas import BoardFace, BoardOrbit
from .reference_canvas import ReferenceCanvas
from .workspace import DocumentLayout

UI = Path(__file__).with_name('ui')


def create_window(startup=None, *, demo=False, settings=None):
    editor = Workbench(startup, demo=demo, settings=settings)
    qmlRegisterType(DesignCanvas, 'GenCircuit', 1, 0, 'DesignCanvas')
    qmlRegisterType(ReferenceCanvas, 'GenCircuit', 1, 0, 'ReferenceCanvas')
    qmlRegisterType(LibraryPreview, 'GenCircuit', 1, 0, 'LibraryPreview')
    qmlRegisterType(LibraryCanvas, 'GenCircuit', 1, 0, 'LibraryCanvas')
    qmlRegisterType(LibraryReferenceCanvas, 'GenCircuit', 1, 0, 'LibraryReferenceCanvas')
    qmlRegisterType(BoardFace, 'GenCircuit', 1, 0, 'BoardFace')
    qmlRegisterType(BoardOrbit, 'GenCircuit', 1, 0, 'BoardOrbit')
    qmlRegisterUncreatableType(DocumentLayout, 'GenCircuit', 1, 0, 'DocumentLayout', 'Created by GenCircuit')
    qmlRegisterUncreatableType(PanelLayout, 'GenCircuit', 1, 0, 'PanelLayout', 'Created by GenCircuit')
    qmlRegisterUncreatableType(LibraryEditor, 'GenCircuit', 1, 0, 'LibraryEditor', 'Created by GenCircuit')
    qmlRegisterUncreatableType(Workbench, 'GenCircuit', 1, 0, 'Workbench', 'Created by GenCircuit')
    engine = QQmlApplicationEngine()
    editor.setParent(engine)
    layout = PanelLayout(settings, engine)
    engine.setInitialProperties({'backend': editor, 'panelLayout': layout})
    engine.load(QUrl.fromLocalFile(str(UI / 'Main.qml')))
    if windows := engine.rootObjects():
        window = windows[0]
        if sys.platform == 'win32' and QGuiApplication.platformName() == 'windows':
            from .winframe import NativeFrame

            NativeFrame.install(window)
        window.show()
    return engine, editor


def create_application():
    os.environ.setdefault('QSG_RENDER_LOOP', 'basic')
    QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.OpenGL)
    QQuickStyle.setStyle('Fusion')
    app = QGuiApplication([sys.argv[0]])
    app.setApplicationName('GenCircuit')
    app.setOrganizationName('GenCircuit')
    app.setWindowIcon(QIcon(str(UI / 'icon.svg')))
    font = QFont('Microsoft YaHei UI' if sys.platform == 'win32' else app.font().family())
    font.setPixelSize(13)
    app.setFont(font)
    palette = QPalette()
    for role, value in {
        'Window': '#ffffff', 'WindowText': '#242b39', 'Base': '#ffffff', 'AlternateBase': '#f7f9fc',
        'Text': '#242b39', 'Button': '#f7f9fc', 'ButtonText': '#242b39', 'Highlight': '#236fdb',
        'HighlightedText': '#ffffff', 'PlaceholderText': '#657488', 'ToolTipBase': '#f5f8fe', 'ToolTipText': '#242b39',
    }.items():
        palette.setColor(getattr(QPalette.ColorRole, role), QColor(value))
    app.setPalette(palette)
    return app


def run(startup=None, *, demo=False):
    app = create_application()
    engine, editor = create_window(startup, demo=demo, settings=QSettings())
    if not engine.rootObjects():
        return 1
    return app.exec()
