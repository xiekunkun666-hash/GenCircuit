import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

ColumnLayout {
    id: layers
    required property Workbench backend
    signal stackupRequested()
    signal rulesRequested()
    signal poursRequested()
    signal focusRequested()
    property int group: 0
    spacing: 0
    Theme { id: tones }

    RowLayout {
        Layout.fillWidth: true
        Layout.leftMargin: 7; Layout.rightMargin: 7
        Layout.preferredHeight: 33
        spacing: 3
        Text { text: "显示图层"; color: tones.text; font.pixelSize: 12; Layout.fillWidth: true }
        ActionButton {
            objectName: "resetLayers"
            text: "重置"; outlined: true; implicitHeight: 24; inset: 6
            tip: "显示全部图层"
            onClicked: { layers.group = 0; layers.backend.resetLayerVisibility() }
        }
        ActionButton {
            objectName: "stackupButton"
            glyph: "layers"; iconSize: 16; tip: "图层管理器 / 物理叠层"
            onClicked: layers.stackupRequested()
        }
    }
    RowLayout {
        Layout.fillWidth: true
        spacing: 0
        Repeater {
            model: ["所有层", "铜层", "非铜层"]
            delegate: WorkspaceTab {
                required property int index
                required property string modelData
                objectName: "layer-group-" + index
                Layout.fillWidth: true
                implicitHeight: 25
                text: modelData; active: layers.group === index
                onClicked: layers.group = index
            }
        }
    }
    ListView {
        id: list
        objectName: "layerList"
        Layout.fillWidth: true
        Layout.fillHeight: true
        clip: true
        ScrollBar.vertical: ScrollBar {}
        model: layers.backend.layers.filter(row => layers.group === 0 || (layers.group === 1) === row.copper)
        delegate: Rectangle {
            id: row
            required property int index
            required property var modelData
            readonly property bool current: modelData.id === layers.backend.drawingLayer
            width: ListView.view.width
            height: 26
            color: current ? tones.selected : index % 2 ? tones.panelTop : tones.panel
            RowLayout {
                anchors.fill: parent
                anchors.rightMargin: 8
                spacing: 2
                Rectangle {
                    Layout.preferredWidth: 8; Layout.fillHeight: true
                    opacity: row.modelData.visible ? 1 : 0.30
                    color: row.modelData.color
                }
                ActionButton {
                    objectName: "layer-eye-" + row.modelData.id
                    implicitWidth: 26; implicitHeight: 24; iconSize: 15
                    glyph: row.modelData.visible ? "eye" : "hidden"
                    tip: (row.modelData.visible ? "隐藏 " : "显示 ") + row.modelData.name
                    onClicked: layers.backend.toggleLayer(row.modelData.id)
                }
                ItemDelegate {
                    objectName: "layer-select-" + row.modelData.id
                    Layout.fillWidth: true; Layout.fillHeight: true
                    focusPolicy: Qt.NoFocus
                    padding: 0
                    Accessible.name: row.modelData.name
                    contentItem: Text {
                        text: row.modelData.name
                        color: row.current ? tones.accent : row.modelData.visible ? tones.text : tones.soft
                        verticalAlignment: Text.AlignVCenter
                        elide: Text.ElideRight
                        font.pixelSize: 12
                        font.weight: row.current ? Font.DemiBold : Font.Normal
                    }
                    background: Rectangle { color: parent.hovered && !row.current ? tones.hover : "transparent" }
                    onClicked: {
                        layers.focusRequested()
                        if (row.modelData.editable) layers.backend.setLayer(row.modelData.id)
                        else layers.backend.toggleLayer(row.modelData.id)
                    }
                }
                Text { visible: row.current; text: "当前"; color: tones.accent; font.pixelSize: 11 }
            }
        }
    }
    Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: tones.stroke }
    RowLayout {
        Layout.fillWidth: true; Layout.margins: 6
        spacing: 5
        ActionButton { objectName: "netClassButton"; Layout.fillWidth: true; text: "网络类"; outlined: true; onClicked: layers.rulesRequested() }
        ActionButton { objectName: "pourManagerButton"; Layout.fillWidth: true; text: "铺铜管理"; outlined: true; onClicked: layers.poursRequested() }
    }
}
