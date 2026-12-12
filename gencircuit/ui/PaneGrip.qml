import QtQuick

Rectangle {
    id: grip
    Theme { id: tones }
    property bool vertical: true
    signal started()
    signal moved(real delta)
    signal finished(bool canceled)
    color: pointer.pressed || pointer.containsMouse ? tones.accentBorder : tones.stroke
    MouseArea {
        id: pointer
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: grip.vertical ? Qt.SplitHCursor : Qt.SplitVCursor
        property real start: 0
        function axis(mouse) {
            const position = mapToItem(null, mouse.x, mouse.y)
            return grip.vertical ? position.x : position.y
        }
        onPressed: mouse => { start = axis(mouse); grip.started() }
        onPositionChanged: mouse => { if (pressed) grip.moved(axis(mouse) - start) }
        onReleased: grip.finished(false)
        onCanceled: grip.finished(true)
    }
}
