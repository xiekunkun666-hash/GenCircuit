import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

RowLayout {
    id: field
    required property string caption
    property var value: ""
    property string fieldName: ""
    property string placeholder: ""
    property bool swatch: false
    property var applyValue: null
    property alias editorText: input.text
    signal accepted()
    spacing: 7
    Theme { id: tones }

    function valueText() { return value === null || value === undefined ? "" : String(value) }
    function takeFocus() { input.forceActiveFocus(); input.selectAll() }
    function reset() { input.text = Qt.binding(() => field.valueText()) }

    Label {
        text: field.caption; elide: Text.ElideRight; color: tones.muted; font.pixelSize: 12
        Layout.minimumWidth: 36; Layout.preferredWidth: 72
    }
    TextField {
        id: input
        objectName: field.fieldName
        Accessible.name: field.caption
        Layout.fillWidth: true; Layout.minimumWidth: 26; Layout.preferredHeight: 27
        selectByMouse: true; font.pixelSize: 12
        leftPadding: field.swatch ? 24 : 7; rightPadding: 5; topPadding: 3; bottomPadding: 3
        placeholderText: field.placeholder
        text: field.valueText()
        color: enabled ? tones.text : tones.soft
        background: Rectangle { radius: 4; color: input.enabled ? tones.field : tones.panelTop; border.color: input.activeFocus ? tones.accent : tones.stroke }
        Rectangle {
            visible: field.swatch; x: 6; anchors.verticalCenter: parent.verticalCenter
            width: 12; height: 12; radius: 3; border.color: tones.stroke
            color: /^#[0-9a-fA-F]{6}$/.test(input.text) ? input.text : tones.title
        }
        onAccepted: field.accepted()
        onEditingFinished: {
            if (field.applyValue && text !== field.valueText()) {
                field.applyValue(text)
                field.reset()
            }
        }
    }
}
