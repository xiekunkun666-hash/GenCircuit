import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Dialog {
    id: dialog
    objectName: "keepoutLayersDialog"
    required property var backend
    required property var theme
    width: 365
    modal: true
    title: "禁止区域 / 适用铜层"
    property bool allCopper: true
    property var selectedIds: []
    property var options: []
    property string activeLayerId: "F.Cu"

    onOpened: {
        const state = backend.keepoutScope
        allCopper = state.all
        selectedIds = state.ids.slice()
        options = state.options
        activeLayerId = state.active
    }

    contentItem: ColumnLayout {
        RowLayout {
            Layout.fillWidth: true
            CheckBox { objectName: "keepoutAllCopper"; text: "所有铜层"; checked: dialog.allCopper; onClicked: dialog.allCopper = checked }
            Item { Layout.fillWidth: true }
            ActionButton {
                objectName: "keepoutOnlyActive"
                text: "只选当前层"
                outlined: true
                onClicked: { dialog.allCopper = false; dialog.selectedIds = [dialog.activeLayerId] }
            }
        }
        ListView {
            id: layers
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(168, count * 31)
            clip: true
            model: dialog.options
            ScrollBar.vertical: ScrollBar {}
            delegate: CheckBox {
                required property var modelData
                objectName: "keepout-layer-" + modelData.id
                enabled: !dialog.allCopper
                width: layers.width - 12
                height: 31
                text: modelData.name + "   " + modelData.id
                checked: dialog.allCopper || dialog.selectedIds.indexOf(modelData.id) >= 0
                onClicked: {
                    const updated = dialog.selectedIds.filter(layer => layer !== modelData.id)
                    if (checked) updated.push(modelData.id)
                    dialog.selectedIds = updated
                }
            }
        }
    }
    footer: RowLayout {
        spacing: 8
        Item { Layout.fillWidth: true }
        ActionButton { text: "取消"; outlined: true; onClicked: dialog.close() }
        ActionButton {
            objectName: "keepoutLayersApply"
            text: "应用"
            primary: true
            enabled: dialog.allCopper || dialog.selectedIds.length > 0
            onClicked: if (dialog.backend.setKeepoutLayers(dialog.allCopper, dialog.selectedIds)) dialog.close()
        }
        Item { Layout.preferredWidth: 6 }
    }
}
