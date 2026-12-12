import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

Dialog {
    id: dialog
    objectName: "jumpCoordinateDialog"
    required property Workbench backend
    readonly property string unit: backend.displayUnit || "图纸单位"
    property string message: ""
    signal targetRequested(var row)
    title: "跳转至坐标点"
    width: 358
    padding: 16
    modal: true
    Theme { id: tones }

    function begin() {
        message = ""
        xField.reset()
        yField.reset()
        open()
    }
    function apply() {
        const xValid = xField.normalize(), yValid = yField.normalize()
        if (!xValid || !yValid) {
            const field = xValid ? yField : xField
            field.forceActiveFocus()
            field.selectAll()
            return
        }
        const report = backend.jumpTargets({kind: "point", at: [xField.text, yField.text]})
        if (report.error) { message = report.error; return }
        targetRequested(report.rows[0])
        accept()
    }
    onOpened: { xField.forceActiveFocus(); xField.selectAll() }

    component CoordinateField: TextField {
        id: input
        required property string axis
        property string lastValue: "0"
        Accessible.name: axis + " 坐标"
        Layout.fillWidth: true; Layout.preferredHeight: 33
        selectByMouse: true; maximumLength: 128
        color: tones.text
        leftPadding: 10
        background: Rectangle { color: tones.field; radius: 5; border.color: input.activeFocus ? tones.accentBorder : tones.stroke }
        function reset() { lastValue = "0"; text = lastValue }
        function normalize() {
            if (text === lastValue) return true
            const result = dialog.backend.jumpCoordinate(text)
            if (result.error) {
                dialog.message = axis + "：" + result.error
                text = lastValue
                return false
            }
            lastValue = result.value
            text = lastValue
            return true
        }
        onEditingFinished: if (!activeFocus && dialog.opened) normalize()
        onTextEdited: dialog.message = ""
        onAccepted: dialog.apply()
    }
    background: Rectangle { color: tones.panel; radius: 10; border.color: tones.stroke }
    header: Item {
        implicitHeight: 64
        Rectangle {
            x: 16; y: 15; width: 35; height: 35; radius: 8; color: tones.selected
            Mark { anchors.centerIn: parent; glyph: "jump"; width: 19; height: 19; ink: tones.accent }
        }
        Column {
            x: 61; y: 12; spacing: 4
            Label { text: dialog.title; color: tones.text; font.pixelSize: 17; font.weight: Font.DemiBold }
            Label { text: "以输入坐标为中心，保留当前缩放"; color: tones.muted; font.pixelSize: 11 }
        }
        ActionButton { anchors.right: parent.right; anchors.rightMargin: 10; y: 13; glyph: "close"; tip: "关闭"; onClicked: dialog.reject() }
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: tones.faint }
    }
    contentItem: ColumnLayout {
        spacing: 8
        GridLayout {
            Layout.fillWidth: true
            columns: 3; rowSpacing: 7; columnSpacing: 10
            Label { text: "X"; color: tones.blue; font.weight: Font.DemiBold }
            CoordinateField { id: xField; objectName: "jumpCoordinateX"; axis: "X" }
            Label { text: dialog.unit; color: tones.muted; Layout.minimumWidth: 50 }
            Label { text: "Y"; color: tones.blue; font.weight: Font.DemiBold }
            CoordinateField { id: yField; objectName: "jumpCoordinateY"; axis: "Y" }
            Label { text: dialog.unit; color: tones.muted }
        }
        Label {
            objectName: "jumpCoordinateMessage"
            Layout.fillWidth: true; Layout.preferredHeight: 18
            text: dialog.message || "支持四则运算，例如 (100+50)/2"
            color: dialog.message ? tones.error : tones.muted; font.pixelSize: 11
            elide: Text.ElideRight
        }
        RowLayout {
            Layout.topMargin: 3
            Item { Layout.fillWidth: true }
            ActionButton { text: "取消"; outlined: true; onClicked: dialog.reject() }
            ActionButton { objectName: "jumpCoordinateApply"; text: "跳转"; solid: true; onClicked: dialog.apply() }
        }
    }
}
