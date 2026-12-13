import QtQml.Models
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Menu {
    id: powerPicker
    required property var styles
    property string prefix: "placePower-"
    signal picked(string style)
    title: "网络标识"
    width: 156
    Theme { id: tones }

    Instantiator {
        model: powerPicker.styles
        delegate: MenuItem {
            id: choice
            required property var modelData
            objectName: powerPicker.prefix + modelData.key
            text: modelData.label
            contentItem: RowLayout {
                spacing: 11
                Mark { glyph: choice.modelData.glyph; ink: tones.muted; Layout.preferredWidth: 18; Layout.preferredHeight: 18 }
                Label { text: choice.text; color: tones.text; font.pixelSize: 13; Layout.fillWidth: true }
            }
            background: Rectangle { color: choice.highlighted ? tones.selected : "transparent"; radius: 4 }
            onTriggered: powerPicker.picked(modelData.key)
        }
        onObjectAdded: (index, item) => powerPicker.insertItem(index, item)
        onObjectRemoved: (index, item) => powerPicker.removeItem(item)
    }
}
