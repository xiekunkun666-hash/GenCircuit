import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Dialog {
    id: dialog
    objectName: "shapedPadDialog"
    property var editTool: null
    property var draft: ({})
    readonly property bool onBoard: !!draft.id
    readonly property bool plated: layers.currentValue === "all"
    title: "异形焊盘属性"
    modal: true
    width: 465
    padding: 14
    Theme { id: tones }
    background: Rectangle { color: tones.panel; border.color: tones.accentBorder; radius: 9 }
    header: Label {
        text: dialog.title; leftPadding: 15; topPadding: 13; bottomPadding: 1
        color: tones.text; font.pixelSize: 15; font.weight: Font.DemiBold
    }

    component Caption: Label {
        color: tones.muted; font.pixelSize: 12; textFormat: Text.PlainText
    }
    component PadInput: TextField {
        Layout.fillWidth: true; Layout.preferredHeight: 30; Layout.minimumWidth: 0
        color: tones.text; font.pixelSize: 12; selectByMouse: true
        background: Rectangle { radius: 4; color: tones.field; border.color: parent.activeFocus ? tones.accent : tones.stroke }
        onAccepted: dialog.applyPad()
    }
    component Choice: ComboBox {
        Layout.fillWidth: true; Layout.preferredHeight: 30; Layout.minimumWidth: 0
        font.pixelSize: 12; textRole: "label"; valueRole: "id"
        popup.width: Math.max(width, 136)
    }

    function begin(tool, data) {
        editTool = tool
        draft = data
        numberField.text = data.number
        layers.currentValue = data.side
        centerX.text = data.at[0].toString()
        centerY.text = data.at[1].toString()
        angleField.text = "0"
        drillField.text = "0.3"
        slotField.text = "0"
        maskField.clear()
        pasteField.clear()
        lockField.checked = false
        netChoice.currentIndex = 0
        connection.currentIndex = 0
        open()
    }

    function applyPad() {
        if (!editTool) return
        const network = netChoice.model[netChoice.currentIndex] || {id: "auto"}
        if (editTool.place({number: numberField.text, side: layers.currentValue, x: centerX.text, y: centerY.text,
                            rotation: angleField.text, drill: drillField.text, slot: slotField.text, mask: maskField.text,
                            paste: pasteField.text, locked: lockField.checked, connection: connection.currentValue,
                            netMode: network.id, net: network.net || ""})) close()
    }

    onOpened: { numberField.forceActiveFocus(); numberField.selectAll() }
    onClosed: if (editTool) editTool.discardPlacement()

    contentItem: ColumnLayout {
        spacing: 10
        Rectangle {
            Layout.fillWidth: true; implicitHeight: 49
            radius: 7; color: tones.selected; border.color: tones.accentBorder
            RowLayout {
                anchors.fill: parent; anchors.margins: 9; spacing: 8
                Rectangle {
                    Layout.preferredWidth: 29; Layout.preferredHeight: 29
                    radius: 5; color: tones.panel
                    Mark { anchors.centerIn: parent; width: 19; height: 19; glyph: "shapedpad"; ink: tones.accent }
                }
                ColumnLayout {
                    spacing: 2; Layout.fillWidth: true
                    Label {
                        Layout.fillWidth: true
                        text: dialog.onBoard ? "PCB · " + dialog.draft.id : "封装 · 异形焊盘"
                        color: tones.blue; font.weight: Font.DemiBold; font.pixelSize: 12
                        textFormat: Text.PlainText
                    }
                    Caption {
                        Layout.fillWidth: true
                        text: dialog.draft.outline ? dialog.draft.outline.length + " 个顶点  ·  " + dialog.draft.size.join(" × ") + " mm" : ""
                    }
                }
            }
        }
        GridLayout {
            columns: 4; columnSpacing: 7; rowSpacing: 5; Layout.fillWidth: true
            Caption { text: "编号" }
            PadInput { id: numberField; objectName: "shapedPadNumber"; Accessible.name: "焊盘编号"; maximumLength: 24 }
            Caption { text: "铜层" }
            Choice {
                id: layers; objectName: "shapedPadLayer"; Accessible.name: "铜层"
                model: [{id: "F.Cu", label: "顶层"}, {id: "B.Cu", label: "底层"}, {id: "all", label: "多层（镀通孔）"}]
            }
            Caption { text: "中心 X" }
            PadInput { id: centerX; objectName: "shapedPadX"; Accessible.name: "中心 X (mm)"; placeholderText: "mm" }
            Caption { text: "中心 Y" }
            PadInput { id: centerY; objectName: "shapedPadY"; Accessible.name: "中心 Y (mm)"; placeholderText: "mm" }
            Caption { text: "角度 (°)" }
            PadInput { id: angleField; objectName: "shapedPadAngle"; Accessible.name: "角度 (°)" }
            CheckBox {
                id: lockField; objectName: "shapedPadLocked"
                Layout.columnSpan: 2; Layout.preferredHeight: 28; leftPadding: 0; text: "锁定焊盘"; font.pixelSize: 12
            }
            Caption { text: "孔宽 (mm)"; visible: dialog.plated }
            PadInput { id: drillField; objectName: "shapedPadDrill"; Accessible.name: "孔宽 (mm)"; visible: dialog.plated }
            Caption { text: "槽长 (mm)"; visible: dialog.plated }
            PadInput { id: slotField; objectName: "shapedPadSlot"; Accessible.name: "槽长 (mm)"; visible: dialog.plated; placeholderText: "0：圆孔" }
            Caption { text: "阻焊扩展" }
            PadInput { id: maskField; objectName: "shapedPadMask"; Accessible.name: "阻焊扩展 (mm)"; placeholderText: "默认 +0.05 mm" }
            Caption { text: "助焊扩展" }
            PadInput { id: pasteField; objectName: "shapedPadPaste"; Accessible.name: "助焊扩展 (mm)"; placeholderText: dialog.plated ? "默认无锡膏" : "默认 0 mm" }
            Caption { text: "网络"; visible: dialog.onBoard }
            Choice {
                id: netChoice; objectName: "shapedPadNet"; Accessible.name: "网络"; visible: dialog.onBoard
                model: [{id: "auto", label: "落在铜箔时取网"}, {id: "none", label: "不连接网络"}].concat(
                           (dialog.draft.nets || []).map(name => ({id: "named", label: name, net: name})))
            }
            Caption { text: "铺铜连接"; visible: dialog.onBoard }
            Choice {
                id: connection; objectName: "shapedPadConnection"; Accessible.name: "铺铜连接"; visible: dialog.onBoard
                model: [{id: "inherit", label: "跟随铺铜"}, {id: "solid", label: "直连"}, {id: "thermal", label: "热焊"}, {id: "none", label: "不连接"}]
            }
        }
        Caption {
            Layout.fillWidth: true
            readonly property string problem: dialog.editTool ? dialog.editTool.errorText : ""
            color: problem ? tones.error : tones.muted
            text: problem || "放置后，可在右侧属性里继续编辑轮廓。"
            wrapMode: Text.Wrap
        }
    }
    footer: RowLayout {
        spacing: 6
        Item { Layout.fillWidth: true }
        ActionButton { text: "取消"; Layout.bottomMargin: 9; outlined: true; onClicked: dialog.close() }
        ActionButton { objectName: "confirmShapedPad"; Layout.bottomMargin: 9; text: "放置焊盘"; primary: true; onClicked: dialog.applyPad() }
        Item { Layout.preferredWidth: 9 }
    }
}
