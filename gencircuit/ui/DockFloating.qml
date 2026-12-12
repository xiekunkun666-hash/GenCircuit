import QtQuick
import QtQuick.Controls

Item {
    id: frame
    required property Item workspace
    required property var group
    readonly property string key: group.key || ""
    readonly property string current: workspace.shownIn(key)
    readonly property bool front: workspace.frontKey === key
    readonly property var tabs: workspace.tabs(key)
    readonly property rect saved: workspace.fit(group.rect || [0, 0, 230, 300])
    readonly property rect bounds: resizing ? liveBounds : (workspace.moving(key) ? workspace.dragRect : saved)
    property bool resizing: false
    property rect liveBounds
    property rect startBounds
    property point startPoint
    property alias body: panelBody
    objectName: "floatingDock-" + key
    x: bounds.x; y: bounds.y; width: bounds.width; height: bounds.height
    z: 20 + (group.rank || 0)
    visible: current !== ""
    Theme { id: tones }

    function hit(position) {
        if (!visible || position.x < x || position.x >= x + width || position.y < y || position.y >= y + height) return null
        return tabStrip.hit(position) || {group: key, before: "", marker: Qt.rect(x, y, width, height)}
    }

    function resizeFrom(position, horizontal, vertical) {
        const dx = position.x - startPoint.x, dy = position.y - startPoint.y
        const minWidth = Math.min(230, workspace.width), minHeight = Math.min(300, workspace.height)
        const farX = startBounds.x + startBounds.width, farY = startBounds.y + startBounds.height
        const left = horizontal < 0 ? Math.max(0, Math.min(farX - minWidth, startBounds.x + dx)) : startBounds.x
        const top = vertical < 0 ? Math.max(0, Math.min(farY - minHeight, startBounds.y + dy)) : startBounds.y
        const right = horizontal > 0 ? Math.max(left + minWidth, Math.min(workspace.width, farX + dx)) : farX
        const bottom = vertical > 0 ? Math.max(top + minHeight, Math.min(workspace.height, farY + dy)) : farY
        liveBounds = Qt.rect(left, top, right - left, bottom - top)
    }

    Repeater {
        model: [9, 6, 3]
        Rectangle {
            required property int modelData
            z: -1
            x: -modelData; y: 3 - modelData
            width: frame.width + 2 * modelData; height: frame.height + 2 * modelData
            radius: 6 + modelData
            color: frame.front ? "#0c18477f" : "#0818477f"
        }
    }
    Rectangle {
        id: chrome
        anchors.fill: parent
        color: tones.panel
        radius: 6
        border.color: frame.front ? tones.accentBorder : tones.stroke
        MouseArea {
            anchors.fill: parent
            acceptedButtons: Qt.AllButtons
            onWheel: event => event.accepted = true
        }
        Rectangle {
            id: titleBar
            objectName: "dock-caption-" + frame.key
            x: 1; y: 1; width: parent.width - 2; height: 31
            radius: 5
            color: frame.front ? tones.selected : tones.title
            Mark { id: mark; x: 10; width: 15; height: 15; anchors.verticalCenter: parent.verticalCenter; glyph: frame.workspace.glyphFor(frame.current); ink: frame.front ? tones.accent : tones.muted }
            Text {
                anchors.left: mark.right; anchors.leftMargin: 6; anchors.right: closeButton.left; anchors.rightMargin: 6
                anchors.verticalCenter: parent.verticalCenter
                text: frame.workspace.titleFor(frame.current)
                color: frame.front ? tones.blue : tones.text
                textFormat: Text.PlainText; font.pixelSize: 12; font.weight: Font.DemiBold
                elide: Text.ElideRight
            }
            Item {
                anchors.fill: parent
                anchors.rightMargin: closeButton.width + 4
                DockDrag { workspace: frame.workspace; groupKey: frame.key }
                TapHandler {
                    acceptedButtons: Qt.RightButton
                    onTapped: point => frame.workspace.showPanelMenu(frame.current, parent, point.position.x, point.position.y)
                }
            }
            ActionButton {
                id: closeButton
                objectName: "dock-close-" + frame.key
                anchors.right: parent.right; anchors.rightMargin: 4; anchors.verticalCenter: parent.verticalCenter
                width: 24; height: 24; inset: 2; iconSize: 12; glyph: "close"
                tip: "关闭此浮窗"
                onClicked: frame.workspace.layout.hideGroup(frame.key)
            }
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: tones.stroke }
        }
        DockTabs {
            id: tabStrip
            anchors.top: titleBar.bottom
            x: 1; width: parent.width - 2; height: visible ? 30 : 0
            visible: frame.tabs.length > 1
            workspace: frame.workspace; groupKey: frame.key
        }
        Item {
            id: panelBody
            anchors.fill: parent
            anchors.topMargin: titleBar.y + titleBar.height + tabStrip.height
            anchors.leftMargin: 1; anchors.rightMargin: 1; anchors.bottomMargin: 1
            clip: true
        }
    }
    Repeater {
        model: ["nw", "n", "ne", "e", "se", "s", "sw", "w"]
        MouseArea {
            required property string modelData
            readonly property int horizontal: modelData.includes("w") ? -1 : modelData.includes("e") ? 1 : 0
            readonly property int vertical: modelData.includes("n") ? -1 : modelData.includes("s") ? 1 : 0
            readonly property bool corner: !!horizontal && !!vertical
            readonly property real edge: corner ? 9 : 4
            objectName: "dock-resize-" + frame.key + "-" + modelData
            x: horizontal < 0 ? 0 : horizontal > 0 ? frame.width - width : 9
            y: vertical < 0 ? 0 : vertical > 0 ? frame.height - height : 9
            width: horizontal ? edge : frame.width - 18
            height: vertical ? edge : frame.height - 18
            cursorShape: corner ? (horizontal === vertical ? Qt.SizeFDiagCursor : Qt.SizeBDiagCursor) : horizontal ? Qt.SizeHorCursor : Qt.SizeVerCursor
            preventStealing: true
            onPressed: mouse => {
                frame.workspace.layout.raiseGroup(frame.key)
                frame.startPoint = mapToItem(frame.workspace, mouse.x, mouse.y)
                frame.startBounds = frame.saved
                frame.liveBounds = frame.saved
                frame.resizing = true
            }
            onPositionChanged: mouse => {
                if (pressed) frame.resizeFrom(mapToItem(frame.workspace, mouse.x, mouse.y), horizontal, vertical)
            }
            onReleased: mouse => {
                frame.resizeFrom(mapToItem(frame.workspace, mouse.x, mouse.y), horizontal, vertical)
                frame.workspace.layout.resizeFloating(frame.key, frame.workspace.rectValues(frame.liveBounds))
                frame.resizing = false
            }
            onCanceled: frame.resizing = false
        }
    }
}
