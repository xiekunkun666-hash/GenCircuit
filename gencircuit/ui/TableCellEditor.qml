import QtQuick
import QtQuick.Controls

Item {
    id: editor
    required property var design
    readonly property var tool: design.tableTool
    readonly property var definition: tool.cellEditor
    readonly property var coords: definition.area || [0, 0, 0, 0]
    readonly property var style: definition.style || ({})
    readonly property var ruler: design.rulerViewport
    readonly property real scaleFactor: ruler.scale || 1
    readonly property real leftEdge: (ruler.x || 0) + coords[0] * scaleFactor
    readonly property real topEdge: (ruler.y || 0) + coords[1] * scaleFactor
    readonly property real cellWidth: (coords[2] - coords[0]) * scaleFactor
    readonly property real cellHeight: (coords[3] - coords[1]) * scaleFactor
    property int token: 0
    property bool committing: false
    visible: !!definition.token
    width: Math.max(1, Math.min(design.width - 6, Math.max(105, cellWidth)))
    height: Math.max(1, Math.min(design.height - 6, Math.max(40, cellHeight)))
    x: Math.max(3, Math.min(design.width - width - 3, leftEdge))
    y: Math.max(3, Math.min(design.height - height - 3, topEdge))
    signal focusRequested()
    Theme { id: tones }

    function finish(advance, focus) {
        if (!visible || committing) return
        committing = true
        const success = tool.finishEdit(input.text, advance)
        committing = false
        if (success && focus) focusRequested()
    }
    onDefinitionChanged: {
        const next = definition.token || 0
        if (token !== next) {
            token = next
            if (next) {
                input.text = definition.value
                input.cursorPosition = input.length
                Qt.callLater(function() { if (editor.token === next) input.forceActiveFocus() })
            }
        }
    }

    TextArea {
        id: input
        objectName: "tableCellTextEditor"
        anchors.fill: parent
        textFormat: TextEdit.PlainText
        wrapMode: TextEdit.Wrap
        selectByMouse: true
        clip: true
        color: editor.style.text_color || tones.text
        font.family: editor.style.font || "Segoe UI"
        font.pixelSize: Math.max(11, Math.min(90, (editor.style.size || 15) * editor.scaleFactor))
        font.bold: editor.style.bold || false; font.italic: editor.style.italic || false; font.underline: editor.style.underline || false
        horizontalAlignment: editor.style.horizontal === "left" ? Text.AlignLeft : editor.style.horizontal === "right" ? Text.AlignRight : Text.AlignHCenter
        verticalAlignment: editor.style.vertical === "top" ? Text.AlignTop : editor.style.vertical === "bottom" ? Text.AlignBottom : Text.AlignVCenter
        leftPadding: 6; rightPadding: 6; topPadding: 4; bottomPadding: 4
        selectionColor: tones.selected; selectedTextColor: tones.blue
        background: Rectangle { radius: 3; color: editor.style.fill || tones.panel; border.width: 2; border.color: tones.accent }
        onActiveFocusChanged: if (!activeFocus && editor.visible) editor.finish("", false)
        Keys.onPressed: event => {
            if (input.inputMethodComposing) return
            if (event.key === Qt.Key_Escape) {
                event.accepted = true
                editor.tool.cancelEdit()
                editor.focusRequested()
            } else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                event.accepted = true
                if (event.modifiers & (Qt.ShiftModifier | Qt.AltModifier)) input.insert(input.cursorPosition, "\n")
                else editor.finish("down", true)
            } else if (event.key === Qt.Key_Tab || event.key === Qt.Key_Backtab) {
                event.accepted = true
                editor.finish(event.key === Qt.Key_Backtab || (event.modifiers & Qt.ShiftModifier) ? "previous" : "next", true)
            }
        }
    }
}
