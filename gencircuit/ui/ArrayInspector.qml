import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

ColumnLayout {
    id: panel
    objectName: "arrayInspector"
    required property DesignCanvas design
    required property bool boardMode
    signal focusRequested()
    signal exitRequested()
    signal cancelRequested()
    property bool circleMode: false
    property var base: ({})
    property var reading: ({})
    property string errorText: ""
    property bool ready: false
    readonly property string unit: boardMode ? "mm" : "图纸单位"
    spacing: 0
    Theme { id: tones }

    function begin() {
        timer.stop()
        base = design.arrayDefaults()
        circleMode = false
        ready = false
        reading = ({})
        errorText = base.error || ""
        if (!base.anchor) return
        rows.text = "2"; columns.text = "2"
        pitchX.text = String(base.pitch[0]); pitchY.text = String(base.pitch[1])
        centerX.text = String(Math.round((base.anchor[0] - base.pitch[0]) * 1e6) / 1e6)
        centerY.text = String(base.anchor[1])
        count.text = "4"; angularStep.text = ""
        order.currentIndex = 0; direction.currentIndex = 0; rotation.currentIndex = 0; follow.checked = false
        queue()
    }
    function queue() {
        if (visible && base.anchor) { ready = false; timer.restart() }
    }
    function switchMode(next) {
        design.pickArrayPoint("")
        circleMode = next
        queue()
    }
    function numeric(input) { return input.text.trim() === "" ? NaN : Number(input.text) }
    function preview() {
        if (!visible || !base.anchor) return
        const turn = rotation.currentIndex * 90
        const options = circleMode ? {type: "circle", count: numeric(count), center: [numeric(centerX), numeric(centerY)],
            direction: direction.currentIndex === 0 ? "clockwise" : "counterclockwise", rotation: turn, follow: follow.checked} :
            {type: "rect", rows: numeric(rows), columns: numeric(columns), pitch_x: numeric(pitchX), pitch_y: numeric(pitchY),
             order: order.currentIndex === 0 ? "rows" : "columns", rotation: turn}
        if (circleMode && angularStep.text.trim() !== "") options.angle_step = numeric(angularStep)
        reading = design.previewArray(options)
        errorText = reading.error || ""
        ready = !errorText && reading.groups > 0
    }
    function apply() {
        if (design.arrayPick !== "") return
        if (timer.running) { timer.stop(); preview() }
        if (!ready) return
        if (design.applyArray()) focusRequested()
        else { ready = false; errorText = "阵列已变化，请检查选择后重新预览。" }
    }

    Timer { id: timer; interval: 130; onTriggered: panel.preview() }
    Connections {
        target: panel.design
        function onArraySourceInvalidated() {
            timer.stop()
            panel.ready = false
            panel.base = ({})
            panel.reading = ({})
            panel.errorText = "选择或工程已变化，请重新打开阵列。"
        }
        function onArrayPointPicked(purpose, x, y) {
            if (purpose === "center") {
                centerX.text = String(x); centerY.text = String(y)
            } else if (panel.base.anchor) {
                if (Number(columns.text) > 1) pitchX.text = String(Math.round((x - panel.base.anchor[0]) * 1e6) / 1e6)
                if (Number(rows.text) > 1) pitchY.text = String(Math.round((y - panel.base.anchor[1]) * 1e6) / 1e6)
            }
            panel.queue()
        }
    }
    component Caption: Label { color: tones.muted; font.pixelSize: 11; elide: Text.ElideRight }
    component Field: TextField {
        id: input
        Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.preferredHeight: 26
        selectByMouse: true; leftPadding: 6; topPadding: 2; bottomPadding: 2; font.pixelSize: 12
        color: tones.text
        background: Rectangle { color: tones.field; radius: 5; border.color: input.activeFocus ? tones.accentBorder : tones.stroke }
        onTextChanged: panel.queue()
        onAccepted: panel.apply()
        Keys.onEscapePressed: panel.cancelRequested()
    }
    component Choice: ComboBox {
        id: list
        Layout.fillWidth: true; Layout.preferredHeight: 27
        font.pixelSize: 12
        background: Rectangle { color: tones.field; radius: 5; border.color: list.activeFocus ? tones.accentBorder : tones.stroke }
        onActivated: panel.queue()
    }
    DraftHeader { title: "阵列对象"; glyph: "array"; onCloseRequested: panel.exitRequested() }
    Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: tones.faint }
    ScrollView {
        id: scroller
        Layout.fillWidth: true; Layout.fillHeight: true
        contentWidth: availableWidth
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
        clip: true
        ColumnLayout {
            x: 10; y: 9; width: Math.max(0, scroller.availableWidth - 20)
            spacing: 8
            RowLayout {
                Layout.fillWidth: true
                spacing: 6
                ActionButton { objectName: "arrayRect"; text: "矩形"; glyph: "array"; Layout.fillWidth: true; active: !panel.circleMode; outlined: true; onClicked: panel.switchMode(false) }
                ActionButton { objectName: "arrayCircle"; text: "圆形"; glyph: "circle"; Layout.fillWidth: true; active: panel.circleMode; outlined: true; onClicked: panel.switchMode(true) }
            }
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: summary.implicitHeight + 14
                color: tones.hover; border.color: tones.faint; radius: 7
                ColumnLayout {
                    id: summary
                    anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 7
                    spacing: 2
                    Label {
                        objectName: "arrayPreviewCount"
                        Layout.fillWidth: true
                        text: panel.ready ? "新增 " + panel.reading.groups + " 组 · " + panel.reading.objects + " 个对象" : panel.base.anchor ? "设置阵列参数" : "没有可阵列的对象"
                        color: tones.blue; font.pixelSize: 12; font.weight: Font.DemiBold; elide: Text.ElideRight
                    }
                    Caption {
                        Layout.fillWidth: true
                        text: panel.circleMode && panel.ready ? "半径 " + Number(panel.reading.radius.toFixed(3)) + " " + panel.unit : "原对象留在原位 · 蓝色为预览"
                    }
                }
            }
            ColumnLayout {
                Layout.fillWidth: true
                visible: !panel.circleMode && !!panel.base.anchor
                spacing: 6
                RowLayout {
                    Layout.fillWidth: true; spacing: 7
                    ColumnLayout {
                        Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 2
                        Caption { text: "行数" }
                        Field { id: rows; objectName: "arrayRows" }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 2
                        Caption { text: "列数" }
                        Field { id: columns; objectName: "arrayColumns" }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true; spacing: 7
                    ColumnLayout {
                        Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 2
                        Caption { text: "列距 · " + panel.unit }
                        Field { id: pitchX; objectName: "arrayPitchX" }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 2
                        Caption { text: "行距 · " + panel.unit }
                        Field { id: pitchY; objectName: "arrayPitchY" }
                    }
                }
                ActionButton {
                    objectName: "arrayPickPitch"; Layout.fillWidth: true; text: "在图上取间距"; glyph: "select"; outlined: true
                    active: panel.design.arrayPick === "pitch"
                    onClicked: { panel.focusRequested(); panel.design.pickArrayPoint("pitch") }
                }
                Caption { text: "编号顺序" }
                Choice { id: order; objectName: "arrayOrder"; model: ["先水平、后垂直", "先垂直、后水平"] }
            }
            ColumnLayout {
                Layout.fillWidth: true
                visible: panel.circleMode && !!panel.base.anchor
                spacing: 6
                RowLayout {
                    Layout.fillWidth: true; spacing: 7
                    ColumnLayout {
                        Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 2
                        Caption { text: "圆心 X" }
                        Field { id: centerX; objectName: "arrayCenterX" }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 2
                        Caption { text: "圆心 Y" }
                        Field { id: centerY; objectName: "arrayCenterY" }
                    }
                }
                ActionButton {
                    objectName: "arrayPickCenter"; Layout.fillWidth: true; text: "在图上取圆心"; glyph: "select"; outlined: true
                    active: panel.design.arrayPick === "center"
                    onClicked: { panel.focusRequested(); panel.design.pickArrayPoint("center") }
                }
                RowLayout {
                    Layout.fillWidth: true; spacing: 7
                    ColumnLayout {
                        Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 2
                        Caption { text: "总数" }
                        Field { id: count; objectName: "arrayCount" }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 2
                        Caption { text: "间隔角度" }
                        Field { id: angularStep; objectName: "arrayAngleStep"; placeholderText: "自动" }
                    }
                }
                Choice { id: direction; objectName: "arrayDirection"; model: ["顺时针", "逆时针"] }
                CheckBox { id: follow; objectName: "arrayFollow"; text: "跟随圆周旋转"; visible: !!panel.base.turn; font.pixelSize: 11; leftPadding: 0; onToggled: panel.queue() }
            }
            RowLayout {
                Layout.fillWidth: true; visible: !!panel.base.turn
                Caption { text: "副本旋转" }
                Choice { id: rotation; objectName: "arrayRotation"; model: ["0°", "90°", "180°", "270°"] }
            }
            Label {
                visible: !!panel.base.linked
                Layout.fillWidth: true
                text: "封装副本会在新原理图页生成位号。新增引脚暂未接线。"
                color: tones.muted; font.pixelSize: 11; wrapMode: Text.Wrap
            }
            Label {
                objectName: "arrayError"
                visible: panel.errorText !== ""
                Layout.fillWidth: true
                text: panel.errorText; color: tones.error; font.pixelSize: 11; wrapMode: Text.WrapAnywhere
            }
            Item { Layout.preferredHeight: 4 }
        }
    }
    Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: tones.faint }
    RowLayout {
        Layout.fillWidth: true; Layout.margins: 8; spacing: 7
        ActionButton { objectName: "arrayFit"; glyph: "fitSelection"; text: "看全"; tip: "适应整个阵列"; outlined: true; enabled: panel.ready; onClicked: { panel.design.fitArray(); panel.focusRequested() } }
        Item { Layout.fillWidth: true }
        ActionButton { objectName: "arrayApply"; text: "应用阵列"; solid: true; enabled: panel.ready && panel.design.arrayPick === ""; onClicked: panel.apply() }
    }
}
