from pathlib import Path
import tempfile

from PySide6.QtCore import QCoreApplication, QMimeData, QObject, QPointF, QSettings, Qt, QUrl, qInstallMessageHandler
from PySide6.QtQuick import QSGRendererInterface
from PySide6.QtTest import QTest

from gencircuit import fragments, project, schematic_graphics, storage
from gencircuit.app import create_application, create_window
from gencircuit.canvas import DesignCanvas
from tests.gui_library import pick_menu_text
from tests.gui_pours import capture, click_item, click_world, enter_text, find_item, key
from tests.gui_sheets import right_click
from tests.gui_start import finish_dialog
from tests.gui_workspace import ordered_row
from tests.test_schematic_editing import sample_image


CONTROL = Qt.KeyboardModifier.ControlModifier
SHIFT = Qt.KeyboardModifier.ShiftModifier
ALT = Qt.KeyboardModifier.AltModifier
NO_MODIFIER = Qt.KeyboardModifier.NoModifier
KEY = Qt.Key


def at_pixel(canvas, at):
    coordinates = canvas.screen(at)
    assert 0 < coordinates[0] < canvas.width() and 0 < coordinates[1] < canvas.height(), (at, coordinates, canvas.viewport())
    return canvas.mapToScene(QPointF(*coordinates)).toPoint()


def cursor(window, canvas, at):
    QTest.mouseMove(window, at_pixel(canvas, at), 35)
    QTest.qWait(42)


def drag(window, canvas, start, end, modifiers=NO_MODIFIER, preview=None):
    first, last = at_pixel(canvas, start), at_pixel(canvas, end)
    QTest.mousePress(window, Qt.MouseButton.LeftButton, modifiers, first, 32)
    QTest.mouseMove(window, last, 55)
    QTest.qWait(50)
    if preview:
        assert canvas.snapshot[preview], (preview, canvas._press)
    QTest.mouseRelease(window, Qt.MouseButton.LeftButton, modifiers, last, 30)
    QTest.qWait(75)


def source():
    return project.apply(project.blank('Graphics and selection'), [
        {'op': 'part.add', 'symbol': 'testpoint', 'at': [-130, 0]},
        {'op': 'part.add', 'symbol': 'testpoint', 'at': [-30, 0]},
        {'op': 'part.add', 'symbol': 'testpoint', 'at': [145, 0]},
        {'op': 'wire.add', 'points': [{'pin': ['TP1', '1']}, {'pin': ['TP2', '1']}]},
        {'op': 'text.add', 'text': 'Graphic tools', 'at': [-208, -125]},
        {'op': 'text.add', 'text': 'Non-electrical graphics', 'at': [-206, 124]},
        {'op': 'pcb.sync'},
        {'op': 'silkline.add', 'points': [[24, 15], [28, 15]]},
    ])


def run(output=None):
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs)
    notes = []
    handler = qInstallMessageHandler(lambda mode, context, message: notes.append(message))
    app = create_application()
    clipboard = app.clipboard()
    original = QMimeData()
    if content := clipboard.mimeData():
        for format_name in content.formats():
            original.setData(format_name, content.data(format_name))
    try:
        with tempfile.TemporaryDirectory() as folder:
            verify(app, clipboard, Path(folder), output, notes)
    finally:
        content = clipboard.mimeData()
        if content is not None and clipboard.ownsClipboard():
            clipboard.setMimeData(original)
        qInstallMessageHandler(handler)
    print('GUI: real OpenGL window; six graphics, native clipboard, file image, resize, selection, undo, PDF and both narrow toolbars passed.', flush=True)


def verify(app, clipboard, directory, output, notes):
    image_file = directory / 'diagram.png'
    assert sample_image().save(str(image_file))
    target = directory / 'schematic-editing.gcp'
    storage.save(target, source())
    settings = QSettings(str(directory / 'recent.ini'), QSettings.Format.IniFormat)
    engine, editor = create_window(target, settings=settings)
    assert engine.rootObjects(), notes
    window = engine.rootObjects()[0]
    canvas = window.findChild(DesignCanvas, 'designCanvas')
    assert QTest.qWaitForWindowExposed(window, 4000)
    QTest.qWait(175)
    assert window.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL
    order = ['zoomFit', 'zoomSelection', 'zoomArea', 'gridChoice', 'tool-part', 'tool-wire', 'tool-bus', 'tool-schematic-testpoint',
             'tool-graphic-polyline', 'tool-graphic-arc', 'tool-graphic-bezier', 'tool-graphic-circle',
             'tool-graphic-ellipse', 'tool-mask', 'tool-graphic-rect', 'tool-text', 'tool-graphic-image', 'tool-table', 'syncButton', 'tool-block', 'pdfButton']
    ordered_row(window, order)

    key(window, KEY.Key_L, ALT)
    assert editor.tool == 'graphic-polyline', notes
    click_world(window, canvas, (-180, -75))
    click_world(window, canvas, (-150, -55))
    cursor(window, canvas, (-130, -80))
    assert canvas.snapshot['graphic_ghost']['type'] == 'polyline' and not editor.get_sheet()['graphics']
    click_world(window, canvas, (-130, -80))
    right_click(window, at_pixel(canvas, (-110, -80)))
    assert editor.selected == ('graphic', 'Graphic1')
    key(window, KEY.Key_Escape)
    key(window, KEY.Key_A, ALT)
    assert editor.tool == 'graphic-arc'
    click_world(window, canvas, (0, -70))
    click_world(window, canvas, (100, -70))
    cursor(window, canvas, (50, -120))
    assert canvas.snapshot['graphic_ghost']['type'] == 'arc'
    click_world(window, canvas, (50, -120))
    assert editor.item('graphic', 'Graphic2')['points'][2] == [50, -120]
    key(window, KEY.Key_Escape)
    drag(window, canvas, (50, -120), (50, -100), preview='graphic_drag')
    assert editor.item('graphic', 'Graphic2')['points'][2] == [50, -100]
    enter_text(window, 'property-graphicWidth', '3.5')
    key(window, KEY.Key_Return)
    assert editor.item('graphic', 'Graphic2')['width'] == 3.5

    click_item(window, 'tool-graphic-bezier')
    for at in ((-170, 60), (-150, 100), (-110, 90), (-70, 60), (-45, 90)):
        click_world(window, canvas, at)
    key(window, KEY.Key_Backspace)
    key(window, KEY.Key_Return)
    assert len(editor.item('graphic', 'Graphic3')['points']) == 4
    key(window, KEY.Key_Escape)
    for kind, points in [('circle', ((155, -80), (180, -80))), ('ellipse', ((0, 60), (75, 100))),
                         ('rect', ((102, 48), (188, 82)))]:
        if kind == 'rect':
            key(window, KEY.Key_R, ALT)
        else:
            click_item(window, f'tool-graphic-{kind}')
        assert editor.tool == f'graphic-{kind}'
        for at in points:
            click_world(window, canvas, at)
        key(window, KEY.Key_Escape)
    assert [item['type'] for item in editor.get_sheet()['graphics']] == ['polyline', 'arc', 'bezier', 'circle', 'ellipse', 'rect']

    image_dialog = window.findChild(QObject, 'schematicImageDialog')
    assert image_dialog.setProperty('currentFolder', QUrl.fromLocalFile(str(directory)))
    click_item(window, 'tool-graphic-image')
    finish_dialog(app, window, '放置图片', image_file.name)
    assert editor.tool == 'graphic-image', (editor.notice, notes)
    cursor(window, canvas, (85, 110))
    assert canvas.snapshot['graphic_ghost']['type'] == 'image'
    click_world(window, canvas, (85, 110))
    assert editor.selected == ('graphic', 'Graphic7') and editor.tool == 'select'
    image_file.unlink()
    canvas.fit()
    before = schematic_graphics.limits(editor.item('graphic', 'Graphic7')['points'])
    left, top, right, bottom = before
    drag(window, canvas, (right, bottom), (right + 20, bottom + 12), SHIFT, 'graphic_drag')
    left, top, new_right, new_bottom = schematic_graphics.limits(editor.item('graphic', 'Graphic7')['points'])
    assert new_right > right and abs((new_right - left) / (new_bottom - top) - 2) < 0.001

    click_item(window, 'zoomFit')
    drag(window, canvas, (-167, -35), (13, 37), preview='marquee')
    assert set(editor.selection) == {('part', 'TP1'), ('part', 'TP2'), ('wire', 'W1')}, editor.selection
    assert find_item(window, 'property-count-part').property('text') == '2'
    QTest.mouseClick(window, Qt.MouseButton.LeftButton, SHIFT, at_pixel(canvas, (145, 0)), 28)
    QTest.qWait(70)
    assert ('part', 'TP3') in editor.selection
    QTest.mouseClick(window, Qt.MouseButton.LeftButton, SHIFT, at_pixel(canvas, (145, 0)), 28)
    QTest.qWait(70)
    assert ('part', 'TP3') not in editor.selection
    key(window, KEY.Key_C, CONTROL)
    assert clipboard.mimeData().hasFormat(fragments.MIME) and len(editor.get_sheet()['parts']) == 3, (
        editor.notice, editor.canCopy, canvas.hasActiveFocus(), window.isActive(), app.focusWindow() == window,
        clipboard.mimeData().formats(), notes)
    key(window, KEY.Key_V, CONTROL)
    assert editor.tool == 'paste'
    cursor(window, canvas, (-140, 170))
    capture(window, output, '01-paste-preview.png')
    assert canvas.snapshot['paste_preview'] and len(editor.get_sheet()['parts']) == 3
    click_world(window, canvas, (-140, 170))
    assert len(editor.get_sheet()['parts']) == 5
    assert editor.item('wire', 'W2')['points'] == [{'pin': ['TP4', '1']}, {'pin': ['TP5', '1']}]
    assert set(editor.selection) == {('part', 'TP4'), ('part', 'TP5'), ('wire', 'W2')}
    group_at = editor.item('part', 'TP4')['at']
    adjusted = [group_at[0] + 20, group_at[1] - 10]
    drag(window, canvas, group_at, adjusted, preview='moving')
    assert editor.item('part', 'TP4')['at'] == adjusted
    key(window, KEY.Key_Z, CONTROL)
    assert editor.item('part', 'TP4')['at'] == group_at
    key(window, KEY.Key_Z, CONTROL)
    assert not editor.item('wire', 'W2')
    key(window, KEY.Key_Y, CONTROL)
    assert editor.item('wire', 'W2')
    drag(window, canvas, (145, 0), (230, 38), CONTROL, 'paste_preview')
    assert editor.selected == ('part', 'TP6')
    key(window, KEY.Key_X, CONTROL)
    assert editor.item('part', 'TP6') is None
    key(window, KEY.Key_V, CONTROL)
    click_world(window, canvas, (220, 36))
    assert editor.item('part', 'TP6')['at'] == [220, 40]
    key(window, KEY.Key_A, CONTROL)
    assert editor.selectionCount == 17, editor.selection
    click_item(window, 'zoomSelection')
    click_item(window, 'zoomFit')
    key(window, KEY.Key_Escape)
    drag(window, canvas, (-53, 13), (-85, 26))
    assert editor.selected == ('wire', 'W1'), editor.selection
    click_item(window, 'zoomArea')
    scale = canvas.viewport()[0]
    drag(window, canvas, (-170, -37), (-10, 43), preview='marquee')
    assert canvas.viewport()[0] > scale and editor.selectionMode == 'rect'
    click_item(window, 'zoomFit')

    click_item(window, 'menu-编辑')
    pick_menu_text(window, '选择对象')
    click_item(window, 'selectFenceMenu')
    assert editor.selectionMode == 'fence'
    click_world(window, canvas, (-70, 7))
    click_world(window, canvas, (-70, 36))
    key(window, KEY.Key_Return)
    assert editor.selected == ('wire', 'W1'), editor.selection
    for mode in ('polygon', 'polygon-outside'):
        editor.setSelectionMode(mode)
        for at in ((130, -18), (188, -18), (188, 31), (130, 31)):
            click_world(window, canvas, at)
        right_click(window, at_pixel(canvas, (130, 31)))
        assert (('part', 'TP3') in editor.selection) == (mode == 'polygon'), editor.selection
    clipboard.setImage(sample_image())
    key(window, KEY.Key_V, CONTROL)
    cursor(window, canvas, (80, 95))
    assert canvas.snapshot['graphic_ghost']['type'] == 'image'
    key(window, KEY.Key_Escape)

    click_item(window, 'pcbTab')
    click_item(window, 'zoomFit')
    drag(window, canvas, (23, 14), (29, 16), preview='marquee')
    assert editor.selected == ('silkline', 'SL1'), editor.selection
    key(window, KEY.Key_C, CONTROL)
    key(window, KEY.Key_V, CONTROL)
    cursor(window, canvas, (24, 20))
    assert canvas.snapshot['paste_preview']
    click_world(window, canvas, (24, 20))
    assert editor.item('silkline', 'SL2')['points'] == [[24, 20], [28, 20]]
    key(window, KEY.Key_A, CONTROL)
    assert {('outline', 'Edge.Cuts'), ('silkline', 'SL1'), ('silkline', 'SL2')} <= set(editor.selection)
    key(window, KEY.Key_Escape)
    window.resize(1000, 660)
    QTest.qWait(150)
    ordered_row(window, ['fileSave', 'findButton', 'pcbPreviewButton', 'zoomSelection', 'zoomArea', 'unitChoice',
                         'tool-via', 'tool-outline', 'tool-silkline', 'syncButton', 'tool-route', 'bomButton'])
    click_item(window, 'zoomFit')
    capture(window, output, '02-narrow-pcb.png')
    click_item(window, 'schematicTab')
    click_item(window, 'zoomFit')
    ordered_row(window, order)
    capture(window, output, '03-narrow-schematic.png')

    key(window, KEY.Key_S, CONTROL)
    saved, _ = storage.load(target)
    assert saved == editor.doc and not editor.dirty
    assert editor.openProject(QUrl.fromLocalFile(str(target)))
    assert editor.doc == saved and editor.item('graphic', 'Graphic7')['data']
    pdf = (output or directory) / 'schematic-editing.pdf'
    if output:
        saved_path = output / 'schematic-editing.gcp'
        if not saved_path.exists():
            storage.save(saved_path, saved)
    assert editor.exportProject('pdf', QUrl.fromLocalFile(str(pdf.resolve())))
    assert b'/Subtype /Image' in pdf.read_bytes()
    window.close()
    app.processEvents()
    assert not [message for message in notes if 'Error:' in message or 'Unable to assign' in message], notes


if __name__ == '__main__':
    run(Path('.artifacts/release-0.9.0'))
