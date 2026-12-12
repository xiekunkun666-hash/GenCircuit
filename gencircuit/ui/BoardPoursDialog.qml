import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Dialog {
    id: dialog
    objectName: "pourManager"
    required property var backend
    required property var theme
    width: 500
    modal: false
    closePolicy: Popup.CloseOnEscape
    title: "铺铜管理器"

    component Cell: Text {
        color: dialog.theme.muted
        font.pixelSize: 12
        textFormat: Text.PlainText
        elide: Text.ElideRight
        verticalAlignment: Text.AlignVCenter
    }

    contentItem: ColumnLayout {
        spacing: 8
        TextField {
            id: filter
            Layout.fillWidth: true
            Layout.preferredHeight: 30
            placeholderText: "筛选名称、网络或铜层"
            placeholderTextColor: dialog.theme.soft
            background: Rectangle { radius: 4; color: dialog.theme.field; border.color: filter.activeFocus ? dialog.theme.accent : dialog.theme.stroke }
        }
        RowLayout {
            Layout.fillWidth: true
            Cell { text: "铺铜区域"; Layout.fillWidth: true }
            Cell { text: "铜层"; Layout.preferredWidth: 67 }
            Cell { text: "网络"; Layout.preferredWidth: 78 }
            Cell { text: "优先级"; Layout.preferredWidth: 52 }
            Cell { text: "面积"; Layout.preferredWidth: 86 }
        }
        ListView {
            id: zones
            Layout.fillWidth: true
            Layout.preferredHeight: 166
            clip: true
            ScrollBar.vertical: ScrollBar {}
            model: dialog.backend.pourRows.filter(row => [row.name, row.net, row.layer, row.id].some(value => value.toLowerCase().includes(filter.text.trim().toLowerCase())))
            delegate: ItemDelegate {
                id: zone
                required property var modelData
                objectName: "pour-row-" + modelData.id
                width: zones.width - 6
                height: 31
                highlighted: dialog.backend.selectedPour === modelData.id
                onClicked: dialog.backend.focusPour(modelData.id)
                background: Rectangle { radius: 4; color: zone.highlighted ? dialog.theme.selected : zone.hovered ? dialog.theme.hover : dialog.theme.field }
                contentItem: RowLayout {
                    spacing: 5
                    Cell { text: zone.modelData.name; Layout.fillWidth: true; color: dialog.theme.text }
                    Cell { text: zone.modelData.layer; color: zone.modelData.color; Layout.preferredWidth: 67 }
                    Cell { text: zone.modelData.net; Layout.preferredWidth: 78 }
                    Cell { text: String(zone.modelData.priority); Layout.preferredWidth: 52 }
                    Cell { text: zone.modelData.area; Layout.preferredWidth: 76 }
                }
            }
        }
        Cell { text: zones.count ? "同一层优先级越高越先铺；选中一行后可在右侧改属性。" : "没有匹配的铺铜区域。按 E 可绘制。"; Layout.fillWidth: true }
    }
    footer: RowLayout {
        spacing: 6
        Item { Layout.preferredWidth: 6 }
        ActionButton { objectName: "pourRaise"; text: "上移"; outlined: true; enabled: dialog.backend.selectedPour !== ""; onClicked: dialog.backend.movePour(dialog.backend.selectedPour, -1) }
        ActionButton { text: "下移"; outlined: true; enabled: dialog.backend.selectedPour !== ""; onClicked: dialog.backend.movePour(dialog.backend.selectedPour, 1) }
        ActionButton { text: "删除"; outlined: true; enabled: dialog.backend.selectedPour !== ""; onClicked: dialog.backend.removePour(dialog.backend.selectedPour) }
        Item { Layout.fillWidth: true }
        ActionButton { text: "重建全部"; glyph: "sync"; primary: true; onClicked: dialog.backend.rebuildPours() }
        ActionButton { objectName: "pourManagerClose"; text: "关闭"; outlined: true; onClicked: dialog.close() }
        Item { Layout.preferredWidth: 6 }
    }
}
