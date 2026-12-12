from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtQuick import QSGRendererInterface
from PySide6.QtTest import QTest

from gencircuit.app import create_application, create_window
from gencircuit.canvas import DesignCanvas
from tests.gui_pours import capture, click_item, click_world, find_item, key
from tests.gui_workspace import change_choice, exists, ordered_row


def run(output=None):
    app = create_application()
    engine, editor = create_window(demo=True)
    window = engine.rootObjects()[0]
    assert QTest.qWaitForWindowExposed(window, 4000)
    assert window.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL
    QTest.qWait(150)
    canvas = window.findChild(DesignCanvas, 'designCanvas')
    assert not exists(window, 'tool-measure')
    key(window, Qt.Key.Key_M, Qt.KeyboardModifier.AltModifier)
    assert editor.activeTool == 'select'
    click_item(window, 'pcbTab')
    before = editor.doc
    window.resize(1000, 660)
    QTest.qWait(170)
    click_item(window, 'zoomFit')
    ordered_row(window, ['tool-silktext', 'tool-measure', 'syncButton', 'bomButton'])
    click_item(window, 'tool-measure')
    assert editor.activeTool == 'measure' and exists(window, 'measurementInspector')
    click_world(window, canvas, (7, 11.73))
    assert canvas.measurementInfo['stage'] == 1
    end = canvas.mapToScene(QPointF(*canvas.screen((36.27, 11.73)))).toPoint()
    QTest.mouseMove(window, end, 40)
    QTest.qWait(100)
    assert canvas.measurementInfo['result']['distance'] == 29.27
    click_world(window, canvas, (36.27, 11.73))
    assert canvas.measurementInfo['stage'] == 2
    assert find_item(window, 'measurementDistance').property('text') == '29.27 mm'
    assert '29.27 mm' in editor.noticeLog[0]['message']
    capture(window, output, 'measurement-narrow.png')
    window.resize(1420, 900)
    QTest.qWait(100)
    click_item(window, 'zoomFit')
    change_choice(window, 'measurementAnchor-0', Qt.Key.Key_Down)
    assert canvas.measurementInfo['result']['start_mm'] != [7, 11.73]
    assert editor.noticeLog[0]['message'].startswith('测量更新')
    change_choice(window, 'measurementAnchor-0', Qt.Key.Key_Up)
    click_item(window, 'measurementUnit')
    assert find_item(window, 'measurementConversion').property('text').endswith(' mil')
    change_choice(window, 'unitChoice', Qt.Key.Key_Down)
    assert canvas.measurementInfo['result']['unit'] == 'mil'
    change_choice(window, 'unitChoice', Qt.Key.Key_Up)

    click_item(window, 'measurementRetain')
    click_world(window, canvas, (7, 14.27))
    click_world(window, canvas, (22.81, 11.73))
    assert canvas.measurementInfo['count'] == 2
    capture(window, output, 'measurement.png')
    key(window, Qt.Key.Key_Escape)
    assert editor.activeTool == 'select' and len(canvas.snapshot['measurements']['history']) == 2
    key(window, Qt.Key.Key_C, Qt.KeyboardModifier.ShiftModifier)
    assert canvas.measurementInfo['count'] == 0
    key(window, Qt.Key.Key_M, Qt.KeyboardModifier.AltModifier)
    assert editor.activeTool == 'measure'
    click_item(window, 'measurementRetain')
    click_item(window, 'measurementPrefer')
    click_world(window, canvas, (10, 12))
    click_world(window, canvas, (14, 15))
    assert canvas.measurementInfo['result']['distance'] == 5
    QTest.mouseClick(window, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier,
                     canvas.mapToScene(QPointF(*canvas.screen((14, 15)))).toPoint(), 30)
    QTest.qWait(180)
    click_item(window, 'measurementClearMenu')
    assert not canvas.measurementInfo['result'] and editor.activeTool == 'measure'
    click_item(window, 'measurementExit')
    click_item(window, 'menu-工具')
    click_item(window, 'measureMenuItem')
    assert editor.activeTool == 'measure'
    key(window, Qt.Key.Key_Escape)
    key(window, Qt.Key.Key_M, Qt.KeyboardModifier.ControlModifier)
    assert editor.activeTool == 'measure'
    key(window, Qt.Key.Key_Escape)
    click_item(window, 'bottom-log')
    assert any('5 mm' in row['message'] for row in editor.noticeLog)
    click_item(window, 'clearNoticeLog')
    assert not editor.noticeLog
    assert editor.doc is before and not editor.dirty and not editor.canUndo
    window.close()
    app.processEvents()
    print('GUI: measure toolbar/menu/keys, grid and pad snaps, unit change, retained results, context clear and log passed.', flush=True)


if __name__ == '__main__':
    run(Path('.artifacts/release-0.9.0'))
