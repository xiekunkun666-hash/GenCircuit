import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

Dialog {
    id: spacingDialog
    required property Workbench backend
    property string mode: ""
    property string message: ""
    readonly property string unit: backend.mode === "pcb" ? backend.displayUnit : "图纸单位"
    objectName: "layoutSpacingDialog"
    title: "指定间距分布"
    width: 374
    modal: true
    padding: 17
    Theme { id: tones }

    function begin(command) {
        mode = command
        message = ""
        distance.text = ""
        open()
        distance.forceActiveFocus()
    }
    function apply() {
        if (backend.distributeSelection(mode, distance.text.trim())) accept()
        else { message = backend.statusText; distance.forceActiveFocus() }
    }

    background: Rectangle { color: tones.panel; radius: 10; border.color: tones.stroke }
    header: Item {
        implicitHeight: 58
        Rectangle {
            x: 17; y: 14; width: 33; height: 33; radius: 8; color: tones.selected
            Mark { anchors.centerIn: parent; glyph: "distribute"; width: 17; height: 17; ink: tones.accent }
        }
        Label {
            x: 60; y: 19; text: spacingDialog.title; font.pixelSize: 16; font.weight: Font.DemiBold; color: tones.text
        }
        ActionButton {
            anchors.right: parent.right; anchors.rightMargin: 10; y: 13
            glyph: "close"; tip: "关闭"; onClicked: spacingDialog.reject()
        }
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: tones.faint }
    }
    contentItem: ColumnLayout {
        spacing: 11
        Rectangle {
            Layout.fillWidth: true; Layout.preferredHeight: 51
            radius: 7; color: tones.hover; border.color: tones.faint
            RowLayout {
                anchors.fill: parent; anchors.margins: 10; spacing: 8
                Label {
                    Layout.fillWidth: true
                    text: (spacingDialog.mode.startsWith("horizontal") ? "水平" : "垂直") + "排列 · " + (spacingDialog.mode.includes("center") ? "按中心间距" : "按边沿净距")
                    font.weight: Font.DemiBold; color: tones.blue
                }
            }
        }
        Label { text: "第一个对象留在原位，其他对象按间距排开。"; color: tones.muted; font.pixelSize: 12; Layout.fillWidth: true; wrapMode: Text.Wrap }
        RowLayout {
            Layout.fillWidth: true
            Label { text: "间距"; color: tones.text }
            TextField {
                id: distance
                objectName: "layoutSpacing"
                Layout.fillWidth: true; Layout.preferredHeight: 31
                selectByMouse: true
                placeholderText: "输入数值"
                background: Rectangle { color: tones.field; radius: 5; border.color: distance.activeFocus ? tones.accentBorder : tones.stroke }
                onAccepted: spacingDialog.apply()
                onTextEdited: spacingDialog.message = ""
            }
            Label { text: spacingDialog.unit; color: tones.muted }
        }
        Label { Layout.fillWidth: true; visible: spacingDialog.message !== ""; text: spacingDialog.message; color: tones.error; wrapMode: Text.Wrap }
        RowLayout {
            Layout.fillWidth: true
            Item { Layout.fillWidth: true }
            ActionButton { text: "取消"; Layout.preferredWidth: 60; outlined: true; onClicked: spacingDialog.reject() }
            ActionButton { objectName: "applyLayoutSpacing"; text: "应用"; Layout.preferredWidth: 68; solid: true; enabled: distance.text.trim() !== ""; onClicked: spacingDialog.apply() }
        }
    }
}
