import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

ColumnLayout {
    id: panel
    objectName: "searchDock"
    required property Workbench backend
    property bool showClose: true
    readonly property var result: {
        const found = backend.findResult
        return found.view === backend.mode ? found : ({})
    }
    readonly property bool usable: !!result.type && !result.stale
    readonly property bool canStep: usable && table.count > 0
    readonly property bool compact: width < 610
    readonly property bool iconActions: width < 355
    readonly property var fractions: width < 790 ? [98, 86, 79, 85] : [135, 122, 114, 108]
    signal closeRequested()
    signal focusRequested()
    signal fitRequested()
    signal editRequested(bool replace)
    spacing: 0
    Theme { id: tones }

    function step(direction) { if (backend.stepFindResult(direction)) focusRequested() }

    component Caption: Label {
        color: tones.muted; font.pixelSize: 11
        elide: Text.ElideRight; textFormat: Text.PlainText
        verticalAlignment: Text.AlignVCenter
    }
    GridLayout {
        Layout.fillWidth: true; Layout.preferredHeight: panel.compact ? (panel.result.stale ? 79 : 58) : 42
        Layout.leftMargin: panel.iconActions ? 5 : 10; Layout.rightMargin: 5
        columns: 4
        rowSpacing: 1; columnSpacing: 4
        Row {
            Layout.row: 0; Layout.column: 0
            Layout.columnSpan: panel.compact ? 3 : 1
            Layout.fillWidth: panel.compact
            spacing: 5
            Rectangle {
                visible: !panel.iconActions
                width: 25; height: 25; radius: 6; color: tones.selected
                Mark { anchors.centerIn: parent; width: 16; height: 16; glyph: panel.result.type === "similar" ? "similar" : "find"; ink: tones.accent }
            }
            Caption { height: 25; text: "查找结果"; color: tones.text; font.pixelSize: 13; font.weight: Font.DemiBold }
            Rectangle {
                visible: panel.usable; radius: 5; color: tones.selected
                anchors.verticalCenter: parent.verticalCenter
                width: total.implicitWidth + 12; height: 20
                Caption { id: total; anchors.centerIn: parent; text: (panel.result.count || 0) + " 条"; color: tones.blue }
            }
        }
        Caption {
            objectName: "searchMessage"
            visible: !panel.compact || !!panel.result.stale
            Layout.row: panel.compact ? 1 : 0; Layout.column: panel.compact ? 0 : 1; Layout.columnSpan: panel.compact ? 4 : 1
            Layout.fillWidth: true
            text: panel.result.stale ? "工程已变化，请重新查找" : panel.result.limited ? "显示前 " + table.count + " 条 · 批量操作覆盖所有匹配项" :
                  panel.usable && table.count ? "单击行定位 · 在右侧改选中对象的属性" : ""
            color: panel.result.stale ? tones.warning : tones.muted
        }
        Row {
            Layout.row: !panel.compact ? 0 : panel.result.stale ? 2 : 1
            Layout.column: panel.compact ? 0 : 2; Layout.columnSpan: panel.compact ? 4 : 1
            spacing: panel.iconActions ? 2 : 5
            ActionButton {
                objectName: "searchPrevious"; text: panel.iconActions ? "" : "上一个"; glyph: panel.iconActions ? "up" : ""; tip: "上一个结果"
                outlined: true; inset: 5; height: panel.compact ? 25 : 30; enabled: panel.canStep; onClicked: panel.step(-1)
            }
            ActionButton {
                objectName: "searchNext"; text: panel.iconActions ? "" : "下一个"; glyph: panel.iconActions ? "down" : ""; tip: "下一个结果"
                outlined: true; inset: 5; height: panel.compact ? 25 : 30; enabled: panel.canStep; onClicked: panel.step(1)
            }
            ActionButton {
                objectName: "searchSelect"; text: panel.iconActions ? "" : "选中本页"; glyph: "selectAll"; tip: "选择本页匹配项"; outlined: true
                height: panel.compact ? 25 : 30; inset: 5; enabled: panel.canStep
                onClicked: {
                    if (panel.backend.selectFindResults()) panel.fitRequested()
                    else panel.backend.stepFindResult(1)
                }
            }
            ActionButton {
                objectName: "searchOpenReplace"; visible: panel.backend.mode === "schematic" && panel.result.type === "text"
                text: panel.iconActions ? "" : "替换…"; glyph: panel.iconActions ? "text" : ""; tip: "替换…"
                outlined: true; height: panel.compact ? 25 : 30; inset: 5; onClicked: panel.editRequested(true)
            }
            ActionButton {
                objectName: "searchEdit"; text: panel.iconActions ? "" : "查找条件…"; glyph: panel.iconActions ? "find" : ""; tip: "查找条件…"
                primary: true; height: panel.compact ? 25 : 30; inset: 5; onClicked: panel.editRequested(false)
            }
        }
        ActionButton {
            objectName: "closeSearchDock"; visible: panel.showClose; Layout.row: 0; Layout.column: 3; Layout.alignment: Qt.AlignRight
            glyph: "close"; tip: "收起查找结果"; height: panel.compact ? 25 : 30; onClicked: panel.closeRequested()
        }
    }
    Rectangle {
        visible: !panel.compact
        Layout.fillWidth: true; Layout.preferredHeight: 25; color: tones.title
        RowLayout {
            anchors.fill: parent; anchors.leftMargin: 10; anchors.rightMargin: 10; spacing: 8
            Caption { text: "文档"; Layout.preferredWidth: panel.fractions[0] }
            Caption { text: "对象类型"; Layout.preferredWidth: panel.fractions[1] }
            Caption { text: "位号 / ID"; Layout.preferredWidth: panel.fractions[2] }
            Caption { text: "属性"; Layout.preferredWidth: panel.fractions[3] }
            Caption { text: "匹配内容"; Layout.fillWidth: true }
        }
    }
    ListView {
        id: table
        objectName: "searchResults"
        Layout.fillWidth: true; Layout.fillHeight: true
        model: panel.result.rows || []
        currentIndex: panel.usable ? panel.backend.findIndex : -1
        onCurrentIndexChanged: if (currentIndex >= 0) positionViewAtIndex(currentIndex, ListView.Contain)
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        Caption {
            anchors.centerIn: parent
            visible: table.count === 0
            text: panel.result.type ? panel.result.stale ? "重新查找可更新结果" : "没有匹配的对象" : "查找结果会显示在这里"
        }
        delegate: ItemDelegate {
            id: row
            required property var modelData
            required property int index
            objectName: "searchResult-" + index
            width: ListView.view.width; height: panel.compact ? 42 : 27
            leftPadding: 10; rightPadding: 15; topPadding: 0; bottomPadding: 0
            enabled: panel.usable; focusPolicy: Qt.NoFocus
            background: Rectangle {
                color: table.currentIndex === row.index ? tones.selected : row.hovered ? tones.hover : row.index % 2 ? tones.panelTop : tones.panel
                Rectangle { visible: table.currentIndex === row.index; width: 3; height: parent.height; color: tones.accent }
            }
            contentItem: Item {
                opacity: row.enabled ? 1 : 0.6
                RowLayout {
                    anchors.fill: parent
                    spacing: 8; visible: !panel.compact
                    Caption { text: row.modelData.sheet_name; Layout.preferredWidth: panel.fractions[0] }
                    Caption { text: row.modelData.kind_name; Layout.preferredWidth: panel.fractions[1] }
                    Caption { text: row.modelData.object[1]; color: tones.blue; Layout.preferredWidth: panel.fractions[2] }
                    Caption { text: row.modelData.field_name; Layout.preferredWidth: panel.fractions[3] }
                    Caption { text: row.modelData.value; color: tones.text; Layout.fillWidth: true }
                    Mark { glyph: "arrow"; ink: tones.accent; Layout.preferredWidth: 12; Layout.preferredHeight: 12; visible: row.hovered }
                }
                ColumnLayout {
                    anchors.fill: parent; anchors.topMargin: 3; anchors.bottomMargin: 3
                    spacing: 1; visible: panel.compact
                    Caption {
                        Layout.fillWidth: true; color: tones.blue
                        text: [row.modelData.object[1], row.modelData.kind_name, row.modelData.sheet_name].filter(value => value).join(" · ")
                    }
                    Caption { Layout.fillWidth: true; text: row.modelData.field_name + "：" + row.modelData.value; color: tones.text }
                }
            }
            ToolTip.text: panel.compact ? [row.modelData.sheet_name, row.modelData.object[1], row.modelData.field_name, row.modelData.value].join(" · ") : row.modelData.value
            ToolTip.visible: row.hovered && (panel.compact || ToolTip.text.length > 40)
            ToolTip.delay: 600
            onClicked: if (panel.backend.focusFindResult(index)) panel.focusRequested()
        }
    }
}
