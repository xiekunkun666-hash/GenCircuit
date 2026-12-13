from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

from PySide6.QtCore import QSettings, Qt, qInstallMessageHandler
from PySide6.QtQuick import QSGRendererInterface
from PySide6.QtTest import QTest

from gencircuit import paint, paper, project, storage
from gencircuit.app import create_application, create_window
from gencircuit.canvas import DesignCanvas
from tests.gui_library import choose, type_text
from tests.gui_pours import capture, click_item, click_world, find_item, key
from tests.gui_schematic_editing import at_pixel, cursor, drag
from tests.gui_schematic_networks import menu
from tests.gui_schematic_signals import check_glyphs
from tests.gui_sheets import right_click
from tests.gui_workspace import exists, frame, ordered_row
from tests.test_schematic_shields import example_ops


KEY = Qt.Key
SHIFT = Qt.KeyboardModifier.ShiftModifier
CTRL = Qt.KeyboardModifier.ControlModifier


def click_shift(window, canvas, at):
    QTest.mouseClick(window, Qt.MouseButton.LeftButton, SHIFT, at_pixel(canvas, at), 28)
    QTest.qWait(75)


def verify(directory, output, notes):
    target = directory / 'schematic-shields.gcp'
    staged = [op for op in example_ops() if op['op'] in ('sheet.update', 'sheet.add', 'text.add', 'part.add', 'wire.add', 'label.add', 'pcb.outline')]
    storage.save(target, project.apply(project.blank('接口探针与备选电路'), staged))
    settings = QSettings(str(directory / 'shields.ini'), QSettings.Format.IniFormat)
    engine, editor = create_window(target, settings=settings)
    assert engine.rootObjects(), notes
    window = engine.rootObjects()[0]
    canvas = window.findChild(DesignCanvas, 'designCanvas')
    assert QTest.qWaitForWindowExposed(window, 4000), notes
    assert window.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL
    window.resize(1320, 805)
    QTest.qWait(150)
    editor.setGridChoice(editor.gridChoices.index('5'))
    ordered_row(window, ['tool-port', 'tool-noconnect', 'tool-connector', 'tool-schematic-testpoint', 'tool-graphic-polyline'])
    ordered_row(window, ['tool-graphic-ellipse', 'tool-mask', 'tool-graphic-rect'])
    click_item(window, 'menu-放置')
    menu_entries = ('placeDiffMarkerMenu', 'placeSchematicTestpoint', 'placeMaskRegion', 'placePartShield', 'placeBlockMenu')
    heights = [frame(window, name)[1] for name in menu_entries]
    assert heights == sorted(set(heights)), heights
    capture(window, output, '01-placement-menu.png')
    click_item(window, 'placeSchematicTestpoint')
    cursor(window, canvas, (-95, 2))
    assert canvas.snapshot['target'] == (-95, 0), canvas.snapshot['target']
    click_world(window, canvas, (-95, 2))
    key(window, KEY.Key_R)
    cursor(window, canvas, (110, 2))
    assert canvas.snapshot['ghost']['rotation'] == 90 and canvas.snapshot['target'] == (110, 0)
    click_world(window, canvas, (110, 2))
    key(window, KEY.Key_Escape)
    assert editor.net_membership['P1']['pin']['TP1.1'] == 'INPUT'
    assert editor.net_membership['P1']['pin']['TP2.1'] == 'OUTPUT'
    assert editor.item('part', 'TP2')['at'] == [130, 0]

    click_item(window, 'tool-mask')
    click_world(window, canvas, (150, -55))
    cursor(window, canvas, (305, 70))
    assert canvas.snapshot['mask_ghost']['points'] == [[150, -55], [305, 70]], canvas.snapshot['mask_ghost']
    click_shift(window, canvas, (305, 70))
    assert editor.selected == ('mask', 'Mask1') and editor.tool == 'select'
    assert editor.item('mask', 'Mask1')['points'] == [[150, -55], [305, 100]]
    assert {net['name'] for net in editor.nets} == {'INPUT', 'OUTPUT'}
    assert next(row for row in editor.navigatorObjects if row['id'] == 'R2')['masked']
    drag(window, canvas, (305, 100), (310, 65), preview='mask_drag')
    assert editor.item('mask', 'Mask1')['points'] == [[150, -55], [310, 65]]
    type_text(window, 'property-maskStroke', '2.3', True)
    assert editor.item('mask', 'Mask1')['width'] == 2.3
    capture(window, output, '02-region-properties.png')
    badge = paint.mask_badge(editor.item('mask', 'Mask1'), 1 / canvas.viewport()[0]).center()
    click_world(window, canvas, (badge.x(), badge.y()))
    assert not editor.item('mask', 'Mask1')['enabled']
    assert len(editor.nets) == 4
    capture(window, output, '03-region-collapsed.png')
    click_item(window, 'toggleSchematicMask')
    assert editor.item('mask', 'Mask1')['enabled']
    right_click(window, at_pixel(canvas, (310, 20)))
    assert find_item(window, 'maskContextToggle').property('text') == '收起屏蔽区域'
    key(window, KEY.Key_Escape)

    menu(window, '放置', 'placePartShield')
    assert find_item(window, 'shieldBOMNo').property('checked') and find_item(window, 'shieldPCBNo').property('checked')
    click_item(window, 'shieldPCBYes')
    click_item(window, 'shieldStyles')
    choose(window, 'shieldPattern', 1)
    type_text(window, 'shieldColor', '#5076aa')
    capture(window, output, '04-shield-options.png')
    click_item(window, 'shieldConfirm')
    assert editor.tool == 'part-shield', (editor.tool, notes)
    assert editor.doc['schematic']['shield_style'] == {'color': '#5076aa', 'pattern': 'diagonal'}
    click_world(window, canvas, (0, 0))
    assert (editor.item('part', 'R1')['in_bom'], editor.item('part', 'R1')['to_pcb']) == (False, True)
    assert editor.previewBom([])['parts'] == 2
    click_shift(window, canvas, (0, 0))
    assert (editor.item('part', 'R1')['in_bom'], editor.item('part', 'R1')['to_pcb']) == (True, False)
    assert editor.previewBom([])['parts'] == 3
    key(window, KEY.Key_Z, CTRL)
    assert not editor.item('part', 'R1')['in_bom']
    key(window, KEY.Key_Tab)
    assert find_item(window, 'shieldPCBYes').property('checked')
    click_item(window, 'shieldConfirm')
    drag(window, canvas, (-130, -43), (47, 23), preview='marquee')
    assert set(editor.selection) == {('part', 'R1'), ('part', 'TP1')}
    assert [row['references'] for row in editor.previewBom([])['rows']] == ['TP2']
    key(window, KEY.Key_Escape)
    key(window, KEY.Key_Escape)
    capture(window, output, '05-hatched-symbols.png')

    window.resize(1000, 680)
    QTest.qWait(140)
    check_glyphs(window, ['tool-schematic-testpoint', 'tool-mask'])
    capture(window, output, '06-narrow-editor.png')
    menu(window, '设计', 'syncForwardMenu')
    click_item(window, 'syncApply')
    assert editor.view == 'pcb' and set(editor.places_by_uid) == {editor.item('part', ref)['uid'] for ref in ('R1', 'TP1', 'TP2')}
    assert not exists(window, 'tool-schematic-testpoint') and not exists(window, 'tool-mask')
    assert {name for name in editor.pcb_nets()} == {'INPUT', 'OUTPUT'}
    key(window, KEY.Key_S, CTRL)
    saved, _ = storage.load(target)
    assert saved == editor.doc and not editor.dirty
    pdf = (output or directory) / 'schematic-shields.pdf'
    paper.write_schematic_pdf(saved, pdf)
    payload = pdf.read_bytes()
    assert payload.startswith(b'%PDF-') and len(re.findall(rb'/Type\s*/Page\b', payload)) == 2
    assert re.search(rb'/FontFile[23]?\b', payload)
    errors = [message for message in notes if any(code in message for code in ('ReferenceError:', 'TypeError:', 'Unable to assign', 'Binding loop'))]
    assert not errors, errors
    window.close()
    QTest.qWait(100)
    reopened_engine, reopened = create_window(target, settings=settings)
    assert reopened_engine.rootObjects() and reopened.doc == saved
    reopened_engine.rootObjects()[0].close()


def run(output=None):
    notes = []
    handler = qInstallMessageHandler(lambda mode, context, message: notes.append(message))
    app = create_application()
    try:
        with TemporaryDirectory() as folder:
            verify(Path(folder), output, notes)
    finally:
        qInstallMessageHandler(handler)
    print('GUI: Windows/OpenGL placement order, probe rotation, region sizing and collapse, component shielding, PCB sync and PDF verified.', flush=True)


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None)
