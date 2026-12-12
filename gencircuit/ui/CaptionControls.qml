import QtQuick
import QtQuick.Controls
import QtQuick.Window

Row {
    id: caption
    required property ApplicationWindow host
    readonly property bool maximized: host.visibility === Window.Maximized

    component CaptionButton: AbstractButton {
        id: button
        property string glyph: ""
        property bool destructive: false
        property bool nativeHot: false
        property bool nativeDown: false
        width: 44
        height: caption.height
        padding: 0
        hoverEnabled: true
        focusPolicy: Qt.NoFocus
        Accessible.name: text
        background: Rectangle {
            color: button.down || button.nativeDown ? (button.destructive ? "#a91836" : "#42ffffff") :
                   button.hovered || button.nativeHot ? (button.destructive ? "#c62743" : "#24ffffff") : "transparent"
        }
        contentItem: Item {
            Mark { anchors.centerIn: parent; width: 15; height: 15; glyph: button.glyph; ink: "#ffffff" }
        }
    }

    CaptionButton {
        objectName: "captionMinimize"
        glyph: "windowMinimize"; text: "最小化"
        onClicked: caption.host.captionMinimizeRequested()
    }
    CaptionButton {
        objectName: "captionMaximize"
        glyph: caption.maximized ? "windowRestore" : "windowMaximize"
        text: caption.maximized ? "还原" : "最大化"
        nativeHot: caption.host.captionMaxHovered; nativeDown: caption.host.captionMaxPressed
        onClicked: caption.host.captionMaximizeRequested()
    }
    CaptionButton {
        objectName: "captionClose"
        glyph: "close"; text: "关闭"; destructive: true
        onClicked: caption.host.captionCloseRequested()
    }
}
