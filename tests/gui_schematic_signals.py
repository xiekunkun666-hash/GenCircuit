from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from PySide6.QtCore import QMimeData, QSettings, Qt, qInstallMessageHandler
from PySide6.QtQuick import QSGRendererInterface
from PySide6.QtTest import QTest

from gencircuit import paper, project, storage
from gencircuit.app import create_application, create_window
from gencircuit.canvas import DesignCanvas
from tests.gui_library import type_text
from tests.gui_pours import capture, click_item, click_world, find_item, key
from tests.gui_schematic_editing import at_pixel, cursor, drag
from tests.gui_sheets import right_click
from tests.gui_workspace import exists, frame, ordered_row
from tests.test_wire_markers import separated_nets


KEY = Qt.Key
ALT = Qt.KeyboardModifier.AltModifier
CONTROL = Qt.KeyboardModifier.ControlModifier
NONE = Qt.KeyboardModifier.NoModifier


def starting_design():
    return project.apply(separated_nets(), [
        {'op': 'wire.add', 'id': 'CrossA', 'points': [[-180, 70], [-40, 70]]},
        {'op': 'wire.add', 'id': 'CrossB', 'points': [[-123, 34], [-123, 120]]},
        {'op': 'wire.add', 'id': 'CrossC', 'points': [[35, 110], [177, 110]]},
        {'op': 'wire.add', 'id': 'CrossD', 'points': [[105, 74], [105, 155]]},
        {'op': 'text.add', 'text': '原理图 · 信号路径', 'at': [-188, -180], 'size': 18},
    ])


def double_click(window, canvas, at, modifiers=NONE):
    QTest.mouseDClick(window, Qt.MouseButton.LeftButton, modifiers, at_pixel(canvas, at), 45)
    QTest.qWait(145)


def check_glyphs(window, names):
    def painted(image, name):
        factor = image.width() / window.width()
        left, top, width, height = frame(window, name)
        center_x, center_y = left + width / 2, top + height / 2
        colors = (image.pixelColor(x_coord, y_coord) for y_coord in range(round((center_y - 7) * factor), round((center_y + 7) * factor))
                  for x_coord in range(round((center_x - 7) * factor), round((center_x + 7) * factor)))
        return any(color.red() < 96 and color.green() < 135 and color.blue() < 190 for color in colors)

    for attempt in range(6):
        image = window.grabWindow()
        missing = [name for name in names if not painted(image, name)]
        if not missing:
            return image
        QTest.qWait(75)
    raise AssertionError(f'窄窗未绘制按钮图标：{missing}')


def verify(app, directory, output, notes):
    target = directory / 'signals.gcp'
    storage.save(target, starting_design())
    settings = QSettings(str(directory / 'signals.ini'), QSettings.Format.IniFormat)
    engine, editor = create_window(target, settings=settings)
    assert engine.rootObjects(), notes
    window = engine.rootObjects()[0]
    canvas = window.findChild(DesignCanvas, 'designCanvas')
    assert QTest.qWaitForWindowExposed(window, 4000)
    window.resize(1320, 805)
    QTest.qWait(150)
    assert window.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL
    ordered_row(window, ['tool-label', 'tool-short', 'tool-power', 'tool-port', 'tool-noconnect', 'tool-connector', 'tool-schematic-testpoint'])
    ordered_row(window, ['tool-graphic-arc', 'tool-junction', 'tool-graphic-bezier', 'tool-diffmarker', 'tool-graphic-circle'])
    ordered_row(window, ['tool-graphic-circle', 'tool-graphic-ellipse', 'tool-graphic-rect', 'tool-text', 'tool-graphic-image', 'tool-table'])
    click_item(window, 'menu-放置')
    for before, after in (('placeLabelMenu', 'placeShortMenu'), ('placeShortMenu', 'placePortMenu'), ('placeNoConnectMenu', 'placeJunctionMenu')):
        assert frame(window, before)[1] < frame(window, after)[1]
    capture(window, output, '01-placement-menu.png')
    click_item(window, 'placeShortMenu')
    assert editor.tool == 'short'
    cursor(window, canvas, (0, 0))
    assert canvas.snapshot['short_ghost']['at'] == (0, 0)
    click_world(window, canvas, (0, 0))
    key(window, KEY.Key_Escape)
    assert editor.short_aliases == {'VSS': 'DGND'} and len(editor.nets) == 1 and not editor.erc
    assert 'VSS' in editor.navigatorNets[0]['detail']
    click_world(window, canvas, (0, 0))
    assert editor.selected == ('short', 'Short1')
    key(window, KEY.Key_Z, CONTROL)
    assert not editor.short_aliases and len(editor.nets) == 2
    key(window, KEY.Key_Y, CONTROL)
    assert len(editor.nets) == 1

    key(window, KEY.Key_J, ALT)
    assert editor.tool == 'junction'
    cursor(window, canvas, (-126, 72))
    assert canvas.snapshot['junction_ghost'] == ((-123, 70), True)
    click_world(window, canvas, (-154, 104))
    assert editor.statusError and not editor.junctions['P1']
    click_world(window, canvas, (-126, 72))
    assert editor.junctions['P1'] == [(-123, 70)]
    key(window, KEY.Key_Escape)
    double_click(window, canvas, (108, 113))
    assert editor.junctions['P1'] == [(-123, 70), (105, 110)]
    assert all(row['kind'] != 'junction' for row in editor.navigatorObjects)
    click_item(window, 'tool-junction')
    assert editor.tool == 'junction'
    key(window, KEY.Key_Escape)

    key(window, KEY.Key_R, ALT)
    assert editor.tool == 'graphic-rect'
    click_world(window, canvas, (-170, -140))
    cursor(window, canvas, (-15, -80))
    assert canvas.snapshot['graphic_ghost']['type'] == 'rect'
    click_world(window, canvas, (-10, -80))
    key(window, KEY.Key_Escape)
    double_click(window, canvas, (-100, -111))
    assert exists(window, 'signalCaptionInput')
    type_text(window, 'signalCaptionInput', '采样接口\n输入整形')
    click_item(window, 'signalConfirm')
    box = editor.item('graphic', 'Graphic1')
    assert box['caption']['text'] == '采样接口\n输入整形'
    type_text(window, 'property-graphicFill', '#e6f0ff')
    key(window, KEY.Key_Return)
    type_text(window, 'property-graphicCorner', '12')
    key(window, KEY.Key_Return)
    assert editor.item('graphic', 'Graphic1')['corner_radius'] == 12
    drag(window, canvas, (-10, -80), (10, -66), preview='graphic_drag')
    assert box['points'] != editor.item('graphic', 'Graphic1')['points']
    key(window, KEY.Key_R)
    assert editor.item('graphic', 'Graphic1')['rotation'] == 90
    key(window, KEY.Key_R)
    assert 'rotation' not in editor.item('graphic', 'Graphic1')

    click_item(window, 'signalChooseLink')
    type_text(window, 'signalLinkSearch', '信号回路')
    assert exists(window, 'signal-link-sheet:Return') and not exists(window, 'signal-link-pcb')
    click_item(window, 'signal-link-sheet:Return')
    capture(window, output, '02-association-picker.png')
    click_item(window, 'signalConfirm')
    assert editor.graphicSignal['path'].endswith('信号回路')
    capture(window, output, '03-signal-editor.png')
    right_click(window, at_pixel(canvas, (-100, -111)))
    assert frame(window, 'objectJumpGraphicLink')[1] < frame(window, 'objectCopySignalImage')[1]
    click_item(window, 'objectCopySignalImage')
    image = app.clipboard().image()
    assert not image.isNull() and image.pixelColor(0, 0).alpha() == 0

    double_click(window, canvas, (-100, -111), CONTROL)
    assert editor.sheet_id == 'Return' and not exists(window, 'signalCaptionInput')
    editor.setSheet('P1')
    QTest.qWait(110)
    right_click(window, at_pixel(canvas, (-100, -111)))
    click_item(window, 'objectJumpGraphicLink')
    assert editor.sheet_id == 'Return'
    editor.setSheet('P1')
    QTest.qWait(100)
    click_world(window, canvas, (-100, -111))
    click_item(window, 'signalJumpLink')
    assert editor.sheet_id == 'Return'

    editor.setSheet('P1')
    QTest.qWait(90)
    click_world(window, canvas, (-100, -111))
    key(window, KEY.Key_C, CONTROL)
    editor.setSheet('Return')
    QTest.qWait(110)
    canvas.forceActiveFocus()
    key(window, KEY.Key_V, CONTROL)
    click_world(window, canvas, (83, 70))
    assert editor.get_sheet()['graphics'][0]['caption']['text'] == '采样接口\n输入整形'
    assert editor.get_sheet()['graphics'][0]['link'] == 'sheet:Return'

    editor.setSheet('P1')
    QTest.qWait(110)
    canvas.forceActiveFocus()
    key(window, KEY.Key_C, ALT)
    assert editor.tool == 'graphic-circle'
    click_world(window, canvas, (125, -107))
    click_world(window, canvas, (150, -107))
    key(window, KEY.Key_Escape)
    click_world(window, canvas, (125, -107))
    click_item(window, 'signalChooseLink')
    click_item(window, 'signal-link-pcb')
    click_item(window, 'signalConfirm')
    click_item(window, 'signalJumpLink')
    assert editor.view == 'pcb'
    assert not exists(window, 'tool-short') and not exists(window, 'tool-junction')
    editor.setSheet('P1')
    QTest.qWait(100)
    canvas.forceActiveFocus()
    key(window, KEY.Key_E, ALT)
    assert editor.tool == 'graphic-ellipse'
    click_world(window, canvas, (30, -65))
    click_world(window, canvas, (179, -36))
    key(window, KEY.Key_Escape)
    assert [item['type'] for item in editor.get_sheet()['graphics']] == ['rect', 'circle', 'ellipse']

    key(window, KEY.Key_S, CONTROL)
    saved, _ = storage.load(target)
    assert saved == editor.doc and not editor.dirty
    assert saved['schematic']['sheets'][0]['graphics'][0]['link'] == 'sheet:Return'
    if output:
        paper.write_schematic_pdf(saved, output / 'signals-workbench.pdf')
    assert editor.removeSheet('Return') and 'link' not in editor.item('graphic', 'Graphic1')
    editor.undo()
    assert editor.item('graphic', 'Graphic1')['link'] == 'sheet:Return'
    window.resize(1000, 700)
    QTest.qWait(140)
    ordered_row(window, ['tool-label', 'tool-short', 'tool-noconnect', 'tool-connector', 'tool-schematic-testpoint', 'tool-junction'])
    narrow = check_glyphs(window, ('tool-short', 'tool-junction'))
    if output:
        assert narrow.save(str(output / '04-narrow-signal-editor.png'))
    errors = [message for message in notes if 'ReferenceError:' in message or 'TypeError:' in message or 'Unable to assign' in message]
    assert not errors, errors
    assert not editor.dirty
    window.close()
    QTest.qWait(120)
    reopened_engine, reopened = create_window(target, settings=settings)
    assert reopened_engine.rootObjects() and reopened.doc == saved
    reopened_engine.rootObjects()[0].close()


def run(output=None):
    notes = []
    previous_handler = qInstallMessageHandler(lambda mode, context, message: notes.append(message))
    app = create_application()
    clipboard = app.clipboard()
    previous = QMimeData()
    if current := clipboard.mimeData():
        for mime in current.formats():
            previous.setData(mime, current.data(mime))
    try:
        with TemporaryDirectory() as folder:
            verify(app, Path(folder), output, notes)
    finally:
        if clipboard.ownsClipboard():
            clipboard.setMimeData(previous)
        qInstallMessageHandler(previous_handler)
    print('GUI: Windows OpenGL markers, cross-sheet signal diagrams, clipboard, keyboard, save and narrow toolbar verified.', flush=True)


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None)
