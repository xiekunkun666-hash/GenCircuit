from pathlib import Path
import tempfile

from PySide6.QtCore import QCoreApplication, QPointF, Qt, QUrl, qInstallMessageHandler
from PySide6.QtGui import QInputMethodEvent
from PySide6.QtTest import QTest

from gencircuit import project, storage
from gencircuit.app import create_application, create_window
from gencircuit.canvas import DesignCanvas
from tests.gui_pours import capture, click_item, click_world, find_item, key
from tests.gui_sheets import right_click, right_click_item
from tests.gui_workspace import change_choice


def enter(window, name, value):
    click_item(window, name)
    key(window, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    event = QInputMethodEvent()
    event.setCommitString(value)
    QCoreApplication.sendEvent(window.activeFocusItem(), event)
    assert find_item(window, name).property('text') == value


def window_position(canvas, at):
    position = canvas.mapToScene(QPointF(*canvas.screen(at))).toPoint()
    assert 0 <= position.x() <= canvas.window().width() and 0 <= position.y() <= canvas.window().height(), (at, position)
    return position


def source():
    operations = [{'op': 'sheet.add', 'id': 'Module', 'name': '输入模块'},
                  {'op': 'part.add', 'sheet': 'Module', 'symbol': 'resistor', 'at': [0, 0]},
                  {'op': 'label.add', 'sheet': 'Module', 'name': 'WIRE', 'anchor': {'pin': ['R1', '1']}},
                  {'op': 'text.add', 'text': 'Bus and hierarchy', 'at': [-190, -155]}]
    operations.extend({'op': 'part.add', 'symbol': 'testpoint', 'at': at} for at in
                      ((-150, 30), (-80, 30), (40, 120), (40, 240)))
    return project.apply(project.blank('Schematic bus and hierarchy'), operations)


def run(output=None):
    notes = []
    qInstallMessageHandler(lambda mode, context, message: notes.append(message))
    app = create_application()
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / 'bus-hierarchy.gcp'
        storage.save(target, source())
        engine, editor = create_window(target)
        assert engine.rootObjects(), notes
        window = engine.rootObjects()[0]
        canvas = window.findChild(DesignCanvas, 'designCanvas')
        assert QTest.qWaitForWindowExposed(window, 4000)
        QTest.qWait(180)

        names = ('tool-wire', 'tool-bus', 'tool-label', 'tool-port', 'tool-connector', 'tool-noconnect', 'tool-block', 'tool-text')
        positions = [item.mapToScene(QPointF()).x() for item in (find_item(window, name) for name in names)]
        assert positions == sorted(set(positions)), positions
        click_item(window, 'menu-放置')
        click_item(window, 'placeBusMenu')
        assert editor.activeTool == 'bus'
        key(window, Qt.Key.Key_Escape)
        key(window, Qt.Key.Key_B, Qt.KeyboardModifier.AltModifier)
        assert editor.activeTool == 'bus'
        enter(window, 'property-busName', 'DATA[0:7]')
        key(window, Qt.Key.Key_Return)
        assert editor.bus_name == 'DATA[0:7]', (editor.bus_name, editor.notice, notes)
        click_world(window, canvas, (-170, -100))
        click_world(window, canvas, (120, -100))
        key(window, Qt.Key.Key_Return)
        assert editor.item('bus', 'Bus1') == {'id': 'Bus1', 'name': 'DATA[0:7]', 'points': [[-170, -100], [120, -100]]}, (editor.get_sheet()['buses'], editor.notice, notes)
        key(window, Qt.Key.Key_Escape)
        click_item(window, 'zoomFit')
        key(window, Qt.Key.Key_W)
        click_world(window, canvas, (-140, -100))
        click_world(window, canvas, (-150, 50))
        click_world(window, canvas, (-80, 50))
        click_world(window, canvas, (-70, -100))
        assert [entry['member'] for entry in editor.get_sheet()['bus_entries']] == [0, 1], editor.get_sheet()
        assert {net['name']: net['pins'] for net in editor.nets} == {'N$P1/DATA0': [['TP1', '1']], 'N$P1/DATA1': [['TP2', '1']], 'WIRE': [['R1', '1']]}
        key(window, Qt.Key.Key_Escape)

        right_click(window, window_position(canvas, (105, -100)))
        click_item(window, 'busFanoutMenu')
        enter(window, 'fanoutName', 'BUS[0:7]')
        click_item(window, 'fanoutMember-7')
        change_choice(window, 'fanoutDirection', Qt.Key.Key_Down)
        change_choice(window, 'fanoutOrder', Qt.Key.Key_Down)
        before = editor.doc
        enter(window, 'fanoutSpacing', '1000')
        click_item(window, 'fanoutPreview')
        assert '放不下' in find_item(window, 'fanoutMessage').property('text') and editor.doc == before
        enter(window, 'fanoutSpacing', '30')
        click_item(window, 'fanoutPreview')
        assert find_item(window, 'fanoutMessage').property('text') == '将新增 5 条分支'
        assert editor.doc == before and find_item(window, 'fanoutPreviewDiagram').height() > 0
        capture(window, output, '01-bus-fanout.png')
        click_item(window, 'fanoutApply')
        entries = editor.get_sheet()['bus_entries']
        assert [entry['member'] for entry in entries] == list(range(7)), editor.notice
        assert entries[2]['at'][0] > entries[-1]['at'][0] and entries[2]['anchor'][1] < entries[2]['at'][1]
        assert editor.item('bus', 'Bus1')['name'] == 'BUS[0:7]'
        key(window, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        assert editor.doc == before
        key(window, Qt.Key.Key_Y, Qt.KeyboardModifier.ControlModifier)
        assert editor.get_sheet()['bus_entries'] == entries

        click_item(window, 'sheetTab-Module')
        click_item(window, 'menu-放置')
        click_item(window, 'placePortMenu')
        key(window, Qt.Key.Key_Tab)
        enter(window, 'portPlaceName', 'IN01')
        enter(window, 'portPlaceStep', '1')
        click_item(window, 'portPlaceApply')
        pins = editor.schematic_pins()
        click_world(window, canvas, pins['R1', '1'])
        key(window, Qt.Key.Key_R)
        click_world(window, canvas, pins['R1', '2'])
        ports = editor.get_sheet()['ports']
        assert [port['name'] for port in ports] == ['IN01', 'IN02'] and ports[1]['rotation'] == 90
        assert not any(issue['severity'] == 'error' for issue in editor.erc)
        key(window, Qt.Key.Key_Escape)
        capture(window, output, '02-child-ports.png')
        click_item(window, 'schematicTab')
        right_click_item(window, 'nav-item-Module')
        click_item(window, 'sheetPlaceBlockMenu')
        assert editor.activeTool == 'block'
        click_world(window, canvas, (120, 100))
        click_world(window, canvas, (120, 220))
        assert [(block['id'], block['child']) for block in editor.get_sheet()['blocks']] == [('Block1', 'Module'), ('Block2', 'P2')]
        key(window, Qt.Key.Key_Escape)
        click_item(window, 'zoomFit')
        key(window, Qt.Key.Key_W)
        for pin, block in (('TP3', 'Block1'), ('TP4', 'Block2')):
            pins = editor.schematic_pins()
            click_world(window, canvas, pins[pin, '1'])
            click_world(window, canvas, pins['block', block, 'Port1'])
        assert [wire['points'][-1] for wire in editor.get_sheet()['wires'][-2:]] == [{'block': ['Block1', 'Port1']}, {'block': ['Block2', 'Port1']}]
        key(window, Qt.Key.Key_Escape)
        right_click(window, window_position(canvas, (150, 114)))
        click_item(window, 'blockExpandMenu')
        assert editor.sheet_id == 'Module' and editor.parentSheet == 'P1'
        click_item(window, 'goParentSheet')
        assert editor.selected == ('block', 'Block1')
        QTest.mouseDClick(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, window_position(canvas, (158, 235)), 40)
        QTest.qWait(120)
        assert editor.sheet_id == 'P2' and editor.item('part', 'R2')
        click_item(window, 'goParentSheet')
        click_item(window, 'zoomFit')
        capture(window, output, '03-parent-sheet.png')
        click_item(window, 'syncButton')
        click_item(window, 'syncApply')
        assert editor.view == 'pcb' and not editor.statusError
        actual = {net['name']: net['pins'] for net in editor.doc['pcb']['nets']}
        assert actual['N$Module/WIRE'] == [['R1', '1'], ['TP3', '1']] and actual['N$P2/WIRE'] == [['R2', '1'], ['TP4', '1']]
        key(window, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
        assert editor.openProject(QUrl.fromLocalFile(str(target))) and not editor.dirty
        assert len(editor.get_sheet()['blocks']) == 2 and editor.get_sheet()['bus_entries'] == entries
        output_pdf = output / 'schematic.pdf' if output else target.with_suffix('.pdf')
        assert editor.exportProject('pdf', QUrl.fromLocalFile(str(output_pdf))) and output_pdf.read_bytes().startswith(b'%PDF-')
        window.close()
        app.processEvents()
        assert not [note for note in notes if 'TypeError' in note or 'ReferenceError' in note or 'Binding loop' in note], notes
    qInstallMessageHandler(None)
    print('GUI: toolbar/menu/shortcuts, two-way bus wiring, fanout/preview/undo, port increment, hierarchy/copies, PCB sync, save/reopen and PDF passed.', flush=True)


if __name__ == '__main__':
    run(Path('.artifacts/bus-hierarchy'))
