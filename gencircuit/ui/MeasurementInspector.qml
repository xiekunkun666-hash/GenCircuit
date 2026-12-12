import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

ColumnLayout {
    id: panel
    required property DesignCanvas design
    required property string unit
    signal focusRequested()
    signal exitRequested()
    readonly property var reading: design.measurementInfo
    readonly property var options: design.measurementOptions
    spacing: 0
    Theme { id: tones }

    component HintText: Label {
        color: tones.muted
        font.pixelSize: 11
        elide: Text.ElideRight
    }
    component Metric: ColumnLayout {
        required property string caption
        required property string value
        spacing: 2
        HintText { Layout.fillWidth: true; text: caption }
        Label { Layout.fillWidth: true; text: value; color: tones.text; font.family: "Consolas"; font.pixelSize: 12; font.weight: Font.DemiBold; elide: Text.ElideRight }
    }
    component OptionRow: CheckBox {
        id: option
        required property string key
        Layout.fillWidth: true
        focusPolicy: Qt.NoFocus
        font.pixelSize: 12
        implicitHeight: 25
        padding: 3; spacing: 7
        indicator: Rectangle {
            x: option.leftPadding; anchors.verticalCenter: parent.verticalCenter
            implicitWidth: 15; implicitHeight: 15; radius: 4
            color: option.checked ? tones.accent : tones.field
            border.color: option.checked ? tones.accent : tones.accentBorder
            Mark { anchors.centerIn: parent; glyph: "tick"; ink: "white"; width: 12; height: 12; visible: option.checked }
        }
        contentItem: Label {
            text: option.text; color: tones.text; font: option.font; verticalAlignment: Text.AlignVCenter
            leftPadding: option.indicator.width + option.spacing
        }
        checked: panel.options[key]
        onClicked: { panel.design.setMeasurementOption(key, checked); panel.focusRequested() }
    }

    RowLayout {
        Layout.fillWidth: true
        Layout.leftMargin: 12; Layout.rightMargin: 7
        Layout.preferredHeight: 39
        spacing: 7
        Mark { glyph: "measure"; ink: tones.accent; Layout.preferredWidth: 17; Layout.preferredHeight: 17 }
        Label { text: "测量距离"; color: tones.text; font.pixelSize: 13; font.weight: Font.DemiBold; Layout.fillWidth: true }
        ActionButton {
            objectName: "measurementClear"; glyph: "trash"; tip: "清除测量结果 · Shift+C"; iconSize: 15
            enabled: panel.reading.count > 0 || panel.reading.stage > 0
            onClicked: { panel.design.clearMeasurements(); panel.focusRequested() }
        }
        ActionButton { objectName: "measurementExit"; glyph: "close"; tip: "退出测量 · Esc"; iconSize: 15; onClicked: panel.exitRequested() }
    }
    Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: tones.faint }
    ScrollView {
        id: scroller
        Layout.fillWidth: true; Layout.fillHeight: true
        contentWidth: availableWidth
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
        clip: true
        ColumnLayout {
            x: 11; y: 10; width: Math.max(0, scroller.availableWidth - 22)
            spacing: 9
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: metrics.implicitHeight + 22
                color: tones.hover; border.color: tones.accentBorder; radius: 8
                ColumnLayout {
                    id: metrics
                    anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 11
                    spacing: 4
                    RowLayout {
                        Layout.fillWidth: true
                        HintText { text: "直线距离"; Layout.fillWidth: true; font.weight: Font.DemiBold }
                        HintText { text: panel.reading.stage === 2 ? "已测量" : panel.reading.stage === 1 ? "预览" : panel.unit; color: tones.accent }
                    }
                    Label {
                        objectName: "measurementDistance"
                        Layout.fillWidth: true
                        text: panel.reading.display.distance || "—"
                        color: tones.blue; font.pixelSize: width < 172 ? 20 : 23; font.weight: Font.DemiBold
                        elide: Text.ElideRight
                    }
                    HintText { objectName: "measurementConversion"; text: panel.reading.conversion; visible: text.length > 0 }
                    Rectangle { Layout.fillWidth: true; Layout.topMargin: 3; Layout.preferredHeight: 1; color: tones.stroke }
                    RowLayout {
                        Layout.fillWidth: true
                        Layout.topMargin: 3
                        spacing: 9
                        Metric { Layout.fillWidth: true; Layout.preferredWidth: 1; caption: "ΔX 水平"; value: panel.reading.display.dx || "—" }
                        Metric { Layout.fillWidth: true; Layout.preferredWidth: 1; caption: "ΔY 垂直"; value: panel.reading.display.dy || "—" }
                    }
                    Metric { visible: panel.options.showAngle; Layout.fillWidth: true; caption: "角度 ∠"; value: panel.reading.display.angle || "—" }
                }
            }
            HintText {
                Layout.fillWidth: true
                text: panel.reading.stage === 0 ? "点击画布设置起点" : panel.reading.stage === 1 ? "移动鼠标，点击确定终点" : "再次点击开始下一次测量"
            }
            Repeater {
                model: panel.design.measurementAnchors
                delegate: ColumnLayout {
                    id: anchorRow
                    required property int index
                    required property var modelData
                    Layout.fillWidth: true
                    spacing: 4
                    HintText { text: anchorRow.index === 0 ? "起点 A" : "终点 B"; font.weight: Font.DemiBold }
                    ComboBox {
                        id: anchorChoice
                        objectName: "measurementAnchor-" + anchorRow.index
                        Layout.fillWidth: true; Layout.preferredHeight: 27
                        model: anchorRow.modelData.choices
                        currentIndex: anchorRow.modelData.index
                        font.pixelSize: 11
                        popup.width: Math.max(width, 282)
                        contentItem: HintText { leftPadding: 7; rightPadding: 21; text: anchorChoice.displayText; verticalAlignment: Text.AlignVCenter }
                        background: Rectangle { color: tones.panelTop; radius: 5; border.color: anchorChoice.activeFocus ? tones.accentBorder : tones.stroke }
                        onActivated: winning => {
                            const endpoint = anchorRow.index
                            Qt.callLater(function() { panel.design.chooseMeasurementAnchor(endpoint, winning); panel.focusRequested() })
                        }
                    }
                }
            }
            Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: tones.faint }
            RowLayout {
                Layout.fillWidth: true
                HintText { text: "测量选项"; font.weight: Font.DemiBold; Layout.fillWidth: true }
                HintText { visible: panel.options.retain; text: panel.reading.count + " 组"; color: tones.accent }
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 1
                OptionRow { objectName: "measurementPrefer"; text: "优先吸附对象"; key: "preferObjects" }
                OptionRow { objectName: "measurementRetain"; text: "保留测量结果"; key: "retain" }
                OptionRow { objectName: "measurementAngle"; text: "显示角度"; key: "showAngle" }
                OptionRow { objectName: "measurementUnit"; text: "显示单位换算"; key: "showConversion" }
            }
            Item { Layout.preferredHeight: 8 }
        }
    }
}
