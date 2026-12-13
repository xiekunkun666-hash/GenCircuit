import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: shelf
    objectName: "tableFloatingTools"
    required property var tool
    readonly property var state: tool.info
    property real customX: -1
    property real customY: -1
    signal commandRequested(string command)
    signal focusRequested()
    width: Math.max(1, Math.min(226, parent.width - 16))
    height: 100
    x: Math.max(4, Math.min(parent.width - width - 4, customX < 0 ? parent.width - width - 12 : customX))
    y: Math.max(4, Math.min(parent.height - height - 4, customY < 0 ? 12 : customY))
    visible: tool.cellMode && parent.width >= 150
    radius: 7; color: tones.panel; border.color: tones.accentBorder
    Theme { id: tones }

    function change(key, value) { tool.editStyle(key, value); focusRequested() }

    MouseArea { anchors.fill: parent; acceptedButtons: Qt.LeftButton | Qt.RightButton; onPressed: mouse => mouse.accepted = true }
    ColumnLayout {
        anchors.fill: parent; anchors.margins: 5; spacing: 2
        Rectangle {
            id: head
            objectName: "tableToolsHeader"
            Layout.fillWidth: true; Layout.preferredHeight: 27
            color: tones.selected; radius: 4
            MouseArea {
                anchors.fill: parent
                cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                property point offset
                onPressed: mouse => offset = Qt.point(mouse.x + head.x, mouse.y + head.y)
                onPositionChanged: mouse => {
                    if (!pressed) return
                    const anchor = mapToItem(shelf.parent, mouse.x, mouse.y)
                    shelf.customX = Math.max(4, anchor.x - offset.x)
                    shelf.customY = Math.max(4, anchor.y - offset.y)
                }
            }
            RowLayout {
                anchors.fill: parent; anchors.leftMargin: 6; anchors.rightMargin: 2; spacing: 4
                Mark { glyph: "table"; ink: tones.accent; Layout.preferredWidth: 15; Layout.preferredHeight: 15 }
                Label { text: "表格设置"; Layout.fillWidth: true; elide: Text.ElideRight; font.pixelSize: 12; font.weight: Font.DemiBold; color: tones.text }
                Label { visible: shelf.width > 170; text: (shelf.state.label || "") + (shelf.state.count > 1 ? " · " + shelf.state.count + " 格" : ""); font.pixelSize: 11; color: tones.blue }
                ActionButton { objectName: "tableCloseTools"; glyph: "close"; tip: "结束单元格选择"; iconSize: 13; Layout.preferredWidth: 24; Layout.preferredHeight: 23
                    onClicked: { shelf.tool.exitCells(); shelf.focusRequested() } }
            }
        }
        RowLayout {
            Layout.fillWidth: true; spacing: 1
            Repeater {
                model: [ ["above", "上方插入行", "addRows"], ["below", "下方插入行", "addRows"], ["left", "左侧插入列", "addColumns"],
                         ["right", "右侧插入列", "addColumns"], ["deleteRows", "删除所选行", "deleteRows"], ["deleteColumns", "删除所选列", "deleteColumns"] ]
                ActionButton {
                    required property var modelData
                    objectName: "table-" + modelData[0]
                    tip: modelData[1]; glyph: objectName; enabled: !!shelf.state[modelData[2]]
                    Layout.fillWidth: true; Layout.minimumWidth: 18; Layout.preferredWidth: 30; Layout.preferredHeight: 28
                    inset: 1; iconSize: 17
                    onClicked: shelf.commandRequested(modelData[0])
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true; spacing: 2
            ActionButton {
                objectName: "table-merge"; tip: "合并单元格"; glyph: objectName; enabled: !!shelf.state.merge; inset: 2; Layout.preferredHeight: 28
                onClicked: shelf.commandRequested("merge")
            }
            ActionButton {
                objectName: "table-split"; tip: "拆分单元格"; glyph: objectName; enabled: !!shelf.state.split; inset: 2; Layout.preferredHeight: 28
                onClicked: shelf.commandRequested("split")
            }
            Rectangle { Layout.preferredWidth: 1; Layout.preferredHeight: 18; color: tones.stroke }
            ActionButton {
                id: borders
                objectName: "tableBorderOptions"
                tip: "单元格边框"; glyph: "table-border"; inset: 2; Layout.preferredHeight: 28
                onClicked: borderMenu.popup(borders, 0, borders.height + 3)
                Menu {
                    id: borderMenu
                    MenuItem { text: "全边框"; onTriggered: shelf.change("borders", ["top", "right", "bottom", "left"]) }
                    MenuItem { text: "无边框"; onTriggered: shelf.change("borders", []) }
                    MenuSeparator {}
                    MenuItem { text: "上边框"; onTriggered: shelf.change("borders", ["top"]) }
                    MenuItem { text: "下边框"; onTriggered: shelf.change("borders", ["bottom"]) }
                    MenuItem { text: "左边框"; onTriggered: shelf.change("borders", ["left"]) }
                    MenuItem { text: "右边框"; onTriggered: shelf.change("borders", ["right"]) }
                }
            }
            ActionButton {
                id: vertical
                objectName: "tableVerticalOptions"
                tip: "文字垂直对齐"; glyph: "table-vertical"; inset: 2; Layout.preferredHeight: 28
                onClicked: verticalMenu.popup(vertical, 0, vertical.height + 3)
                Menu {
                    id: verticalMenu
                    MenuItem { text: "靠上"; onTriggered: shelf.change("vertical", "top") }
                    MenuItem { text: "垂直居中"; onTriggered: shelf.change("vertical", "middle") }
                    MenuItem { text: "靠下"; onTriggered: shelf.change("vertical", "bottom") }
                }
            }
            ActionButton {
                id: horizontal
                objectName: "tableHorizontalOptions"
                tip: "文字水平对齐"; glyph: "table-horizontal"; inset: 2; Layout.preferredHeight: 28
                onClicked: horizontalMenu.popup(horizontal, 0, horizontal.height + 3)
                Menu {
                    id: horizontalMenu
                    MenuItem { text: "左对齐"; onTriggered: shelf.change("horizontal", "left") }
                    MenuItem { text: "水平居中"; onTriggered: shelf.change("horizontal", "center") }
                    MenuItem { text: "右对齐"; onTriggered: shelf.change("horizontal", "right") }
                }
            }
            Item { Layout.fillWidth: true }
        }
    }
}
