import csv
from pathlib import Path
import tempfile

from PySide6.QtCore import QCoreApplication, QObject, QUrl, Qt
from PySide6.QtQuick import QQuickWindow, QSGRendererInterface
from PySide6.QtTest import QTest

from gencircuit import board, storage
from gencircuit.app import create_application, create_window
from gencircuit.canvas import DesignCanvas
from gencircuit.silk import text_path
from tests.gui_library import choose, drag, pick_menu_text, type_text
from tests.gui_pours import capture, click_item, click_world, key
from tests.gui_workspace import ordered_row
from tests.test_assembly import sample_project


def run(output=None):
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs)
    app = create_application()
    with tempfile.TemporaryDirectory() as folder:
        directory = Path(folder)
        target = directory / 'assembly.gcp'
        storage.save(target, sample_project())
        engine, editor = create_window(target)
        assert engine.rootObjects()
        window = engine.rootObjects()[0]
        canvas = window.findChild(DesignCanvas, 'designCanvas')
        assert QTest.qWaitForWindowExposed(window, 4000)
        assert window.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL
        ordered_row(window, ['tool-part', 'tool-wire', 'tool-label', 'tool-connector', 'tool-text', 'syncButton', 'checkButton', 'pdfButton'])
        capture(window, output, 'schematic-toolbar.png')

        click_item(window, 'pcbTab')
        click_world(window, canvas, (43, 36))
        assert editor.selected == ('placement', 'R2') and editor.canFlip
        click_item(window, 'menu-布局')
        click_item(window, 'flipMenuItem')
        assert editor.item('placement', 'R2')['side'] == 'top'
        assert 'unrouted' in {issue['code'] for issue in editor.drc}
        click_item(window, 'flipButton')
        assert editor.item('placement', 'R2')['side'] == 'bottom' and not editor.airwires
        key(window, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        assert editor.item('placement', 'R2')['side'] == 'top'
        key(window, Qt.Key.Key_Y, Qt.KeyboardModifier.ControlModifier)
        assert editor.item('placement', 'R2')['side'] == 'bottom'
        choose(window, 'choice-side', 0)
        assert editor.item('placement', 'R2')['side'] == 'top'
        key(window, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        assert editor.item('placement', 'R2')['side'] == 'bottom'
        assert board.pad_positions(editor.doc['pcb'], catalog=editor.catalog)['R2', '1'][0] == (43, 36)

        click_item(window, 'right-layers')
        click_item(window, 'layer-group-2')
        click_item(window, 'layer-select-B.SilkS')
        assert editor.drawingLayer == 'B.SilkS' and editor.active_layer == 'F.Cu'
        click_item(window, 'menu-放置')
        pick_menu_text(window, '线条')
        click_item(window, 'placeSilkLine')
        type_text(window, 'property-width', '0.3', True)
        for at in ((31, 45), (36, 45), (36, 47)):
            click_world(window, canvas, at)
        key(window, Qt.Key.Key_Return)
        line = editor.doc['pcb']['silk_lines'][-1]
        assert (line['layer'], line['width'], line['points']) == ('B.SilkS', 0.3, [[31, 45], [36, 45], [36, 47]]), line
        key(window, Qt.Key.Key_Escape)
        click_world(window, canvas, (33.5, 45))
        assert editor.selected == ('silkline', line['id'])
        drag(window, canvas, (31, 45), (30, 45))
        assert editor.item('silkline', line['id'])['points'][0] == [30, 45]
        drag(window, canvas, (33, 45), (33, 44))
        assert editor.item('silkline', line['id'])['points'] == [[30, 44], [36, 44], [36, 46]]

        click_item(window, 'tool-silktext')
        type_text(window, 'property-text', 'BACK 0', True)
        key(window, Qt.Key.Key_R)
        click_world(window, canvas, (35, 28))
        key(window, Qt.Key.Key_Escape)
        item = editor.doc['pcb']['silk_texts'][-1]
        assert (item['layer'], item['text'], item['rotation'], item['at']) == ('B.SilkS', 'BACK 0', 90, [35, 28]), item
        center = text_path(item).boundingRect().center()
        click_world(window, canvas, (center.x(), center.y()))
        assert editor.selected == ('silktext', item['id'])
        assert window.property('rightPage') == 'properties'
        capture(window, output, 'pcb-silk-properties.png')
        click_item(window, 'right-layers')
        click_item(window, 'layer-eye-B.SilkS')
        click_world(window, canvas, (center.x(), center.y()))
        assert editor.selected != ('silktext', item['id'])
        click_item(window, 'right-layers')
        click_item(window, 'layer-eye-B.SilkS')

        click_item(window, 'menu-放置')
        pick_menu_text(window, '线条')
        click_item(window, 'placeSilkRectangle')
        click_world(window, canvas, (51, 23))
        click_world(window, canvas, (56, 26))
        assert editor.item('silkshape', 'SS1')['shape'] == {'type': 'rect', 'bounds': [51, 23, 56, 26]}
        click_item(window, 'menu-放置')
        pick_menu_text(window, '线条')
        click_item(window, 'placeSilkCircle')
        click_world(window, canvas, (52, 31))
        click_world(window, canvas, (54, 31))
        key(window, Qt.Key.Key_Escape)
        ring = editor.item('silkshape', 'SS2')
        assert ring['shape'] == {'type': 'circle', 'center': [52, 31], 'radius': 2} and ring['layer'] == 'B.SilkS'
        click_world(window, canvas, (52, 31))
        assert editor.selected is None
        click_world(window, canvas, (54, 31))
        assert editor.selected == ('silkshape', 'SS2') and editor.canFlip
        type_text(window, 'property-shapeRadius', '2.5', True)
        assert editor.item('silkshape', 'SS2')['shape']['radius'] == 2.5
        drag(window, canvas, (54.5, 31), (54.5, 33.5))
        assert editor.item('silkshape', 'SS2')['shape'] == {'type': 'circle', 'center': [52, 33.5], 'radius': 2.5}
        click_item(window, 'flipButton')
        assert editor.item('silkshape', 'SS2')['layer'] == 'F.SilkS'

        click_item(window, 'menu-导出')
        click_item(window, 'cplMenuItem')
        choose(window, 'placementUnit', 1)
        choose(window, 'placementDelimiter', 1)
        click_item(window, 'placementMirrorRotation')
        click_item(window, 'placementSmdOnly')
        click_item(window, 'placementColumnUp-Comment')
        click_item(window, 'placementColumn-Footprint')
        capture(window, output, 'placement-export.png')
        file_dialog = window.findChild(QObject, 'placementFileDialog')
        file_dialog.setProperty('currentFolder', QUrl.fromLocalFile(str(directory)))
        click_item(window, 'placementChooseFile')
        assert file_dialog.property('visible')
        chooser = next((candidate for candidate in app.topLevelWindows() if isinstance(candidate, QQuickWindow)
                        and candidate.isVisible() and candidate.title() == '保存坐标文件'), window)
        type_text(chooser, 'fileNameTextField', 'desktop.csv', True)
        QTest.qWait(250)
        exported = directory / 'desktop.csv'
        assert exported.exists(), (editor.statusText, file_dialog.property('selectedFile'))
        with exported.open(encoding='utf-8-sig', newline='') as stream:
            reader = csv.DictReader(stream, delimiter='\t')
            assert reader.fieldnames[:3] == ['Comment', 'Designator', 'Mid X']
            rows = list(reader)
        assert [(row['Designator'], row['Rotation']) for row in rows] == [('R1', '270'), ('R2', '90')]
        assert abs(float(rows[-1]['Mid X']) - 32.125 / 0.0254) < 1e-5

        key(window, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
        saved, _ = storage.load(target)
        assert saved == editor.doc and not editor.dirty
        click_item(window, 'menu-文件')
        pick_menu_text(window, '重新载入磁盘版')
        click_item(window, 'pcbTab')
        assert editor.doc == saved and editor.item('placement', 'R2')['side'] == 'bottom'
        assert editor.item('silktext', item['id']) == item
        window.close()
        app.processEvents()
    print('GUI Assembly: layout/flip, undo/redo, side property, silk placement/drag/hide, configured export, save and reopen passed.', flush=True)


if __name__ == '__main__':
    run(Path('.artifacts/assembly-gui'))
