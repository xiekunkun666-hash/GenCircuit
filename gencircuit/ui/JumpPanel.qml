import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

FocusScope {
    id: panel
    objectName: "jumpPanel"
    required property Workbench backend
    required property bool boardMode
    property var report: ({count: 0, rows: []})
    property int resultIndex: -1
    readonly property var currentRow: resultIndex >= 0 ? report.rows[resultIndex] : null
    readonly property string field: choice.currentValue || "ref"
    signal targetRequested(var row)
    signal dismissed(bool restoreFocus)
    width: Math.min(394, parent.width - 20)
    height: card.implicitHeight + 22
    visible: false
    Theme { id: tones }

    function begin(field) {
        pending.stop()
        choice.currentIndex = Math.max(0, choice.indexOfValue(field))
        keyword.clear()
        report = {count: 0, rows: []}
        resultIndex = -1
        targetRequested(null)
        visible = true
        Qt.callLater(() => { if (panel.visible) keyword.forceActiveFocus() })
    }
    function dismiss(restoreFocus) {
        if (!visible) return
        pending.stop()
        visible = false
        dismissed(restoreFocus)
    }
    function reveal(index) {
        resultIndex = index
        targetRequested(currentRow)
    }
    function refresh() {
        const text = keyword.text.trim()
        resultIndex = -1
        report = text ? backend.jumpTargets({kind: "object", field: field, text: text}) : {count: 0, rows: []}
        reveal(report.count > 0 ? 0 : -1)
    }
    function step(direction) {
        if (pending.running) { pending.stop(); refresh(); return }
        if (report.count > 0) reveal((resultIndex + direction + report.count) % report.count)
    }
    Keys.onEscapePressed: dismiss(true)
    Keys.onPressed: event => {
        if (!keyword.activeFocus && event.modifiers === Qt.NoModifier && (event.key === Qt.Key_P || event.key === Qt.Key_N)) {
            step(event.key === Qt.Key_N ? 1 : -1)
            event.accepted = true
        }
    }
    Timer { id: pending; interval: 95; onTriggered: panel.refresh() }
    Connections { target: panel.backend; function onDocumentChanged() { panel.dismiss(panel.activeFocus) } }

    Rectangle { anchors.fill: parent; anchors.topMargin: 3; anchors.bottomMargin: -3; color: "#20284978"; radius: 9 }
    Rectangle { anchors.fill: parent; color: tones.panel; border.color: tones.accentBorder; radius: 9 }
    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onWheel: event => event.accepted = true }
    ColumnLayout {
        id: card
        anchors.fill: parent; anchors.margins: 11
        spacing: 7
        RowLayout {
            spacing: 8
            Rectangle {
                Layout.preferredWidth: 27; Layout.preferredHeight: 27; radius: 6; color: tones.selected
                Mark { anchors.centerIn: parent; width: 17; height: 17; glyph: "jump"; ink: tones.accent }
            }
            Label {
                Layout.fillWidth: true
                text: panel.field === "net" ? "跳转至网络" : "跳转至元件"
                color: tones.text; font.weight: Font.DemiBold; font.pixelSize: 14
            }
            Rectangle {
                Layout.preferredWidth: Math.max(49, counter.implicitWidth + 14); Layout.preferredHeight: 22
                radius: 5; color: tones.selected
                Label {
                    id: counter
                    objectName: "jumpCounter"
                    anchors.centerIn: parent
                    text: (panel.resultIndex + 1) + " / " + panel.report.count
                    color: tones.blue; font.pixelSize: 11; font.weight: Font.DemiBold
                }
            }
            ActionButton { objectName: "jumpDismiss"; glyph: "close"; tip: "关闭 · Esc"; implicitHeight: 26; onClicked: panel.dismiss(true) }
        }
        RowLayout {
            spacing: 5
            ComboBox {
                id: choice
                objectName: "jumpField"
                Accessible.name: "跳转条件"
                Layout.preferredWidth: 72; Layout.preferredHeight: 30
                textRole: "name"; valueRole: "key"
                model: panel.backend.jumpFields[panel.boardMode ? "pcb" : "schematic"]
                background: Rectangle { color: tones.field; radius: 5; border.color: choice.activeFocus ? tones.accentBorder : tones.stroke }
                onActivated: { pending.stop(); panel.refresh(); keyword.forceActiveFocus() }
            }
            TextField {
                id: keyword
                objectName: "jumpText"
                Accessible.name: "查找内容"
                Layout.fillWidth: true; Layout.preferredHeight: 30; Layout.minimumWidth: 98
                color: tones.text; selectByMouse: true; maximumLength: 500; leftPadding: 8
                placeholderText: panel.field === "net" ? "例如 GND、DATA*" : "输入关键字，支持 * 和 ?"
                background: Rectangle { color: tones.field; radius: 5; border.color: keyword.activeFocus ? tones.accentBorder : tones.stroke }
                onTextEdited: pending.restart()
                onAccepted: panel.step(1)
            }
            ActionButton { objectName: "jumpPrevious"; glyph: "previous"; tip: "上一个 · P"; outlined: true; enabled: panel.report.count > 0; onClicked: panel.step(-1) }
            ActionButton { objectName: "jumpNext"; glyph: "next"; tip: "下一个 · N / Enter"; outlined: true; enabled: panel.report.count > 0; onClicked: panel.step(1) }
        }
        Label {
            objectName: "jumpStatus"
            Layout.fillWidth: true; Layout.preferredHeight: 17
            text: panel.report.error || (panel.currentRow ? [panel.currentRow.sheet_name, panel.currentRow.label || panel.currentRow.id, panel.currentRow.detail].filter(Boolean).join("  ·  ") :
                  keyword.text.trim() ? (pending.running ? "正在查找…" : (panel.field === "net" ? "未查找到相应网络" : "未查找到相应元件")) : "输入即定位 · Enter 切换结果")
            color: panel.report.error ? tones.error : panel.currentRow ? tones.blue : tones.muted
            textFormat: Text.PlainText; font.pixelSize: 11; elide: Text.ElideRight
        }
    }
}
