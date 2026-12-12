import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

Rectangle {
    id: pane
    required property Workbench backend
    required property Theme theme
    signal openRequested(string path)
    signal openFileRequested()
    color: theme.panel

    function search() { filter.forceActiveFocus(); filter.selectAll() }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        Rectangle {
            color: pane.theme.title
            Layout.fillWidth: true; implicitHeight: 29
            Label { x: 9; anchors.verticalCenter: parent.verticalCenter; text: "所有工程"; color: pane.theme.accent; font.weight: Font.DemiBold }
        }
        RowLayout {
            Layout.margins: 6; Layout.fillWidth: true
            Label { text: "工作区"; color: pane.theme.muted }
            Label { text: "本地"; Layout.fillWidth: true; color: pane.theme.text }
            ActionButton { objectName: "homeProjectOpen"; glyph: "open"; tip: "打开本地工程"; implicitHeight: 23; inset: 4; onClicked: pane.openFileRequested() }
        }
        TextField {
            id: filter
            objectName: "homeProjectFilter"
            Layout.fillWidth: true; Layout.leftMargin: 7; Layout.rightMargin: 7; Layout.bottomMargin: 5
            placeholderText: "过滤工程"; selectByMouse: true
            onAccepted: if (projects.count) pane.openRequested(projects.model[0].path)
        }
        ListView {
            id: projects
            Layout.fillWidth: true; Layout.fillHeight: true; clip: true
            ScrollBar.vertical: ScrollBar {}
            model: {
                const query = filter.text.trim().toLowerCase()
                return pane.backend.recentProjects.filter(row => !query || row.name.toLowerCase().includes(query) || row.path.toLowerCase().includes(query))
            }
            delegate: ItemDelegate {
                id: row
                required property var modelData
                objectName: "homeProject-" + modelData.name
                width: ListView.view.width; implicitHeight: 28; padding: 0
                focusPolicy: Qt.NoFocus
                highlighted: pane.backend.filePath === modelData.path
                onClicked: pane.openRequested(modelData.path)
                ToolTip.visible: hovered
                ToolTip.delay: 500
                ToolTip.text: modelData.path
                contentItem: RowLayout {
                    spacing: 4
                    Mark { glyph: "open"; ink: pane.theme.accent; Layout.leftMargin: 11; Layout.preferredWidth: 17; Layout.preferredHeight: 17 }
                    Label { text: row.modelData.name; textFormat: Text.PlainText; Layout.fillWidth: true; elide: Text.ElideRight; color: pane.theme.text }
                }
                background: Rectangle { color: row.highlighted ? pane.theme.selected : row.hovered ? pane.theme.hover : pane.theme.panel }
            }
            Label {
                visible: projects.count === 0
                anchors.top: parent.top; anchors.left: parent.left; anchors.margins: 11
                text: filter.text ? "找不到匹配的工程" : "暂无本地工程"
                color: pane.theme.soft; font.pixelSize: 11
            }
        }
        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: pane.theme.stroke }
        Label { Layout.margins: 7; text: pane.backend.recentProjects.length + " 个最近工程"; color: pane.theme.soft; font.pixelSize: 11 }
    }
}
