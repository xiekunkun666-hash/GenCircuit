import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

RowLayout {
    id: banner
    property string title: ""
    property string glyph: ""
    signal closeRequested()
    Layout.fillWidth: true
    Layout.preferredHeight: 40
    Layout.leftMargin: 10; Layout.rightMargin: 5
    spacing: 7
    Theme { id: tones }

    Rectangle {
        Layout.preferredWidth: 24; Layout.preferredHeight: 24
        radius: 6; color: tones.selected
        Mark { anchors.centerIn: parent; glyph: banner.glyph; width: 15; height: 15; ink: tones.accent }
    }
    Label { Layout.fillWidth: true; text: banner.title; font.pixelSize: 13; font.weight: Font.DemiBold; color: tones.text; elide: Text.ElideRight }
    ActionButton { glyph: "close"; iconSize: 15; tip: "退出工具 · Esc"; onClicked: banner.closeRequested() }
}
