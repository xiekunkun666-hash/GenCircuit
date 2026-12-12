import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

Rectangle {
    id: navigator
    required property Workbench backend
    readonly property LibraryEditor editor: backend.libraryEditor
    readonly property bool footprintMode: editor.kind === "footprint"
    signal rootPropertiesRequested()
    signal focusRequested()
    color: tones.panel
    Theme { id: tones }

    function showSearch() { search.forceActiveFocus(); search.selectAll() }
    function showWizard() {
        navigator.editor.setTool("pad")
        wizard.problem = ""
        wizard.open()
    }

    component Label: Text {
        font.pixelSize: 12; color: tones.text; textFormat: Text.PlainText
        verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        Rectangle {
            Layout.fillWidth: true; Layout.preferredHeight: 30
            color: tones.title
            Label { anchors.fill: parent; leftPadding: 9; text: navigator.editor.title; color: tones.accent; font.weight: Font.DemiBold }
        }
        RowLayout {
            Layout.fillWidth: true; Layout.preferredHeight: 32
            Layout.leftMargin: 6; Layout.rightMargin: 4
            spacing: 4
            ActionButton {
                objectName: "libraryRootProperties"
                text: navigator.footprintMode ? "封装属性" : "符号属性"
                onClicked: navigator.rootPropertiesRequested()
            }
            Item { Layout.fillWidth: true }
            ActionButton { objectName: "padWizardButton"; visible: navigator.footprintMode; text: "封装向导"; onClicked: navigator.showWizard() }
        }
        TextField {
            id: search
            objectName: "libraryObjectSearch"
            Layout.fillWidth: true; Layout.preferredHeight: 26; Layout.margins: 6
            placeholderText: navigator.footprintMode ? "查找焊盘或图形" : "查找引脚或图形"
            font.pixelSize: 12; selectByMouse: true
            onAccepted: if (itemList.model.length) {
                navigator.editor.focusObject(itemList.model[0].group, itemList.model[0].id)
                navigator.focusRequested()
            }
        }
        Rectangle {
            Layout.fillWidth: true; Layout.preferredHeight: 23
            color: tones.title
            Label { anchors.fill: parent; leftPadding: 9; text: navigator.footprintMode ? "焊盘列表 / 图形" : "引脚编辑器 / 图形"; color: tones.muted }
        }
        ListView {
            id: itemList
            objectName: "libraryObjectList"
            Layout.fillWidth: true; Layout.fillHeight: true
            clip: true
            model: navigator.editor.objects.filter(row => (row.id + " " + row.name + " " + row.label).toLowerCase().includes(search.text.trim().toLowerCase()))
            ScrollBar.vertical: ScrollBar {}
            Label {
                anchors.centerIn: parent; visible: !itemList.count; color: tones.soft
                text: search.text ? "没有匹配的对象" : "用上方工具开始绘制"
            }
            delegate: ItemDelegate {
                id: row
                required property int index
                required property var modelData
                readonly property bool chosen: navigator.editor.objectKeys.includes(modelData.group + ":" + modelData.id)
                objectName: "library-object-" + modelData.group + "-" + modelData.id
                width: ListView.view.width; height: 26
                leftPadding: 8; rightPadding: 7; topPadding: 0; bottomPadding: 0
                focusPolicy: Qt.NoFocus
                contentItem: RowLayout {
                    spacing: 5
                    Label { text: row.modelData.id; color: tones.accent; Layout.preferredWidth: 44 }
                    Label { text: row.modelData.name; Layout.fillWidth: true }
                    Label { text: row.modelData.label; color: tones.muted; font.pixelSize: 11 }
                }
                background: Rectangle { color: row.chosen ? tones.selected : row.hovered ? tones.hover : row.index % 2 ? tones.panelTop : tones.panel }
                onClicked: { navigator.editor.focusObject(modelData.group, modelData.id); navigator.focusRequested() }
            }
        }
    }

    Dialog {
        id: wizard
        objectName: "padWizardDialog"
        anchors.centerIn: Overlay.overlay
        width: 380
        modal: true
        title: "封装向导 · 焊盘排列"
        property string problem: ""
        contentItem: ColumnLayout {
            spacing: 6
            Label {
                Layout.fillWidth: true; text: "使用右侧单焊盘的尺寸和孔径，在原点附近生成一组焊盘。"
                wrapMode: Text.Wrap; color: tones.muted
            }
            GridLayout {
                Layout.fillWidth: true; columns: 2; columnSpacing: 8
                Label { text: "排列" }
                ComboBox { id: pattern; objectName: "padWizardPattern"; Layout.fillWidth: true; model: ["单列", "双列（逆时针编号）"] }
                Label { text: "焊盘数量" }
                SpinBox { id: padCount; objectName: "padWizardCount"; Layout.fillWidth: true; from: 1; to: 128; value: 4; editable: true }
                Label { text: "间距 (mm)" }
                TextField { id: pitch; objectName: "padWizardPitch"; Layout.fillWidth: true; text: "2.54"; selectByMouse: true }
                Label { text: "列距 (mm)"; visible: pattern.currentIndex === 1 }
                TextField { id: gap; objectName: "padWizardGap"; Layout.fillWidth: true; text: "7.62"; selectByMouse: true; visible: pattern.currentIndex === 1 }
            }
            Label { Layout.fillWidth: true; text: wizard.problem; visible: !!text; wrapMode: Text.Wrap; color: tones.error }
        }
        footer: DialogButtonBox {
            ActionButton { text: "取消"; onClicked: wizard.close() }
            ActionButton {
                objectName: "padWizardApply"; text: "生成焊盘"; primary: true
                onClicked: {
                    const padPitch = Number(pitch.text), rowGap = pattern.currentIndex === 1 ? Number(gap.text) : 1
                    if (!Number.isFinite(padPitch) || !Number.isFinite(rowGap)) { wizard.problem = "请输入有效的间距和列距。"; return }
                    if (navigator.editor.generatePads(padCount.value, padPitch, rowGap, pattern.currentIndex === 1)) {
                        wizard.close(); navigator.editor.setTool("select"); navigator.focusRequested()
                    } else wizard.problem = navigator.backend.statusText
                }
            }
        }
    }
}
