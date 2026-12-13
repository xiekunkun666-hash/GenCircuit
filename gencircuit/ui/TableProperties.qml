import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: properties
    required property var tool
    readonly property var info: tool.info
    spacing: 5
    Theme { id: tones }

    component Dimension: TableValueField {
        id: control
        required property string key
        Layout.fillWidth: true
        fieldName: "tableProperty-" + key
        value: properties.info[key] === undefined ? "" : Number(properties.info[key].toFixed(3))
        applyValue: input => properties.tool.editProperty(control.key, input)
    }

    Rectangle {
        Layout.fillWidth: true; Layout.preferredHeight: 29
        color: tones.selected; radius: 4
        RowLayout {
            anchors.fill: parent; anchors.leftMargin: 7; anchors.rightMargin: 7; spacing: 5
            Mark { glyph: "table"; ink: tones.accent; Layout.preferredWidth: 14; Layout.preferredHeight: 14 }
            Label { Layout.fillWidth: true; color: tones.blue; font.pixelSize: 12; elide: Text.ElideRight
                text: properties.tool.cellMode ? properties.info.label + " · " + properties.info.count + " 格" : (properties.info.rows || 0) + " 行 × " + (properties.info.columns || 0) + " 列" }
        }
    }
    Dimension { caption: "X"; key: "atX"; visible: !properties.tool.cellMode }
    Dimension { caption: "Y"; key: "atY"; visible: !properties.tool.cellMode }
    Dimension { caption: "总宽度"; key: "width" }
    Dimension { caption: "总高度"; key: "height" }
    Dimension { caption: "单元格宽"; key: "cellWidth"; visible: properties.tool.cellMode }
    Dimension { caption: "单元格高"; key: "cellHeight"; visible: properties.tool.cellMode }
    TextArea {
        id: note
        objectName: "tablePropertyText"
        visible: properties.tool.cellMode
        Layout.fillWidth: true; Layout.preferredHeight: 55
        textFormat: TextEdit.PlainText; wrapMode: TextEdit.Wrap; clip: true
        selectByMouse: true; font.pixelSize: 12; color: tones.text; placeholderText: "单元格文字"
        text: properties.info.text || ""
        background: Rectangle { radius: 4; color: tones.field; border.color: note.activeFocus ? tones.accent : tones.stroke }
        onActiveFocusChanged: {
            if (!activeFocus && visible && text !== (properties.info.text || "")) {
                properties.tool.editProperty("text", text)
                text = Qt.binding(() => properties.info.text || "")
            }
        }
    }
    TableStyleFields {
        Layout.fillWidth: true
        prefix: "tablePropertyStyle-"
        style: properties.info.style || ({})
        applyStyle: (key, value) => properties.tool.editStyle(key, value)
    }
}
