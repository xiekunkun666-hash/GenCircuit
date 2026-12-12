import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

ColumnLayout {
    id: filters
    required property Workbench backend
    spacing: 0
    Theme { id: tones }
    Rectangle {
        Layout.fillWidth: true; Layout.preferredHeight: 28
        color: tones.panelTop
        Text { x: 9; anchors.verticalCenter: parent.verticalCenter; text: "允许鼠标选中"; font.pixelSize: 12; font.weight: Font.DemiBold; color: tones.text }
    }
    RowLayout {
        Layout.fillWidth: true; Layout.margins: 7
        spacing: 4
        ActionButton { text: "全选"; Layout.fillWidth: true; outlined: true; onClicked: filters.backend.setAllSelectionAllowed(true) }
        ActionButton { text: "清空"; Layout.fillWidth: true; outlined: true; onClicked: filters.backend.setAllSelectionAllowed(false) }
    }
    ListView {
        id: list
        Layout.fillHeight: true; Layout.fillWidth: true
        clip: true
        model: filters.backend.selectionFilters
        ScrollBar.vertical: ScrollBar {}
        delegate: CheckBox {
            required property var modelData
            objectName: "filter-" + modelData.kind
            width: ListView.view.width; height: 29
            leftPadding: 10
            text: modelData.name
            font.pixelSize: 12
            checked: modelData.checked
            onClicked: filters.backend.setSelectionAllowed(modelData.kind, checked)
        }
    }
}
