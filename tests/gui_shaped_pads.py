from pathlib import Path
import tempfile

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from gencircuit import board, library, project, storage
from gencircuit.app import create_application
from gencircuit.preview import FINISHES
from tests.gui_layout_clipboard import click_at, launch, move_at, world_position
from tests.gui_library import choose, drag, type_text
from tests.gui_pours import capture, click_item, find_item, key
from tests.gui_preview import face_color, orbit_color
from tests.gui_window_arrangement import open_library
from tests.gui_workspace import exists, ordered_row

KEY = Qt.Key
CONTROL = Qt.KeyboardModifier.ControlModifier
RIGHT = Qt.MouseButton.RightButton


def double_click(window, canvas, at):
    QTest.mouseDClick(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, world_position(canvas, at), 25)
    QTest.qWait(110)


def run(output=None):
    app = create_application()
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / 'shaped.gcp'
        source = project.apply(project.blank('异形焊盘绘制'), [
            {'op': 'pcb.stackup', 'count': 4},
            {'op': 'pcb.net.add', 'name': 'DATA'},
            {'op': 'pcb.net.add', 'name': 'GND'},
            {'op': 'pad.add', 'id': 'Receiver', 'at': [25, 9], 'net': 'DATA', 'drill': 0},
            {'op': 'library.footprint.add', 'id': 'Workshop', 'name': '触片封装'},
        ])
        storage.save(target, source)
        engine, window, editor = launch(target)
        canvas = find_item(window, 'designCanvas')
        assert not exists(window, 'tool-shapedpad')
        click_item(window, 'pcbTab')
        ordered_row(window, ['tool-via', 'tool-pad', 'tool-shapedpad', 'tool-outline'])
        click_item(window, 'menu-放置')
        assert find_item(window, 'placePadMenu').y() < find_item(window, 'placeShapedPadMenu').y()
        capture(window, output, 'pcb-place-menu.png')
        click_item(window, 'placeShapedPadMenu')
        assert editor.tool == 'shapedpad' and canvas.padOutline.cornerLabel == '45°'
        key(window, KEY.Key_L)
        assert canvas.padOutline.cornerLabel == '90°'
        key(window, KEY.Key_L)
        assert canvas.padOutline.cornerLabel == '任意角度'
        for at in ((9, 8), (16, 8), (16, 14), (14, 14), (14, 11), (9, 11)):
            click_at(window, canvas, at)
        move_at(window, canvas, (8, 12))
        assert len(canvas.snapshot['pad_outline'][0]) == 6
        capture(window, output, 'pcb-draft.png')
        click_at(window, canvas, (8, 12), button=RIGHT)
        assert exists(window, 'confirmShapedPad'), editor.statusText
        assert len(editor.doc['pcb']['pads']) == 1
        capture(window, output, 'pcb-placement-dialog.png')
        type_text(window, 'shapedPadNumber', 'A1')
        type_text(window, 'shapedPadMask', 'no')
        click_item(window, 'confirmShapedPad')
        assert exists(window, 'confirmShapedPad') and canvas.padOutline.errorText
        type_text(window, 'shapedPadMask', '0.15')
        choose(window, 'shapedPadNet', 2)
        click_item(window, 'confirmShapedPad')
        assert editor.selected == ('pad', 'Pad1'), editor.statusText
        pad = editor.item('pad', 'Pad1')
        assert (pad['number'], pad['shape'], pad['mask'], pad['net']) == ('A1', 'polygon', 0.15, 'DATA'), pad
        assert editor.airwires
        click_at(window, canvas, (10, 13))
        assert not editor.selected, editor.selected
        click_at(window, canvas, (10, 9))
        click_item(window, 'editPcbPadOutline')
        assert editor.tool == 'padoutline'
        drag(window, canvas, (9, 8), (8, 8))
        pad = library.make_pad(editor.item('pad', 'Pad1'))
        assert (8, 8) in pad.core_points(pad.at), pad
        double_click(window, canvas, (8, 8))
        assert exists(window, 'padVertexX')
        type_text(window, 'padVertexX', '7.75')
        capture(window, output, 'pcb-vertex-dialog.png')
        click_item(window, 'confirmPadVertex')
        double_click(window, canvas, (12, 8))
        assert len(editor.item('pad', 'Pad1')['outline']) == 7
        key(window, KEY.Key_Delete)
        assert len(editor.item('pad', 'Pad1')['outline']) == 6
        capture(window, output, 'pcb-outline-editor.png')
        key(window, KEY.Key_Return)
        assert editor.tool == 'select' and editor.selected == ('pad', 'Pad1')
        key(window, KEY.Key_X)
        click_at(window, canvas, (15, 9))
        click_at(window, canvas, (25, 9))
        assert editor.doc['pcb']['tracks'][0]['points'] == [[15, 9], [25, 9]], editor.doc['pcb']['tracks']
        assert not editor.airwires and not editor.drc
        key(window, KEY.Key_Escape)
        click_item(window, 'pcbPreviewButton')
        click_item(window, 'toolbarPreview2D')
        face = find_item(window, 'boardFaceCanvas')
        assert face_color(window, face, (15, 12)).name() == FINISHES['gold']
        assert face_color(window, face, (10, 13)).name() != FINISHES['gold']
        capture(window, output, 'pcb-2d.png')
        click_item(window, 'menu-视图')
        click_item(window, 'menuPreview3D')
        orbit = find_item(window, 'boardOrbitCanvas')
        click_item(window, 'orbitView-top')
        center = editor.preview_board().center
        assert orbit_color(window, orbit, (15, 12), 0.8, center).red() > 170
        notch = orbit_color(window, orbit, (10, 13), 0.8, center)
        assert notch.blue() > notch.red()
        capture(window, output, 'pcb-3d.png')

        click_item(window, 'pcbTab')
        open_library(window, 'footprint', 'Workshop')
        if window.property('bottomPage'):
            key(window, KEY.Key_S)
        drawing = find_item(window, 'libraryCanvas')
        ordered_row(window, ['libraryTool-pad', 'libraryTool-shapedpad', 'libraryTool-line'])
        click_item(window, 'menu-放置')
        assert not exists(window, 'placeShapedPadMenu')
        click_item(window, 'placeLibraryShapedPad')
        points = ((-3, -2), (2, -2), (2, 1), (-0.5, 1), (-0.5, 2.5), (-3, 2.5))
        for at in points:
            click_at(window, drawing, at)
        key(window, KEY.Key_Return)
        assert exists(window, 'confirmShapedPad') and not exists(window, 'shapedPadNet')
        choose(window, 'shapedPadLayer', 2)
        type_text(window, 'shapedPadSlot', '1.2')
        click_item(window, 'confirmShapedPad')
        controller = editor.library_editor
        item = controller.entry()['pads'][0]
        assert (item['drill'], item['slot']) == (0.3, 1.2) and controller.canEditPadOutline, editor.statusText
        click_item(window, 'editLibraryPadOutline')
        assert controller.tool == 'padoutline'
        drag(window, drawing, (-3, -2), (-3.5, -2))
        item = controller.entry()['pads'][0]
        assert item['size'][0] == 5.5
        capture(window, output, 'footprint-outline-editor.png')
        key(window, KEY.Key_Escape)
        assert controller.tool == 'select'
        key(window, KEY.Key_C, CONTROL)
        click_item(window, 'pcbTab')
        key(window, KEY.Key_V, CONTROL)
        click_at(window, canvas, (34, 19))
        pasted = editor.doc['pcb']['pads'][-1]
        assert pasted['outline'] == item['outline'] and pasted['at'] == [34, 19]
        shapes = {shape.key: shape for shape in board.copper_shapes(editor.doc['pcb'], editor.catalog)}
        assert shapes['pad', pasted['id']].layers == editor.copper
        key(window, KEY.Key_S, CONTROL)
        assert storage.load(target)[0] == editor.doc and not editor.dirty
        window.close()
        app.processEvents()
    print('GUI: OpenGL menu placement, corner keys, dialog validation, vertex drag and coordinates, notch hit, routing, footprint editing and clipboard passed.', flush=True)


if __name__ == '__main__':
    run(Path('.artifacts/shaped-pads-ui'))
