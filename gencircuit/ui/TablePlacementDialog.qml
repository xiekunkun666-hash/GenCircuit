import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Dialog {
    id: dialog
    objectName: "tablePlacementDialog"
    required property var tool
    property bool advanced: false
    property var draft: ({style: {}})
    property string failure: ""
    width: Math.min(498, parent.width - 34)
    height: Math.min(parent.height - 36, advanced ? 540 : 216)
    title: "表格属性"
    modal: true
    padding: 13
    Theme { id: tones }

    function load(values) {
        draft = values
        for (const input of [rowsField, columnsField, heightField, widthField]) input.reset()
        mouseSize.checked = values.mouseSize
        styleFields.reset()
        failure = ""
    }
    function begin() {
        load(tool.draftOptions)
        open()
    }
    function apply() {
        failure = tool.begin(JSON.stringify({rows: Number(rowsField.editorText), columns: Number(columnsField.editorText),
            rowHeight: mouseSize.checked ? draft.rowHeight : Number(heightField.editorText),
            columnWidth: mouseSize.checked ? draft.columnWidth : Number(widthField.editorText),
            mouseSize: mouseSize.checked, style: styleFields.collect()}))
        if (!failure) close()
    }

    onOpened: rowsField.takeFocus()
    background: Rectangle { radius: 8; color: tones.panel; border.color: tones.stroke }
    header: Rectangle {
        implicitHeight: 43; radius: 7; color: tones.title
        RowLayout {
            anchors.fill: parent; anchors.leftMargin: 13; anchors.rightMargin: 8; spacing: 8
            Mark { glyph: "table"; ink: tones.accent; Layout.preferredWidth: 18; Layout.preferredHeight: 18 }
            Label { Layout.fillWidth: true; text: dialog.title; color: tones.text; font.pixelSize: 14; font.weight: Font.DemiBold }
            ActionButton { glyph: "close"; tip: "关闭"; onClicked: dialog.close() }
        }
    }
    contentItem: ScrollView {
        id: sheet
        contentWidth: availableWidth
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
        clip: true
        ColumnLayout {
            width: Math.max(0, sheet.availableWidth - 2); spacing: 7
            TableValueField { id: rowsField; Layout.fillWidth: true; caption: "行数"; value: dialog.draft.rows; fieldName: "createTableRows"; onAccepted: dialog.apply() }
            TableValueField { id: columnsField; Layout.fillWidth: true; caption: "列数"; value: dialog.draft.columns; fieldName: "createTableColumns"; onAccepted: dialog.apply() }
            Label {
                Layout.fillWidth: true; color: dialog.failure ? tones.error : tones.soft; wrapMode: Text.Wrap; font.pixelSize: 11
                text: dialog.failure || (mouseSize.checked ? "确认后在图页上点击两个对角点。" : "确认后将表格移到目标位置，点击落位。")
            }
            CheckBox {
                id: mouseSize
                objectName: "createTableMouseSize"
                visible: dialog.advanced; leftPadding: 0; implicitHeight: 25; spacing: 7
                text: "鼠标决定单元格尺寸"; font.pixelSize: 12
                indicator: Rectangle {
                    x: mouseSize.leftPadding; y: (mouseSize.height - height) / 2
                    implicitWidth: 15; implicitHeight: 15; radius: 3
                    color: mouseSize.checked ? tones.accent : tones.panel; border.color: mouseSize.checked ? tones.accent : tones.stroke
                    Label { anchors.centerIn: parent; text: "✓"; color: "white"; visible: mouseSize.checked; font.pixelSize: 12 }
                }
            }
            GridLayout {
                visible: dialog.advanced; Layout.fillWidth: true
                columns: dialog.width >= 386 ? 2 : 1; columnSpacing: 15; rowSpacing: 5
                TableValueField { id: heightField; Layout.fillWidth: true; caption: "行高"; fieldName: "createTableHeight"; value: dialog.draft.rowHeight; enabled: !mouseSize.checked }
                TableValueField { id: widthField; Layout.fillWidth: true; caption: "列宽"; fieldName: "createTableWidth"; value: dialog.draft.columnWidth; enabled: !mouseSize.checked }
            }
            TableStyleFields { id: styleFields; prefix: "createTableStyle-"; visible: dialog.advanced; Layout.fillWidth: true; style: dialog.draft.style; wide: dialog.width >= 386 }
        }
    }
    footer: Item {
        implicitHeight: 48
        RowLayout {
            anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 12; spacing: 6
            ActionButton { objectName: "tableMoreSettings"; text: dialog.advanced ? "收起设置" : "更多设置"; glyph: dialog.advanced ? "down" : "next"; ink: tones.accent; inset: 4; onClicked: dialog.advanced = !dialog.advanced }
            ActionButton {
                visible: dialog.advanced; text: "恢复默认样式"; inset: 4
                onClicked: { dialog.draft = Object.assign({}, dialog.draft, {style: dialog.tool.defaults.style}); styleFields.reset() }
            }
            Item { Layout.fillWidth: true }
            ActionButton { objectName: "tablePlaceConfirm"; text: "确认"; solid: true; inset: 21; onClicked: dialog.apply() }
            ActionButton { text: "取消"; outlined: true; inset: 15; onClicked: dialog.close() }
        }
    }
}
