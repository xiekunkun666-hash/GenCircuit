from pathlib import Path
import tempfile

from PySide6.QtCore import QCoreApplication, QObject, QSettings, QUrl, Qt
from PySide6.QtTest import QTest

from gencircuit import toolbar
from gencircuit.app import create_application, create_window
from tests.gui_library import pick_menu_text, type_text
from tests.gui_pours import capture, click_item, find_item
from tests.gui_start import finish_dialog
from tests.gui_workspace import exists, ordered_row


def run(output=None):
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs)
    app = create_application()
    with tempfile.TemporaryDirectory() as folder:
        directory = Path(folder)
        configuration = str(directory / 'toolbar.ini')
        exported = directory / 'my-toolbars.json'
        invalid = directory / 'bad-toolbars.json'
        invalid.write_text('{"version": 99}', encoding='utf-8')
        engine, editor = create_window(demo=True, settings=QSettings(configuration, QSettings.Format.IniFormat))
        window = engine.rootObjects()[0]
        assert QTest.qWaitForWindowExposed(window, 4000)
        QTest.qWait(130)
        assert editor.toolbarOrders['schematic'] == list(toolbar.DEFAULTS['schematic'])
        click_item(window, 'toolbarSettingsButton')
        ordered_row(window, ['toolbarImport', 'toolbarExport', 'toolbarRestore', 'toolbarApplyStay', 'toolbarApply', 'toolbarCancel'])
        capture(window, output, 'toolbar-settings.png')
        click_item(window, 'toolbarAssigned-fileOpen')
        click_item(window, 'toolbarMoveUp')
        click_item(window, 'toolbarAssigned-fileSave')
        click_item(window, 'toolbarRemove')
        click_item(window, 'toolbarAssigned-fileNew')
        type_text(window, 'toolbarSearch', '复制')
        click_item(window, 'toolbarAvailable-editCopy')
        click_item(window, 'toolbarAdd')
        dialog = window.findChild(QObject, 'toolbarExportDialog')
        dialog.setProperty('currentFolder', QUrl.fromLocalFile(folder))
        click_item(window, 'toolbarExport')
        finish_dialog(app, window, '保存工具栏配置', exported.name)
        assert editor.toolbarOrders['schematic'] == list(toolbar.DEFAULTS['schematic'])
        imported_orders = toolbar.read_config(exported)
        assert imported_orders['schematic'][:3] == ['fileOpen', 'fileNew', 'editCopy']
        assert imported_orders['pcb'] == list(toolbar.DEFAULTS['pcb'])
        click_item(window, 'toolbarApply')
        assert editor.toolbarOrders['schematic'][:3] == ['fileOpen', 'fileNew', 'editCopy']
        assert 'fileSave' not in editor.toolbarOrders['schematic'] and not exists(window, 'fileSave')
        ordered_row(window, ['fileOpen', 'fileNew', 'editCopy', 'editUndo'])
        click_item(window, 'pcbTab')
        assert exists(window, 'fileSave') and not exists(window, 'editCopy')
        click_item(window, 'menu-设置')
        click_item(window, 'toolbarSettingsMenu')
        assert find_item(window, 'toolbarPrefsBoard').property('active')
        click_item(window, 'toolbarAssigned-fileNew')
        click_item(window, 'toolbarRemove')
        click_item(window, 'toolbarCancel')
        assert editor.toolbarOrders['pcb'] == list(toolbar.DEFAULTS['pcb'])
        window.close()
        app.processEvents()

        reopened_engine, reopened = create_window(demo=True, settings=QSettings(configuration, QSettings.Format.IniFormat))
        reopened_window = reopened_engine.rootObjects()[0]
        assert QTest.qWaitForWindowExposed(reopened_window, 4000)
        QTest.qWait(130)
        assert reopened.toolbarOrders == editor.toolbarOrders
        ordered_row(reopened_window, ['fileOpen', 'fileNew', 'editCopy', 'editUndo'])
        click_item(reopened_window, 'toolbarSettingsButton')
        click_item(reopened_window, 'toolbarRestore')
        click_item(reopened_window, 'toolbarApply')
        assert reopened.toolbarOrders['schematic'] == list(toolbar.DEFAULTS['schematic'])
        ordered_row(reopened_window, ['fileNew', 'fileOpen', 'fileSave', 'editUndo'])
        capture(reopened_window, output, 'schematic.png')

        opener = reopened_window.findChild(QObject, 'toolbarImportDialog')
        opener.setProperty('currentFolder', QUrl.fromLocalFile(folder))
        click_item(reopened_window, 'toolbarSettingsButton')
        click_item(reopened_window, 'toolbarImport')
        finish_dialog(app, reopened_window, '导入工具栏配置', invalid.name)
        assert '导入失败' in find_item(reopened_window, 'toolbarPrefsMessage').property('text')
        assert exists(reopened_window, 'toolbarAssigned-fileSave')
        click_item(reopened_window, 'toolbarImport')
        finish_dialog(app, reopened_window, '导入工具栏配置', exported.name)
        assert exists(reopened_window, 'toolbarAssigned-editCopy') and exists(reopened_window, 'fileSave')
        click_item(reopened_window, 'toolbarCancel')
        assert reopened.toolbarOrders['schematic'] == list(toolbar.DEFAULTS['schematic'])
        click_item(reopened_window, 'toolbarSettingsButton')
        click_item(reopened_window, 'toolbarImport')
        finish_dialog(app, reopened_window, '导入工具栏配置', exported.name)
        click_item(reopened_window, 'toolbarApplyStay')
        assert reopened.toolbarOrders == imported_orders and exists(reopened_window, 'toolbarApply')
        click_item(reopened_window, 'toolbarRestore')
        click_item(reopened_window, 'toolbarApply')
        assert exists(reopened_window, 'fileSave')

        reopened_window.resize(1000, 660)
        QTest.qWait(130)
        click_item(reopened_window, 'zoomFit')
        capture(reopened_window, output, 'narrow-schematic.png')
        click_item(reopened_window, 'pcbTab')
        click_item(reopened_window, 'zoomFit')
        ordered_row(reopened_window, ['tool-measure', 'tool-route', 'alignButton', 'distributeButton', 'gerberButton', 'cplButton', 'bomButton'])
        capture(reopened_window, output, 'narrow-pcb.png')
        overloaded = reopened.toolbarOrders
        commands = [entry for entry in toolbar.available('pcb') if entry not in ('divider', 'space', 'unitChoice')]
        overloaded['pcb'] = [*commands, 'unitChoice']
        assert reopened.saveToolbarOrders(overloaded)
        QTest.qWait(110)
        assert exists(reopened_window, 'toolbarOverflow') and not exists(reopened_window, 'unitChoice')
        click_item(reopened_window, 'toolbarOverflow')
        capture(reopened_window, output, 'toolbar-overflow.png')
        click_item(reopened_window, 'overflow-unitChoice')
        pick_menu_text(reopened_window, 'mil')
        assert reopened.displayUnit == 'mil'

        click_item(reopened_window, 'toolbarSettingsButton')
        click_item(reopened_window, 'toolbarRestore')
        click_item(reopened_window, 'toolbarApply')
        assert not exists(reopened_window, 'toolbarOverflow')
        reopened_window.resize(1420, 900)
        QTest.qWait(140)
        click_item(reopened_window, 'zoomFit')
        capture(reopened_window, output, 'pcb.png')
        reopened_window.close()
        app.processEvents()
    print('GUI: toolbar customization, config dialogs and validation, cancel, reopen, compact layout and overflow passed.', flush=True)


if __name__ == '__main__':
    run(Path('.artifacts/release-0.10.0'))
