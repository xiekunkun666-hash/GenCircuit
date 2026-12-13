from pathlib import Path
import tempfile

from PySide6.QtCore import Qt
from PySide6.QtGui import QVector3D
from PySide6.QtTest import QTest

from gencircuit import profile, project, storage
from gencircuit.app import create_application
from gencircuit.preview import FINISHES
from tests.gui_layout_clipboard import click_at, launch, move_at
from tests.gui_library import choose, drag, type_text
from tests.gui_pours import capture, click_item, find_item, key
from tests.gui_preview import face_color, image_color
from tests.gui_window_arrangement import open_library
from tests.gui_workspace import exists, ordered_row


KEY = Qt.Key
CONTROL = Qt.KeyboardModifier.ControlModifier


def run(output=None):
    app = create_application()
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / 'standalone.gcp'
        source = project.apply(project.blank('独立焊盘演示'), [
            {'op': 'pcb.stackup', 'count': 4},
            {'op': 'keepout.add', 'id': 'NoLands', 'shape': profile.rectangle([30, 19, 40, 25]), 'blocks': ['pad']},
            {'op': 'library.footprint.add', 'id': 'Workshop', 'name': '独立焊盘库'},
        ])
        storage.save(target, source)
        engine, window, editor = launch(target)
        canvas = find_item(window, 'designCanvas')
        assert not exists(window, 'tool-pad')
        click_item(window, 'pcbTab')
        ordered_row(window, ['tool-via', 'tool-pad', 'tool-shapedpad', 'tool-outline'])
        click_item(window, 'menu-放置')
        assert find_item(window, 'placePadMenu').property('chord') == 'P'
        capture(window, output, 'place-menu.png')
        click_item(window, 'placePadMenu')
        assert editor.tool == 'pad' and exists(window, 'choice-pad-side')
        move_at(window, canvas, (10, 10))
        assert canvas.snapshot['pad_ghost']['at'] == (10, 10) and not editor.doc['pcb']['pads']
        click_at(window, canvas, (10, 10))
        click_at(window, canvas, (35, 22))
        assert len(editor.doc['pcb']['pads']) == 1 and 'NoLands' in editor.statusText
        key(window, KEY.Key_Escape)
        click_at(window, canvas, (10, 10))
        assert editor.selected == ('pad', 'Pad1') and editor.canPickPadNet
        click_item(window, 'addPadNet')
        type_text(window, 'pcbNetName', 'TEST', True)
        assert editor.doc['pcb']['local_nets'] == ['TEST'] and editor.item('pad', 'Pad1')['net'] == 'TEST', editor.statusText
        choose(window, 'pad-shape-all', 1)
        assert editor.item('pad', 'Pad1')['shape'] == 'rect'
        for field, value in (('size-x', '4'), ('size-y', '2.5'), ('corner', '40')):
            type_text(window, 'pad-dimension-all-' + field, value, True)
        for field, value in (('slot', '2.4'), ('rotation', '30'), ('mask', '0.13')):
            type_text(window, 'property-pad-' + field, value, True)
        slot = editor.item('pad', 'Pad1')
        assert (slot['slot'], slot['drill'], slot['corner'], slot['rotation'], slot['mask']) == (2.4, 0.8, 20, 30, 0.13), slot
        capture(window, output, 'slot-properties.png')
        key(window, KEY.Key_P)
        assert editor.tool == 'pad'
        choose(window, 'choice-pad-side', 0)
        assert editor.pad_options['drill'] == 0
        click_at(window, canvas, (21, 10))
        key(window, KEY.Key_Escape)
        click_at(window, canvas, (21, 10))
        assert editor.selected == ('pad', 'Pad2') and editor.item('pad', 'Pad2')['net'] is None
        click_item(window, 'pickPadNet')
        assert editor.tool == 'padpick'
        click_at(window, canvas, (10, 10))
        assert editor.selected == ('pad', 'Pad2') and editor.item('pad', 'Pad2')['net'] == 'TEST' and editor.airwires
        drag(window, canvas, (21, 10), (20, 10))
        assert editor.item('pad', 'Pad2')['at'] == [20, 10]
        key(window, KEY.Key_X)
        click_at(window, canvas, (10, 10))
        click_at(window, canvas, (20, 10))
        assert editor.doc['pcb']['tracks'][0]['points'] == [[10, 10], [20, 10]] and not editor.airwires and not editor.drc
        key(window, KEY.Key_Escape)
        key(window, KEY.Key_Z, CONTROL)
        assert editor.airwires and not editor.doc['pcb']['tracks']
        key(window, KEY.Key_Y, CONTROL)
        assert not editor.airwires
        click_item(window, 'nav-tab-1')
        click_item(window, 'nav-branch-@nets')
        click_item(window, 'nav-item-TEST')
        assert editor.highlightedNet == 'TEST' and '2 焊盘' in editor.navigatorNets[0]['detail']
        click_item(window, 'clearNet')
        open_library(window, 'footprint', 'Workshop')
        if window.property('bottomPage'):
            key(window, KEY.Key_S)
        click_item(window, 'pcbTab')
        click_at(window, canvas, (10, 10))
        key(window, KEY.Key_C, CONTROL)
        click_item(window, 'libraryTab-footprint-Workshop')
        drawing = find_item(window, 'libraryCanvas')
        key(window, KEY.Key_V, CONTROL)
        move_at(window, drawing, (0, 0))
        capture(window, output, 'pad-library-paste.png')
        click_at(window, drawing, (0, 0))
        library_editor = editor.library_editor
        land = library_editor.entry()['pads'][0]
        assert (land['at'], land['slot'], land['rotation']) == ([0, 0], 2.4, 30) and 'net' not in land
        key(window, KEY.Key_C, CONTROL)
        click_item(window, 'pcbTab')
        key(window, KEY.Key_V, CONTROL)
        click_at(window, canvas, (27, 16))
        assert editor.selected == ('pad', 'Pad3') and editor.item('pad', 'Pad3')['slot'] == 2.4
        key(window, KEY.Key_S, CONTROL)
        assert storage.load(target)[0] == editor.doc and not editor.dirty
        click_item(window, 'pcbPreviewButton')
        click_item(window, 'toolbarPreview2D')
        face = find_item(window, 'boardFaceCanvas')
        assert face_color(window, face, (10, 10)).name() == find_item(window, 'boardPreview').property('backgroundColor')
        assert face_color(window, face, (10, 9.2)).name() == FINISHES['gold']
        capture(window, output, 'pad-preview.png')
        click_item(window, 'menu-视图')
        click_item(window, 'menuPreview3D')
        orbit = find_item(window, 'boardOrbitCanvas')
        click_item(window, 'orbitView-top')
        mesh, projection, rotation, *_ = orbit.render_state
        assert any(part.material == 'barrel' for part in mesh.ranges)
        hole = (projection * rotation).map(QVector3D(-15, 7.5, 0.8))
        assert image_color(window, orbit, ((1 + hole.x()) * orbit.width() / 2, (1 - hole.y()) * orbit.height() / 2)).name() == '#0a0e16'
        capture(window, output, 'pad-3d.png')
        window.close()
        app.processEvents()
        QTest.qWait(100)
    print('GUI: standalone pad placement, keepout, slot properties, local net and picker, route, undo/redo, footprint clipboard and 2D/3D openings passed.', flush=True)


if __name__ == '__main__':
    run(Path('.artifacts/independent-pads'))
