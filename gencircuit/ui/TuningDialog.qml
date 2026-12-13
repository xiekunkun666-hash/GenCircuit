import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Dialog {
    id: dialog
    objectName: "tuningSettingsDialog"
    required property var design
    required property Theme tones
    property bool paired: false
    property string issue: ""
    anchors.centerIn: parent
    modal: true
    width: Math.min(514, parent.width - 28)
    padding: 13
    title: paired ? "差分对等长调节设置" : "等长调节设置"

    function begin(pair) {
        paired = pair
        const data = design.tuningDraft()
        corners.model = data.corners
        corners.currentIndex = data.corners.findIndex(item => item.id === data.corner)
        sides.currentIndex = data.both_sides ? 1 : 0
        amount.text = data.add ?? ""
        spacingEntry.text = data.spacing
        amplitudeEntry.text = data.amplitude
        stepEntry.text = data.step
        issue = ""
        open()
    }
    function save() {
        issue = design.saveTuning({corner: corners.currentValue, both_sides: sides.currentIndex === 1,
            add: amount.text, spacing: spacingEntry.text, amplitude: amplitudeEntry.text, step: stepEntry.text})
        if (!issue) accept()
    }

    component Caption: Text {
        Layout.fillWidth: true
        textFormat: Text.PlainText
        color: dialog.tones.muted
        font.pixelSize: 12
        wrapMode: Text.Wrap
    }
    component Entry: TextField {
        id: entry
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        Layout.preferredHeight: 32
        selectByMouse: true
        onAccepted: dialog.save()
        background: Rectangle {
            radius: 5; color: dialog.tones.field
            border.color: entry.activeFocus ? dialog.tones.accent : dialog.tones.stroke
        }
    }
    component Choice: ComboBox {
        id: control
        Layout.fillWidth: true
        Layout.preferredHeight: 32
        font.pixelSize: 12
        indicator: Mark {
            width: 13; height: 13; glyph: "down"; ink: dialog.tones.muted
            x: control.width - width - 9; anchors.verticalCenter: parent.verticalCenter
        }
        background: Rectangle {
            radius: 5; color: control.down || control.hovered ? dialog.tones.hover : dialog.tones.field
            border.color: control.activeFocus || control.hovered ? dialog.tones.accentBorder : dialog.tones.stroke
        }
    }
    onOpened: amount.forceActiveFocus()
    background: Rectangle { radius: 9; color: dialog.tones.panel; border.color: dialog.tones.stroke }
    header: Item {
        implicitHeight: 40
        Text {
            text: dialog.title; color: dialog.tones.text; font.pixelSize: 14; font.weight: Font.DemiBold
            anchors.left: parent.left; anchors.leftMargin: 13; anchors.verticalCenter: parent.verticalCenter
        }
        Rectangle { anchors.bottom: parent.bottom; anchors.left: parent.left; anchors.right: parent.right; height: 1; color: dialog.tones.faint }
    }
    contentItem: ColumnLayout {
        spacing: 10
        Rectangle {
            Layout.fillWidth: true; Layout.preferredHeight: 61
            color: dialog.tones.hover; border.color: dialog.tones.faint; radius: 7
            RowLayout {
                anchors.fill: parent; anchors.margins: 10; spacing: 9
                Mark { glyph: dialog.paired ? "tunePair" : "tuneLength"; ink: dialog.tones.accent; Layout.preferredWidth: 30; Layout.preferredHeight: 30 }
                ColumnLayout {
                    Layout.fillWidth: true; spacing: 2
                    Caption { text: dialog.paired ? "增加共同长度" : "补齐较短的走线"; font.weight: Font.DemiBold; color: dialog.tones.text }
                    Caption { text: dialog.paired ? "两根线增加相同长度，保留原有长度差。" : "留空会按等长网络组或同一差分对计算目标。" }
                }
            }
        }
        GridLayout {
            columns: 2; Layout.fillWidth: true; columnSpacing: 13; rowSpacing: 6
            Caption { text: "增加长度 (mm) · 可留空"; Layout.columnSpan: 2 }
            Entry { id: amount; objectName: "tuningAdd"; placeholderText: "自动，例如可输入 5+2"; Layout.columnSpan: 2 }
            Caption { text: "拐角" }
            Caption { text: "走线方式" }
            Choice {
                id: corners; objectName: "tuningCorners"
                textRole: "name"; valueRole: "id"
            }
            Choice {
                id: sides; objectName: "tuningSides"
                model: ["单边", "双边"]
            }
            Caption { text: "间距 W (mm)" }
            Caption { text: "最小振幅 H (mm)" }
            Entry { id: spacingEntry; objectName: "tuningSpacing" }
            Entry { id: amplitudeEntry; objectName: "tuningAmplitude" }
            Caption { text: "间距步进 (mm) · 小键盘 + / −"; Layout.columnSpan: 2 }
            Entry { id: stepEntry; objectName: "tuningStep"; Layout.columnSpan: 2 }
        }
        Caption { objectName: "tuningError"; visible: text.length > 0; text: dialog.issue; color: dialog.tones.error }
    }
    footer: Item {
        implicitHeight: 49
        Rectangle { anchors.top: parent.top; anchors.left: parent.left; anchors.right: parent.right; height: 1; color: dialog.tones.faint }
        Row {
            anchors.right: parent.right; anchors.rightMargin: 13; anchors.verticalCenter: parent.verticalCenter; spacing: 8
            ActionButton { objectName: "tuningApply"; text: "确定"; solid: true; onClicked: dialog.save() }
            ActionButton { objectName: "tuningCancel"; text: "取消"; outlined: true; onClicked: dialog.reject() }
        }
    }
}
