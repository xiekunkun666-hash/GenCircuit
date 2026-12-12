import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

Dialog {
    id: editor
    required property Workbench backend
    property string sheetId: ""
    property string problem: ""
    objectName: "sheetNameDialog"
    width: 360
    modal: true
    title: sheetId ? "重命名图页" : "新建图页"
    Theme { id: tones }

    function begin(identity) {
        const entry = backend.sheetRows.find(row => row.id === identity)
        sheetId = entry ? identity : ""
        nameInput.text = entry ? entry.name : backend.proposedSheetName
        problem = ""
        open()
    }

    function applyName() {
        const name = nameInput.text.trim()
        if (!name) { problem = "请输入图页名称"; return }
        const success = sheetId ? backend.renameSheet(sheetId, name) : backend.createSheet(name)
        if (success) close()
        else problem = backend.statusText
    }

    onOpened: { nameInput.forceActiveFocus(); nameInput.selectAll() }

    contentItem: ColumnLayout {
        spacing: 8
        Text { text: "图页名称"; color: tones.muted; font.pixelSize: 12 }
        TextField {
            id: nameInput
            objectName: "sheetNameInput"
            Layout.fillWidth: true
            selectByMouse: true
            maximumLength: 64
            onAccepted: editor.applyName()
        }
        Text { text: editor.problem; visible: text.length > 0; color: tones.error; font.pixelSize: 12; wrapMode: Text.Wrap; Layout.fillWidth: true; textFormat: Text.PlainText }
    }
    footer: RowLayout {
        spacing: 6
        Item { Layout.fillWidth: true }
        ActionButton { text: "取消"; outlined: true; onClicked: editor.close() }
        ActionButton { objectName: "sheetNameApply"; text: "确定"; primary: true; onClicked: editor.applyName() }
        Item { Layout.preferredWidth: 6 }
    }
}
