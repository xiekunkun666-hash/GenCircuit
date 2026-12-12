import QtQuick
import QtQuick.Controls

Button {
    id: tab
    Theme { id: tones }
    property bool active: false
    property bool vertical: false
    property string glyph: ""
    property real maxTextWidth: Infinity
    padding: 0
    implicitWidth: vertical ? 26 : Math.max(48, tabContent.implicitWidth + 16)
    implicitHeight: vertical ? Math.max(61, tabContent.implicitHeight + 17) : 31
    focusPolicy: Qt.NoFocus
    hoverEnabled: true
    background: Rectangle {
        color: tones.title
        Rectangle {
            anchors.fill: parent; anchors.margins: 2
            radius: 5
            color: tab.active ? (tab.vertical ? tones.panel : tones.selected) : tab.hovered ? tones.hover : "transparent"
            border.color: tab.active ? tones.accentBorder : "transparent"
        }
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom; anchors.bottomMargin: 2
            visible: tab.active && !tab.vertical
            color: tones.accent
            width: 16; height: 2; radius: 1
        }
    }
    contentItem: Item {
        Row {
            id: tabContent
            anchors.centerIn: parent
            spacing: 5
            Mark {
                glyph: tab.glyph
                ink: tab.active ? tones.accent : tones.muted
                width: 16; height: 16
                visible: tab.glyph !== ""
                anchors.verticalCenter: parent.verticalCenter
            }
            Text {
                width: Math.min(implicitWidth, tab.maxTextWidth)
                elide: Text.ElideRight
                color: tab.active ? tones.accent : tones.text
                font.pixelSize: 12
                font.weight: tab.active ? Font.DemiBold : Font.Normal
                text: tab.vertical ? tab.text.split("").join("\n") : tab.text
                textFormat: Text.PlainText
                horizontalAlignment: Text.AlignHCenter
                anchors.verticalCenter: parent.verticalCenter
            }
        }
    }
}
