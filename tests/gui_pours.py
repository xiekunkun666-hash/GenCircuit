from pathlib import Path
import tempfile

from PySide6.QtCore import QPointF, QUrl, Qt
from PySide6.QtTest import QTest
from shapely.geometry import Point

from gencircuit import project, storage
from gencircuit.app import create_application, create_window
from gencircuit.canvas import DesignCanvas
from gencircuit.demo import led_demo


def find_item(window, name):
    items = [window.contentItem()]
    while items:
        item = items.pop()
        if item.objectName() == name and item.isVisible():
            return item
        items.extend(item.childItems())
    raise AssertionError(name)


def click(window, position):
    QTest.mouseClick(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, position, 28)
    QTest.qWait(75)


def click_item(window, name):
    item = find_item(window, name)
    click(window, item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint())


def click_world(window, canvas, at):
    click(window, canvas.mapToScene(QPointF(*canvas.screen(at))).toPoint())


def key(window, code, modifiers=Qt.KeyboardModifier.NoModifier):
    QTest.keyClick(window, code, modifiers, 25)
    QTest.qWait(60)


def enter_text(window, name, text):
    click_item(window, name)
    key(window, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    for character in text:
        QTest.keyClick(window, ord(character.upper()), Qt.KeyboardModifier.ShiftModifier if character.isupper() else Qt.KeyboardModifier.NoModifier)


def capture(window, output, name):
    if output:
        output.mkdir(parents=True, exist_ok=True)
        assert window.grabWindow().save(str(output / name))


def run(output=None):
    app = create_application()
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / 'regions.gcp'
        original = project.apply(led_demo(), [{'op': 'track.remove', 'id': 'T3'}])
        storage.save(target, original)
        engine, editor = create_window(target)
        assert engine.rootObjects()
        window = engine.rootObjects()[0]
        canvas = window.findChild(DesignCanvas, 'designCanvas')
        assert QTest.qWaitForWindowExposed(window, 4000)
        click_item(window, 'pcbTab')
        assert editor.airwires

        key(window, Qt.Key.Key_E)
        click_item(window, 'choice-connection')
        key(window, Qt.Key.Key_Down)
        key(window, Qt.Key.Key_Return)
        assert editor.pour_options['connection'] == 'thermal'
        click_world(window, canvas, (1, 2))
        click_world(window, canvas, (44, 26))
        assert editor.selected == ('pour', 'Pour1')
        assert editor.item('pour', 'Pour1')['net'] == 'GND'
        assert editor.fill['Pour1'] and not editor.airwires and not editor.drc

        click_item(window, 'tool-keepout')
        click_item(window, 'keepoutLayerScope')
        click_item(window, 'keepoutOnlyActive')
        click_item(window, 'keepoutLayersApply')
        assert editor.keepout_layers == ['F.Cu']
        click_item(window, 'toggle-block_placement')
        assert 'placement' not in editor.keepout_blocks
        click_world(window, canvas, (10, 17))
        click_world(window, canvas, (20, 22))
        assert editor.selected == ('keepout', 'Keepout1')
        assert editor.item('keepout', 'Keepout1')['layers'] == ['F.Cu']
        assert not any(island.polygon.covers(Point(14, 20)) for island in editor.fill['Pour1'])
        key(window, Qt.Key.Key_Escape)

        click_item(window, 'right-layers')
        click_item(window, 'netClassButton')
        click_item(window, 'netclassNew')
        enter_text(window, 'netclassName', 'GROUND')
        enter_text(window, 'netclassWidth', '0.62')
        enter_text(window, 'netclassClearance', '0.32')
        click_item(window, 'netclass-net-GND')
        click_item(window, 'netclassAddMembers')
        click_item(window, 'netclassApply')
        assert editor.doc['pcb']['net_classes'] == [
            {'id': 'Class1', 'name': 'GROUND', 'nets': ['GND'], 'track_width': 0.62,
             'clearance': 0.32, 'via_diameter': 0.65, 'via_drill': 0.3}], (editor.doc['pcb']['net_classes'], editor.statusText)
        capture(window, output, 'netclass-manager.png')
        click_item(window, 'netclassClose')

        key(window, Qt.Key.Key_X)
        click_world(window, canvas, (7, 14.27))
        assert '0.62 mm' in editor.statusText
        num_tracks = len(editor.doc['pcb']['tracks'])
        click_world(window, canvas, (14, 20))
        assert editor.statusError and 'Keepout1' in editor.statusText
        assert len(editor.doc['pcb']['tracks']) == num_tracks
        click_world(window, canvas, (7, 23))
        assert len(editor.doc['pcb']['tracks']) == num_tracks + 1
        assert editor.doc['pcb']['tracks'][-1]['width'] == 0.62
        key(window, Qt.Key.Key_Escape)

        key(window, Qt.Key.Key_E)
        click_world(window, canvas, (3, 3))
        click_world(window, canvas, (12, 16))
        assert editor.doc['pcb']['pours'][1]['priority'] > editor.doc['pcb']['pours'][0]['priority']
        key(window, Qt.Key.Key_Escape)
        click_item(window, 'right-layers')
        click_item(window, 'pourManagerButton')
        click_item(window, 'pour-row-Pour1')
        click_item(window, 'pourRaise')
        assert editor.doc['pcb']['pours'][0]['priority'] > editor.doc['pcb']['pours'][1]['priority']
        capture(window, output, 'pour-manager.png')
        click_item(window, 'pourManagerClose')
        click_item(window, 'choice-fill_style')
        key(window, Qt.Key.Key_Down)
        key(window, Qt.Key.Key_Down)
        key(window, Qt.Key.Key_Return)
        assert editor.item('pour', 'Pour1')['fill_style'] == 'grid45'
        click_item(window, 'toggle-locked')
        assert editor.item('pour', 'Pour1')['locked']
        assert next(field for field in editor.fields if field['key'] == 'shapeWidth')['readonly']
        click_world(window, canvas, (7, 6))

        key(window, Qt.Key.Key_B, Qt.KeyboardModifier.ShiftModifier)
        assert '已重建铺铜' in editor.statusText
        key(window, Qt.Key.Key_F)
        capture(window, output, 'copper-pours.png')
        assert not editor.drc
        key(window, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
        assert editor.revision == 2 and not editor.dirty
        assert editor.openProject(QUrl.fromLocalFile(str(target)))
        assert len(editor.fill) == 2 and len(editor.doc['pcb']['keepouts']) == 1
        assert editor.item('pour', 'Pour1')['fill_style'] == 'grid45' and editor.item('pour', 'Pour1')['locked']
        assert not editor.drc and not editor.airwires
        window.close()
        app.processEvents()
    print('GUI: thermal and grid pours, keepout scope and route blocking, net class, pour priority and locking, save and reopen passed.', flush=True)


if __name__ == '__main__':
    run(Path('.artifacts'))
