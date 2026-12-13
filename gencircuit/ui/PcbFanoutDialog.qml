import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Page {
    id: dialog
    objectName: "pcbFanoutDialog"
    required property var tool
    signal focusCanvas()
    signal rulesRequested()
    readonly property var batchReport: tool.report
    readonly property string kind: fanoutType.currentValue || "bga"
    readonly property bool radial: ["outward", "inward", "alternate"].includes(kind)
    readonly property bool centeredVia: kind === "via-in-pad"
    readonly property bool removing: remove.checked
    readonly property bool hasRows: !!batchReport.rows
    readonly property bool canRun: tool.selectedPads > 0
    property real preferredX: -1
    property real preferredY: 56
    title: "扇出设置"
    visible: false
    z: 20
    width: Math.min(580, parent.width * 0.52)
    height: Math.min(hasRows ? 562 : 456, parent.height - 72)
    x: Math.max(8, Math.min(parent.width - width - 8, preferredX < 0 ? parent.width - width - 23 : preferredX))
    y: Math.max(8, Math.min(parent.height - height - 8, preferredY))
    padding: 12
    background: Rectangle {
        color: tones.panel; border.color: tones.accentBorder; radius: 7
        MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons }
    }
    Theme { id: tones }

    function begin() {
        preferredX = -1
        preferredY = 56
        add.checked = true
        pick.checked = false
        tool.begin()
        visible = true
        focusCanvas()
    }
    function close() {
        tool.end()
        visible = false
        focusCanvas()
    }
    Keys.onEscapePressed: close()

    function options() {
        if (removing) return {action: "remove"}
        const opts = {action: "add", type: kind, direction: direction.currentIndex === 0 ? 45 : 90,
            distance_mode: radial || gapType.checked ? "gap" : "midpoint", outer_rows: outerRows.checked,
            ignore_drc: ignoreDrc.checked}
        if (!centeredVia && (radial || gapType.checked)) opts.gap = parseFloat(gapField.text)
        if (radial) opts.channel = parseFloat(channel.text)
        if (!centeredVia && widthCustom.checked) opts.width = parseFloat(widthField.text)
        if (viaCustom.checked) { opts.via_diameter = parseFloat(diameter.text); opts.via_drill = parseFloat(drill.text) }
        if (blind.checked && span.currentIndex >= 0) opts.span = dialog.tool.blindSpans[span.currentIndex].span
        return opts
    }
    function run(apply) {
        tool.fanout(JSON.stringify(options()), apply)
        focusCanvas()
    }

    component Caption: Label {
        color: tones.muted
        font.pixelSize: 12
        textFormat: Text.PlainText
        elide: Text.ElideRight
        verticalAlignment: Text.AlignVCenter
    }
    component Field: TextField {
        id: field
        Layout.fillWidth: true; Layout.minimumWidth: 52
        implicitHeight: 27
        font.pixelSize: 12; selectByMouse: true
        color: enabled ? tones.text : tones.soft
        validator: DoubleValidator { locale: "C"; notation: DoubleValidator.StandardNotation; bottom: 0; top: 30; decimals: 6 }
        background: Rectangle { color: field.enabled ? tones.field : tones.panelTop; border.color: field.activeFocus ? tones.accent : tones.stroke; radius: 4 }
        onTextEdited: dialog.tool.invalidate()
    }
    component Option: RadioButton {
        id: radio
        font.pixelSize: 12; implicitHeight: 26; spacing: 6; padding: 1
        indicator: Rectangle {
            x: radio.leftPadding; y: (radio.height - height) / 2
            implicitWidth: 14; implicitHeight: 14; radius: 7
            color: radio.hovered ? tones.hover : tones.field
            border.color: radio.checked ? tones.accent : tones.accentBorder
            opacity: radio.enabled ? 1 : 0.5
            Rectangle { anchors.centerIn: parent; width: 6; height: 6; radius: 3; visible: radio.checked; color: tones.accent }
        }
        onClicked: dialog.tool.invalidate()
    }
    component Tick: CheckBox {
        id: tick
        font.pixelSize: 12; implicitHeight: 26; spacing: 6; padding: 1
        indicator: Rectangle {
            x: tick.leftPadding; y: (tick.height - height) / 2
            implicitWidth: 14; implicitHeight: 14; radius: 3
            color: tick.checked ? tones.accent : tick.hovered ? tones.hover : tones.field
            border.color: tick.checked ? tones.accent : tones.accentBorder
            opacity: tick.enabled ? 1 : 0.5
            Text { anchors.centerIn: parent; visible: tick.checked; text: "✓"; color: "white"; font.pixelSize: 11 }
        }
    }
    component Section: GroupBox {
        id: section
        Layout.fillWidth: true
        topPadding: 21; bottomPadding: 9; leftPadding: 11; rightPadding: 11
        background: Rectangle { y: 8; height: section.height - 8; width: section.width; radius: 5; color: tones.panel; border.color: tones.stroke }
        label: Caption {
            x: 9; leftPadding: 5; rightPadding: 5
            text: section.title; color: tones.text; font.weight: Font.DemiBold
            background: Rectangle { color: tones.panel }
        }
    }
    component Choice: ComboBox {
        Layout.fillWidth: true; Layout.minimumWidth: 60
        implicitHeight: 27; font.pixelSize: 12
        palette.highlight: tones.accent
        onActivated: dialog.tool.invalidate()
    }

    header: Rectangle {
        id: bar
        implicitHeight: 40; radius: 7; color: tones.title
        property point initialOffset
        DragHandler {
            target: null
            onActiveChanged: if (active) bar.initialOffset = Qt.point(dialog.x, dialog.y)
            onActiveTranslationChanged: if (active) {
                dialog.preferredX = Math.max(8, bar.initialOffset.x + activeTranslation.x)
                dialog.preferredY = bar.initialOffset.y + activeTranslation.y
            }
        }
        RowLayout {
            anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 6; spacing: 8
            Rectangle {
                Layout.preferredWidth: 23; Layout.preferredHeight: 23; radius: 5; color: tones.selected
                Mark { anchors.centerIn: parent; glyph: "via"; width: 16; height: 16; ink: tones.accent }
            }
            Caption { Layout.fillWidth: true; text: dialog.title; color: tones.text; font.weight: Font.DemiBold; font.pixelSize: 14 }
            ActionButton { objectName: "fanoutClose"; glyph: "close"; iconSize: 15; tip: "关闭扇出设置"; onClicked: dialog.close() }
        }
    }

    contentItem: ScrollView {
        id: scroll
        clip: true
        contentWidth: availableWidth
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
        ColumnLayout {
            width: scroll.availableWidth; spacing: 8
            Rectangle {
                Layout.fillWidth: true; Layout.preferredHeight: 34; radius: 5; color: tones.hover
                RowLayout {
                    anchors.fill: parent; anchors.leftMargin: 9; anchors.rightMargin: 8; spacing: 9
                    Caption {
                        Layout.fillWidth: true; font.weight: Font.DemiBold; color: tones.blue
                        text: dialog.tool.selectedPads ? "已选 " + dialog.tool.selectedPads + " 个焊盘" : "在画布选择元件或焊盘"
                    }
                    Tick {
                        id: pick; objectName: "fanoutPickPads"; text: "逐个点选焊盘"
                        onToggled: { dialog.tool.setPicking(checked); dialog.focusCanvas() }
                    }
                    ActionButton { visible: pick.checked; text: "清空"; implicitHeight: 24; onClicked: dialog.tool.clearPicks() }
                }
            }
            Section {
                title: "扇出选项"
                ColumnLayout {
                    anchors.fill: parent; spacing: 3
                    GridLayout {
                        Layout.fillWidth: true; columns: 4; columnSpacing: 8; rowSpacing: 3
                        ButtonGroup { id: operations }
                        ButtonGroup { id: distanceModes }
                        Caption { text: "操作类型" }
                        Option { id: add; objectName: "fanoutAddMode"; text: "新增"; checked: true; ButtonGroup.group: operations }
                        Option { id: remove; objectName: "fanoutRemoveMode"; text: "移除"; ButtonGroup.group: operations }
                        Item { Layout.fillWidth: true }
                        Caption { text: "扇出类型"; enabled: !dialog.removing }
                        Choice { id: fanoutType; objectName: "fanoutType"; enabled: !dialog.removing; textRole: "label"; valueRole: "value"; model: dialog.tool.fanoutTypes }
                        Caption { text: dialog.kind === "bga" ? "扇出方向" : dialog.radial ? "最小通道" : ""; enabled: !dialog.removing }
                        RowLayout {
                            Layout.fillWidth: true; spacing: 5; enabled: !dialog.removing
                            Choice { id: direction; objectName: "fanoutBgaDirection"; visible: dialog.kind === "bga"; model: ["45°", "90°"] }
                            Field { id: channel; objectName: "fanoutChannel"; visible: dialog.radial; text: "0.25"; Accessible.name: "最小通道间距" }
                            Caption { visible: dialog.radial; text: "mm" }
                        }
                        Caption { text: "过孔-焊盘间距"; enabled: !dialog.removing; visible: !dialog.centeredVia }
                        Option { text: "焊盘中心"; checked: true; ButtonGroup.group: distanceModes; enabled: !dialog.removing && !dialog.radial; visible: !dialog.centeredVia }
                        Option { id: gapType; objectName: "fanoutGapMode"; text: "自定义"; ButtonGroup.group: distanceModes; enabled: !dialog.removing && !dialog.radial; visible: !dialog.centeredVia }
                        RowLayout {
                            Layout.fillWidth: true; visible: !dialog.centeredVia; enabled: !dialog.removing && (gapType.checked || dialog.radial)
                            Field { id: gapField; objectName: "fanoutGap"; text: "0.20"; Accessible.name: "过孔-焊盘间距 (mm)" }
                            Caption { text: "mm" }
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true; enabled: !dialog.removing
                        Tick { id: ignoreDrc; objectName: "fanoutIgnoreDrc"; text: "扇出时忽略铜间距 DRC"; onToggled: dialog.tool.invalidate() }
                        Item { Layout.fillWidth: true }
                        Tick { id: outerRows; objectName: "fanoutOuterRows"; text: "扇出外面两行焊盘"; checked: true; visible: dialog.kind === "bga"; onToggled: dialog.tool.invalidate() }
                    }
                }
            }
            Section {
                title: "导线属性"
                enabled: !dialog.removing
                GridLayout {
                    anchors.fill: parent; columns: 4; columnSpacing: 8; rowSpacing: 3
                    ButtonGroup { id: widthModes }
                    ButtonGroup { id: viaKinds }
                    ButtonGroup { id: viaModes }
                    Caption { text: "线宽"; enabled: !dialog.centeredVia }
                    Option { text: "跟随规则"; checked: true; enabled: !dialog.centeredVia; ButtonGroup.group: widthModes }
                    Option { id: widthCustom; objectName: "fanoutCustomWidth"; text: "自定义"; enabled: !dialog.centeredVia; ButtonGroup.group: widthModes }
                    RowLayout {
                        Layout.fillWidth: true; enabled: widthCustom.checked && !dialog.centeredVia
                        Field { id: widthField; text: "0.26"; Accessible.name: "扇出线宽 (mm)" }
                        Caption { text: "mm" }
                    }
                    Caption { text: "过孔" }
                    Option { id: through; objectName: "fanoutThrough"; text: "通孔"; checked: true; ButtonGroup.group: viaKinds }
                    Option { id: blind; objectName: "fanoutBlind"; text: "盲埋孔"; enabled: !!dialog.tool.blindSpans.length; ButtonGroup.group: viaKinds }
                    Choice { id: span; objectName: "fanoutSpan"; textRole: "label"; enabled: blind.checked; model: dialog.tool.blindSpans; onCountChanged: if (!count) through.checked = true }
                    Caption { text: "过孔尺寸" }
                    Option { text: "跟随规则"; checked: true; ButtonGroup.group: viaModes }
                    Option { id: viaCustom; objectName: "fanoutCustomVia"; text: "自定义"; ButtonGroup.group: viaModes }
                    Item { Layout.fillWidth: true }
                    RowLayout {
                        Layout.columnSpan: 4; Layout.fillWidth: true; enabled: viaCustom.checked; spacing: 7
                        Caption { text: "外径" }
                        Field { id: diameter; objectName: "fanoutDiameter"; text: "0.65"; Accessible.name: "扇出过孔外径 (mm)" }
                        Caption { text: "mm" }
                        Item { Layout.preferredWidth: 9 }
                        Caption { text: "孔径" }
                        Field { id: drill; objectName: "fanoutDrill"; text: "0.30"; Accessible.name: "扇出过孔孔径 (mm)" }
                        Caption { text: "mm" }
                    }
                }
            }
            Caption {
                Layout.fillWidth: true; Layout.preferredHeight: 22
                text: dialog.batchReport.error || (dialog.hasRows ?
                    (dialog.batchReport.applied ? "已应用 " : "预览：" + (dialog.batchReport.removing ? "橙色虚线标记待移除走线 · " : "蓝色标记新增铜箔 · ")) +
                        dialog.batchReport.accepted + " 个焊盘，跳过 " + (dialog.batchReport.selected - dialog.batchReport.accepted) + " 个" :
                    "先在画布选择，再预览；整批操作可以一次撤销。")
                color: dialog.batchReport.error ? tones.error : dialog.hasRows ? tones.blue : tones.muted
            }
            ListView {
                id: results
                objectName: "fanoutPadResults"
                visible: dialog.hasRows
                Layout.fillWidth: true; Layout.preferredHeight: 100
                boundsBehavior: Flickable.StopAtBounds; clip: true
                model: dialog.batchReport.rows || []
                ScrollBar.vertical: ScrollBar { policy: results.contentHeight > results.height ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff }
                delegate: Rectangle {
                    required property var modelData
                    required property int index
                    height: 25; width: results.width; color: index % 2 ? tones.panel : tones.panelTop
                    RowLayout {
                        anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 12; spacing: 8
                        Caption { text: modelData.label; color: tones.text; Layout.preferredWidth: 105 }
                        Caption { text: modelData.net; Layout.preferredWidth: 100 }
                        Caption { text: modelData.text; Layout.fillWidth: true; color: modelData.status === "skipped" ? tones.warning : tones.blue }
                    }
                }
            }
        }
    }
    footer: Rectangle {
        implicitHeight: 48; color: tones.panelTop; radius: 7
        Rectangle { width: parent.width; height: 1; color: tones.stroke }
        RowLayout {
            anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 12; spacing: 7
            ActionButton { text: "设计规则"; outlined: true; onClicked: dialog.rulesRequested() }
            Item { Layout.fillWidth: true }
            ActionButton { objectName: "fanoutPreview"; text: "预览"; outlined: true; enabled: dialog.canRun; onClicked: dialog.run(false) }
            ActionButton { objectName: "fanoutApply"; text: "应用"; solid: true; enabled: dialog.canRun; onClicked: dialog.run(true) }
            ActionButton { objectName: "fanoutCancel"; text: "取消"; outlined: true; onClicked: dialog.close() }
        }
    }
}
