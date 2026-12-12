import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

ColumnLayout {
    id: panel
    objectName: "regionInspector"
    required property DesignCanvas design
    readonly property var preview: design.regionInfo
    signal exitRequested()
    signal focusRequested()
    spacing: 0
    Theme { id: tones }

    function begin() {
        timer.stop()
        spacingInput.text = design.beginRegion()
    }
    function apply() {
        if (timer.running) { timer.stop(); design.previewRegion(spacingInput.text) }
        if (design.applyRegion()) focusRequested()
    }

    Timer { id: timer; interval: 140; onTriggered: panel.design.previewRegion(spacingInput.text) }
    DraftHeader { title: "元件区域分布"; glyph: "region"; onCloseRequested: panel.exitRequested() }
    Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: tones.faint }
    ScrollView {
        id: scroller
        Layout.fillWidth: true; Layout.fillHeight: true
        contentWidth: availableWidth
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
        clip: true
        ColumnLayout {
            x: 10; y: 10; width: Math.max(0, scroller.availableWidth - 20)
            spacing: 10
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: summary.implicitHeight + 18
                color: tones.hover; border.color: tones.faint; radius: 8
                ColumnLayout {
                    id: summary
                    anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 9
                    spacing: 3
                    Label {
                        objectName: "regionPreviewCount"
                        Layout.fillWidth: true
                        text: panel.preview.ready ? panel.preview.count + " 个元件可以摆放" : panel.preview.count ? "已选 " + panel.preview.count + " 个元件" : "请选择 PCB 元件"
                        color: tones.blue; font.pixelSize: 13; font.weight: Font.DemiBold; elide: Text.ElideRight
                    }
                    Label {
                        Layout.fillWidth: true
                        text: panel.preview.size ? panel.preview.size[0] + " × " + panel.preview.size[1] + " mm" : "在 PCB 上拖出目标矩形"
                        color: tones.muted; font.pixelSize: 11; wrapMode: Text.Wrap
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                enabled: !!panel.preview.count
                spacing: 6
                Label { text: "元件间距"; color: tones.text; font.pixelSize: 12 }
                TextField {
                    id: spacingInput
                    objectName: "regionSpacing"
                    Layout.fillWidth: true; Layout.preferredHeight: 28
                    selectByMouse: true; leftPadding: 7; topPadding: 2; bottomPadding: 2; font.pixelSize: 12
                    color: tones.text
                    background: Rectangle { color: tones.field; radius: 5; border.color: spacingInput.activeFocus ? tones.accentBorder : tones.stroke }
                    onTextEdited: timer.restart()
                    onAccepted: { panel.focusRequested(); panel.apply() }
                    Keys.onEscapePressed: panel.exitRequested()
                }
                Label { text: "mm"; color: tones.muted; font.pixelSize: 11 }
            }
            Label {
                objectName: "regionError"
                visible: !!panel.preview.error
                Layout.fillWidth: true
                text: panel.preview.error || ""; color: tones.error; font.pixelSize: 11; wrapMode: Text.WrapAnywhere
            }
            Label {
                Layout.fillWidth: true
                text: panel.preview.ready ? "蓝色虚线是新位置。应用后请检查走线，原走线留在原处。" : "大元件优先排放，会避开板边、挖槽、禁区和其他元件。"
                color: tones.muted; font.pixelSize: 11; wrapMode: Text.WrapAnywhere
            }
            Item { Layout.preferredHeight: 2 }
        }
    }
    Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: tones.faint }
    RowLayout {
        Layout.fillWidth: true; Layout.margins: 8; spacing: 7
        ActionButton { objectName: "regionCancel"; text: "取消"; outlined: true; onClicked: panel.exitRequested() }
        Item { Layout.fillWidth: true }
        ActionButton { objectName: "regionApply"; text: "应用摆放"; tip: "确认摆放 · Enter"; solid: true; enabled: !!panel.preview.ready && !timer.running; onClicked: panel.apply() }
    }
}
