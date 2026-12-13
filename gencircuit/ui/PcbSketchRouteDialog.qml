import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Page {
    id: dialog
    objectName: "pcbSketchRouteDialog"
    required property var tool
    signal focusCanvas()
    readonly property var routeReport: tool.report
    title: "草图自动布线"
    visible: false
    z: 25
    width: Math.min(430, parent.width - 20)
    height: Math.min(365, parent.height - 24)
    x: Math.max(8, parent.width - width - 28)
    y: Math.max(8, (parent.height - height) / 2)
    padding: 10
    background: Rectangle {
        color: tones.panel
        border.color: tones.accentBorder
        radius: 8
        MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons }
    }
    Theme { id: tones }

    function begin() {
        layer.currentIndex = 0
        angle.currentIndex = 0
        vias.checked = false
        tool.begin()
        visible = true
        focusCanvas()
    }
    function close() {
        tool.end()
        visible = false
        focusCanvas()
    }
    function updateOptions() {
        tool.setOptions(layer.currentValue || "auto", angle.currentValue || "45", vias.checked)
        focusCanvas()
    }
    Keys.onEscapePressed: close()

    component Caption: Label {
        color: tones.muted
        font.pixelSize: 12
        textFormat: Text.PlainText
        elide: Text.ElideRight
        verticalAlignment: Text.AlignVCenter
    }
    component Choice: ComboBox {
        Layout.fillWidth: true
        implicitHeight: 29
        font.pixelSize: 12
        textRole: "label"
        valueRole: "value"
        palette.highlight: tones.accent
        onActivated: dialog.updateOptions()
        background: Rectangle {
            color: tones.field
            border.color: parent.activeFocus ? tones.accent : tones.stroke
            radius: 4
        }
    }
    component Tick: CheckBox {
        id: tick
        font.pixelSize: 12
        implicitHeight: 27
        spacing: 7
        padding: 1
        indicator: Rectangle {
            x: tick.leftPadding
            y: (tick.height - height) / 2
            implicitWidth: 15
            implicitHeight: 15
            radius: 3
            color: tick.checked ? tones.accent : tick.hovered ? tones.hover : tones.field
            border.color: tick.checked ? tones.accent : tones.accentBorder
            Text { anchors.centerIn: parent; visible: tick.checked; text: "✓"; color: "white"; font.pixelSize: 11 }
        }
        onToggled: dialog.updateOptions()
    }

    header: Rectangle {
        implicitHeight: 42
        radius: 8
        color: tones.title
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 12
            anchors.rightMargin: 7
            spacing: 9
            Rectangle {
                Layout.preferredWidth: 25
                Layout.preferredHeight: 25
                radius: 6
                color: tones.selected
                Text { anchors.centerIn: parent; text: "⌁"; color: tones.accent; font.pixelSize: 19 }
            }
            Caption {
                Layout.fillWidth: true
                text: dialog.title
                color: tones.text
                font.pixelSize: 14
                font.weight: Font.DemiBold
            }
            ActionButton { objectName: "sketchRouteClose"; glyph: "close"; iconSize: 15; tip: "退出草图布线"; onClicked: dialog.close() }
        }
    }

    contentItem: ColumnLayout {
        spacing: 10
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 56
            radius: 6
            color: tones.hover
            ColumnLayout {
                anchors.fill: parent
                anchors.leftMargin: 11
                anchors.rightMargin: 8
                spacing: 3
                Caption {
                    Layout.fillWidth: true
                    text: dialog.routeReport.error || dialog.routeReport.status || "左键框选飞线后，在画布上单击添加引导拐点"
                    color: dialog.routeReport.error ? tones.error : tones.blue
                    font.weight: Font.DemiBold
                    wrapMode: Text.WordWrap
                }
                Caption {
                    Layout.fillWidth: true
                    visible: (dialog.routeReport.selected || 0) > 0
                    text: "已选 " + (dialog.routeReport.selected || 0) + " 条飞线 · " + (dialog.routeReport.guidePoints || 0) + " 个引导点"
                    color: tones.soft
                }
            }
        }
        GridLayout {
            Layout.fillWidth: true
            columns: 2
            columnSpacing: 9
            rowSpacing: 7
            Caption { text: "布线角度" }
            Choice {
                id: angle
                objectName: "sketchRouteAngle"
                model: [{label: "45°", value: "45"}, {label: "90°", value: "90"}]
            }
            Caption { text: "允许铜层" }
            Choice {
                id: layer
                objectName: "sketchRouteLayer"
                model: dialog.tool.layers
            }
            Tick {
                id: vias
                objectName: "sketchRouteAllowVias"
                Layout.columnSpan: 2
                text: "允许自动换层并放置过孔"
            }
        }
        Caption {
            Layout.fillWidth: true
            text: "框选飞线 → 单击画布添加路径点 → 右键执行。可用退格逐点撤回；每组最多 64 条飞线。"
            color: tones.soft
            wrapMode: Text.WordWrap
        }
        ListView {
            id: results
            objectName: "sketchRouteResults"
            visible: !!dialog.routeReport.rows && dialog.routeReport.rows.length > 0
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(84, contentHeight)
            clip: true
            model: dialog.routeReport.rows || []
            delegate: Rectangle {
                required property var modelData
                width: results.width
                height: 26
                color: tones.panelTop
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 7
                    anchors.rightMargin: 8
                    Caption { Layout.preferredWidth: 185; text: modelData.label; color: tones.text }
                    Caption {
                        Layout.fillWidth: true
                        text: modelData.text
                        color: modelData.status === "routed" ? tones.blue : tones.warning
                    }
                }
            }
        }
    }

    footer: Rectangle {
        implicitHeight: 43
        color: tones.panelTop
        radius: 7
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 9
            anchors.rightMargin: 9
            spacing: 7
            Caption { Layout.fillWidth: true; text: "蓝色预览 · 一次撤销整组走线"; color: tones.soft }
            ActionButton {
                objectName: "sketchRouteBack"
                text: "退回一点"
                outlined: true
                enabled: (dialog.routeReport.guidePoints || 0) > 0
                onClicked: { dialog.tool.backPoint(); dialog.focusCanvas() }
            }
            ActionButton {
                objectName: "sketchRouteApply"
                text: "应用并继续"
                solid: true
                enabled: !!dialog.routeReport.canApply
                onClicked: { dialog.tool.finish(); dialog.focusCanvas() }
            }
        }
    }
}
