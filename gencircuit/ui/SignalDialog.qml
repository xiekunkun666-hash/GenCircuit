import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

Dialog {
    id: dialog
    objectName: "signalDialog"
    required property Workbench backend
    property string mode: "text"
    property string sourceSheet: ""
    property string sourceId: ""
    property string selectedKey: ""
    property string failure: ""
    readonly property bool choosing: mode === "link"
    readonly property var rows: {
        const term = filter.text.trim().toLowerCase()
        return backend.associationRows.filter(row => !term || row.path.toLowerCase().includes(term) || row.id.toLowerCase().includes(term))
    }
    readonly property string selectedPath: rows.find(row => row.id === selectedKey)?.path || ""
    modal: true
    width: Math.min(parent.width - 32, choosing ? 506 : 462)
    height: Math.min(parent.height - 32, choosing ? 412 : 286)
    padding: 13
    title: choosing ? "关联文档" : "编辑框图文字"
    Theme { id: tones }

    function begin(action) {
        const info = backend.graphicSignal
        if (!info.id) return
        mode = action
        sourceId = info.id
        sourceSheet = info.sheet
        editor.text = info.caption.text
        filter.text = ""
        selectedKey = info.link || ""
        failure = ""
        open()
    }

    function step(direction) {
        if (!rows.length) return
        const index = rows.findIndex(row => row.id === selectedKey)
        const next = Math.max(0, Math.min(rows.length - 1, index + direction))
        selectedKey = rows[next].id
        targets.positionViewAtIndex(next, ListView.Contain)
    }

    function apply() {
        const info = backend.graphicSignal
        if (info.id !== sourceId || info.sheet !== sourceSheet) { failure = "请重新选中要编辑的框图"; return }
        if (choosing && !selectedPath) return
        const accepted = choosing ? backend.linkGraphic(selectedKey) : backend.editSignalText(editor.text)
        if (accepted) close()
        else failure = backend.statusText
    }

    onOpened: {
        if (choosing) {
            filter.forceActiveFocus()
            const selected = rows.findIndex(row => row.id === selectedKey)
            if (selected >= 0) targets.positionViewAtIndex(selected, ListView.Contain)
        } else { editor.forceActiveFocus(); editor.selectAll() }
    }
    background: Rectangle { radius: 8; color: tones.panel; border.color: tones.stroke }
    header: Rectangle {
        implicitHeight: 43; radius: 7; color: tones.title
        RowLayout {
            anchors.fill: parent; anchors.leftMargin: 13; anchors.rightMargin: 8; spacing: 8
            Mark { glyph: dialog.choosing ? "link" : "text"; ink: tones.accent; Layout.preferredWidth: 18; Layout.preferredHeight: 18 }
            Label { Layout.fillWidth: true; text: dialog.title; color: tones.text; font.pixelSize: 14; font.weight: Font.DemiBold }
            ActionButton { glyph: "close"; tip: "关闭"; onClicked: dialog.close() }
        }
    }
    contentItem: ColumnLayout {
        spacing: 7
        TextField {
            id: filter
            objectName: "signalLinkSearch"
            visible: dialog.choosing
            Layout.fillWidth: true; Layout.preferredHeight: 31
            leftPadding: 30; font.pixelSize: 12; selectByMouse: true
            placeholderText: "搜索原理图、图页或 PCB"
            background: Rectangle { radius: 5; color: tones.panelTop; border.color: filter.activeFocus ? tones.accentBorder : tones.stroke }
            Mark { x: 8; anchors.verticalCenter: parent.verticalCenter; width: 16; height: 16; glyph: "find"; ink: tones.accent }
            onTextEdited: dialog.selectedKey = ""
            Keys.onDownPressed: dialog.step(1)
            Keys.onUpPressed: dialog.step(-1)
            onAccepted: {
                if (!dialog.selectedPath && dialog.rows.length === 1) dialog.selectedKey = dialog.rows[0].id
                dialog.apply()
            }
        }
        Rectangle {
            visible: dialog.choosing
            Layout.fillWidth: true; Layout.fillHeight: true
            radius: 5; color: tones.panelTop; border.color: tones.stroke
            ColumnLayout {
                anchors.fill: parent; anchors.margins: 4; spacing: 2
                Label {
                    Layout.fillWidth: true; Layout.leftMargin: 5; Layout.preferredHeight: 26
                    text: dialog.backend.projectName; color: tones.blue; elide: Text.ElideRight; verticalAlignment: Text.AlignVCenter
                    font.pixelSize: 12; font.weight: Font.DemiBold; textFormat: Text.PlainText
                }
                ListView {
                    id: targets
                    Layout.fillWidth: true; Layout.fillHeight: true
                    clip: true; model: dialog.rows
                    ScrollBar.vertical: ScrollBar {}
                    delegate: ItemDelegate {
                        id: choice
                        required property var modelData
                        objectName: "signal-link-" + modelData.id
                        width: targets.width; height: 29
                        leftPadding: 9 + Math.min(7, modelData.depth) * 17; rightPadding: 17
                        focusPolicy: Qt.NoFocus
                        highlighted: dialog.selectedKey === modelData.id
                        contentItem: RowLayout {
                            spacing: 7
                            Mark { glyph: choice.modelData.glyph; ink: tones.accent; Layout.preferredWidth: 15; Layout.preferredHeight: 15 }
                            Label { Layout.fillWidth: true; text: choice.modelData.name; color: tones.text; elide: Text.ElideRight; font.pixelSize: 12; textFormat: Text.PlainText }
                        }
                        background: Rectangle { radius: 4; color: choice.highlighted ? tones.selected : choice.hovered ? tones.hover : "transparent" }
                        onClicked: dialog.selectedKey = modelData.id
                        onDoubleClicked: { dialog.selectedKey = modelData.id; dialog.apply() }
                    }
                    Label { anchors.centerIn: parent; visible: !targets.count; text: "没有匹配的文档"; color: tones.soft; font.pixelSize: 12 }
                }
            }
        }
        ScrollView {
            id: textFrame
            visible: !dialog.choosing
            Layout.fillWidth: true; Layout.fillHeight: true
            clip: true
            background: Rectangle { radius: 5; color: tones.panelTop; border.color: editor.activeFocus ? tones.accentBorder : tones.stroke }
            TextArea {
                id: editor
                objectName: "signalCaptionInput"
                placeholderText: "输入要显示在图形中央的文字"
                selectByMouse: true; wrapMode: TextEdit.NoWrap; textFormat: TextEdit.PlainText
                font.pixelSize: 14; color: tones.text; padding: 10
                Keys.onReturnPressed: event => { if (event.modifiers & Qt.ControlModifier) dialog.apply(); else event.accepted = false }
            }
        }
        Label {
            Layout.fillWidth: true
            text: dialog.failure || (dialog.choosing ? dialog.selectedPath || "选择要跳转的文档" : "Enter 换行 · Ctrl+Enter 确定 · 画布上不自动换行")
            elide: Text.ElideRight; font.pixelSize: 11; textFormat: Text.PlainText
            color: dialog.failure ? tones.error : tones.soft
        }
    }
    footer: Item {
        implicitHeight: 46
        RowLayout {
            anchors.fill: parent; anchors.leftMargin: 13; anchors.rightMargin: 13; spacing: 6
            Item { Layout.fillWidth: true }
            ActionButton { objectName: "signalConfirm"; text: dialog.choosing ? "选择" : "确定"; solid: true; inset: 21; enabled: !dialog.choosing || !!dialog.selectedPath; onClicked: dialog.apply() }
            ActionButton { text: "取消"; outlined: true; inset: 15; onClicked: dialog.close() }
        }
    }
}
