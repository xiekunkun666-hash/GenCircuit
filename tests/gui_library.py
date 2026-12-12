from pathlib import Path
import tempfile

from PySide6.QtCore import QPointF, QUrl, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QSGRendererInterface
from PySide6.QtTest import QTest

from gencircuit import project, storage
from gencircuit.app import create_application, create_window
from gencircuit.canvas import DesignCanvas
from gencircuit.library_canvas import LibraryCanvas
from tests.gui_pours import capture, click, click_item, click_world, find_item, key
from tests.gui_workspace import frame, ordered_row


def type_text(window, control, text, commit=False):
    click_item(window, control)
    key(window, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    QGuiApplication.clipboard().setText(text)
    key(window, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
    if commit:
        key(window, Qt.Key.Key_Return)


def pick_menu_text(window, text):
    items = [window.contentItem()]
    while items:
        item = items.pop()
        if item.isVisible() and item.inherits('QQuickMenuItem') and item.property('text') == text:
            click(window, item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint())
            return
        items.extend(item.childItems())
    raise AssertionError(f'No visible menu entry {text}')


def choose(window, control, index):
    click_item(window, control)
    key(window, Qt.Key.Key_Home)
    for _ in range(index):
        key(window, Qt.Key.Key_Down)
    key(window, Qt.Key.Key_Return)


def new_entry(window, menu, identity, name, prefix=None):
    click_item(window, menu)
    type_text(window, 'libraryEntryId', identity)
    type_text(window, 'libraryEntryName', name)
    if prefix:
        type_text(window, 'libraryEntryPrefix', prefix)
    click_item(window, 'libraryEntryApply')


def through_menu(window, name):
    click_item(window, 'menu-文件')
    pick_menu_text(window, '新建')
    return find_item(window, name)


def drag(window, canvas, start, end):
    start, end = (canvas.mapToScene(QPointF(*canvas.screen(at))).toPoint() for at in (start, end))
    QTest.mousePress(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start, 40)
    QTest.mouseMove(window, end, 70)
    QTest.mouseRelease(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end, 40)
    QTest.qWait(100)


def run(output=None):
    app = create_application()
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / 'drawing.gcp'
        storage.save(target, project.blank('器件绘制练习'))
        engine, editor = create_window(target)
        assert engine.rootObjects()
        window = engine.rootObjects()[0]
        canvas = window.findChild(DesignCanvas, 'designCanvas')
        drawing = window.findChild(LibraryCanvas, 'libraryCanvas')
        controller = editor.library_editor
        assert QTest.qWaitForWindowExposed(window, 4000)
        assert window.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL
        QTest.qWait(140)

        through_menu(window, 'menuNewSymbol')
        new_entry(window, 'menuNewSymbol', 'GuiSymbol', '双脚接口', 'J')
        assert controller.active == ('symbol', 'GuiSymbol')
        assert frame(window, 'libraryNavigator')[0] < frame(window, 'libraryCanvas')[0] < frame(window, 'libraryInspector')[0]
        ordered_row(window, ['libraryFileNew', 'libraryZoomFit', 'libraryTool-pin', 'libraryTool-line', 'libraryTool-rect', 'libraryTool-circle'])
        click_item(window, 'libraryTool-rect')
        click_world(window, drawing, (-30, -30))
        click_world(window, drawing, (30, 30))
        click_item(window, 'menu-放置')
        click_item(window, 'placeLibraryPin')
        click_world(window, drawing, (-50, 0))
        key(window, Qt.Key.Key_R)
        key(window, Qt.Key.Key_R)
        click_world(window, drawing, (50, 0))
        key(window, Qt.Key.Key_Escape)
        click_item(window, 'library-object-pins-1')
        type_text(window, 'libraryProperty-name', 'IN', True)
        drag(window, drawing, (-50, 0), (-60, 0))
        type_text(window, 'libraryProperty-length', '30', True)
        assert [(item['number'], item['at'], item['rotation'], item['length']) for item in controller.entry()['pins']] == [
            ('1', [-60, 0], 0, 30), ('2', [50, 0], 180, 20)]
        key(window, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        assert controller.entry()['pins'][0]['length'] == 20
        key(window, Qt.Key.Key_Y, Qt.KeyboardModifier.ControlModifier)
        assert controller.entry()['pins'][0]['length'] == 30
        click_item(window, 'libraryZoomFit')
        key(window, Qt.Key.Key_F8)
        assert not editor.statusError
        capture(window, output, 'symbol-editor.png')

        click_item(window, 'libraryFileNew')
        new_entry(window, 'libraryToolbarNewFootprint', 'GuiFootprint', '自建混合封装')
        assert controller.active == ('footprint', 'GuiFootprint')
        click_item(window, 'menu-放置')
        pick_menu_text(window, '焊盘')
        click_item(window, 'placeLibraryPad')
        choose(window, 'libraryChoice-shape', 1)
        type_text(window, 'libraryProperty-size-x', '2.4', True)
        click_world(window, drawing, (-3, 0))
        choose(window, 'libraryChoice-shape', 2)
        type_text(window, 'libraryProperty-drill', '0.8', True)
        click_world(window, drawing, (3, 0))
        click_item(window, 'libraryTool-rect')
        click_world(window, drawing, (-5, -1.5))
        click_world(window, drawing, (5, 1.5))
        click_item(window, 'libraryTool-circle')
        click_world(window, drawing, (0, -2.25))
        click_world(window, drawing, (0.5, -2.25))
        click_item(window, 'library-object-pads-2')
        click_item(window, 'libraryZoomFit')
        assert [(item['shape'], item['drill'], item['at']) for item in controller.entry()['pads']] == [('rect', 0, [-3, 0]), ('oval', 0.8, [3, 0])]
        assert [graphic['type'] for graphic in controller.entry()['graphics']] == ['rect', 'circle']
        click_item(window, 'libraryToolbarCheck')
        assert not editor.statusError
        capture(window, output, 'footprint-editor.png')

        click_item(window, 'libraryFileNew')
        new_entry(window, 'libraryToolbarNewFootprint', 'GuiWizard', '向导样板')
        click_item(window, 'padWizardButton')
        choose(window, 'padWizardPattern', 1)
        click_item(window, 'padWizardApply')
        assert [(pad['number'], pad['at']) for pad in controller.entry()['pads']] == [
            ('1', [-3.81, -1.27]), ('2', [-3.81, 1.27]), ('3', [3.81, 1.27]), ('4', [3.81, -1.27])]
        capture(window, output, 'footprint-wizard.png')
        click_item(window, 'closeLibraryTab-footprint-GuiWizard')
        click_item(window, 'bottom-projectLibrary')
        click_item(window, 'projectLibraryTab-footprint')
        click_item(window, 'project-library-row-footprint-GuiWizard')
        click_item(window, 'projectLibraryDelete')
        click_item(window, 'projectLibraryDeleteConfirm')
        assert 'GuiWizard' not in editor.catalog.footprints
        click_item(window, 'bottom-projectLibrary')

        click_item(window, 'libraryFileNew')
        click_item(window, 'libraryToolbarNewDevice')
        type_text(window, 'libraryEntryId', 'GuiDevice')
        type_text(window, 'libraryEntryName', '板边信号接口')
        type_text(window, 'libraryEntryValue', 'IO-2P')
        choose(window, 'libraryEntrySymbol', list(editor.catalog.templates).index('GuiSymbol'))
        choose(window, 'libraryEntryFootprint', list(editor.catalog.footprints).index('TP_1.8'))
        assert not find_item(window, 'libraryEntryApply').isEnabled()
        assert '缺少焊盘' in find_item(window, 'libraryEntryMatchStatus').property('text')
        choose(window, 'libraryEntryFootprint', list(editor.catalog.footprints).index('GuiFootprint'))
        type_text(window, 'libraryEntryAlternates', 'R_AXIAL_7.62')
        click_item(window, 'libraryEntryApply')
        assert editor.catalog.choices['GuiDevice'] == ('GuiFootprint', 'R_AXIAL_7.62')
        assert window.property('bottomPage') == 'projectLibrary'
        assert find_item(window, 'projectLibrarySymbolPreview').property('symbol') == 'GuiDevice'
        assert find_item(window, 'projectLibraryFootprintPreview').property('footprint') == 'GuiFootprint'
        capture(window, output, 'engine-project-library.png')
        click_item(window, 'projectLibraryPlace')
        click_world(window, canvas, (0, 0))
        key(window, Qt.Key.Key_Escape)
        click_item(window, 'tool-part')
        type_text(window, 'librarySearch', 'testpoint')
        click_item(window, 'libraryPlace')
        click_world(window, canvas, (-110, -20))
        click_world(window, canvas, (130, -20))
        key(window, Qt.Key.Key_Escape)
        for first, second in [((-60, 0), (-110, 0)), ((50, 0), (130, 0))]:
            click_item(window, 'tool-wire')
            click_world(window, canvas, first)
            click_world(window, canvas, second)
            key(window, Qt.Key.Key_Escape)
        assert not editor.erc and len(editor.nets) == 2, (editor.erc, editor.nets)
        click_item(window, 'zoomFit')
        capture(window, output, 'placed-schematic.png')

        click_item(window, 'syncButton')
        click_item(window, 'syncApply')
        click_item(window, 'nav-tab-2')
        for ref, at in [('J1', (18, 14)), ('TP1', (6, 14)), ('TP2', (30, 14))]:
            click_item(window, f'nav-item-{ref}')
            type_text(window, 'property-x', str(at[0]), True)
            type_text(window, 'property-y', str(at[1]), True)
        click_item(window, 'zoomFit')
        for first, second in [((14.3, 14.75), (6, 14)), ((21, 14), (30, 14))]:
            click_item(window, 'tool-route')
            click_world(window, canvas, first)
            click_world(window, canvas, second)
            key(window, Qt.Key.Key_Escape)
        assert not editor.drc and not editor.airwires, editor.drc
        assert editor.doc['pcb']['tracks'][0]['points'][0] == [15, 14]
        capture(window, output, 'routed-project-footprint.png')
        key(window, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
        saved, _ = storage.load(target)
        assert saved == editor.doc and not editor.dirty and saved['format'] == project.FORMAT
        editor.openProject(QUrl.fromLocalFile(str(target)))
        QTest.qWait(100)
        assert not controller.open_tabs and not editor.erc and not editor.drc
        click_item(window, 'bottom-projectLibrary')
        click_item(window, 'projectLibraryTab-symbol')
        click_item(window, 'project-library-row-symbol-GuiSymbol')
        click_item(window, 'projectLibraryEdit')
        assert controller.entry() == saved['library']['symbol'][0]
        window.resize(1000, 660)
        QTest.qWait(130)
        ordered_row(window, ['libraryFileNew', 'libraryZoomFit', 'libraryTool-pin', 'libraryTool-circle', 'libraryToolbarCheck'])
        capture(window, output, 'narrow-library-editor.png')
        window.close()
        app.processEvents()
    print('GUI: File/New, symbol drawing and editing, pad shapes, silk, footprint wizard, device matching, placement, routing and reopen passed.', flush=True)


if __name__ == '__main__':
    run(Path('.artifacts/library-check'))
