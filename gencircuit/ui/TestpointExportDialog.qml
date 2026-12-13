import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs as SystemDialogs
import QtQuick.Layouts
import GenCircuit 1.0

Dialog {
    id: dialog
    objectName: "testpointExportDialog"
    required property Workbench backend
    property url folder
    property string failure: ""
    property string overwritePath: ""
    readonly property string format: csv.checked ? "csv" : "xlsx"
    readonly property string stem: nameField.text.trim().replace(/\.(csv|xlsx)$/i, "")
    readonly property bool valid: stem.length > 0 && !/[<>:"\/\\|?*]/.test(stem) && !/[. ]$/.test(stem)
    title: "导出测试点报告"
    modal: true
    width: 474
    padding: 16
    Theme { id: tones }

    function begin() {
        const name = backend.projectName.replace(/[<>:"\/\\|?*]/g, "_")
        folder = backend.testpointReportFolder()
        nameField.text = "TestPoint_" + name + "_" + Qt.formatDate(new Date(), "yyyy-MM-dd")
        resetMessage()
        open()
    }
    function resetMessage() {
        overwritePath = ""
        failure = ""
    }
    function choose() {
        if (valid && backend.testpointCount) {
            const result = backend.exportTestpoints(folder, stem + "." + format, format, overwritePath !== "")
            if (result.path) close()
            else {
                overwritePath = result.exists || ""
                failure = result.error || ""
            }
        }
    }
    onFormatChanged: resetMessage()
    SystemDialogs.FolderDialog {
        id: directories
        objectName: "testpointReportFolderDialog"
        title: "选择报告文件夹"
        acceptLabel: "选择此文件夹"
        onAccepted: { dialog.folder = selectedFolder; dialog.resetMessage() }
    }
    component Caption: Text { color: tones.muted; font.pixelSize: 12; textFormat: Text.PlainText }

    background: Rectangle { radius: 8; color: tones.panelTop; border.color: tones.stroke }
    header: Item {
        implicitHeight: 39
        Rectangle { anchors.fill: parent; anchors.margins: 1; radius: 7; color: tones.title }
        RowLayout {
            anchors.fill: parent; anchors.leftMargin: 15; anchors.rightMargin: 9; spacing: 8
            Mark { glyph: "export"; ink: tones.accent; Layout.preferredWidth: 17; Layout.preferredHeight: 17 }
            Caption { text: dialog.title; Layout.fillWidth: true; color: tones.text; font.weight: Font.DemiBold; font.pixelSize: 14 }
            ActionButton { glyph: "close"; tip: "关闭"; onClicked: dialog.close() }
        }
    }
    contentItem: ColumnLayout {
        spacing: 11
        GridLayout {
            Layout.fillWidth: true
            columns: 2; rowSpacing: 7; columnSpacing: 12
            Caption { text: "文件名" }
            RowLayout {
                Layout.fillWidth: true; spacing: 0
                TextField {
                    id: nameField
                    objectName: "testpointReportName"
                    Layout.fillWidth: true
                    Layout.preferredHeight: 31
                    font.pixelSize: 12; selectByMouse: true
                    Accessible.name: "报告文件名"
                    onAccepted: dialog.choose()
                    onTextEdited: dialog.resetMessage()
                    background: Rectangle { radius: 4; color: tones.field; border.color: nameField.activeFocus ? tones.accent : tones.stroke }
                }
                Rectangle {
                    Layout.preferredWidth: 49; Layout.fillHeight: true
                    radius: 4; color: tones.title; border.color: tones.stroke
                    Caption { anchors.centerIn: parent; text: "." + dialog.format }
                }
            }
            Caption { text: "导出文件类型" }
            RowLayout {
                ButtonGroup { id: formats }
                RadioButton { objectName: "testpointReportXlsx"; text: "XLSX"; checked: true; ButtonGroup.group: formats; font.pixelSize: 12 }
                RadioButton { id: csv; objectName: "testpointReportCsv"; text: "CSV"; ButtonGroup.group: formats; font.pixelSize: 12 }
            }
            Caption { text: "保存到" }
            RowLayout {
                Layout.fillWidth: true; spacing: 6
                Caption {
                    Layout.fillWidth: true
                    elide: Text.ElideMiddle
                    text: backend.localFolderName(dialog.folder)
                    ToolTip.visible: directoryHover.hovered
                    ToolTip.text: text
                    HoverHandler { id: directoryHover }
                }
                ActionButton {
                    objectName: "testpointReportBrowse"
                    text: "浏览…"; outlined: true
                    onClicked: { directories.currentFolder = dialog.folder; directories.open() }
                }
            }
        }
        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: tones.faint }
        Caption {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: dialog.failure || !dialog.valid || !backend.testpointCount ? tones.error : dialog.overwritePath ? tones.warning : tones.accent
            text: dialog.failure || (!backend.testpointCount ? "请先在「放置 → 测试点」中添加。" : !dialog.valid ? "请输入有效的文件名。" :
                dialog.overwritePath ? "该目录已有同名报告。要替换它吗？" :
                backend.testpointCount + " 个测试点  ·  板框左下为原点  ·  " + (backend.displayUnit || "mm"))
        }
    }
    footer: RowLayout {
        spacing: 7
        Item { Layout.fillWidth: true }
        ActionButton { objectName: "testpointReportChoose"; text: dialog.overwritePath ? "覆盖" : "确认"; solid: true; inset: 20; enabled: dialog.valid && backend.testpointCount > 0; onClicked: dialog.choose() }
        ActionButton { text: "取消"; outlined: true; inset: 20; onClicked: dialog.close() }
        Item { Layout.preferredWidth: 12 }
    }
}
