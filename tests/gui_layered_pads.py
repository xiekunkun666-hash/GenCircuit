from pathlib import Path
import tempfile

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from gencircuit import project, storage
from gencircuit.app import create_application
from gencircuit.preview import FINISHES
from tests.gui_layout_clipboard import click_at, launch
from tests.gui_library import choose, type_text
from tests.gui_pours import capture, click_item, find_item, key
from tests.gui_preview import face_color, image_color, orbit_color
from tests.gui_window_arrangement import open_library
from tests.gui_workspace import exists
from tests.test_layered_pads import example, record


KEY = Qt.Key
CONTROL = Qt.KeyboardModifier.ControlModifier


def span(window, layer_count):
    if window.property('rightPage') != 'layers':
        click_item(window, 'right-layers')
    click_item(window, 'stackupButton')
    field = find_item(window, 'stackupCount')
    field.forceActiveFocus()
    current = field.property('value')
    for _ in range(abs(layer_count - current) // 2):
        key(window, KEY.Key_Up if layer_count > current else KEY.Key_Down)
    assert field.property('value') == layer_count
    click_item(window, 'stackupApply')


def run(output=None):
    app = create_application()
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / 'layered.gcp'
        document = project.apply(example(), [{'op': 'pad.add', 'id': 'RouteEnd', 'at': [21, 10], 'net': 'LINK'}])
        storage.save(target, document)
        engine, window, editor = launch(target)
        canvas = find_item(window, 'designCanvas')
        assert not exists(window, 'pad-size-custom')
        click_item(window, 'pcbTab')
        click_at(window, canvas, (12, 10))
        assert editor.selected == ('pad', 'Stack')
        assert find_item(window, 'pad-size-custom').property('active')
        capture(window, output, 'pcb-layer-table.png')
        assert not find_item(window, 'pad-dimension-In1.Cu-corner').isEnabled()
        click_item(window, 'preview-pad-layer-In1.Cu')
        assert editor.active_layer == 'In1.Cu' and not canvas._copper_target((14.4, 10))[2]
        type_text(window, 'pad-dimension-In1.Cu-size-y', '2.7', True)
        assert record(editor.doc)['layer_shapes']['In1.Cu']['size'] == [2.7, 2.7]
        assert find_item(window, 'pad-dimension-In1.Cu-size-x').property('text') == '2.7'
        type_text(window, 'pad-dimension-In1.Cu-size-x', '0.3', True)
        assert find_item(window, 'pad-dimension-In1.Cu-size-x').property('text') == '2.7'
        assert '内层 1' in editor.statusText
        assert image_color(window, canvas, canvas.screen((14.15, 9.55))).name() != '#e6b861'
        click_item(window, 'preview-pad-layer-In2.Cu')
        assert canvas._copper_target((14.4, 10))[2] and editor.active_layer == 'In2.Cu'
        assert image_color(window, canvas, canvas.screen((14.15, 9.55))).name() == '#e6b861'
        canvas.forceActiveFocus()
        key(window, KEY.Key_X)
        click_at(window, canvas, (14.3, 10))
        click_at(window, canvas, (21, 10))
        assert editor.doc['pcb']['tracks'][-1]['layer'] == 'In2.Cu' and not editor.airwires and not editor.drc
        key(window, KEY.Key_Escape)
        key(window, KEY.Key_Z, CONTROL)
        assert len(editor.doc['pcb']['tracks']) == 2
        span(window, 2)
        assert editor.copper == ('F.Cu', 'B.Cu')
        click_at(window, canvas, (12, 10))
        if window.property('rightPage') != 'properties':
            click_item(window, 'right-properties')
        inactive = find_item(window, 'pad-dimension-In2.Cu-size-x')
        assert not inactive.isEnabled() and inactive.property('font').strikeOut()
        capture(window, output, 'pcb-removed-layers.png')
        span(window, 6)
        assert len(editor.copper) == 6
        click_at(window, canvas, (12, 10))
        if window.property('rightPage') != 'properties':
            click_item(window, 'right-properties')
        assert record(editor.doc)['layer_shapes']['In1.Cu']['size'] == [2.7, 2.7]
        assert find_item(window, 'pad-dimension-In3.Cu-size-x').property('text') == '4'
        click_item(window, 'pad-size-common')
        assert 'layer_shapes' not in record(editor.doc) and exists(window, 'pad-shape-all')
        capture(window, output, 'pcb-common.png')
        canvas.forceActiveFocus()
        key(window, KEY.Key_Z, CONTROL)
        assert 'layer_shapes' in record(editor.doc) and exists(window, 'pad-shape-In3.Cu')
        key(window, KEY.Key_C, CONTROL)
        open_library(window, 'footprint', 'LayeredLead')
        if window.property('bottomPage'):
            key(window, KEY.Key_S)
        drawing = find_item(window, 'libraryCanvas')
        controller = editor.library_editor
        drawing.forceActiveFocus()
        key(window, KEY.Key_V, CONTROL)
        assert controller.tool == 'paste'
        click_at(window, drawing, (1, 2))
        assert controller.entry()['pads'][-1]['layer_shapes'] == record(editor.doc)['layer_shapes']
        drawing.forceActiveFocus()
        key(window, KEY.Key_Z, CONTROL)
        assert len(controller.entry()['pads']) == 1
        click_at(window, drawing, (1, -0.5))
        assert controller.selected == ('pads', '1')
        click_item(window, 'preview-pad-layer-B.Cu')
        assert drawing.snapshot['pad_layer'] == 'B.Cu'
        choose(window, 'pad-shape-B.Cu', 1)
        assert controller.selected_entry()['layer_shapes']['B.Cu']['shape'] == 'rect'
        type_text(window, 'pad-dimension-B.Cu-corner', '100', True)
        assert controller.selected_entry()['layer_shapes']['B.Cu']['corner'] == 50, editor.statusText
        assert image_color(window, drawing, drawing.screen((2.6, -0.5))).name() == '#e6b861'
        assert image_color(window, drawing, drawing.screen((3.7, -0.5))).name() != '#e6b861'
        QTest.mouseMove(window, drawing.mapToScene(drawing.boundingRect().center()).toPoint())
        capture(window, output, 'footprint-layer-table.png')
        type_text(window, 'pad-dimension-B.Cu-corner', '32.5', True)
        assert find_item(window, 'pad-dimension-B.Cu-corner').property('text') == '100'
        click_item(window, 'pcbTab')
        click_item(window, 'pcbPreviewButton')
        click_item(window, 'toolbarPreview2D')
        face = find_item(window, 'boardFaceCanvas')
        capture(window, output, '2d-top.png')
        top_color = face_color(window, face, (13.7, 10)).name()
        assert top_color == FINISHES['gold'], (top_color, face.rulerViewport, face.options, record(editor.doc))
        click_item(window, 'flipPreviewButton')
        assert face_color(window, face, (13.7, 10)).name() != FINISHES['gold']
        capture(window, output, '2d-bottom.png')
        click_item(window, 'menu-视图')
        click_item(window, 'menuPreview3D')
        orbit = find_item(window, 'boardOrbitCanvas')
        click_item(window, 'orbitView-top')
        model = editor.preview_board()
        assert not find_item(window, 'boardPreview').property('glError')
        assert orbit_color(window, orbit, (13.7, 10), model.thickness / 2, model.center).red() > 170
        type_text(window, 'previewLayerGap', '2.4', True)
        assert orbit.render_state[4] == 2.4 and any(part.material == 'foil' for part in orbit.render_state[0].ranges)
        click_item(window, 'orbitReset')
        capture(window, output, '3d-exploded.png')
        click_item(window, 'pcbTab')
        if window.property('bottomPage'):
            key(window, KEY.Key_S)
        window.resize(1000, 730)
        QTest.qWait(150)
        click_at(window, canvas, (12, 10))
        row = find_item(window, 'pad-shape-F.Cu')
        assert row.width() > 41
        capture(window, output, 'pcb-compact.png')
        key(window, KEY.Key_S, CONTROL)
        assert storage.load(target)[0] == editor.doc and not editor.dirty
        window.close()
        app.processEvents()
        reopened, saved_window, saved_editor = launch(target)
        assert not saved_editor.dirty and record(saved_editor.doc)['layer_shapes']['In1.Cu']['size'] == [2.7, 2.7]
        saved_window.close()
        app.processEvents()
    print('GUI: per-layer editing, removed rows, routing, undo, footprint clipboard, 2D/3D, compact panel and reopen passed.', flush=True)


if __name__ == '__main__':
    run(Path('.artifacts/layered-pads-ui'))
