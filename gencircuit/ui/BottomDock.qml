import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

ColumnLayout {
    id: dock
    required property Workbench backend
    property string page: ""
    property real panelHeight: 215
    signal pageRequested(string page)
    signal heightRequested(real height)
    signal placeRequested(string symbol)
    signal focusRequested()
    signal entryRequested(string kind, string identity)
    signal createEntry(string kind)
    spacing: 0
    Theme { id: tones }

    function selectLibrary(kind, identity) { projectEntries.selectEntry(kind, identity) }

    component Message: Text {
        font.pixelSize: 12
        color: tones.text
        textFormat: Text.PlainText
        elide: Text.ElideRight
        verticalAlignment: Text.AlignVCenter
    }

    PaneGrip {
        Layout.fillWidth: true
        Layout.preferredHeight: dock.page ? 4 : 1
        enabled: dock.page !== ""
        vertical: false
        property real startHeight: 0
        onStarted: startHeight = dock.panelHeight
        onMoved: delta => dock.heightRequested(startHeight - delta)
    }
    Rectangle {
        objectName: "bottomPanel"
        Layout.fillWidth: true
        Layout.preferredHeight: dock.panelHeight
        visible: dock.page !== ""
        color: tones.panel
        ComponentLibrary {
            anchors.fill: parent
            visible: dock.page === "library"
            backend: dock.backend
            onPlaceRequested: symbol => dock.placeRequested(symbol)
            onCloseRequested: dock.pageRequested("")
        }
        ProjectLibrary {
            id: projectEntries
            anchors.fill: parent
            visible: dock.page === "projectLibrary"
            backend: dock.backend
            onPlaceRequested: symbol => dock.placeRequested(symbol)
            onOpenRequested: (kind, identity) => dock.entryRequested(kind, identity)
            onNewRequested: kind => dock.createEntry(kind)
            onCloseRequested: dock.pageRequested("")
        }
        ColumnLayout {
            anchors.fill: parent
            visible: dock.page === "checks"
            spacing: 0
            RowLayout {
                Layout.fillWidth: true; Layout.preferredHeight: 32
                Layout.leftMargin: 8; Layout.rightMargin: 5
                spacing: 8
                Message { text: dock.backend.mode === "pcb" ? "PCB 设计规则检查 (DRC)" : "原理图电气检查 (ERC)"; font.weight: Font.DemiBold }
                Message { text: dock.backend.errorCount + " 错误 · " + (dock.backend.diagnostics.length - dock.backend.errorCount) + " 警告"; color: dock.backend.errorCount ? tones.error : tones.accent }
                Item { Layout.fillWidth: true }
                ActionButton { glyph: "close"; tip: "收起检查"; onClicked: dock.pageRequested("") }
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
        ListView {
            objectName: "noticeLog"
            anchors.fill: parent
            visible: dock.page === "log"
            clip: true
            model: dock.backend.noticeLog
            ScrollBar.vertical: ScrollBar {}
            delegate: Rectangle {
                id: entry
                required property int index
                required property var modelData
                width: ListView.view.width; height: 25
                color: index % 2 ? tones.panelTop : tones.panel
                Message { anchors.fill: parent; anchors.margins: 5; text: entry.modelData.message; color: entry.modelData.error ? tones.error : tones.text }
            }
        }
    }
    Rectangle {
        Layout.fillWidth: true; Layout.preferredHeight: 27
        color: tones.title
        Row {
            anchors.fill: parent
            anchors.leftMargin: 26
            WorkspaceTab { objectName: "bottom-library"; height: parent.height; text: "元件库"; active: dock.page === "library"; onClicked: dock.pageRequested("library") }
            WorkspaceTab { objectName: "bottom-projectLibrary"; height: parent.height; text: "工程库"; active: dock.page === "projectLibrary"; onClicked: dock.pageRequested("projectLibrary") }
            WorkspaceTab { objectName: "bottom-log"; height: parent.height; text: "日志"; active: dock.page === "log"; onClicked: dock.pageRequested("log") }
            WorkspaceTab { objectName: "bottom-checks"; height: parent.height; text: "检查"; active: dock.page === "checks"; onClicked: dock.pageRequested("checks") }
        }
    }
}
