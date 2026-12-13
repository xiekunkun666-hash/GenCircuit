import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

Item {
    id: dock
    required property Workbench backend
    required property Item workspace
    signal placeRequested(string symbol)
    signal moduleRequested(string path)
    signal moduleImportRequested()
    signal focusRequested()
    signal searchFitRequested()
    signal searchEditRequested(bool replace)
    signal entryRequested(string kind, string identity)
    signal createEntry(string kind)
    Theme { id: tones }

    function selectLibrary(kind, identity) { projectEntries.selectEntry(kind, identity) }
    function showModules() { componentPanel.modules = true }
    function showParts() { componentPanel.modules = false }

    component Message: Text {
        font.pixelSize: 12
        color: tones.text
        textFormat: Text.PlainText
        elide: Text.ElideRight
        verticalAlignment: Text.AlignVCenter
    }

    DockPanel {
        id: componentPanel
        property bool modules: false
        workspace: dock.workspace; panelKey: "library"
        ColumnLayout {
            anchors.fill: parent
            spacing: 0
            Rectangle {
                Layout.fillWidth: true; Layout.preferredHeight: 29; color: tones.panelTop
                RowLayout {
                    anchors.fill: parent; anchors.leftMargin: 7; anchors.rightMargin: 6; spacing: 5
                    ActionButton { objectName: "componentLibraryTab"; text: "器件"; active: !componentPanel.modules; onClicked: dock.showParts() }
                    ActionButton { objectName: "moduleLibraryTab"; text: "复用模块"; active: componentPanel.modules; onClicked: dock.showModules() }
                    Item { Layout.fillWidth: true }
                    ActionButton { visible: componentPanel.modules && !componentPanel.floating; glyph: "close"; tip: "收起元件库"; onClicked: dock.workspace.dismiss("library") }
                }
                Rectangle { width: parent.width; height: 1; anchors.bottom: parent.bottom; color: tones.stroke }
            }
            Item {
                Layout.fillWidth: true; Layout.fillHeight: true
                ComponentLibrary {
                    anchors.fill: parent
                    visible: !componentPanel.modules
                    backend: dock.backend
                    showClose: !componentPanel.floating
                    onPlaceRequested: symbol => dock.placeRequested(symbol)
                    onCloseRequested: dock.workspace.dismiss("library")
                }
                ModuleLibrary {
                    anchors.fill: parent
                    visible: componentPanel.modules
                    backend: dock.backend
                    onImportRequested: dock.moduleImportRequested()
                    onPlaceRequested: path => dock.moduleRequested(path)
                }
            }
        }
    }
    DockPanel {
        id: projectPanel
        workspace: dock.workspace; panelKey: "projectLibrary"
        ProjectLibrary {
            id: projectEntries
            anchors.fill: parent
            backend: dock.backend
            showClose: !projectPanel.floating
            onPlaceRequested: symbol => dock.placeRequested(symbol)
            onOpenRequested: (kind, identity) => dock.entryRequested(kind, identity)
            onNewRequested: kind => dock.createEntry(kind)
            onCloseRequested: dock.workspace.dismiss("projectLibrary")
        }
    }
    DockPanel {
        id: searchPanel
        workspace: dock.workspace; panelKey: "search"
        SearchDock {
            anchors.fill: parent
            backend: dock.backend
            showClose: !searchPanel.floating
            onFocusRequested: dock.focusRequested()
            onFitRequested: dock.searchFitRequested()
            onCloseRequested: { dock.workspace.dismiss("search"); dock.focusRequested() }
            onEditRequested: replace => dock.searchEditRequested(replace)
        }
    }
    DockPanel {
        id: checkPanel
        workspace: dock.workspace; panelKey: "checks"
        ColumnLayout {
            anchors.fill: parent
            spacing: 0
            RowLayout {
                Layout.fillWidth: true; Layout.preferredHeight: 32
                Layout.leftMargin: 8; Layout.rightMargin: 5
                spacing: 6
                Message {
                    Layout.fillWidth: true
                    text: dock.backend.mode === "pcb" ? (parent.width < 360 ? "DRC" : "PCB 设计规则检查 (DRC)") :
                          (parent.width < 360 ? "ERC" : "原理图电气检查 (ERC)")
                    font.weight: Font.DemiBold
                }
                Message { text: dock.backend.errorCount + " 错误 · " + (dock.backend.diagnostics.length - dock.backend.errorCount) + " 警告"; color: dock.backend.errorCount ? tones.error : tones.accent }
                ActionButton { visible: !checkPanel.floating; glyph: "close"; tip: "收起检查"; onClicked: dock.workspace.dismiss("checks") }
            }
            Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: tones.stroke }
            ListView {
                id: issues
                objectName: "issuesList"
                Layout.fillWidth: true; Layout.fillHeight: true
                model: dock.backend.diagnostics
                clip: true
                ScrollBar.vertical: ScrollBar {}
                Message { anchors.centerIn: parent; visible: !issues.count; text: "没有发现设计问题"; color: tones.accent }
                delegate: ItemDelegate {
                    id: row
                    required property int index
                    required property var modelData
                    objectName: "issue-" + index
                    width: ListView.view.width; height: 26
                    topPadding: 0; bottomPadding: 0; leftPadding: 8; rightPadding: 12
                    focusPolicy: Qt.NoFocus
                    background: Rectangle { color: row.hovered ? tones.hover : row.index % 2 ? tones.panelTop : tones.panel }
                    contentItem: RowLayout {
                        spacing: 7
                        Message { Layout.preferredWidth: 44; text: row.modelData.severity === "error" ? "错误" : "警告"; color: row.modelData.severity === "error" ? tones.error : tones.warning }
                        Message { Layout.preferredWidth: 54; text: row.modelData.sheet || ""; visible: text.length > 0; color: tones.accent }
                        Message { Layout.fillWidth: true; text: row.modelData.message }
                    }
                    onClicked: { dock.focusRequested(); dock.backend.focusIssue(index) }
                }
            }
        }
    }
    DockPanel {
        id: logPanel
        workspace: dock.workspace; panelKey: "log"
        ColumnLayout {
            anchors.fill: parent
            spacing: 0
            RowLayout {
                Layout.fillWidth: true; Layout.preferredHeight: 32; Layout.leftMargin: 9; Layout.rightMargin: 5
                Message { text: "操作日志"; font.weight: Font.DemiBold; Layout.fillWidth: true }
                ActionButton {
                    objectName: "clearNoticeLog"; glyph: "trash"; tip: "清空日志"; enabled: dock.backend.noticeLog.length > 0
                    onClicked: { dock.backend.clearNoticeLog(); dock.focusRequested() }
                }
                ActionButton { visible: !logPanel.floating; glyph: "close"; tip: "收起日志"; onClicked: dock.workspace.dismiss("log") }
            }
            Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: tones.stroke }
            ListView {
                objectName: "noticeLog"
                Layout.fillWidth: true; Layout.fillHeight: true
                clip: true; model: dock.backend.noticeLog
                ScrollBar.vertical: ScrollBar {}
                Message { anchors.centerIn: parent; visible: !parent.count; text: "日志为空"; color: tones.soft }
                delegate: ItemDelegate {
                    id: entry
                    required property int index
                    required property var modelData
                    width: ListView.view.width; height: 25
                    readonly property bool locatable: !!modelData.focus && !!modelData.focus.view
                    objectName: !locatable ? "noticeLogLine" : (modelData.focus.type === "testpoint" ? "testpointLog-" : "syncLog-") + modelData.focus.ref
                    padding: 5; focusPolicy: Qt.NoFocus
                    background: Rectangle { color: entry.hovered && entry.locatable ? tones.hover : entry.index % 2 ? tones.panelTop : tones.panel }
                    contentItem: Message { text: entry.modelData.message; color: entry.modelData.error ? tones.error : entry.locatable ? tones.accent : tones.text }
                    onClicked: if (locatable) { dock.backend.focusSyncChange(modelData.focus); dock.focusRequested() }
                }
            }
        }
    }
}
