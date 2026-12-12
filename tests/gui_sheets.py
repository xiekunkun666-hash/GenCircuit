from pathlib import Path
import tempfile

from PySide6.QtCore import QPointF, Qt, QUrl
from PySide6.QtTest import QTest

from gencircuit import project, storage
from gencircuit.app import create_application, create_window
from gencircuit.canvas import DesignCanvas
from tests.gui_pours import capture, click_item, click_world, enter_text, find_item, key
from tests.gui_workspace import change_choice


def right_click(window, position):
    QTest.mouseClick(window, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier, position, 40)
    QTest.qWait(120)


def right_click_item(window, name):
    item = find_item(window, name)
    right_click(window, item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint())


def set_field(window, name, value):
    enter_text(window, name, value)
    key(window, Qt.Key.Key_Return)


def add_testpoint(window, canvas, at):
    click_item(window, 'tool-part')
    enter_text(window, 'librarySearch', 'testpoint')
    QTest.qWait(90)
    click_item(window, 'libraryPlace')
    click_world(window, canvas, at)
    key(window, Qt.Key.Key_Escape)


def draw_wire(window, canvas, points):
    click_item(window, 'tool-wire')
    for point in points:
        click_world(window, canvas, point)
    key(window, Qt.Key.Key_Return)
    key(window, Qt.Key.Key_Escape)


def run(output=None):
    app = create_application()
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / 'pages.gcp'
        storage.save(target, project.blank('Cross-sheet board'))
        engine, editor = create_window(target)
        assert engine.rootObjects()
        window = engine.rootObjects()[0]
        design = window.findChild(DesignCanvas, 'designCanvas')
        assert QTest.qWaitForWindowExposed(window, 4000)
        QTest.qWait(160)

        key(window, Qt.Key.Key_F2)
        set_field(window, 'sheetNameInput', 'SOURCE')
        click_item(window, 'fileNew')
        click_item(window, 'toolbarNewSheet')
        set_field(window, 'sheetNameInput', 'RECEIVER')
        assert editor.sheet_id == 'P2' and editor.get_sheet()['name'] == 'RECEIVER'
        right_click_item(window, 'nav-item-P2')
        click_item(window, 'sheetMoveUpMenu')
        assert [row['id'] for row in editor.sheetRows] == ['P2', 'P1']
        right_click_item(window, 'nav-item-P2')
        click_item(window, 'sheetMoveDownMenu')
        assert [row['id'] for row in editor.sheetRows] == ['P1', 'P2']
        click_item(window, 'newSheetButton')
        set_field(window, 'sheetNameInput', 'Scratch')
        assert editor.sheet_id == 'P3'
        right_click_item(window, 'nav-item-P3')
        click_item(window, 'sheetRemoveMenu')
        click_item(window, 'removeSheetApply')
        assert [row['id'] for row in editor.sheetRows] == ['P1', 'P2'] and editor.sheet_id == 'P1'
        key(window, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        assert [row['id'] for row in editor.sheetRows] == ['P1', 'P2', 'P3']
        key(window, Qt.Key.Key_Y, Qt.KeyboardModifier.ControlModifier)
        assert [row['id'] for row in editor.sheetRows] == ['P1', 'P2']

        add_testpoint(window, design, (-60, 0))
        draw_wire(window, design, [(-60, 20), (-60, 50), (40, 50)])
        click_item(window, 'tool-connector')
        set_field(window, 'property-connectorName', 'BUS')
        change_choice(window, 'choice-direction', Qt.Key.Key_Up)
        click_world(window, design, (40, 50))
        assert (mark := editor.item('connector', 'Link1'))['name'] == 'BUS' and mark['direction'] == 'output'
        key(window, Qt.Key.Key_Escape)
        click_item(window, 'tool-text')
        set_field(window, 'property-text', 'Signal source')
        set_field(window, 'property-size', '20')
        click_world(window, design, (-65, -45))
        assert editor.item('text', 'Text1')['size'] == 20
        key(window, Qt.Key.Key_Escape)
        click_item(window, 'zoomFit')
        page_one = design.viewport()

        click_item(window, 'sheetTab-P2')
        assert not editor.get_sheet()['parts'] and editor.sheet_id == 'P2'
        add_testpoint(window, design, (50, 0))
        draw_wire(window, design, [(50, 20), (50, 50), (-40, 50)])
        click_item(window, 'tool-connector')
        change_choice(window, 'choice-direction', Qt.Key.Key_Up)
        key(window, Qt.Key.Key_R)
        key(window, Qt.Key.Key_R)
        click_world(window, design, (-40, 50))
        assert (mark := editor.item('connector', 'Link1'))['rotation'] == 180 and mark['direction'] == 'input', mark
        key(window, Qt.Key.Key_Escape)
        add_testpoint(window, design, (100, 70))
        click_item(window, 'tool-noconnect')
        click_world(window, design, (0, 0))
        assert editor.statusError
        click_world(window, design, (100, 90))
        assert editor.get_sheet()['no_connects'] == [{'ref': 'TP3', 'pin': '1'}]
        key(window, Qt.Key.Key_Escape)
        click_item(window, 'zoomFit')
        assert len(editor.nets) == 1 and editor.nets[0]['pins'] == [['TP1', '1'], ['TP2', '1']]
        assert not editor.erc

        click_item(window, 'schematicTab')
        assert editor.sheet_id == 'P1' and design.viewport() == page_one
        click_world(window, design, (50, 50))
        assert editor.selected == ('connector', 'Link1')
        capture(window, output, 'source.png')
        click_item(window, 'connector-link-P2-Link1')
        assert editor.sheet_id == 'P2' and editor.selected == ('connector', 'Link1')
        click_item(window, 'zoomFit')
        capture(window, output, 'receiver.png')
        right_click(window, design.mapToScene(QPointF(*design.screen((-49, 50)))).toPoint())
        click_item(window, 'connector-jump-P1-Link1')
        assert editor.sheet_id == 'P1' and editor.selected == ('connector', 'Link1')

        click_item(window, 'menu-设计')
        click_item(window, 'schematicSettingsMenu')
        click_item(window, 'globalLabelsToggle')
        click_item(window, 'sheetScopeApply')
        assert not editor.globalLabels and editor.nets[0]['name'] == 'BUS'

        click_item(window, 'sheetTab-P2')
        click_item(window, 'zoomFit')
        click_world(window, design, (100, 90))
        assert editor.selected == ('noconnect', 'TP3.1')
        key(window, Qt.Key.Key_Delete)
        assert editor.get_sheet()['no_connects'] == []
        click_item(window, 'schematicTab')
        key(window, Qt.Key.Key_F8)
        assert editor.erc[0]['sheet'] == 'P2'
        click_item(window, 'issue-0')
        assert editor.sheet_id == 'P2' and editor.selected == ('part', 'TP3')
        click_item(window, 'bottom-checks')
        click_item(window, 'tool-noconnect')
        click_world(window, design, (100, 90))
        click_item(window, 'syncButton')
        click_item(window, 'syncApply')
        assert editor.view == 'pcb' and {item['ref'] for item in editor.doc['pcb']['placements']} == {'TP1', 'TP2', 'TP3'}
        click_item(window, 'nav-tab-2')
        for identity, at in (('TP1', (8, 12)), ('TP2', (28, 12)), ('TP3', (28, 22))):
            click_item(window, 'nav-item-' + identity)
            set_field(window, 'property-x', str(at[0]))
            set_field(window, 'property-y', str(at[1]))
        click_item(window, 'zoomFit')
        click_item(window, 'tool-route')
        click_world(window, design, (8, 12))
        click_world(window, design, (28, 12))
        assert not editor.drc and not editor.airwires and editor.doc['pcb']['tracks'][0]['net'] == 'BUS'
        key(window, Qt.Key.Key_Escape)
        capture(window, output, 'routed-pcb.png')
        click_item(window, 'nav-item-TP2')
        click_item(window, 'crossProbe')
        assert editor.sheet_id == 'P2' and editor.selected == ('part', 'TP2')
        key(window, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
        assert editor.revision == 2 and not editor.dirty
        assert editor.openProject(QUrl.fromLocalFile(str(target)))
        assert [row['name'] for row in editor.sheetRows] == ['SOURCE', 'RECEIVER'] and not editor.globalLabels
        assert not editor.erc and not editor.drc and len(editor.doc['pcb']['tracks']) == 1
        pdf = target.with_suffix('.pdf')
        assert editor.exportProject('pdf', QUrl.fromLocalFile(str(pdf))) and pdf.read_bytes().startswith(b'%PDF-')
        window.close()
        app.processEvents()
    print('GUI: sheet creation, renaming, reordering, delete/undo, page viewports, connector jumps, NC and ERC, cross-probing, PCB routing and save/reopen passed.', flush=True)


if __name__ == '__main__':
    run(Path('.artifacts/sheets-check'))
