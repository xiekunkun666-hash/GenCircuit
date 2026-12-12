import QtQuick
import QtQuick.Controls

Button {
    id: actionButton
    Theme { id: tones }
    property string glyph: ""
    property string tip: ""
    property bool active: false
    property bool primary: false
    property bool outlined: false
    property bool solid: false
    property color ink: solid ? "white" : primary || active ? tones.accent : tones.text
    property int iconSize: 17
    property int inset: 9
    implicitWidth: Math.max(30, contentItem.implicitWidth + inset * 2)
    implicitHeight: 30
    padding: 0
    focusPolicy: Qt.NoFocus
    hoverEnabled: true
    Accessible.name: text.length ? text : tip
    background: Rectangle {
        radius: 5
        color: actionButton.solid ? (actionButton.down || actionButton.hovered ? tones.blue : tones.accent) :
                                    actionButton.down ? tones.selected : actionButton.hovered ? tones.hover :
                                    actionButton.primary || actionButton.active ? tones.selected : "transparent"
        border.width: !actionButton.solid && (actionButton.primary || actionButton.active || actionButton.outlined) ? 1 : 0
        border.color: actionButton.primary || actionButton.active ? tones.accentBorder : tones.stroke
        opacity: actionButton.enabled ? 1 : 0.55
    }
    contentItem: Item {
        implicitWidth: buttonContents.implicitWidth
        implicitHeight: buttonContents.implicitHeight
        opacity: actionButton.enabled ? 1 : 0.36
        Row {
            id: buttonContents
            anchors.centerIn: parent
            spacing: 6
            Mark {
                glyph: actionButton.glyph
                width: actionButton.iconSize
                height: actionButton.iconSize
                ink: actionButton.ink
                visible: actionButton.glyph !== ""
                anchors.verticalCenter: parent.verticalCenter
            }
            Text {
                text: actionButton.text
                visible: text.length > 0
                color: actionButton.ink
                font.pixelSize: 12
                font.weight: actionButton.primary || actionButton.active ? Font.DemiBold : Font.Normal
                anchors.verticalCenter: parent.verticalCenter
            }
        }
    }
    ToolTip.visible: hovered && tip !== ""
    ToolTip.text: tip
    ToolTip.delay: 450
}
