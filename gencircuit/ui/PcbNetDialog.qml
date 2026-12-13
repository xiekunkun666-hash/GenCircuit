import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

Dialog {
    id: editor
    objectName: "pcbNetDialog"
    required property Workbench backend
    property string original: ""
    property string problem: ""
    property bool assign: false
    width: 370
    modal: true
    title: original ? "重命名 PCB 网络" : "新建 PCB 网络"
    Theme { id: tones }

    function begin(name, assignToPad) {
        original = name
        assign = assignToPad
        nameInput.text = name
        problem = ""
        open()
    }

    function applyName() {
        const name = nameInput.text.trim()
        if (!name) { problem = "请输入网络名称"; return }
        if (backend.editPcbNet(original ? "rename" : "add", original || name, name, assign)) close()
        else problem = backend.statusText
    }

    onOpened: { nameInput.forceActiveFocus(); nameInput.selectAll() }

    contentItem: ColumnLayout {
        spacing: 8
        Text { text: "网络名称"; color: tones.muted; font.pixelSize: 12 }
        TextField {
            id: nameInput
            objectName: "pcbNetName"
            Layout.fillWidth: true
            placeholderText: "例如 GND 或 TEST_OUT"
            selectByMouse: true
            maximumLength: 64
            onAccepted: editor.applyName()
        }
        Text {
            Layout.fillWidth: true
            text: editor.problem || (editor.assign ? "创建后分配给当前焊盘。" : "可在焊盘属性里选用这个网络。")
            color: editor.problem ? tones.error : tones.muted
            font.pixelSize: 12
            wrapMode: Text.Wrap
            textFormat: Text.PlainText
        }
    }
    footer: RowLayout {
        spacing: 6
        Item { Layout.fillWidth: true }
        ActionButton { text: "取消"; outlined: true; onClicked: editor.close() }
        ActionButton { text: "确定"; primary: true; onClicked: editor.applyName() }
        Item { Layout.preferredWidth: 6 }
    }
}
