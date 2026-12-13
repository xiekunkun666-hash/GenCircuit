from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from PySide6.QtCore import QSettings, Qt, QUrl, qInstallMessageHandler
from PySide6.QtQuick import QSGRendererInterface
from PySide6.QtTest import QTest

from gencircuit import project, storage
from gencircuit.app import create_application, create_window
from gencircuit.canvas import DesignCanvas
from tests.gui_library import choose, type_text
from tests.gui_pours import capture, click_item, click_world, find_item, key
from tests.gui_schematic_networks import menu
from tests.gui_workspace import exists, frame
from tests.test_netgroups import prepared


KEY = Qt.Key
CTRL = Qt.KeyboardModifier.ControlModifier
RULE_ENTRIES = ('netClassManagerMenu', 'diffPairManagerMenu', 'lengthGroupManagerMenu')


def check_design_menu(window):
    click_item(window, 'menu-设计')
    rows = [frame(window, name)[1] for name in RULE_ENTRIES]
    assert rows == sorted(set(rows))


def check_layout(window, kind):
    items = [kind + name for name in ('GroupList', 'AvailableList', 'AddMembers', 'MemberList')]
    columns = [frame(window, item)[0] for item in items]
    assert columns == sorted(set(columns)), columns
    assert frame(window, kind + 'New')[1] < frame(window, kind + 'GroupFilter')[1] < frame(window, kind + 'GroupList')[1]
    assert frame(window, kind + 'AddMembers')[1] < frame(window, kind + 'RemoveMembers')[1]
    assert frame(window, kind + 'Apply')[0] < frame(window, kind + 'Confirm')[0] < frame(window, kind + 'Close')[0]


def add_data_nets(window, kind):
    type_text(window, kind + 'AvailableFilter', 'data')
    click_item(window, kind + '-net-DATA_N')
    click_item(window, kind + '-net-DATA_P')
    click_item(window, kind + 'AddMembers')
    assert find_item(window, kind + 'MemberList').property('count') == 2


def verify(directory, output):
    path = directory / 'rules.gcp'
    storage.save(path, prepared())
    settings = QSettings(str(directory / 'rules.ini'), QSettings.Format.IniFormat)
    engine, editor = create_window(path, settings=settings)
    assert engine.rootObjects()
    window = engine.rootObjects()[0]
    canvas = window.findChild(DesignCanvas, 'designCanvas')
    assert QTest.qWaitForWindowExposed(window, 4000)
    assert window.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.OpenGL
    window.resize(1000, 660)
    QTest.qWait(175)

    check_design_menu(window)
    capture(window, output, '01-schematic-design-menu.png')
    click_item(window, 'netClassManagerMenu')
    check_layout(window, 'netclass')
    click_item(window, 'netclassNew')
    type_text(window, 'netclassName', '数据线规则')
    type_text(window, 'netclassWidth', '0.36')
    type_text(window, 'netclassClearance', '0.42')
    type_text(window, 'netclassViaDiameter', '0.8')
    type_text(window, 'netclassViaDrill', '0.8')
    add_data_nets(window, 'netclass')
    type_text(window, 'netclassMemberFilter', 'DATA_N')
    click_item(window, 'netclass-member-DATA_N')
    click_item(window, 'netclassRemoveMembers')
    assert not find_item(window, 'netclassMemberList').property('count')
    click_item(window, 'netclass-net-DATA_N')
    click_item(window, 'netclassAddMembers')
    click_item(window, 'netclassMemberFilter')
    key(window, KEY.Key_A, CTRL)
    key(window, KEY.Key_Backspace)
    click_item(window, 'netclassApply')
    assert '外径必须大于孔径' in find_item(window, 'netclassStatus').property('text')
    assert 'net_classes' not in editor.doc['schematic']
    type_text(window, 'netclassViaDrill', '0.35')
    click_item(window, 'netclassApply')
    class_row, = editor.doc['schematic']['net_classes']
    assert class_row['id'] == 'Class1' and set(class_row['nets']) == {'DATA_N', 'DATA_P'}
    capture(window, output, '02-network-class.png')
    click_item(window, 'netclassNew')
    type_text(window, 'netclassName', '取消这组')
    type_text(window, 'netclassGroupFilter', '取消')
    assert find_item(window, 'netclassGroupList').property('count') == 1
    click_item(window, 'netclassClose')
    assert editor.doc['schematic']['net_classes'] == [class_row]

    click_item(window, 'nav-tab-1')
    click_item(window, 'nav-add-lengthgroup')
    check_layout(window, 'lengthgroup')
    assert find_item(window, 'lengthgroupName').property('text') == '等长网络组 1'
    type_text(window, 'lengthgroupName', '数据线等长')
    type_text(window, 'lengthgroupDeltaLimit', '0.15')
    add_data_nets(window, 'lengthgroup')
    click_item(window, 'lengthgroupConfirm')
    length_row, = editor.doc['schematic']['length_groups']
    assert length_row['max_delta'] == .15
    click_item(window, 'nav-branch-@lengthgroup')
    click_item(window, 'nav-branch-@lengthgroup/Length1')
    click_item(window, 'nav-member-@lengthgroup/Length1-DATA_P')
    assert editor.highlightedNet == 'DATA_P'
    capture(window, output, '03-schematic-network-tree.png')
    click_item(window, 'clearNet')
    key(window, KEY.Key_F)

    click_world(window, canvas, (150, -50))
    assert editor.selected == ('part', 'J2'), editor.selected
    choose(window, 'choice-pcb_side', 1)
    assert editor.item('part', 'J2')['pcb_side'] == 'top'
    capture(window, output, '04-component-side.png')

    menu(window, '设计', 'syncForwardMenu')
    assert find_item(window, 'syncCount').property('text').startswith('1 / 1')
    click_item(window, 'syncIncludeRules')
    assert find_item(window, 'syncCount').property('text').startswith('4 / 4')
    assert frame(window, 'syncIncludeRules')[1] < frame(window, 'syncRows')[1]
    side_key = 'side/' + editor.item('part', 'J2')['uid']
    click_item(window, 'syncCheck-' + side_key)
    assert find_item(window, 'syncCount').property('text').startswith('3 / 4')
    capture(window, output, '05-selective-import.png')
    click_item(window, 'syncApply')
    assert editor.view == 'pcb' and editor.item('placement', 'J2')['side'] == 'bottom'
    assert len(editor.doc['pcb']['net_classes']) == 2 and editor.doc['pcb']['length_groups'][0]['source'] == 'schematic'
    assert len([item for item in editor.drc if item['code'] == 'track-width']) == 4
    key(window, KEY.Key_Z, CTRL)
    assert not editor.doc['pcb'].get('length_groups')
    key(window, KEY.Key_Y, CTRL)
    assert editor.doc['pcb']['length_groups'][0]['max_delta'] == .15

    window.resize(1280, 790)
    QTest.qWait(145)
    check_design_menu(window)
    assert frame(window, 'boardRulesMenu')[1] < frame(window, 'checkDesignMenu')[1]
    click_item(window, 'boardRulesMenu')
    type_text(window, 'boardRouteMaxWidth', '0.33')
    click_item(window, 'boardRulesApply')
    assert '最小线宽' in find_item(window, 'boardRulesError').property('text')
    type_text(window, 'boardRouteMaxWidth', '0.69')
    click_item(window, 'boardRulesApply')
    assert editor.doc['pcb']['rules']['max_track_width'] == .69

    menu(window, '设计', 'lengthGroupManagerMenu')
    assert find_item(window, 'lengthgroupName').property('readOnly')
    assert find_item(window, 'lengthgroupMeasuredDelta').property('text') == '0.000 mm'
    capture(window, output, '06-pcb-length-group.png')
    click_item(window, 'lengthgroupClose')
    assert editor.commit([{'op': 'track.update', 'id': 'TopP', 'points': [[8, 10], [12, 7], [16, 10], [32, 10]]}])
    assert any(issue['code'] == 'length-group-delta' for issue in editor.drc)
    menu(window, '设计', 'lengthGroupManagerMenu')
    assert find_item(window, 'lengthgroupMeasuredDelta').property('text') == '2.000 mm'
    capture(window, output, '07-pcb-length-difference.png')
    click_item(window, 'lengthgroupClose')
    key(window, KEY.Key_Z, CTRL)
    assert not any(issue['code'] == 'length-group-delta' for issue in editor.drc)
    click_item(window, 'nav-tab-1')
    assert exists(window, 'nav-branch-@airwires') and exists(window, 'nav-branch-@netclass/BoardGround')
    key(window, KEY.Key_S, CTRL)
    saved, _ = storage.load(path)
    assert editor.doc == saved and saved['format'] == project.FORMAT and saved['revision'] == 2
    assert editor.openProject(QUrl.fromLocalFile(str(path)))
    assert editor.doc == saved and not editor.dirty
    window.close()


def run(output=None):
    notes = []
    app = create_application()
    qInstallMessageHandler(lambda mode, context, message: notes.append(message))
    try:
        with TemporaryDirectory() as folder:
            verify(Path(folder), output)
            app.processEvents()
        bad = [message for message in notes if any(problem in message for problem in
               ('TypeError:', 'ReferenceError:', 'Binding loop', 'Unable to assign'))]
        assert not bad, bad
    finally:
        qInstallMessageHandler(None)
    print('GUI: OpenGL, menu positions, three-column group editors, membership, selective sync, side, DRC, undo and reopen verified.', flush=True)


if __name__ == '__main__':
    run(Path(sys.argv[1]) if len(sys.argv) > 1 else Path('.artifacts/design-rules-ui'))
