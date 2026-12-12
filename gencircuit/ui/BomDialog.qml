import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

Dialog {
    id: dialog
    objectName: "bomDialog"
    required property Workbench backend
    property bool configureOnly: false
    property var fields: []
    property var report: ({parts: 0, pending: 0, rows: []})
    readonly property bool groupEnabled: configureOnly || grouped.checked
    signal groupingChosen(var fields)
    signal targetRequested(var exportFields, var configuredFields)
    title: configureOnly ? "设置 BOM 分组" : "导出 BOM"
    width: Math.min(665, parent.width - 28)
    modal: true
    padding: 14
    Theme { id: tones }

    function begin(configure, initialFields, grouping) {
        configureOnly = configure
        fields = initialFields
        grouped.checked = grouping
        refresh()
        open()
    }
    function refresh() { report = backend.previewBom(groupEnabled ? fields : []) }
    function toggle(key, checked) {
        fields = checked ? [...fields, key] : fields.filter(entry => entry !== key)
        refresh()
    }
    function confirm() {
        if (configureOnly) groupingChosen(fields)
        else targetRequested(groupEnabled ? fields : [], fields)
        accept()
    }
    Connections { target: dialog.backend; function onDocumentChanged() { if (dialog.visible) dialog.refresh() } }

    component Caption: Label { color: tones.muted; font.pixelSize: 12; textFormat: Text.PlainText; elide: Text.ElideRight }
    background: Rectangle { radius: 11; color: tones.panel; border.color: tones.stroke }
    header: Item {
        implicitHeight: 61
        Rectangle {
            x: 15; y: 13; width: 34; height: 34; radius: 8; color: tones.selected
            Mark { anchors.centerIn: parent; glyph: "bom"; width: 20; height: 20; ink: tones.accent }
        }
        Column {
            x: 59; y: 10; spacing: 3
            Caption { text: dialog.title; color: tones.text; font.pixelSize: 17; font.weight: Font.DemiBold }
            Caption { text: "物料清单 · 同组条件共同决定哪些元件合在一行"; font.pixelSize: 11 }
        }
        ActionButton { anchors.right: parent.right; anchors.rightMargin: 11; y: 13; glyph: "close"; tip: "关闭"; onClicked: dialog.reject() }
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: tones.faint }
    }
    contentItem: ColumnLayout {
        spacing: 8
        Rectangle {
            Layout.fillWidth: true; Layout.preferredHeight: 42
            color: tones.panelTop; border.color: tones.faint; radius: 7
            RowLayout {
                anchors.fill: parent; anchors.leftMargin: 10; anchors.rightMargin: 10; spacing: 12
                FindCheck { id: grouped; objectName: "bomGrouped"; visible: !dialog.configureOnly; text: "合并同组"; onToggled: dialog.refresh() }
                Caption { text: "分组字段"; color: tones.text; font.weight: Font.DemiBold; visible: dialog.groupEnabled }
                Repeater {
                    model: dialog.backend.designatorChoices.bomFields
                    delegate: FindCheck {
                        required property var modelData
                        objectName: "bomGroup-" + modelData.key
                        text: modelData.name; enabled: dialog.groupEnabled
                        checked: dialog.fields.includes(modelData.key)
                        onToggled: dialog.toggle(modelData.key, checked)
                    }
                }
                Item { Layout.fillWidth: true }
            }
        }
        Rectangle {
            Layout.fillWidth: true; Layout.preferredHeight: 27; radius: 5; color: tones.title
            RowLayout {
                anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 11; spacing: 7
                Caption { text: "位号"; Layout.fillWidth: true }
                Caption { text: "数量"; Layout.preferredWidth: 35 }
                Caption { text: "数值 / 型号"; Layout.preferredWidth: 110 }
                Caption { text: "器件"; Layout.preferredWidth: 100 }
                Caption { text: "封装"; Layout.preferredWidth: 112 }
            }
        }
        ListView {
            id: rows
            objectName: "bomPreviewRows"
            Layout.fillWidth: true; Layout.preferredHeight: 188
            model: dialog.report.rows
            clip: true; boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            delegate: Rectangle {
                required property var modelData
                required property int index
                width: rows.width; height: 26; radius: 4
                color: index % 2 ? tones.panelTop : tones.panel
                RowLayout {
                    anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 11; spacing: 7
                    Caption { text: modelData.references; Layout.fillWidth: true; font.family: "Consolas"; color: tones.blue }
                    Caption { text: String(modelData.quantity); Layout.preferredWidth: 35 }
                    Caption { text: modelData.value; Layout.preferredWidth: 110 }
                    Caption { text: modelData.symbol; Layout.preferredWidth: 100 }
                    Caption { text: modelData.footprint; Layout.preferredWidth: 112 }
                }
            }
            Caption { anchors.centerIn: parent; visible: !rows.count; text: "暂无器件" }
        }
    }
    footer: Item {
        implicitHeight: 50
        Rectangle { width: parent.width; height: 1; color: tones.faint }
        RowLayout {
            anchors.fill: parent; anchors.leftMargin: 15; anchors.rightMargin: 15; spacing: 7
            Caption {
                objectName: "bomPreviewSummary"; Layout.fillWidth: true
                readonly property bool invalid: dialog.groupEnabled && !dialog.fields.length || dialog.report.pending > 0 && !dialog.configureOnly
                text: dialog.groupEnabled && !dialog.fields.length ? "至少选择一个分组字段" :
                      dialog.report.pending > 0 && !dialog.configureOnly ? "还有 " + dialog.report.pending + " 个元件未分配位号" :
                      dialog.report.parts + " 个元件  ·  " + dialog.report.rows.length + " 行"
                color: invalid ? tones.error : tones.muted
            }
            ActionButton { objectName: "bomCancel"; text: "取消"; outlined: true; Layout.preferredWidth: 66; onClicked: dialog.reject() }
            ActionButton {
                objectName: "bomConfirm"; text: dialog.configureOnly ? "确认" : "导出 CSV…"; solid: true; Layout.preferredWidth: 91
                enabled: (!dialog.groupEnabled || dialog.fields.length > 0) && (dialog.configureOnly || dialog.report.pending === 0) && !dialog.report.error
                onClicked: dialog.confirm()
            }
        }
    }
}
