import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Dialog {
    id: dialog
    objectName: "portPlacementDialog"
    required property var backend
    title: "网络端口设置"
    width: 340
    modal: true
    function apply() {
        if (backend.setPortPlacement(nameInput.text, stepInput.text)) close()
    }
    onOpened: {
        nameInput.text = backend.portPlacement.name
        stepInput.text = String(backend.portPlacement.step)
        nameInput.forceActiveFocus()
        nameInput.selectAll()
    }
    contentItem: GridLayout {
        columns: 2
        columnSpacing: 10
        rowSpacing: 8
        Label { text: "端口名称" }
        TextField { id: nameInput; objectName: "portPlaceName"; Layout.fillWidth: true; selectByMouse: true; onAccepted: dialog.apply() }
        Label { text: "名称增量" }
        TextField { id: stepInput; objectName: "portPlaceStep"; Layout.fillWidth: true; selectByMouse: true; onAccepted: dialog.apply() }
        Label { Layout.columnSpan: 2; Layout.fillWidth: true; text: "0 不递增；例如 P01 增加 1 变成 P02。"; wrapMode: Text.Wrap }
    }
    footer: RowLayout {
        spacing: 7
        Item { Layout.fillWidth: true }
        ActionButton { text: "取消"; outlined: true; onClicked: dialog.close() }
        ActionButton { objectName: "portPlaceApply"; text: "确定"; primary: true; onClicked: dialog.apply() }
        Item { Layout.preferredWidth: 6 }
    }
}
