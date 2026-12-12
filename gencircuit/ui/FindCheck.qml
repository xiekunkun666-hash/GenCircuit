import QtQuick
import QtQuick.Controls

CheckBox {
    id: box
    Theme { id: tones }
    implicitHeight: 24
    padding: 0
    spacing: 6
    font.pixelSize: 12
    indicator: Rectangle {
        x: box.leftPadding; y: Math.round((box.height - height) / 2)
        width: 15; height: 15; radius: 4
        color: box.checkState !== Qt.Unchecked ? tones.accent : box.hovered ? tones.hover : tones.field
        border.color: box.checkState !== Qt.Unchecked ? tones.accent : box.activeFocus || box.hovered ? tones.accentBorder : tones.stroke
        opacity: box.enabled ? 1 : 0.48
        Mark { anchors.centerIn: parent; width: 13; height: 13; glyph: "tick"; ink: "#ffffff"; visible: box.checkState === Qt.Checked }
        Rectangle { anchors.centerIn: parent; width: 7; height: 2; radius: 1; color: "white"; visible: box.checkState === Qt.PartiallyChecked }
    }
    contentItem: Text {
        leftPadding: box.indicator.width + box.spacing
        text: box.text; font: box.font; color: box.enabled ? tones.text : tones.soft
        opacity: box.enabled ? 1 : 0.62
        verticalAlignment: Text.AlignVCenter
        textFormat: Text.PlainText
    }
}
