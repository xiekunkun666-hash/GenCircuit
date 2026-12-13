import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

Dialog {
    id: dialog
    objectName: "partShieldDialog"
    required property Workbench backend
    signal pickingRequested()
    property var draft: ({})
    property bool styling: false
    property string failure: ""
    title: "设置元件屏蔽"
    modal: true
    width: Math.min(490, parent.width - 28)
    padding: 14
    Theme { id: tones }

    function begin() {
        draft = backend.shieldDraft
        bomYes.checked = draft.in_bom
        bomNo.checked = !draft.in_bom
        pcbYes.checked = draft.to_pcb
        pcbNo.checked = !draft.to_pcb
        pattern.currentIndex = Math.max(0, draft.patterns.findIndex(entry => entry.key === draft.pattern))
        ink.text = draft.color
        failure = ""
        styling = false
        open()
    }

    function submit(selection) {
        const style = (draft.patterns || [])[pattern.currentIndex]
        if (!style) return
        failure = backend.configurePartShield({in_bom: bomYes.checked, to_pcb: pcbYes.checked,
                                              color: ink.text.trim(), pattern: style.key}, selection)
        if (failure) { styling = true; return }
        accept()
        if (!selection) pickingRequested()
    }

    component Caption: Text {
        color: tones.text
        font.pixelSize: 13
        textFormat: Text.PlainText
        verticalAlignment: Text.AlignVCenter
    }

    component Option: RadioButton {
        id: radio
        padding: 0; spacing: 6
        font.pixelSize: 13
        implicitHeight: 27
        indicator: Rectangle {
            x: radio.leftPadding; y: (radio.height - height) / 2
            implicitWidth: 15; implicitHeight: 15; radius: 8
            color: radio.hovered ? tones.hover : tones.panel
            border.color: radio.checked ? tones.accent : tones.accentBorder
            Rectangle { anchors.centerIn: parent; width: 7; height: 7; radius: 4; color: tones.accent; visible: radio.checked }
        }
    }

    background: Rectangle { radius: 8; color: tones.panelTop; border.color: tones.stroke }
    header: Item {
        implicitHeight: 42
        Rectangle { anchors.fill: parent; anchors.margins: 1; radius: 7; color: tones.title }
        RowLayout {
            anchors.fill: parent; anchors.leftMargin: 15; anchors.rightMargin: 9; spacing: 8
            Mark { glyph: "shield"; ink: tones.accent; Layout.preferredWidth: 18; Layout.preferredHeight: 18 }
            Caption { text: dialog.title; font.weight: Font.DemiBold; font.pixelSize: 14; Layout.fillWidth: true }
            ActionButton { glyph: "close"; tip: "关闭"; onClicked: dialog.reject() }
        }
    }
    contentItem: ColumnLayout {
        spacing: 10
        GridLayout {
            Layout.fillWidth: true; columns: 3; rowSpacing: 5; columnSpacing: 13
            ButtonGroup { id: bomGroup }
            ButtonGroup { id: pcbGroup }
            Caption { text: "加入 BOM"; Layout.preferredWidth: 102 }
            Option { id: bomYes; objectName: "shieldBOMYes"; text: "是"; ButtonGroup.group: bomGroup }
            Option { id: bomNo; objectName: "shieldBOMNo"; text: "否"; ButtonGroup.group: bomGroup; Layout.fillWidth: true }
            Caption { text: "转到 PCB" }
            Option { id: pcbYes; objectName: "shieldPCBYes"; text: "是"; ButtonGroup.group: pcbGroup }
            Option { id: pcbNo; objectName: "shieldPCBNo"; text: "否"; ButtonGroup.group: pcbGroup; Layout.fillWidth: true }
        }
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: directions.implicitHeight + 16
            radius: 5; color: tones.hover; border.color: tones.faint
            Caption {
                id: directions
                anchors.fill: parent; anchors.margins: 8
                color: tones.muted; font.pixelSize: 12; wrapMode: Text.Wrap
                text: "确认后可点选或框选元件。按 Tab 改规则，按住 Shift 可以临时反转规则。"
            }
        }
        RowLayout {
            Layout.fillWidth: true
            visible: dialog.styling
            Caption { text: "样式"; Layout.preferredWidth: 44 }
            ComboBox {
                id: pattern
                objectName: "shieldPattern"
                Layout.fillWidth: true; Layout.preferredHeight: 30
                model: dialog.draft.patterns || []
                textRole: "name"
            }
            Caption { text: "颜色" }
            TextField {
                id: ink
                objectName: "shieldColor"
                Layout.preferredWidth: 90; Layout.preferredHeight: 30
                maximumLength: 7; placeholderText: "#77869a"; selectByMouse: true
                background: Rectangle { radius: 4; color: tones.field; border.color: ink.activeFocus ? tones.accent : tones.stroke }
            }
        }
        Caption { Layout.fillWidth: true; visible: !!dialog.failure; color: tones.error; text: dialog.failure; wrapMode: Text.Wrap }
    }
    footer: Item {
        implicitHeight: 45
        RowLayout {
            anchors.fill: parent; anchors.leftMargin: 14; anchors.rightMargin: 14; anchors.bottomMargin: 9
            spacing: 6
            ActionButton { objectName: "shieldStyles"; text: "设置样式"; outlined: true; active: dialog.styling; onClicked: dialog.styling = !dialog.styling }
            Item { Layout.fillWidth: true }
            ActionButton {
                objectName: "shieldApplySelected"
                visible: dialog.draft.selected > 0
                text: "应用到选中项"; outlined: true; onClicked: dialog.submit(true)
            }
            ActionButton { objectName: "shieldConfirm"; Layout.preferredWidth: 77; text: "确认"; solid: true; onClicked: dialog.submit(false) }
            ActionButton { objectName: "shieldCancel"; Layout.preferredWidth: 65; text: "取消"; outlined: true; onClicked: dialog.reject() }
        }
    }
}
