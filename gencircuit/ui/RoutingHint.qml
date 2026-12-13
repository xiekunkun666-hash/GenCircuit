import QtQuick
import QtQuick.Layouts

Rectangle {
    id: card
    objectName: "routingHint"
    required property var info
    required property Theme tones
    readonly property bool blocked: !!info.error
    readonly property var metrics: info.metrics || []
    readonly property real cursorX: info.x ?? parent.width
    readonly property real cursorY: info.y ?? 0
    visible: !!info.title && parent.width > 125
    width: Math.max(0, Math.min(parent.width - 20, 228))
    height: contents.implicitHeight + 18
    x: Math.max(10, Math.min(parent.width - width - 10, cursorX + width + 18 < parent.width ? cursorX + 16 : cursorX - width - 16))
    y: Math.max(10, Math.min(parent.height - height - 10, cursorY > height + 16 ? cursorY - height - 12 : cursorY + 12))
    radius: 8
    color: tones.panel
    border.color: blocked ? "#e3959e" : tones.accentBorder
    z: 6

    component Caption: Text {
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        textFormat: Text.PlainText
        elide: Text.ElideRight
        color: card.tones.muted
        font.pixelSize: 11
    }
    ColumnLayout {
        id: contents
        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 9
        spacing: 4
        RowLayout {
            spacing: 6
            Rectangle {
                color: card.tones.selected; radius: 5
                Layout.preferredWidth: 24; Layout.preferredHeight: 24
                Mark {
                    anchors.centerIn: parent; width: 16; height: 16; ink: card.tones.accent
                    glyph: ({route: "route", stretch: "stretchRoute", "route-diff": "diffRoute", "tune-diff": "tunePair"})[card.info.tool] || "tuneLength"
                }
            }
            Caption {
                objectName: "routingHintTitle"
                text: card.info.title || ""
                color: card.tones.text; font.weight: Font.DemiBold; font.pixelSize: 12
            }
            Text { text: card.info.layer || ""; color: card.tones.blue; font.pixelSize: 10; visible: card.width >= 182 }
        }
        RowLayout {
            visible: !!card.info.detail || !!card.info.mode
            spacing: 6
            Caption { text: card.info.detail || "" }
            Rectangle {
                visible: !!card.info.mode
                Layout.preferredWidth: modeLabel.implicitWidth + 12
                Layout.preferredHeight: 18
                color: card.tones.selected; radius: 4
                Text { id: modeLabel; anchors.centerIn: parent; text: card.info.mode || ""; color: card.tones.blue; font.pixelSize: 10 }
            }
        }
        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: card.tones.faint; visible: card.metrics.length > 0 }
        Repeater {
            model: card.metrics
            delegate: RowLayout {
                required property var modelData
                spacing: 6
                Caption { text: modelData.net; color: card.tones.text; font.weight: Font.Medium }
                Text { text: modelData.added; visible: text.length > 0; color: card.tones.soft; font.pixelSize: 10 }
                Text {
                    objectName: "routingLength-" + modelData.net
                    text: modelData.length + " mm"
                    color: card.tones.blue; font.pixelSize: 11; font.weight: Font.DemiBold
                }
            }
        }
        Caption {
            objectName: "routingHintDelta"
            visible: !!card.info.delta
            text: visible ? "长度差  " + card.info.delta + " mm" : ""
            color: card.tones.accent
        }
        Caption {
            objectName: "routingHintError"
            visible: text.length > 0
            text: card.info.error || ""
            color: card.tones.error; wrapMode: Text.Wrap; elide: Text.ElideNone
        }
        Caption { text: card.info.hint || ""; visible: !card.blocked; wrapMode: Text.Wrap; elide: Text.ElideNone }
    }
}
