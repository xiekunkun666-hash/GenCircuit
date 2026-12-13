import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: table
    required property var layerModel
    required property var edit
    required property var preview
    readonly property var rows: layerModel.rows || []
    readonly property bool custom: !!layerModel.custom
    readonly property bool locked: !!layerModel.locked
    readonly property real layerWidth: Math.min(43, Math.max(30, Math.floor(width * 0.20)))
    readonly property real numberWidth: Math.min(56, Math.max(24, Math.floor(width * 0.15)))
    spacing: 2
    visible: rows.length > 0
    Theme { id: tones }

    component Heading: Text {
        Layout.fillHeight: true
        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
        color: tones.muted; font.pixelSize: 11
    }

    component Dimension: TextField {
        id: cell
        required property string layerId
        required property string fieldKey
        required property string label
        required property string stored
        required property bool removed
        required property bool applies
        property string editingTarget: ""
        property string editingLayer: ""
        objectName: "pad-dimension-" + layerId + "-" + fieldKey
        Layout.preferredWidth: table.numberWidth; Layout.minimumWidth: table.numberWidth; Layout.fillHeight: true
        text: applies ? stored : "—"
        enabled: applies && !removed && !table.locked
        color: enabled ? tones.text : tones.soft
        horizontalAlignment: Text.AlignHCenter
        font.pixelSize: 11; font.strikeout: removed
        selectByMouse: true
        padding: 2
        Accessible.name: label
        ToolTip.visible: hovered && enabled
        ToolTip.text: label + " · " + text
        ToolTip.delay: 450
        background: Rectangle {
            radius: 3; color: cell.enabled ? tones.field : "transparent"
            border.color: cell.activeFocus ? tones.accent : cell.enabled ? tones.stroke : "transparent"
        }
        onActiveFocusChanged: {
            if (activeFocus) {
                editingTarget = table.layerModel.target || ""
                editingLayer = layerId
            }
        }
        onEditingFinished: {
            if (enabled && editingTarget === table.layerModel.target && editingLayer === layerId && text.trim() !== stored)
                table.edit(editingTarget, editingLayer, fieldKey, text.trim())
            text = Qt.binding(function() { return cell.applies ? cell.stored : "—" })
        }
    }

    RowLayout {
        Layout.fillWidth: true; Layout.preferredHeight: 28
        Text {
            Layout.fillWidth: true; Layout.minimumWidth: 0; Layout.leftMargin: 2
            text: "焊盘尺寸"; color: tones.text; font.pixelSize: 12; font.weight: Font.DemiBold
        }
        ActionButton {
            objectName: "pad-size-common"
            Layout.preferredHeight: 24; inset: 6
            active: !table.custom; outlined: true; enabled: !table.locked
            text: "通用"; tip: "所有铜层使用顶层尺寸，可撤销"
            onClicked: table.edit(table.layerModel.target, "", "mode", "common")
        }
        ActionButton {
            objectName: "pad-size-custom"
            Layout.preferredHeight: 24; inset: 6
            active: table.custom; outlined: true; enabled: !table.locked
            text: "自定义"; tip: "分别设置每层的焊盘形状和大小"
            onClicked: table.edit(table.layerModel.target, "", "mode", "custom")
        }
    }
    Rectangle {
        Layout.fillWidth: true; Layout.preferredHeight: 23
        radius: 4; color: tones.title
        RowLayout {
            anchors.fill: parent; anchors.leftMargin: 2; anchors.rightMargin: 2; spacing: 3
            Heading { Layout.preferredWidth: table.layerWidth; text: "层" }
            Heading { Layout.fillWidth: true; Layout.minimumWidth: 0; text: "形状" }
            Heading { Layout.preferredWidth: table.numberWidth; text: "宽" }
            Heading { Layout.preferredWidth: table.numberWidth; text: "高" }
            Heading { Layout.preferredWidth: table.numberWidth; text: "圆角" }
        }
    }
    Repeater {
        model: table.rows.length
        delegate: Rectangle {
            id: layerRow
            required property int index
            readonly property var entry: table.rows[index] || ({id: "", name: "", removed: true, shape: "", width: "", height: "", corner: ""})
            readonly property bool highlighted: table.custom && !entry.removed && entry.id === table.layerModel.active
            readonly property bool editable: !table.locked && !entry.removed
            Layout.fillWidth: true; Layout.preferredHeight: 27
            radius: 4; color: highlighted ? tones.selected : tones.panelTop
            RowLayout {
                anchors.fill: parent; anchors.margins: 2; spacing: 3
                ToolButton {
                    id: layerName
                    objectName: "preview-pad-layer-" + layerRow.entry.id
                    Layout.preferredWidth: table.layerWidth; Layout.minimumWidth: table.layerWidth; Layout.fillHeight: true
                    enabled: table.custom && !layerRow.entry.removed
                    hoverEnabled: true
                    padding: 0
                    Accessible.name: "查看" + layerRow.entry.name + "焊盘"
                    background: Rectangle { radius: 3; color: layerName.hovered && layerName.enabled ? tones.hover : "transparent" }
                    contentItem: Text {
                        text: layerRow.entry.name; font.pixelSize: 11; font.strikeout: layerRow.entry.removed
                        color: layerRow.highlighted ? tones.accent : tones.muted
                        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight
                    }
                    onClicked: table.preview(table.layerModel.target, layerRow.entry.id)
                    ToolTip.visible: hovered
                    ToolTip.text: layerRow.entry.removed ? layerRow.entry.name + "已从叠层移除" : layerRow.entry.name + " · 点击预览"
                    ToolTip.delay: 400
                }
                ComboBox {
                    id: shapePick
                    objectName: "pad-shape-" + layerRow.entry.id
                    Layout.fillWidth: true; Layout.minimumWidth: 0; Layout.fillHeight: true
                    enabled: layerRow.editable
                    model: table.layerModel.shapes || []
                    textRole: "label"; valueRole: "id"; currentValue: layerRow.entry.shape
                    padding: 0; leftPadding: 0; rightPadding: 0; font.pixelSize: 11
                    Accessible.name: layerRow.entry.name + "形状"
                    ToolTip.visible: hovered && shapeLabel.truncated
                    ToolTip.text: displayText
                    ToolTip.delay: 400
                    background: Rectangle {
                        radius: 3; color: shapePick.enabled ? tones.field : "transparent"
                        border.color: shapePick.activeFocus ? tones.accent : shapePick.enabled ? tones.stroke : "transparent"
                    }
                    indicator: Mark {
                        x: shapePick.width - 12; y: (shapePick.height - height) / 2; width: 10; height: 10
                        visible: shapePick.enabled; glyph: "down"; ink: tones.muted
                    }
                    contentItem: Text {
                        id: shapeLabel
                        text: shapePick.displayText; color: shapePick.enabled ? tones.text : tones.soft
                        font.pixelSize: 11; font.strikeout: layerRow.entry.removed
                        leftPadding: 3; rightPadding: shapePick.enabled ? 12 : 2
                        verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight
                    }
                    popup.width: Math.max(width, 100)
                    onActivated: index => {
                        const target = table.layerModel.target
                        const layer = layerRow.entry.id
                        const value = valueAt(index)
                        Qt.callLater(function() {
                            if (!table.edit(target, layer, "shape", value))
                                shapePick.currentValue = Qt.binding(function() { return layerRow.entry.shape })
                        })
                    }
                }
                Dimension { layerId: layerRow.entry.id; fieldKey: "size-x"; label: layerRow.entry.name + "宽度 (mm)"; stored: layerRow.entry.width; removed: layerRow.entry.removed; applies: true }
                Dimension { layerId: layerRow.entry.id; fieldKey: "size-y"; label: layerRow.entry.name + "高度 (mm)"; stored: layerRow.entry.height; removed: layerRow.entry.removed; applies: true }
                Dimension { layerId: layerRow.entry.id; fieldKey: "corner"; label: layerRow.entry.name + "圆角 (0–100%)"; stored: layerRow.entry.corner; removed: layerRow.entry.removed; applies: layerRow.entry.shape === "rect" }
            }
        }
    }
    Text {
        Layout.fillWidth: true; Layout.topMargin: 1; Layout.bottomMargin: 3; Layout.leftMargin: 2
        text: table.custom ? "宽高 mm · 圆角 % · 点击层名预览" : "宽高 mm · 圆角 %"
        color: tones.soft; font.pixelSize: 10; elide: Text.ElideRight
    }
}
