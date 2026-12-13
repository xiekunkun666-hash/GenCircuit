from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

from PySide6.QtCore import QSettings, Qt, qInstallMessageHandler
from PySide6.QtQuick import QSGRendererInterface
from PySide6.QtTest import QTest

from gencircuit import paper, project, storage
from gencircuit.app import create_application, create_window
from gencircuit.canvas import DesignCanvas
from tests.gui_library import choose, type_text
from tests.gui_pours import capture, click_item, click_world, find_item, key
from tests.gui_schematic_editing import at_pixel, cursor
from tests.gui_schematic_signals import check_glyphs, double_click
from tests.gui_sheets import right_click
from tests.gui_workspace import exists, frame, ordered_row
from tests.test_network_marks import example


KEY = Qt.Key
CTRL = Qt.KeyboardModifier.ControlModifier


def menu(window, parent, item):
    click_item(window, 'menu-' + parent)
    click_item(window, item)


def staged_document():
    source = project.apply(example(), [{'op': 'diffmarker.remove', 'id': 'DiffP'}, {'op': 'diffmarker.remove', 'id': 'DiffN'},
                                       {'op': 'pcb.rules', 'rules': {'route_width': None, 'max_track_width': None}}])
    source['pcb'].pop('diff_pairs')
    return source


def verify(directory, output, notes):
    path = directory / 'networks.gcp'
    storage.save(path, staged_document())
    settings = QSettings(str(directory / 'networks.ini'), QSettings.Format.IniFormat)
    engine, editor = create_window(path, settings=settings)
    assert engine.rootObjects(), notes
    window = engine.rootObjects()[0]
    canvas = window.findChild(DesignCanvas, 'designCanvas')
    assert QTest.qWaitForWindowExposed(window, 4000), notes
    assert window.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL
    window.resize(1280, 805)
    QTest.qWait(190)
    ordered_row(window, ['tool-short', 'tool-power', 'tool-port'])
    ordered_row(window, ['tool-graphic-arc', 'tool-junction', 'tool-graphic-bezier', 'tool-diffmarker', 'tool-graphic-circle'])
    click_item(window, 'menu-放置')
    assert frame(window, 'placeShortMenu')[1] < frame(window, 'placePowerMenu')[1] < frame(window, 'placePortMenu')[1]
    assert frame(window, 'placeJunctionMenu')[1] < frame(window, 'placeDiffMarkerMenu')[1] < frame(window, 'placeBlockMenu')[1]
    click_item(window, 'placePowerMenu')
    ordered = [frame(window, 'placePower-' + style)[1] for style in ('vcc', '5v', 'gnd', 'agnd', 'pe')]
    assert ordered == sorted(set(ordered)), ordered
    capture(window, output, '01-power-menu.png')
    click_item(window, 'placePower-vcc')
    assert editor.tool == 'power'
    key(window, KEY.Key_R)
    cursor(window, canvas, (-101, 185))
    kind, preview, at = canvas.snapshot['net_marker_ghost']
    assert (kind, preview['rotation'], at) == ('power', 90, (-100.0, 185.0)), (kind, preview, at)
    click_world(window, canvas, (-101, 185))
    assert editor.net_membership['P1']['power']['Power2'] == 'VCC'
    key(window, KEY.Key_Escape)
    click_item(window, 'tool-power')
    click_item(window, 'toolbarPower-pe')
    assert editor.marker_options['power']['style'] == 'pe'
    key(window, KEY.Key_Escape)

    click_item(window, 'tool-label')
    type_text(window, 'property-labelText', 'SUPPLY', True)
    before = editor.doc
    click_world(window, canvas, (-82, 185))
    assert exists(window, 'wireMergeConfirm') and editor.doc is before
    assert exists(window, 'wireMergeOption-SUPPLY') and exists(window, 'wireMergeOption-VCC')
    capture(window, output, '02-strict-network-merge.png')
    click_item(window, 'wireMergeCancel')
    assert editor.doc is before
    click_world(window, canvas, (-82, 185))
    click_item(window, 'wireMergeShort')
    assert editor.doc is before and editor.tool == 'short'
    key(window, KEY.Key_Escape)
    click_item(window, 'tool-label')
    click_world(window, canvas, (-82, 185))
    click_item(window, 'wireMergeConfirm')
    assert editor.wire_data['aliases'] == {'SUPPLY': 'VCC'}
    assert editor.wire_data['wire_names']['P1']['W1'] == ['VCC']
    key(window, KEY.Key_Escape)
    key(window, KEY.Key_Z, CTRL)
    assert editor.doc == before
    key(window, KEY.Key_Y, CTRL)

    menu(window, '设置', 'wireNetworkSettingsMenu')
    choose(window, 'wireNetworkMode', 1)
    click_item(window, 'sheetScopeApply')
    assert editor.wireNetworkMode == 'flexible'
    click_item(window, 'tool-label')
    type_text(window, 'property-labelText', 'VCC_ALIAS', True)
    click_world(window, canvas, (-125, 185))
    assert not exists(window, 'wireMergeConfirm')
    key(window, KEY.Key_Escape)
    click_world(window, canvas, (-134, 185))
    assert editor.selected == ('wire', 'W1'), editor.selected
    assert find_item(window, 'property-wireNetNames').property('text') == 'VCC、VCC_ALIAS'
    assert editor.wire_data['aliases']['VCC_ALIAS'] == 'VCC'
    capture(window, output, '03-flexible-network-names.png')
    right_click(window, at_pixel(canvas, (-134, 185)))
    click_item(window, 'wireContextHighlight')
    assert editor.highlighted_net == 'VCC'
    right_click(window, at_pixel(canvas, (-134, 185)))
    click_item(window, 'wireContextClearHighlight')
    assert not editor.highlighted_net
    click_item(window, 'tool-wire')
    key(window, KEY.Key_Tab)
    type_text(window, 'wireNameInput', 'SYNC')
    click_item(window, 'wireNameConfirm')
    assert editor.wire_name == 'SYNC'
    key(window, KEY.Key_Escape)

    menu(window, '放置', 'placeDiffMarkerMenu')
    click_world(window, canvas, (20, 0))
    assert len(editor.wire_data['pairs']) == 0 and any(issue['code'] == 'diffmarker-unpaired' for issue in editor.erc)
    key(window, KEY.Key_Escape)
    click_item(window, 'tool-diffmarker')
    click_world(window, canvas, (20, 85))
    key(window, KEY.Key_Escape)
    auto, = editor.wire_data['pairs']
    double_click(window, canvas, (48, -10))
    type_text(window, 'wireNameInput', '接口 TX')
    click_item(window, 'wireNameConfirm')
    assert editor.item('diffmarker', 'Diff1')['name'] == '接口 TX' and editor.wire_data['pairs'] == [auto]
    assert editor.net_membership['P1']['diffmarker'] == {'Diff1': 'USB_P', 'Diff2': 'USB_N'}
    capture(window, output, '04-schematic-editing.png')

    window.resize(1000, 660)
    QTest.qWait(170)
    check_glyphs(window, ['tool-power', 'tool-diffmarker'])
    menu(window, '设计', 'diffPairManagerMenu')
    assert find_item(window, 'diffPairSource').property('text') == '标识生成 · 只读'
    assert not find_item(window, 'diffPairNegative').isEnabled()
    capture(window, output, '05-differential-manager.png')
    click_item(window, 'diffPairAdd')
    type_text(window, 'diffPairName', 'USB')
    names = [''] + editor.diffPairDraft('schematic')['networks']
    choose(window, 'diffPairPositive', names.index('USB_P'))
    choose(window, 'diffPairNegative', names.index('USB_N'))
    click_item(window, 'diffPairApply')
    assert editor.doc['schematic']['diff_pairs'][0]['name'] == 'USB', editor.notice
    click_item(window, 'diffPairConfirm')

    menu(window, '设计', 'schematicPcbWidthsMenu')
    assert find_item(window, 'schematicWidthsEnabled').property('checked')
    type_text(window, 'schematicWidthDefault', '0.33')
    type_text(window, 'schematicWidthMax', '0.28')
    click_item(window, 'schematicWidthsApply')
    assert exists(window, 'schematicWidthError')
    type_text(window, 'schematicWidthMax', '0.38')
    click_item(window, 'schematicWidthsApply')
    assert editor.doc['schematic']['pcb_widths']['route_width'] == 0.33

    menu(window, '设计', 'syncForwardMenu')
    assert find_item(window, 'syncCount').property('text').startswith('0 / 0')
    click_item(window, 'syncIncludeRules')
    assert find_item(window, 'syncCount').property('text').startswith('3 / 3')
    capture(window, output, '06-import-design-rules.png')
    click_item(window, 'syncApply')
    assert editor.view == 'pcb' and len(editor.doc['pcb']['diff_pairs']) == 2
    assert editor.doc['pcb']['rules']['route_width'] == 0.33 and editor.doc['pcb']['rules']['max_track_width'] == 0.38
    assert [track['width'] for track in editor.doc['pcb']['tracks']] == [0.26] * 3
    menu(window, '设计', 'diffPairManagerMenu')
    assert find_item(window, 'diffPairSource').property('text') == '来自原理图 · 只读'
    assert find_item(window, 'diffPairPositiveLength').property('text') == '34.000 mm'
    assert find_item(window, 'diffPairDelta').property('text') == '0.000 mm'
    capture(window, output, '07-pcb-pair-length.png')
    click_item(window, 'diffPairConfirm')
    key(window, KEY.Key_S, CTRL)
    saved, _ = storage.load(path)
    assert saved == editor.doc and project.check(saved, 'all') == {'schematic': [], 'pcb': []}
    pdf = (output or directory) / 'schematic-networks.pdf'
    paper.write_schematic_pdf(saved, pdf)
    content = pdf.read_bytes()
    assert content.startswith(b'%PDF-') and len(re.findall(rb'/Type\s*/Page\b', content)) == 2
    assert not [note for note in notes if any(error in note for error in ('ReferenceError:', 'TypeError:', 'Binding loop'))], notes
    window.close()


def run(output=None):
    notes = []
    app = create_application()
    qInstallMessageHandler(lambda mode, context, message: notes.append(message))
    try:
        with TemporaryDirectory() as folder:
            verify(Path(folder), output, notes)
        app.processEvents()
    finally:
        qInstallMessageHandler(None)
    print('GUI: Windows/OpenGL power and differential marks, strict/flexible wires, selective PCB rules, save and PDF verified.', flush=True)


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None)
