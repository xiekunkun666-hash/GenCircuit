from pathlib import Path

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtQuick import QSGRendererInterface
from PySide6.QtTest import QTest

from gencircuit.app import create_application, create_window
from gencircuit.canvas import DesignCanvas
from tests.gui_pours import capture, click_item, click_world, enter_text, find_item, key


def frame(window, name):
    item = find_item(window, name)
    position = item.mapToScene(QPointF())
    return position.x(), position.y(), item.width(), item.height()


def exists(window, name):
    try:
        return find_item(window, name) is not None
    except AssertionError:
        return False


def ordered_row(window, names):
    bounds = [frame(window, name) for name in names]
    for previous, current in zip(bounds, bounds[1:]):
        assert previous[0] + previous[2] <= current[0] + 1, (names, bounds)
        assert abs(previous[1] + previous[3] / 2 - current[1] - current[3] / 2) <= 2, (names, bounds)
    assert bounds[-1][0] + bounds[-1][2] <= window.width()


def change_choice(window, name, direction):
    click_item(window, name)
    key(window, direction)
    key(window, Qt.Key.Key_Return)


def run(output=None):
    app = create_application()
    engine, editor = create_window(demo=True)
    assert engine.rootObjects()
    window = engine.rootObjects()[0]
    canvas = window.findChild(DesignCanvas, 'designCanvas')
    assert QTest.qWaitForWindowExposed(window, 4000)
    assert window.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL
    QTest.qWait(160)

    assert editor.view == 'schematic' and window.property('rightPage') == 'properties'
    assert not exists(window, 'menu-布线') and not exists(window, 'tool-route')
    ordered_row(window, ['menu-文件', 'menu-编辑', 'menu-视图', 'menu-放置', 'menu-设计', 'menu-布局', 'menu-工具', 'menu-导出'])
    ordered_row(window, ['fileNew', 'fileOpen', 'fileSave', 'editUndo', 'editRedo', 'arrayButton', 'similarButton', 'filterButton', 'findButton', 'zoomIn', 'zoomOut',
                         'zoomFit', 'gridChoice', 'tool-part', 'tool-wire', 'tool-label', 'tool-noconnect', 'tool-connector',
                         'tool-text', 'syncButton', 'checkButton', 'pdfButton', 'bomButton'])
    ordered_row(window, ['nav-tab-0', 'nav-tab-1', 'nav-tab-2', 'nav-tab-3', 'pcbTab', 'schematicTab'])
    assert frame(window, 'projectNavigator')[0] < frame(window, 'designCanvas')[0] < frame(window, 'inspectorDock')[0]
    assert frame(window, 'documentTabs')[1] < frame(window, 'horizontalRuler')[1] < frame(window, 'designCanvas')[1]
    capture(window, output, 'schematic.png')

    click_item(window, 'tool-wire')
    assert editor.activeTool == 'wire'
    click_item(window, 'tool-label')
    assert editor.activeTool == 'label' and exists(window, 'property-labelText')
    key(window, Qt.Key.Key_Escape)
    click_item(window, 'nav-tab-1')
    click_item(window, 'nav-branch-@nets')
    click_item(window, 'nav-item-GND')
    assert editor.highlightedNet == 'GND' and canvas.snapshot['net_pins']
    assert 'GND' in canvas.snapshot['net_membership']['wire'].values()
    capture(window, output, 'schematic-network.png')
    click_item(window, 'clearNet')
    assert not editor.highlightedNet
    click_item(window, 'zoomFit')
    click_item(window, 'filterButton')
    click_item(window, 'filter-part')
    assert not editor.can_pick('part')
    click_world(window, canvas, editor.item('part', 'R1')['at'])
    assert editor.selected != ('part', 'R1')
    click_item(window, 'filterButton')
    click_item(window, 'filter-part')
    assert editor.can_pick('part')
    click_item(window, 'findButton')
    enter_text(window, 'findText', 'r1')
    click_item(window, 'findAll')
    assert editor.selected == ('part', 'R1') and exists(window, 'property-value')
    assert window.property('bottomPage') == 'search'

    click_item(window, 'tool-part')
    assert window.property('bottomPage') == 'library'
    ordered_row(window, ['librarySearch', 'libraryPlace'])
    assert frame(window, 'bottomPanel')[1] >= frame(window, 'designCanvas')[1] + frame(window, 'designCanvas')[3]
    assert frame(window, 'libraryTable')[2] > 380
    assert frame(window, 'footprintPreview')[0] > frame(window, 'libraryTable')[0] + 380
    capture(window, output, 'library.png')
    enter_text(window, 'librarySearch', 'testpoint')
    QTest.qWait(100)
    assert find_item(window, 'symbolPreview').property('symbol') == 'testpoint'
    click_item(window, 'symbol-testpoint')
    click_item(window, 'libraryPlace')
    assert editor.symbol_key == 'testpoint' and editor.tool == 'part' and not window.property('bottomPage')
    key(window, Qt.Key.Key_Escape)

    click_item(window, 'pcbTab')
    assert editor.view == 'pcb' and window.property('rightPage') == 'layers'
    assert not exists(window, 'tool-wire')
    ordered_row(window, ['menu-设计', 'menu-布线', 'menu-布局', 'menu-工具', 'menu-导出'])
    pcb_toolbar = ['fileSave', 'arrayButton', 'similarButton', 'filterButton', 'findButton', 'pcbPreviewButton', 'zoomFit', 'flipBoardViewButton', 'unitChoice', 'tool-via', 'tool-outline', 'tool-cutout', 'tool-pour',
                   'tool-keepout', 'tool-silkline', 'tool-silktext', 'syncButton', 'checkButton', 'tool-route', 'routeAngle',
                   'rotateButton', 'flipButton', 'gerberButton', 'cplButton', 'bomButton']
    ordered_row(window, pcb_toolbar)
    capture(window, output, 'pcb.png')
    click_item(window, 'layer-eye-B.Cu')
    assert not editor.shown_layers['B.Cu']
    click_item(window, 'layer-select-B.Cu')
    assert editor.active_layer == 'B.Cu' and editor.shown_layers['B.Cu']
    click_item(window, 'layer-select-F.Cu')
    click_item(window, 'layer-group-1')
    assert not exists(window, 'layer-eye-Pads')
    click_item(window, 'resetLayers')
    assert exists(window, 'layer-eye-Pads')
    change_choice(window, 'unitChoice', Qt.Key.Key_Down)
    assert editor.displayUnit == 'mil' and canvas.rulerViewport['unit'] == 'mil' and editor.cursorText.endswith('mil')
    change_choice(window, 'unitChoice', Qt.Key.Key_Up)
    assert editor.displayUnit == 'mm'
    click_item(window, 'rulerButton')
    assert not exists(window, 'verticalRuler')
    click_item(window, 'rulerButton')

    change_choice(window, 'routeAngle', Qt.Key.Key_Down)
    assert editor.route_angle == 90
    for expected in (90, 0):
        if expected == 0:
            change_choice(window, 'routeAngle', Qt.Key.Key_Down)
        assert editor.route_angle == expected, (editor.route_angle, expected)
        click_item(window, 'tool-route')
        click_world(window, canvas, (7, 11.73))
        click_world(window, canvas, (13.5, 7.5))
        key(window, Qt.Key.Key_Return)
        points = editor.doc['pcb']['tracks'][-1]['points']
        assert points[0] == [7.0, 11.73] and points[-1] == [13.5, 7.5], points
        if expected == 90:
            assert points[1] == [13.5, 11.73], points
        else:
            assert len(points) == 2, points
        key(window, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        key(window, Qt.Key.Key_Escape)
        assert not editor.dirty
    click_item(window, 'checkButton')
    assert editor.drawerOpen and window.property('bottomPage') == 'checks'
    click_item(window, 'bottom-log')
    assert not editor.drawerOpen and exists(window, 'noticeLog') and editor.noticeLog
    click_item(window, 'bottom-log')
    assert not window.property('bottomPage')

    before = frame(window, 'projectNavigator')[2]
    grip_x, grip_y, _, _ = frame(window, 'leftGrip')
    origin = QPoint(round(grip_x + 1), round(grip_y + 82))
    destination = origin + QPoint(31, 0)
    QTest.mousePress(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, origin, 40)
    QTest.mouseMove(window, destination, 60)
    QTest.mouseRelease(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, destination, 30)
    QTest.qWait(100)
    assert abs(frame(window, 'projectNavigator')[2] - before - 31) < 2
    click_item(window, 'rail-project')
    assert not exists(window, 'projectNavigator')
    click_item(window, 'menu-编辑')
    click_item(window, 'editLocateMenu')
    assert exists(window, 'projectNavigator')
    window.resize(1000, 660)
    QTest.qWait(180)
    ordered_row(window, pcb_toolbar)
    click_item(window, 'right-layers')
    click_item(window, 'zoomFit')
    capture(window, output, 'narrow-pcb.png')
    window.close()
    app.processEvents()
    print('GUI: both toolbar orders, locating objects, network highlight, selection filters, library previews, layer toggles, units, routing angles, and narrow workspace passed.', flush=True)


if __name__ == '__main__':
    run(Path('.artifacts/layout-check'))
