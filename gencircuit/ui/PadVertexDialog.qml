import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Dialog {
    id: dialog
    objectName: "padVertexDialog"
    property var editTool: null
    property int vertex: -1
    title: "编辑焊盘顶点"
    modal: true
    width: 320
    Theme { id: tones }
    background: Rectangle { color: tones.panel; border.color: tones.accentBorder; radius: 9 }
    header: Label {
        text: dialog.title; leftPadding: 13; topPadding: 11; bottomPadding: 1
        color: tones.text; font.pixelSize: 15; font.weight: Font.DemiBold
    }

    function begin(tool, index, x, y) {
        editTool = tool
        vertex = index
        xInput.text = x.toString()
        yInput.text = y.toString()
        open()
    }
    function applyVertex() {
        if (editTool && editTool.editVertex(vertex, xInput.text, yInput.text)) close()
    }
    onOpened: { xInput.forceActiveFocus(); xInput.selectAll() }
    contentItem: ColumnLayout {
        spacing: 7
        Label { text: "顶点 " + (dialog.vertex + 1) + " · 画布绝对坐标"; color: tones.blue; font.pixelSize: 12 }
        GridLayout {
            columns: 2; Layout.fillWidth: true
            Label { text: "X (mm)"; color: tones.muted }
            TextField { id: xInput; objectName: "padVertexX"; Layout.fillWidth: true; selectByMouse: true; onAccepted: dialog.applyVertex() }
            Label { text: "Y (mm)"; color: tones.muted }
            TextField { id: yInput; objectName: "padVertexY"; Layout.fillWidth: true; selectByMouse: true; onAccepted: dialog.applyVertex() }
        }
        Label {
            Layout.fillWidth: true
            text: dialog.editTool ? dialog.editTool.errorText : ""
            visible: text.length > 0; color: tones.error; font.pixelSize: 12; textFormat: Text.PlainText; wrapMode: Text.Wrap
        }
    }
    footer: RowLayout {
        spacing: 6
        Item { Layout.fillWidth: true }
        ActionButton { text: "取消"; Layout.bottomMargin: 8; outlined: true; onClicked: dialog.close() }
        ActionButton { objectName: "confirmPadVertex"; Layout.bottomMargin: 8; text: "确定"; primary: true; onClicked: dialog.applyVertex() }
        Item { Layout.preferredWidth: 6 }
    }
}
