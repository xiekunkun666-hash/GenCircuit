import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

ColumnLayout {
    id: panel
    objectName: "searchDock"
    required property Workbench backend
    readonly property var result: {
        const found = backend.findResult
        return found.view === backend.mode ? found : ({})
    }
    readonly property bool usable: !!result.type && !result.stale
    readonly property bool canStep: usable && table.count > 0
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
    RowLayout {
        Layout.fillWidth: true; Layout.preferredHeight: 42; Layout.leftMargin: 10; Layout.rightMargin: 6
        spacing: 8
        Rectangle {
            Layout.preferredWidth: 26; Layout.preferredHeight: 26; radius: 6; color: tones.selected
            Mark { anchors.centerIn: parent; width: 16; height: 16; glyph: panel.result.type === "similar" ? "similar" : "find"; ink: tones.accent }
        }
        Caption { text: "查找结果"; color: tones.text; font.pixelSize: 13; font.weight: Font.DemiBold }
        Rectangle {
            visible: panel.usable; radius: 5; color: tones.selected
            Layout.preferredWidth: total.implicitWidth + 14; Layout.preferredHeight: 21
            Caption { id: total; anchors.centerIn: parent; text: (panel.result.count || 0) + " 条结果"; color: tones.blue }
        }
        Caption {
            objectName: "searchMessage"
            Layout.fillWidth: true
            text: panel.result.stale ? "工程已变化，请重新查找" : panel.result.limited ? "显示前 " + table.count + " 条 · 批量操作覆盖所有匹配项" :
                  panel.usable && table.count ? "单击行定位 · 在右侧改选中对象的属性" : ""
            color: panel.result.stale ? tones.warning : tones.muted
        }
        ActionButton { objectName: "searchPrevious"; text: "上一个"; outlined: true; inset: 6; enabled: panel.canStep; onClicked: panel.step(-1) }
        ActionButton { objectName: "searchNext"; text: "下一个"; outlined: true; inset: 6; enabled: panel.canStep; onClicked: panel.step(1) }
        ActionButton {
            objectName: "searchSelect"; text: "选中本页"; glyph: "selectAll"; outlined: true
            enabled: panel.canStep
            onClicked: {
                if (panel.backend.selectFindResults()) panel.fitRequested()
                else panel.backend.stepFindResult(1)
            }
        }
        ActionButton { objectName: "searchOpenReplace"; visible: panel.backend.mode === "schematic" && panel.result.type === "text"; text: "替换…"; outlined: true; onClicked: panel.editRequested(true) }
        ActionButton { objectName: "searchEdit"; text: "查找条件…"; primary: true; onClicked: panel.editRequested(false) }
        ActionButton { objectName: "closeSearchDock"; glyph: "close"; tip: "收起查找结果"; onClicked: panel.closeRequested() }
    }
    Rectangle {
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
            width: ListView.view.width; height: 27
            leftPadding: 10; rightPadding: 15; topPadding: 0; bottomPadding: 0
            enabled: panel.usable; focusPolicy: Qt.NoFocus
            background: Rectangle {
                color: table.currentIndex === row.index ? tones.selected : row.hovered ? tones.hover : row.index % 2 ? tones.panelTop : tones.panel
                Rectangle { visible: table.currentIndex === row.index; width: 3; height: parent.height; color: tones.accent }
            }
            contentItem: RowLayout {
                spacing: 8; opacity: row.enabled ? 1 : 0.6
                Caption { text: row.modelData.sheet_name; Layout.preferredWidth: panel.fractions[0] }
                Caption { text: row.modelData.kind_name; Layout.preferredWidth: panel.fractions[1] }
                Caption { text: row.modelData.object[1]; color: tones.blue; Layout.preferredWidth: panel.fractions[2] }
                Caption { text: row.modelData.field_name; Layout.preferredWidth: panel.fractions[3] }
                Caption { text: row.modelData.value; color: tones.text; Layout.fillWidth: true }
                Mark { glyph: "arrow"; ink: tones.accent; Layout.preferredWidth: 12; Layout.preferredHeight: 12; visible: row.hovered }
            }
            ToolTip.text: row.modelData.value
            ToolTip.visible: row.hovered && ToolTip.text.length > 40
            ToolTip.delay: 600
            onClicked: if (panel.backend.focusFindResult(index)) panel.focusRequested()
        }
    }
}
