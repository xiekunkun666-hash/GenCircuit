import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

Dialog {
    id: dialog
    objectName: "wireNameDialog"
    required property Workbench backend
    property string kind: "wire"
    property string identity: ""
    property string error: ""
    property var names: []
    property var choices: []
    readonly property bool draft: kind === "wire" && !identity
    title: draft ? "导线设置" : kind === "wire" ? "导线名称" : "编辑标识名称"
    modal: true
    anchors.centerIn: parent
    width: Math.min(470, parent.width - 30)
    Theme { id: tones }

    function begin(target, id) {
        kind = target
        identity = id
        const data = target === "wire" ? backend.wireNameDraft(id) : backend.markerNameDraft(target, id)
        choices = data.choices || []
        names = data.names || []
        input.currentIndex = -1
        input.editText = data.name || ""
        error = ""
        open()
    }
    function submit() {
        error = kind === "wire" ? backend.saveWireName(identity, input.editText) : backend.saveMarkerName(kind, identity, input.editText)
        if (!error) accept()
    }
    onOpened: { input.contentItem.forceActiveFocus(); input.contentItem.selectAll() }
    background: Rectangle { radius: 8; color: tones.panel; border.color: tones.stroke }
    contentItem: ColumnLayout {
        spacing: 8
        Label { text: "名称"; color: tones.muted; font.pixelSize: 12 }
        ComboBox {
            id: input
            objectName: "wireNameChoice"
            Layout.fillWidth: true
            Layout.preferredHeight: 33
            model: dialog.choices
            editable: true
            font.pixelSize: 13
            onAccepted: dialog.submit()
            Component.onCompleted: contentItem.objectName = "wireNameInput"
            background: Rectangle { radius: 4; color: tones.field; border.color: input.activeFocus ? tones.accent : tones.stroke }
        }
        Label {
            Layout.fillWidth: true; font.pixelSize: 12; color: tones.muted; wrapMode: Text.WrapAnywhere
            text: dialog.draft ? "留空时自动命名。连接已有的不同网络名时会提示合并。" :
                  dialog.names.length > 1 ? "当前名称：" + dialog.names.join("、") :
                  dialog.kind === "diffmarker" ? "只改变标识上的文字，差分对按导线网络名识别。" : ""
            visible: text.length > 0
        }
        Label { Layout.fillWidth: true; visible: !!dialog.error; text: dialog.error; color: tones.error; wrapMode: Text.WrapAnywhere }
    }
    footer: RowLayout {
        spacing: 8
        Item { Layout.fillWidth: true }
        ActionButton { objectName: "wireNameConfirm"; text: "确认"; primary: true; solid: true; onClicked: dialog.submit() }
        ActionButton { text: "取消"; outlined: true; onClicked: dialog.reject() }
        Item { Layout.preferredWidth: 10 }
    }
}
