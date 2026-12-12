import QtQml.Models
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

Menu {
    id: tools
    required property Workbench backend
    required property bool alignment
    property bool edgeReference: false
    property bool centerReference: false
    signal referenceChanged(bool center, bool enabled)
    signal requested(string mode)
    title: alignment ? "对齐" : "分布"
    width: alignment ? 231 : 244
    Theme { id: tones }

    Instantiator {
        model: tools.alignment ? tools.backend.alignCommands : tools.backend.distributeCommands
        delegate: MenuItem {
            id: command
            required property var modelData
            objectName: (tools.alignment ? "layoutAlign-" : "layoutDistribute-") + modelData.mode
            text: modelData.name
            enabled: tools.backend.layoutCount >= modelData.minimum
            contentItem: RowLayout {
                Label { text: command.text; color: command.enabled ? tones.text : tones.soft; font.pixelSize: 12; Layout.fillWidth: true }
                Label { text: command.modelData.shortcut; color: tones.muted; font.pixelSize: 11; visible: text !== "" }
            }
            onTriggered: {
                const mode = modelData.mode
                Qt.callLater(() => tools.requested(mode))
            }
        }
        onObjectAdded: (index, item) => tools.insertItem(index, item)
        onObjectRemoved: (index, item) => tools.removeItem(item)
    }
    MenuSeparator { visible: tools.alignment; height: visible ? implicitHeight : 0 }
    MenuItem {
        objectName: "layoutEdgeReference"
        text: "边缘对齐时选择参考对象"
        visible: tools.alignment; height: visible ? implicitHeight : 0
        checkable: true; checked: tools.edgeReference
        onToggled: tools.referenceChanged(false, checked)
    }
    MenuItem {
        objectName: "layoutCenterReference"
        text: "居中对齐时选择参考对象"
        visible: tools.alignment; height: visible ? implicitHeight : 0
        checkable: true; checked: tools.centerReference
        onToggled: tools.referenceChanged(true, checked)
    }
    MenuSeparator { visible: !tools.alignment; height: visible ? implicitHeight : 0 }
    MenuItem {
        objectName: "layoutDistribute-array"
        text: "阵列分布"
        visible: !tools.alignment; height: visible ? implicitHeight : 0
        enabled: tools.backend.canArray
        onTriggered: Qt.callLater(() => tools.requested("array"))
    }
    MenuItem {
        id: regionItem
        objectName: "layoutDistribute-region"
        text: "元件区域分布"
        visible: !tools.alignment && tools.backend.mode === "pcb"; height: visible ? implicitHeight : 0
        enabled: tools.backend.canPlaceInRegion
        contentItem: RowLayout {
            Label { text: regionItem.text; color: regionItem.enabled ? tones.text : tones.soft; font.pixelSize: 12; Layout.fillWidth: true }
            Label { text: "Shift+P"; color: tones.muted; font.pixelSize: 11 }
        }
        onTriggered: Qt.callLater(() => tools.requested("region"))
    }
}
