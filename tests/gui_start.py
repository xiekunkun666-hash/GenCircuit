from pathlib import Path
import tempfile

from PySide6.QtCore import QCoreApplication, QObject, QPointF, QSettings, QUrl, Qt
from PySide6.QtQuick import QQuickWindow
from PySide6.QtTest import QTest

from gencircuit import project, storage
from gencircuit.app import create_application, create_window
from tests.gui_library import pick_menu_text, type_text
from tests.gui_pours import capture, click_item, find_item, key
from tests.gui_workspace import exists, frame, ordered_row


def double_click(window, name):
    item = find_item(window, name)
    point = item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()
    QTest.mouseDClick(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point, 25)
    QTest.qWait(150)


def finish_dialog(app, window, title, name):
    chooser = next((item for item in app.topLevelWindows() if isinstance(item, QQuickWindow) and item.isVisible()
                    and item.title() == title), window)
    if not title.startswith('保存'):
        pending = [find_item(chooser, 'fileDialogListView')]
        while pending:
            item = pending.pop()
            if item.isVisible() and item.property('text') == name:
                point = item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()
                QTest.mouseClick(chooser, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point, 25)
                key(chooser, Qt.Key.Key_Return)
                break
            pending.extend(item.childItems())
        else:
            raise AssertionError(name)
    else:
        type_text(chooser, 'fileNameTextField', name, True)
    QTest.qWait(200)


def run(output=None):
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs)
    app = create_application()
    with tempfile.TemporaryDirectory() as folder:
        directory = Path(folder)
        configuration = str(directory / 'recent.ini')
        first, second = (directory / name for name in ('starter.gcp', 'another.gcp'))
        storage.save(second, project.blank('另一个工程'))
        engine, editor = create_window(settings=QSettings(configuration, QSettings.Format.IniFormat))
        window = engine.rootObjects()[0]
        assert QTest.qWaitForWindowExposed(window, 4000)
        QTest.qWait(110)
        assert window.property('homeMode') and not editor.hasProject and not editor.recentProjects
        assert not exists(window, 'designCanvas') and not exists(window, 'pcbTab')
        ordered_row(window, ['menu-文件', 'menu-视图', 'menu-设置', 'menu-帮助'])
        ordered_row(window, ['startToolbarOpen', 'startToolbarProjects'])
        assert frame(window, 'homeProjects')[0] < frame(window, 'startTab')[0]
        for size, image in (((1420, 900), 'start.png'), ((1000, 660), 'narrow-start.png')):
            window.resize(*size)
            QTest.qWait(130)
            banner = frame(window, 'homeBanner')
            quick, recent = frame(window, 'homeQuick'), frame(window, 'homeRecentDesigns')
            assert banner[2] > 400 and banner[0] + banner[2] < frame(window, 'homeOpenSample')[0]
            assert banner[1] + banner[3] <= quick[1] < recent[1]
            capture(window, output, image)
        window.resize(1420, 900)
        click_item(window, 'startToolbarProjects')
        assert not exists(window, 'homeProjects')
        key(window, Qt.Key.Key_F, Qt.KeyboardModifier.ControlModifier)
        assert exists(window, 'homeProjects') and window.activeFocusItem().objectName() == 'homeProjectFilter'

        click_item(window, 'homeNewProject')
        type_text(window, 'projectNameInput', '新建测试工程', True)
        assert editor.hasProject and editor.projectName == '新建测试工程' and not window.property('homeMode')
        assert exists(window, 'designCanvas') and exists(window, 'startTab')
        save = window.findChild(QObject, 'saveProjectDialog')
        save.setProperty('currentFolder', QUrl.fromLocalFile(str(directory)))
        key(window, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
        finish_dialog(app, window, '保存 GenCircuit 工程', first.name)
        assert first.exists() and editor.recentProjects[0]['path'] == str(first)

        click_item(window, 'startTab')
        assert exists(window, 'pcbTab') and find_item(window, 'startTab').property('active')
        click_item(window, 'homeResume')
        assert not window.property('homeMode') and editor.filePath == str(first)
        click_item(window, 'startTab')
        opener = window.findChild(QObject, 'openProjectDialog')
        opener.setProperty('currentFolder', QUrl.fromLocalFile(str(directory)))
        click_item(window, 'homeOpenProject')
        finish_dialog(app, window, '打开 GenCircuit 工程', second.name)
        assert editor.filePath == str(second) and [row['path'] for row in editor.recentProjects] == [str(second), str(first)]

        assert editor.commit([{'op': 'project.rename', 'name': '还没保存'}])
        click_item(window, 'startTab')
        double_click(window, 'recentDesign-1')
        assert exists(window, 'discardCancel')
        click_item(window, 'discardCancel')
        assert editor.projectName == '还没保存' and window.property('homeMode')
        double_click(window, 'recentDesign-1')
        click_item(window, 'discardConfirm')
        assert editor.filePath == str(first) and not editor.dirty
        assert storage.load(second)[0]['name'] == '另一个工程'

        click_item(window, 'menu-文件')
        click_item(window, 'closeAllProjects')
        assert window.property('homeMode') and not editor.hasProject and not exists(window, 'pcbTab')
        capture(window, output, 'recent-start.png')
        window.close()
        app.processEvents()

        reopened_engine, reopened = create_window(settings=QSettings(configuration, QSettings.Format.IniFormat))
        reopened_window = reopened_engine.rootObjects()[0]
        assert QTest.qWaitForWindowExposed(reopened_window, 4000)
        QTest.qWait(125)
        assert [row['path'] for row in reopened.recentProjects] == [str(first), str(second)]
        click_item(reopened_window, 'menu-文件')
        pick_menu_text(reopened_window, '最近工程')
        capture(reopened_window, output, 'recent-menu.png')
        click_item(reopened_window, 'openRecent-1')
        assert reopened.filePath == str(second) and reopened.recentProjects[0]['path'] == str(second)

        click_item(reopened_window, 'startTab')
        type_text(reopened_window, 'homeProjectFilter', 'starter', True)
        assert reopened.filePath == str(first)
        click_item(reopened_window, 'menu-文件')
        pick_menu_text(reopened_window, '最近工程')
        click_item(reopened_window, 'clearRecentMenu')
        click_item(reopened_window, 'clearRecentCancel')
        assert len(reopened.recentProjects) == 2
        click_item(reopened_window, 'menu-文件')
        pick_menu_text(reopened_window, '最近工程')
        click_item(reopened_window, 'clearRecentMenu')
        click_item(reopened_window, 'clearRecentConfirm')
        assert not reopened.recentProjects and first.exists() and second.exists()
        click_item(reopened_window, 'startTab')
        click_item(reopened_window, 'homeOpenSample')
        assert reopened.filePath == '' and reopened.doc['schematic']['sheets'][0]['parts'] and not reopened.recentProjects
        reopened_window.close()
        app.processEvents()
    print('GUI Start: home layout, named new, file dialogs, dirty-project guard, persistent recent order, menu, filter and LED example passed.', flush=True)


if __name__ == '__main__':
    run(Path('.artifacts/start-page'))
