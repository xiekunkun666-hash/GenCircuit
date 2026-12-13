import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

Dialog {
    id: dialog
    objectName: "schematicWidthsDialog"
    required property Workbench backend
    property string failure: ""
    anchors.centerIn: parent
    title: "PCB 设计规则 · 导线线宽"
    modal: true
    width: Math.min(520, parent.width - 30)
    Theme { id: tones }

    onOpened: {
        const draft = backend.schematicWidthDraft()
        participate.checked = draft.enabled
        minimum.value = draft.track_width
        preferred.value = draft.route_width
        maximum.value = draft.max_track_width
        failure = ""
    }
    function save() {
        failure = backend.saveSchematicWidths(participate.checked,
            {track_width: minimum.value, route_width: preferred.value, max_track_width: maximum.value})
        if (!failure) accept()
    }
    component WidthControl: ColumnLayout {
        id: control
        required property string caption
        required property string fieldName
        property alias value: entry.text
        Layout.fillWidth: true
        spacing: 4
        Label { text: control.caption; color: tones.muted; font.pixelSize: 12 }
        TextField {
            id: entry
            objectName: control.fieldName
            Layout.fillWidth: true; Layout.preferredHeight: 33
            enabled: participate.checked; selectByMouse: true; inputMethodHints: Qt.ImhFormattedNumbersOnly
            background: Rectangle { radius: 4; color: entry.enabled ? tones.field : tones.panelTop; border.color: entry.activeFocus ? tones.accent : tones.stroke }
            onAccepted: dialog.save()
        }
    }

    background: Rectangle { radius: 8; color: tones.panel; border.color: tones.stroke }
    contentItem: ColumnLayout {
        spacing: 11
        FindCheck { id: participate; objectName: "schematicWidthsEnabled"; text: "在原理图中定义 PCB 线宽规则" }
        RowLayout {
            Layout.fillWidth: true; spacing: 9
            WidthControl { id: minimum; caption: "最小线宽 (mm)"; fieldName: "schematicWidthMin" }
            WidthControl { id: preferred; caption: "默认线宽 (mm)"; fieldName: "schematicWidthDefault" }
            WidthControl { id: maximum; caption: "最大线宽 (mm)"; fieldName: "schematicWidthMax" }
        }
        Label {
            Layout.fillWidth: true; wrapMode: Text.Wrap; color: tones.muted; font.pixelSize: 12
            text: "更新 PCB 时勾选「包含设计规则」，再选择导线线宽。默认值用于没有单独网络类的走线。"
        }
        Label { objectName: "schematicWidthError"; Layout.fillWidth: true; visible: !!dialog.failure; text: dialog.failure; color: tones.error; wrapMode: Text.Wrap }
    }
    footer: RowLayout {
        spacing: 8
        Item { Layout.fillWidth: true }
        ActionButton { objectName: "schematicWidthsApply"; text: "应用"; primary: true; solid: true; onClicked: dialog.save() }
        ActionButton { text: "取消"; outlined: true; onClicked: dialog.reject() }
        Item { Layout.preferredWidth: 10 }
    }
}
