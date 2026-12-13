import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Page {
    id: dialog
    objectName: "pcbAutoRouteDialog"
    required property var tool
    signal focusCanvas()
    property string scope: "all"
    readonly property var routeReport: tool.report
    readonly property bool hasRows: !!routeReport.rows && routeReport.rows.length > 0
    title: "自动布线"
    visible: false
    z: 24
    width: Math.min(560, parent.width - 24)
    height: Math.min(hasRows ? 516 : 430, parent.height - 32)
    x: Math.max(8, (parent.width - width) / 2)
    y: Math.max(8, (parent.height - height) / 2)
    padding: 12
    background: Rectangle {
        color: tones.panel
        border.color: tones.accentBorder
        radius: 8
        MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons }
    }
    Theme { id: tones }

    function begin(mode) {
        scope = mode
        tool.begin(mode)
        angle.currentIndex = 0
        layer.currentIndex = 0
        visible = true
        focusCanvas()
    }
    function close() {
        tool.end()
        visible = false
        focusCanvas()
    }
    function preview() {
        tool.run(scope, JSON.stringify({angle: angle.currentIndex === 0 ? 45 : 90,
                                        layer: layer.currentValue || "auto", allow_vias: vias.checked}))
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
        Layout.minimumWidth: 80
        implicitHeight: 29
        font.pixelSize: 12
        palette.highlight: tones.accent
        onActivated: dialog.tool.invalidate()
        background: Rectangle {
            color: tones.field
            border.color: parent.activeFocus ? tones.accent : tones.stroke
            radius: 4
        }
    }
    component Section: GroupBox {
        id: section
        Layout.fillWidth: true
        topPadding: 21
        bottomPadding: 10
        leftPadding: 11
        rightPadding: 11
        background: Rectangle {
            y: 8
            height: section.height - 8
            width: section.width
            radius: 5
            color: tones.panel
            border.color: tones.stroke
        }
        label: Caption {
            x: 9
            leftPadding: 5
            rightPadding: 5
            text: section.title
            color: tones.text
            font.weight: Font.DemiBold
            background: Rectangle { color: tones.panel }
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
            Text {
                anchors.centerIn: parent
                visible: tick.checked
                text: "✓"
                color: "white"
                font.pixelSize: 11
            }
        }
        onToggled: dialog.tool.invalidate()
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
                Text {
                    anchors.centerIn: parent
                    text: "✦"
                    color: tones.accent
                    font.pixelSize: 16
                }
            }
            Caption {
                Layout.fillWidth: true
                text: dialog.title
                color: tones.text
                font.pixelSize: 14
                font.weight: Font.DemiBold
            }
            ActionButton { objectName: "autoRouteClose"; glyph: "close"; iconSize: 15; tip: "关闭自动布线"; onClicked: dialog.close() }
        }
    }

    contentItem: ScrollView {
        id: scroll
        clip: true
        contentWidth: availableWidth
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
        ColumnLayout {
            width: scroll.availableWidth
            spacing: 9
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 36
                radius: 5
                color: tones.hover
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 10
                    anchors.rightMargin: 10
                    spacing: 8
                    Caption {
                        Layout.fillWidth: true
                        text: dialog.scope === "all" ? "扫描所有网络的未连接飞线" :
                              dialog.scope === "devices" ? "按选中器件的网络布线" : "按高亮网络或所选对象布线"
                        color: tones.blue
                        font.weight: Font.DemiBold
                    }
                    Caption { text: "预览后再应用；整个批次可撤销"; color: tones.soft }
                }
            }
            Section {
                title: "布线设置"
                GridLayout {
                    anchors.fill: parent
                    columns: 4
                    columnSpacing: 9
                    rowSpacing: 7
                    Caption { text: "布线角度" }
                    Choice {
                        id: angle
                        objectName: "autoRouteAngle"
                        model: ["45°", "90°"]
                    }
                    Caption { text: "布线铜层" }
                    Choice {
                        id: layer
                        objectName: "autoRouteLayer"
                        textRole: "label"
                        valueRole: "value"
                        model: dialog.tool.layers
                    }
                    Caption { text: "寻路方式" }
                    Caption { Layout.columnSpan: 3; text: "按飞线连接关系排序，使用设计规则绕开板边、禁区和异网铜箔" }
                    Tick {
                        id: vias
                        objectName: "autoRouteAllowVias"
                        Layout.columnSpan: 4
                        text: "允许端点落孔，为异层网络自动加通孔"
                    }
                }
            }
            Caption {
                Layout.fillWidth: true
                Layout.preferredHeight: 25
                text: routeReport.error || (routeReport.applied ?
                    "已应用 " + (routeReport.routed || 0) + " 条连接 · 可撤销" :
                    hasRows ? "预览：完成 " + (routeReport.routed || 0) + " 条 · 剩余 " + (routeReport.remaining || 0) + " 条" :
                    "选择范围与设置，然后预览候选走线")
                color: routeReport.error ? tones.error : routeReport.applied || hasRows ? tones.blue : tones.muted
            }
            ListView {
                id: results
                objectName: "autoRouteResults"
                visible: dialog.hasRows
                Layout.fillWidth: true
                Layout.preferredHeight: Math.min(174, contentHeight)
                boundsBehavior: Flickable.StopAtBounds
                clip: true
                model: routeReport.rows || []
                ScrollBar.vertical: ScrollBar { policy: results.contentHeight > results.height ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff }
                delegate: Rectangle {
                    required property var modelData
                    required property int index
                    width: results.width
                    height: 28
                    color: index % 2 ? tones.panel : tones.panelTop
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 8
                        anchors.rightMargin: 12
                        spacing: 9
                        Caption { text: modelData.label; color: tones.text; Layout.preferredWidth: 205 }
                        Caption {
                            text: modelData.text
                            color: modelData.status === "routed" ? tones.blue : tones.warning
                            Layout.fillWidth: true
                        }
                    }
                }
            }
            Caption {
                Layout.fillWidth: true
                visible: routeReport.requested === 0 && !routeReport.error
                text: "当前范围没有未连接飞线。"
                color: tones.muted
            }
        }
    }

    footer: Rectangle {
        implicitHeight: 48
        color: tones.panelTop
        radius: 8
        Rectangle { width: parent.width; height: 1; color: tones.stroke }
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 12
            anchors.rightMargin: 12
            spacing: 8
            Caption { Layout.fillWidth: true; text: "蓝色预览 · 默认不开换层孔"; color: tones.soft }
            ActionButton { objectName: "autoRoutePreview"; text: "预览布线"; outlined: true; onClicked: dialog.preview() }
            ActionButton {
                objectName: "autoRouteApply"
                text: "应用布线"
                solid: true
                enabled: !!routeReport.canApply && !routeReport.applied
                onClicked: dialog.tool.applyPreview()
            }
        }
    }
}
