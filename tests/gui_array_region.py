from pathlib import Path
import tempfile

from PySide6.QtCore import Qt, qInstallMessageHandler
from PySide6.QtQuick import QSGRendererInterface
from PySide6.QtTest import QTest

from gencircuit import project, storage
from gencircuit.app import create_application, create_window
from gencircuit.canvas import DesignCanvas
from gencircuit.demo import led_demo
from tests.gui_arrange import select_parts
from tests.gui_library import pick_menu_text
from tests.gui_pours import capture, click_item, click_world, find_item, key
from tests.gui_schematic_editing import drag
from tests.gui_workspace import exists, ordered_row
from tests.test_array_region import placements


KEY = Qt.Key
CTRL = Qt.KeyboardModifier.ControlModifier
SHIFT = Qt.KeyboardModifier.ShiftModifier


def replace_digits(window, name, digits):
    click_item(window, name)
    key(window, KEY.Key_A, CTRL)
    for digit in digits:
        QTest.keyClick(window, getattr(KEY, f'Key_{digit}'))


def verify(app, target, output):
    original, _ = storage.save(target, led_demo())
    engine, editor = create_window(target)
    window, = engine.rootObjects()
    assert QTest.qWaitForWindowExposed(window, 4000)
    assert window.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL
    QTest.qWait(160)
    canvas = window.findChild(DesignCanvas, 'designCanvas')
    ordered_row(window, ['editRedo', 'arrayButton', 'filterButton', 'findButton'])
    assert not find_item(window, 'arrayButton').isEnabled()
    select_parts(window, canvas, editor, 'part', ('R1',))
    click_item(window, 'menu-编辑')
    click_item(window, 'arrayObjectsMenu')
    QTest.qWait(200)
    click_item(window, 'arrayFit')
    assert canvas.snapshot['paste_preview'] and not editor.dirty
    assert '新增 3 组' in find_item(window, 'arrayPreviewCount').property('text')
    capture(window, output, 'schematic-array.png')
    replace_digits(window, 'arrayRows', '0')
    QTest.qWait(190)
    assert exists(window, 'arrayError') and not find_item(window, 'arrayApply').isEnabled()
    assert canvas.snapshot['paste_preview'] is None and editor.doc == original
    replace_digits(window, 'arrayColumns', '3')
    pitch = float(find_item(window, 'arrayPitchX').property('text'))
    replace_digits(window, 'arrayRows', '1')
    QTest.keyClick(window, KEY.Key_Return)
    QTest.qWait(110)
    assert editor.tool == 'select' and not exists(window, 'arrayInspector')
    assert editor.selection == (('part', 'R2'), ('part', 'R3')), editor.selection
    assert editor.item('part', 'R2')['at'] == [-30 + pitch, -50]
    assert editor.item('part', 'R3')['at'] == [-30 + 2 * pitch, -50]
    ready = editor.doc
    key(window, KEY.Key_Z, CTRL)
    assert editor.doc == original
    key(window, KEY.Key_Y, CTRL)
    assert editor.doc == ready

    window.resize(1000, 660)
    QTest.qWait(170)
    ordered_row(window, ['editRedo', 'arrayButton', 'filterButton', 'pdfButton', 'bomButton', 'toolbarSettingsButton'])
    assert not exists(window, 'toolbarOverflow')
    click_item(window, 'pcbTab')
    click_item(window, 'zoomFit')
    ordered_row(window, ['editRedo', 'arrayButton', 'filterButton', 'pcbPreviewButton', 'tool-measure', 'gerberButton', 'cplButton', 'bomButton'])
    assert not exists(window, 'toolbarOverflow')
    select_parts(window, canvas, editor, 'placement', ('D1',))
    click_item(window, 'arrayButton')
    click_item(window, 'arrayCircle')
    click_item(window, 'arrayPickCenter')
    assert canvas.arrayPick == 'center'
    click_world(window, canvas, [29, 11.75])
    QTest.qWait(190)
    assert not canvas.arrayPick
    assert float(find_item(window, 'arrayCenterX').property('text')) == 29
    assert float(find_item(window, 'arrayCenterY').property('text')) == 11.75
    assert editor.doc == ready and canvas.snapshot['array_overlay'][2] == (29, 11.75)
    capture(window, output, 'pcb-circle-array-compact.png')
    click_item(window, 'arrayApply')
    assert len(editor.sheets) == 2
    assert {part['ref'] for part in editor.sheets[-1]['parts']} == {'D2', 'D3', 'D4'}
    assert set(placements(editor.doc)) - set(placements(ready)) == {'D2', 'D3', 'D4'}
    key(window, KEY.Key_Z, CTRL)
    assert editor.doc == ready

    select_parts(window, canvas, editor, 'placement', ('R1', 'D1'))
    click_item(window, 'menu-布局')
    pick_menu_text(window, '分布')
    click_item(window, 'layoutDistribute-region')
    assert editor.tool == 'region'
    drag(window, canvas, [3, 3], [5, 5], preview='region_overlay')
    assert exists(window, 'regionError') and not find_item(window, 'regionApply').isEnabled()
    assert editor.doc == ready and not canvas.snapshot['paste_preview']
    drag(window, canvas, [2, 3], [42, 24], preview='region_overlay')
    assert editor.doc == ready and canvas.regionInfo['ready']
    capture(window, output, 'pcb-region-compact.png')
    key(window, KEY.Key_Escape)
    assert editor.tool == 'select' and editor.doc == ready
    assert not canvas.snapshot['region_overlay'] and not exists(window, 'regionInspector')
    key(window, KEY.Key_P, SHIFT)
    assert editor.tool == 'region'
    drag(window, canvas, [42, 24], [2, 3], preview='region_overlay')
    expected = project.apply(ready, [{'op': 'pcb.place_region', 'refs': ['R1', 'D1'], 'bounds': [2, 3, 42, 24],
                                      'spacing': 2, 'grid': 0.25}])
    replace_digits(window, 'regionSpacing', '2')
    QTest.keyClick(window, KEY.Key_Return)
    QTest.qWait(130)
    assert editor.doc == expected
    assert editor.tool == 'select' and not exists(window, 'regionInspector')
    key(window, KEY.Key_Z, CTRL)
    assert editor.doc == ready
    key(window, KEY.Key_Y, CTRL)
    assert editor.doc == expected
    click_item(window, 'fileSave')
    assert not editor.dirty and storage.load(target)[0] == editor.doc
    window.close()
    app.processEvents()
    reopened, saved = create_window(target)
    saved_window, = reopened.rootObjects()
    assert QTest.qWaitForWindowExposed(saved_window, 4000)
    assert saved.doc == {**expected, 'revision': original['revision'] + 1}
    saved_window.close()
    app.processEvents()


def run(output=None):
    notes = []
    handler = qInstallMessageHandler(lambda mode, context, message: notes.append(message))
    try:
        app = create_application()
        with tempfile.TemporaryDirectory() as folder:
            verify(app, Path(folder) / 'array-and-region.gcp', output)
        errors = [message for message in notes if any(term in message for term in ('ReferenceError', 'TypeError', 'Binding loop', 'Unable to assign'))]
        assert not errors, errors
    finally:
        qInstallMessageHandler(handler)
    print('GUI: schematic array, PCB center pick, region preview, invalid input, immediate Enter, cancel, undo/redo, compact toolbars, and reopen passed.', flush=True)


if __name__ == '__main__':
    run(Path('.artifacts/release-0.10.0'))
