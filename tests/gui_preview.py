from pathlib import Path
import tempfile

from PySide6.QtCore import QCoreApplication, QObject, QPoint, QPointF, QUrl, Qt
from PySide6.QtGui import QImage, QVector3D, QWheelEvent
from PySide6.QtQuick import QQuickWindow, QSGRendererInterface
from PySide6.QtTest import QTest

from gencircuit import project, storage
from gencircuit.app import create_application, create_window
from gencircuit.canvas import DesignCanvas
from gencircuit.preview import DEFAULT_BOARD_COLOR, FINISHES
from tests.gui_library import choose, drag, type_text
from tests.gui_pours import capture, click_item, click_world, find_item, key
from tests.gui_workspace import exists, frame, ordered_row
from tests.test_assembly import sample_project


def scroll_at(window, item, point, amount):
    scene = item.mapToScene(QPointF(*point))
    event = QWheelEvent(scene, window.mapToGlobal(scene.toPoint()), QPoint(), QPoint(0, amount), Qt.MouseButton.NoButton,
                        Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
    QCoreApplication.sendEvent(window, event)
    QTest.qWait(90)


def mouse_drag(window, item, start, end, button=Qt.MouseButton.MiddleButton):
    start_scene, end_scene = (item.mapToScene(QPointF(*point)).toPoint() for point in (start, end))
    QTest.mousePress(window, button, Qt.KeyboardModifier.NoModifier, start_scene, 25)
    QTest.mouseMove(window, end_scene, 40)
    QTest.mouseRelease(window, button, Qt.KeyboardModifier.NoModifier, end_scene, 25)
    QTest.qWait(90)


def image_color(window, item, position):
    image = window.grabWindow()
    point = item.mapToScene(QPointF(*position)) * image.devicePixelRatio()
    return image.pixelColor(point.toPoint())


def face_color(window, item, at):
    view = item.rulerViewport
    position = view['x'] + at[0] * view['scale'] * view['xDirection'], view['y'] + at[1] * view['scale']
    return image_color(window, item, position)


def orbit_color(window, item, at, z, center=(35, 35)):
    _, projection, rotation, *_ = item.render_state
    position = (projection * rotation).map(QVector3D(at[0] - center[0], center[1] - at[1], z))
    return image_color(window, item, ((1 + position.x()) * item.width() / 2, (1 - position.y()) * item.height() / 2))


def export_png(app, window, directory, name):
    dialog = window.findChild(QObject, 'previewPngDialog')
    dialog.setProperty('currentFolder', QUrl.fromLocalFile(str(directory)))
    click_item(window, 'previewExportPng')
    assert dialog.property('visible')
    chooser = next((item for item in app.topLevelWindows() if isinstance(item, QQuickWindow) and item.isVisible()
                    and item.title() == '导出预览图片'), window)
    type_text(chooser, 'fileNameTextField', name, True)
    assert QTest.qWaitForWindowActive(window, 3000), 'PNG 导出关闭后应返回主窗口'
    QTest.qWait(320)
    image = QImage(str(directory / name))
    assert image.width() == 2160 and image.height() > 500
    interior = [image.pixelColor(image.width() * column // 4, image.height() * row // 4).alpha()
                for column in (1, 2, 3) for row in (1, 2, 3)]
    assert image.pixelColor(0, 0).alpha() == 0 and 255 in interior, (name, image.size(), interior)
    return image


def run(output=None):
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs)
    app = create_application()
    with tempfile.TemporaryDirectory() as folder:
        directory = Path(folder)
        target = directory / 'preview.gcp'
        document = project.apply(sample_project(), [
            {'op': 'cutout.add', 'id': 'RoundCut', 'shape': {'type': 'circle', 'center': [53, 27], 'radius': 2}},
            {'op': 'cutout.add', 'id': 'Slot', 'shape': {'type': 'polygon', 'points': [[53, 43], [57, 45], [53, 47]]}},
        ])
        original, _ = storage.save(target, document)
        payload = target.read_bytes()
        engine, editor = create_window(target)
        window = engine.rootObjects()[0]
        assert QTest.qWaitForWindowExposed(window, 4000)
        assert window.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL
        QTest.qWait(120)
        canvas = window.findChild(DesignCanvas, 'designCanvas')
        assert not exists(window, 'pcbPreviewButton')
        key(window, Qt.Key.Key_F)
        assert not editor.boardFlipped and canvas.rulerViewport['xDirection'] == 1

        click_item(window, 'pcbTab')
        ordered_row(window, ['findButton', 'pcbPreviewButton', 'zoomFit', 'flipBoardViewButton', 'unitChoice', 'tool-via'])
        top_x, top_y = canvas.screen((43, 36))
        start_scale = canvas.viewport()[0]
        key(window, Qt.Key.Key_F)
        flipped_x, flipped_y = canvas.screen((43, 36))
        assert editor.boardFlipped and canvas.rulerViewport['xDirection'] == -1
        assert abs(top_x + flipped_x - canvas.width()) < 1e-6 and top_y == flipped_y
        assert editor.active_layer == 'F.Cu' and editor.doc == original and not editor.canUndo
        assert exists(window, 'flippedViewStatus')
        anchored = (390, 360)
        at = canvas.world(anchored)
        scroll_at(window, canvas, anchored, 120)
        assert canvas.viewport()[0] > start_scale and all(abs(old - new) < 1e-6 for old, new in zip(at, canvas.world(anchored)))
        at = canvas.world(anchored)
        mouse_drag(window, canvas, anchored, (424, 378))
        assert all(abs(old - new) < 1e-6 for old, new in zip(at, canvas.world((424, 378))))
        key(window, Qt.Key.Key_Home)
        click_world(window, canvas, (43, 36))
        assert editor.selected == ('placement', 'R2')
        drag(window, canvas, (43, 36), (45, 37))
        assert editor.item('placement', 'R2')['at'] == [44, 35] and editor.item('placement', 'R2')['side'] == 'bottom'
        key(window, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)

        click_item(window, 'right-layers')
        click_item(window, 'layer-select-B.Cu')
        key(window, Qt.Key.Key_X)
        click_world(window, canvas, (43.05, 36.08))
        key(window, Qt.Key.Key_F)
        key(window, Qt.Key.Key_F)
        click_world(window, canvas, (45, 36))
        key(window, Qt.Key.Key_Return)
        track = editor.doc['pcb']['tracks'][-1]
        assert (track['net'], track['layer'], track['points']) == ('GND', 'B.Cu', [[43, 36], [45, 36]]), track
        key(window, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        key(window, Qt.Key.Key_Escape)
        capture(window, output, 'pcb-flipped.png')

        click_item(window, 'pcbPreviewButton')
        click_item(window, 'toolbarPreview2D')
        assert window.property('previewKind') == '2d' and not exists(window, 'tool-route')
        preview = find_item(window, 'boardPreview')
        face = find_item(window, 'boardFaceCanvas')
        assert frame(window, 'boardFaceCanvas')[0] < frame(window, 'previewInspector')[0]
        ordered_row(window, ['flipPreviewButton', 'previewExportPng', 'previewSettings'])
        assert face.rulerViewport['xDirection'] == 1
        assert face_color(window, face, (21, 31)).name() == FINISHES['gold']
        assert face_color(window, face, (43, 36)).name() == DEFAULT_BOARD_COLOR
        assert face_color(window, face, (53, 27)).name() == preview.property('backgroundColor')
        assert face_color(window, face, (54, 45)).name() == preview.property('backgroundColor')
        capture(window, output, '2d-top.png')
        key(window, Qt.Key.Key_F, Qt.KeyboardModifier.ShiftModifier)
        assert preview.property('side') == 'bottom' and face.rulerViewport['xDirection'] == -1
        assert face_color(window, face, (21, 31)).name() == DEFAULT_BOARD_COLOR
        assert face_color(window, face, (43, 36)).name() == FINISHES['gold']
        choose(window, 'previewFinish', 1)
        assert face_color(window, face, (43, 36)).name() == FINISHES['silver']
        choose(window, 'previewSilk', 1)
        assert face_color(window, face, (45, 46)).name() == DEFAULT_BOARD_COLOR
        choose(window, 'previewSilk', 0)
        assert face_color(window, face, (45, 46)).red() > 180
        choose(window, 'previewSideChoice', 0)
        assert preview.property('side') == 'top'
        click_item(window, 'flipPreviewButton')
        assert preview.property('side') == 'bottom'
        capture(window, output, '2d-bottom.png')
        export_png(app, window, directory, 'face.png')

        click_item(window, 'menu-视图')
        click_item(window, 'menuPreview3D')
        orbit_preview = find_item(window, 'boardPreview')
        assert window.property('previewKind') == '3d' and not orbit_preview.property('glError')
        assert orbit_preview.property('finish') == 'gold' and preview.property('finish') == 'silver'
        orbit = find_item(window, 'boardOrbitCanvas')
        capture(window, output, '3d-iso.png')
        click_item(window, 'orbitView-top')
        assert orbit.viewName == 'top' and orbit_color(window, orbit, (21, 31), 0.8).red() > 170
        assert orbit_color(window, orbit, (43, 36), 0.8).blue() > 130
        assert orbit_color(window, orbit, (53, 27), 0.8).name() == preview.property('backgroundColor')
        click_item(window, 'orbitView-bottom')
        assert orbit.viewName == 'bottom' and orbit_color(window, orbit, (43, 36), -0.8).red() > 170
        assert orbit_color(window, orbit, (21, 31), -0.8).blue() > 130
        assert orbit_color(window, orbit, (54, 45), -0.8).name() == preview.property('backgroundColor')
        capture(window, output, '3d-bottom.png')
        rotation = orbit.render_state[2]
        mouse_drag(window, orbit, (380, 310), (472, 352), Qt.MouseButton.LeftButton)
        assert orbit.viewName == 'free' and orbit.render_state[2] != rotation
        projection = orbit.render_state[1]
        scroll_at(window, orbit, (415, 400), 120)
        assert orbit.render_state[1] != projection
        click_item(window, 'orbitReset')
        assert orbit.viewName == 'iso'
        type_text(window, 'previewLayerGap', '2.5', True)
        assert orbit_preview.property('layerGap') == 2.5 and orbit.render_state[4] == 2.5
        assert preview.property('layerGap') == 0
        assert any(part.material == 'foil' for part in orbit.render_state[0].ranges)
        capture(window, output, '3d-stack.png')
        export_png(app, window, directory, 'orbit.png')

        click_item(window, 'schematicTab')
        assert editor.view == 'schematic' and exists(window, 'tool-wire') and not window.property('previewKind')
        click_item(window, 'previewTab-2d')
        assert window.property('previewKind') == '2d' and preview.property('side') == 'bottom'
        assert editor.view == 'schematic'
        click_item(window, 'closePreviewTab-2d')
        assert window.property('previewKind') == '3d' and not exists(window, 'previewTab-2d')
        assert editor.view == 'schematic' and editor.boardFlipped and orbit.render_state[4] == 2.5
        key(window, Qt.Key.Key_Escape)
        click_item(window, 'flipBoardViewButton')
        assert not editor.boardFlipped
        assert editor.doc == original and not editor.dirty and target.read_bytes() == payload
        window.close()
        app.processEvents()
    print('GUI Preview: mirrored edit and route, 2D settings, GPU board and cutouts, orbit camera, stack spread, both PNG dialogs and tab returns passed.', flush=True)


if __name__ == '__main__':
    run(Path('.artifacts/board-preview'))
