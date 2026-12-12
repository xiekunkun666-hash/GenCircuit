import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

Dialog {
    id: stackup
    objectName: "stackupDialog"
    required property Workbench backend
    width: 418
    modal: true
    title: "图层管理器 / 物理叠层"
    property string errorMessage: ""
    Theme { id: tones }

    component Caption: Text { color: tones.muted; font.pixelSize: 12; textFormat: Text.PlainText }

    onOpened: {
        copperCount.value = backend.stackInfo.count
        stackThickness.text = backend.stackInfo.thickness
        errorMessage = ""
        stackThickness.forceActiveFocus()
    }
    function saveStack() {
        if (backend.setStackup(copperCount.value, stackThickness.text)) close()
        else errorMessage = backend.statusText
    }

    contentItem: ColumnLayout {
        spacing: 9
        GridLayout {
            columns: 2
            Layout.fillWidth: true
            columnSpacing: 10
            Caption { text: "铜层数"; Layout.fillWidth: true }
            SpinBox {
                id: copperCount
                objectName: "stackupCount"
                from: 2; to: 32; stepSize: 2
                Layout.preferredWidth: 126
            }
            Caption { text: "总板厚 (mm)"; Layout.fillWidth: true }
            TextField {
                id: stackThickness
                objectName: "stackupThickness"
                Layout.preferredWidth: 126; Layout.preferredHeight: 32
                selectByMouse: true
                onAccepted: stackup.saveStack()
            }
        }
        Caption { text: "当前叠层 · 从顶层到底层"; Layout.fillWidth: true; font.weight: Font.DemiBold }
        ListView {
            Layout.fillWidth: true; Layout.preferredHeight: 149
            clip: true
            model: stackup.backend.stackInfo.rows
            ScrollBar.vertical: ScrollBar {}
            delegate: Rectangle {
                id: row
                required property var modelData
                required property int index
                width: ListView.view.width; height: 26
                color: index % 2 ? tones.panel : tones.panelTop
                Rectangle { x: 7; width: 8; height: 8; radius: 2; color: row.modelData.color; anchors.verticalCenter: parent.verticalCenter }
                Caption { text: row.modelData.name; x: 22; anchors.verticalCenter: parent.verticalCenter }
                Caption { text: row.modelData.value; anchors.right: parent.right; anchors.rightMargin: 19; anchors.verticalCenter: parent.verticalCenter }
            }
        }
        Caption { text: "切换层数时按 35 µm 铜箔预设调整介质；减少层数须先移走对应走线、过孔、铺铜和禁区。"; wrapMode: Text.Wrap; Layout.fillWidth: true }
        Caption { text: stackup.errorMessage; color: tones.error; visible: text.length > 0; wrapMode: Text.Wrap; Layout.fillWidth: true }
    }
    footer: RowLayout {
        spacing: 8
        Item { Layout.fillWidth: true }
        ActionButton { text: "取消"; outlined: true; onClicked: stackup.close() }
        ActionButton { objectName: "stackupApply"; text: "应用"; primary: true; onClicked: stackup.saveStack() }
        Item { Layout.preferredWidth: 7 }
    }
}
