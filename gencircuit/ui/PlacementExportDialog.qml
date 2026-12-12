import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Dialog {
    id: dialog
    objectName: "placementExportDialog"
    required property var backend
    required property var theme
    signal chooseTarget(var options)
    property var columnOrder: backend.placementColumns.all
    property var excluded: []
    readonly property var totals: backend.placementStats
    anchors.centerIn: parent
    width: 650
    modal: true
    title: "导出坐标文件"

    function moveColumn(index, offset) {
        const order = columnOrder.slice()
        const name = order.splice(index, 1)[0]
        order.splice(index + offset, 0, name)
        columnOrder = order
    }

    component Caption: Text {
        color: dialog.theme.muted
        font.pixelSize: 12
        textFormat: Text.PlainText
    }

    contentItem: RowLayout {
        spacing: 15
        ColumnLayout {
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignTop
            spacing: 6
            GridLayout {
                Layout.fillWidth: true
                columns: 2
                columnSpacing: 9
                Caption { text: "文件类型" }
                ComboBox { id: fileType; objectName: "placementFileType"; Layout.fillWidth: true; model: ["CSV", "TXT", "XLSX"] }
                Caption { text: "坐标单位" }
                ComboBox { id: unit; objectName: "placementUnit"; Layout.fillWidth: true; model: ["mm", "mil"] }
                Caption { text: "分隔符"; visible: fileType.currentIndex === 0 }
                ComboBox { id: separator; objectName: "placementDelimiter"; visible: fileType.currentIndex === 0; Layout.fillWidth: true; model: ["逗号", "Tab"] }
            }
            CheckBox { id: includeUnit; objectName: "placementSuffixUnit"; text: "坐标值带单位" }
            CheckBox { id: mirrorX; objectName: "placementMirrorX"; text: "镜像底层元件 X 坐标（沿板中心线）" }
            CheckBox { id: mirrorAngle; objectName: "placementMirrorRotation"; text: "镜像底层元件旋转角度" }
            CheckBox { id: smdOnly; objectName: "placementSmdOnly"; text: "只导出全贴片元件" }
            Caption {
                readonly property int topCount: smdOnly.checked ? dialog.totals.smd_top : dialog.totals.top
                readonly property int bottomCount: smdOnly.checked ? dialog.totals.smd_bottom : dialog.totals.bottom
                text: "顶面 " + topCount + "  ·  底面 " + bottomCount + "  ·  共 " + (topCount + bottomCount) + " 个"
                color: dialog.theme.text
            }
            Caption {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: "原点与 Gerber 相同。给嘉立创贴片用时选 mm，两个镜像选项留空。"
            }
        }
        Rectangle { Layout.fillHeight: true; implicitWidth: 1; color: dialog.theme.stroke }
        ColumnLayout {
            Layout.preferredWidth: 244
            spacing: 4
            Caption { text: "导出列（可调整顺序）"; color: dialog.theme.text }
            ListView {
                id: columns
                Layout.fillWidth: true
                Layout.preferredHeight: 288
                model: dialog.columnOrder
                clip: true
                ScrollBar.vertical: ScrollBar {}
                delegate: RowLayout {
                    required property int index
                    required property string modelData
                    readonly property bool requiredColumn: dialog.backend.placementColumns.required.includes(modelData)
                    width: columns.width - 10
                    height: 26
                    spacing: 4
                    CheckBox {
                        objectName: "placementColumn-" + parent.modelData
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        text: parent.modelData
                        enabled: !parent.requiredColumn
                        checked: !dialog.excluded.includes(parent.modelData)
                        onClicked: {
                            const column = parent.modelData
                            dialog.excluded = checked ? dialog.excluded.filter(name => name !== column) : [...dialog.excluded, column]
                        }
                    }
                    ActionButton {
                        objectName: "placementColumnUp-" + parent.modelData
                        text: "↑"; tip: "上移列"; inset: 4
                        enabled: parent.index > 0
                        onClicked: dialog.moveColumn(parent.index, -1)
                    }
                    ActionButton {
                        objectName: "placementColumnDown-" + parent.modelData
                        text: "↓"; tip: "下移列"; inset: 4
                        enabled: parent.index < dialog.columnOrder.length - 1
                        onClicked: dialog.moveColumn(parent.index, 1)
                    }
                }
            }
        }
    }
    footer: RowLayout {
        spacing: 7
        Item { Layout.fillWidth: true }
        ActionButton { text: "取消"; outlined: true; onClicked: dialog.close() }
        ActionButton {
            objectName: "placementChooseFile"
            text: "导出…"
            primary: true
            enabled: smdOnly.checked ? dialog.totals.smd_top + dialog.totals.smd_bottom > 0 : dialog.totals.top + dialog.totals.bottom > 0
            onClicked: {
                const format = fileType.currentText.toLowerCase()
                const options = {
                    file_type: format, unit: unit.currentText,
                    delimiter: format === "txt" || separator.currentIndex === 1 ? "tab" : "comma",
                    suffix_unit: includeUnit.checked, mirror_bottom_x: mirrorX.checked,
                    mirror_bottom_rotation: mirrorAngle.checked, smd_only: smdOnly.checked,
                    columns: dialog.columnOrder.filter(name => !dialog.excluded.includes(name))
                }
                dialog.close()
                dialog.chooseTarget(options)
            }
        }
        Item { Layout.preferredWidth: 7 }
    }
}
