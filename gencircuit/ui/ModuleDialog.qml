import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

Dialog {
    id: dialog
    required property Workbench backend
    signal destinationRequested()
    signal drawingRequested()
    property string operation: "new"
    property string error: ""
    readonly property bool saving: operation === "save"
    readonly property bool arranging: operation === "layout"
    readonly property var current: picker.currentIndex >= 0 ? picker.model[picker.currentIndex] : null
    readonly property string heading: arranging ? "从复用模板更新布局布线" : saving ? "复用模块另存为" : "新建层次图模块"
    anchors.centerIn: parent
    width: Math.min(504, parent ? parent.width - 40 : 504)
    padding: 16; topPadding: 3; modal: true
    Theme { id: tones }

    function begin(mode, sheet) {
        operation = mode
        const index = picker.model.findIndex(row => (arranging ? !row.applied : row.id === sheet))
        picker.currentIndex = index >= 0 ? index : picker.count ? 0 : -1
        moduleName.text = saving && current ? current.name : ""
        includePcb.checked = false
        error = ""
        open()
        Qt.callLater(() => { if (!arranging) { moduleName.forceActiveFocus(); moduleName.selectAll() } })
    }

    function acceptInput() {
        error = arranging ? backend.beginModuleLayout(current.root) : saving ?
            backend.prepareModuleExport(current.id, moduleName.text, includePcb.checked) : backend.prepareNewModule(moduleName.text)
        if (error) return
        close()
        if (saving) destinationRequested()
        else drawingRequested()
    }

    component Caption: Label {
        color: tones.text; font.pixelSize: 12
        textFormat: Text.PlainText
    }
    background: Rectangle { radius: 10; color: tones.panel; border.color: tones.stroke }
    header: Item {
        implicitHeight: 65
        Rectangle {
            x: 16; y: 14; width: 36; height: 36; radius: 8; color: tones.selected
            Mark { anchors.centerIn: parent; width: 20; height: 20; glyph: "block"; ink: tones.accent }
        }
        Column {
            x: 64; y: 12; spacing: 4
            Caption { text: dialog.heading; font.pixelSize: 18; font.weight: Font.DemiBold }
            Caption { text: dialog.arranging ? "PCB 设计  /  复用模板" : "原理图  /  复用模块"; font.pixelSize: 11; color: tones.muted }
        }
        ActionButton { anchors.right: parent.right; anchors.rightMargin: 11; y: 15; glyph: "close"; tip: "关闭"; onClicked: dialog.close() }
    }
    contentItem: ColumnLayout {
        spacing: 10
        GridLayout {
            Layout.fillWidth: true; columns: 2; columnSpacing: 10; rowSpacing: 7
            Caption { visible: dialog.saving || dialog.arranging; text: dialog.arranging ? "模块实例" : "根图页"; Layout.preferredWidth: 65 }
            ComboBox {
                id: picker
                objectName: "reuseDialogPicker"
                visible: dialog.saving || dialog.arranging
                model: dialog.arranging ? dialog.backend.moduleLayouts : dialog.backend.sheetRows
                textRole: "name"; Layout.fillWidth: true; Layout.preferredHeight: 32
                background: Rectangle { radius: 5; color: tones.field; border.color: picker.activeFocus ? tones.accentBorder : tones.stroke }
                onActivated: {
                    if (dialog.saving && dialog.current) moduleName.text = dialog.current.name
                    dialog.error = ""
                }
            }
            Caption { visible: !dialog.arranging; text: "模块名称"; Layout.preferredWidth: 65 }
            TextField {
                id: moduleName
                objectName: "reuseDialogName"
                visible: !dialog.arranging; Layout.fillWidth: true; Layout.preferredHeight: 32
                font.pixelSize: 12; selectByMouse: true; maximumLength: 64; placeholderText: "例如 电源入口"
                background: Rectangle { radius: 5; color: tones.field; border.color: moduleName.activeFocus ? tones.accentBorder : tones.stroke }
                onTextEdited: dialog.error = ""
                onAccepted: if (confirm.enabled) dialog.acceptInput()
            }
        }
        CheckBox {
            id: includePcb
            objectName: "reuseDialogWithPcb"
            visible: dialog.saving; text: "保留 PCB 的布局和布线"
            onToggled: dialog.error = ""
        }
        Rectangle {
            Layout.fillWidth: true; Layout.preferredHeight: hint.implicitHeight + 18
            radius: 6; color: tones.selected
            Caption {
                id: hint; anchors.fill: parent; anchors.margins: 9; wrapMode: Text.Wrap; color: tones.muted
                text: dialog.arranging ? (dialog.current ?
                          (dialog.current.applied ? "该实例已套用模板。可以直接编辑板上的对象。" :
                           dialog.current.placements + " 个封装 · " + dialog.current.tracks + " 条走线 · " + dialog.current.vias + " 个过孔。先从原理图导入变更，再移动鼠标预览落位。") :
                          "当前 PCB 没有复用模板。请从底部模块库放置带 PCB 布局的模块。") : dialog.saving ?
                          (includePcb.checked ? "所选图页及其子页须包含板上的全部元件，并已同步 PCB。板框和设计规则不会套用到目标板。" :
                           "保存所选图页、子图页和用到的工程库。其他工程可从底部「元件库 → 复用模块」放置。") :
                          "确认后在当前图页放置符号。双击符号进入子图页，放置网络端口即可生成模块引脚。"
            }
        }
        Caption {
            objectName: "reuseDialogError"
            visible: dialog.error !== ""; Layout.fillWidth: true
            text: dialog.error; color: tones.error; wrapMode: Text.Wrap
        }
        RowLayout {
            Layout.fillWidth: true; spacing: 6
            Item { Layout.fillWidth: true }
            ActionButton { objectName: "reuseDialogCancel"; text: "取消"; outlined: true; onClicked: dialog.close() }
            ActionButton {
                id: confirm; objectName: "reuseDialogConfirm"
                text: dialog.saving ? "选择保存位置…" : dialog.arranging ? "预览落位" : "开始放置"
                primary: true
                enabled: dialog.arranging ? !!dialog.current && !dialog.current.applied :
                         moduleName.text.trim().length > 0 && (!dialog.saving || !!dialog.current)
                onClicked: dialog.acceptInput()
            }
        }
    }
}
