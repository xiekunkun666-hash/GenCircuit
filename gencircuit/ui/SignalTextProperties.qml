import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

ColumnLayout {
    id: properties
    required property Workbench backend
    required property var caption
    signal editRequested()
    spacing: 3
    Theme { id: tones }

    Rectangle {
        Layout.fillWidth: true; Layout.preferredHeight: 25; Layout.topMargin: 6
        radius: 4; color: tones.title
        Label { anchors.verticalCenter: parent.verticalCenter; x: 6; text: "文字属性"; font.pixelSize: 12; color: tones.muted }
    }
    ItemDelegate {
        id: edit
        objectName: "signalEditCaption"
        Layout.fillWidth: true; Layout.preferredHeight: 30
        focusPolicy: Qt.NoFocus; padding: 6
        contentItem: RowLayout {
            spacing: 5
            Mark { glyph: "text"; ink: tones.accent; Layout.preferredWidth: 15; Layout.preferredHeight: 15 }
            Label {
                Layout.fillWidth: true; text: (properties.caption.text || "").split("\n")[0] || "编辑居中文字…"
                elide: Text.ElideRight; font.pixelSize: 12; color: tones.text; textFormat: Text.PlainText
            }
            Mark { glyph: "next"; ink: tones.soft; Layout.preferredWidth: 13; Layout.preferredHeight: 13 }
        }
        background: Rectangle { radius: 4; color: edit.hovered ? tones.hover : tones.panelTop; border.color: tones.stroke }
        onClicked: properties.editRequested()
    }
    TableValueField {
        Layout.fillWidth: true; caption: "字体颜色"; fieldName: "signalCaptionColor"; swatch: true; value: properties.caption.color
        applyValue: value => properties.backend.editSignalStyle("color", value)
    }
    TableValueField {
        Layout.fillWidth: true; caption: "字体"; fieldName: "signalCaptionFont"; value: properties.caption.font
        applyValue: value => properties.backend.editSignalStyle("font", value)
    }
    TableValueField {
        Layout.fillWidth: true; caption: "字号"; fieldName: "signalCaptionSize"; value: properties.caption.size
        applyValue: value => properties.backend.editSignalStyle("size", value)
    }
    TableValueField {
        Layout.fillWidth: true; caption: "行距"; fieldName: "signalCaptionSpacing"; value: properties.caption.line_spacing
        applyValue: value => properties.backend.editSignalStyle("line_spacing", value)
    }
    RowLayout {
        Layout.fillWidth: true; spacing: 4
        Repeater {
            model: [{key: "bold", label: "B", tip: "粗体"}, {key: "italic", label: "I", tip: "斜体"}, {key: "underline", label: "U", tip: "下划线"}]
            ActionButton {
                required property var modelData
                objectName: "signal-style-" + modelData.key
                text: modelData.label; tip: modelData.tip; active: !!properties.caption[modelData.key]
                outlined: true; Layout.preferredHeight: 26
                onClicked: properties.backend.editSignalStyle(modelData.key, active ? "false" : "true")
            }
        }
        Item { Layout.fillWidth: true }
        ActionButton { text: "恢复默认"; tip: "恢复默认文字样式"; inset: 3; ink: tones.accent; onClicked: properties.backend.resetSignalStyle() }
    }
}
