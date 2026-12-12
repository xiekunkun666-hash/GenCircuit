import QtQuick
import QtQuick.Controls
import GenCircuit 1.0

Item {
    id: preview
    required property Workbench backend
    required property Theme theme
    property string kind: ""
    property string side: "top"
    property string backgroundColor: "#0a0e16"
    property string boardColor: "#16579d"
    property string finish: "gold"
    property bool silkVisible: true
    property bool maskVisible: true
    property real layerGap: 0
    property bool showRulers: true
    property string glError: ""
    readonly property bool in3D: kind === "3d"
    readonly property int rulerSize: showRulers && !in3D ? 19 : 0
    readonly property Item imageSource: in3D ? orbit : face
    readonly property bool canvasFocused: visible && imageSource.activeFocus
    visible: kind !== ""

    function focusView() { imageSource.forceActiveFocus() }
    function fit() { if (in3D) orbit.fit(); else face.fit() }
    function zoom(delta) {
        if (in3D) orbit.wheelZoom(orbit.width / 2, orbit.height / 2, delta)
        else face.wheelZoom(face.width / 2, face.height / 2, delta)
    }
    function flipSide() { side = side === "top" ? "bottom" : "top" }
    function resetAppearance() {
        side = "top"
        backgroundColor = "#0a0e16"
        boardColor = "#16579d"
        finish = "gold"
        silkVisible = true
        maskVisible = true
        layerGap = 0
    }
    function capture(target) {
        const source = imageSource
        const width = Math.min(2160, Math.floor(4096 * source.width / source.height))
        if (!source.grabToImage(result => backend.savePreviewImage(target, result.image),
                                Qt.size(width, Math.max(1, Math.round(width * source.height / source.width))))) {
            backend.previewFailure("没有取得可导出的预览图片")
        }
    }

    Rectangle { anchors.fill: parent; color: preview.backgroundColor }
    Rectangle {
        visible: preview.rulerSize > 0
        width: preview.rulerSize; height: width
        color: preview.theme.title
        Text { anchors.centerIn: parent; text: preview.backend.displayUnit; color: preview.theme.muted; font.pixelSize: 8 }
    }
    ScaleRuler { visible: preview.rulerSize > 0; x: preview.rulerSize; width: parent.width - x; height: preview.rulerSize; viewport: face.rulerViewport }
    ScaleRuler { visible: preview.rulerSize > 0; y: preview.rulerSize; height: parent.height - y; width: preview.rulerSize; vertical: true; viewport: face.rulerViewport }

    component ViewPointer: MouseArea {
        property point previous
        signal dragged(real dx, real dy, bool rotate)
        signal scrolled(real x, real y, real delta)
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton | Qt.MiddleButton | Qt.RightButton
        cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
        onPressed: mouse => { preview.focusView(); previous = Qt.point(mouse.x, mouse.y) }
        onPositionChanged: mouse => {
            if (!pressed) return
            dragged(mouse.x - previous.x, mouse.y - previous.y, Boolean(pressedButtons & Qt.LeftButton))
            previous = Qt.point(mouse.x, mouse.y)
        }
        onWheel: wheel => { scrolled(wheel.x, wheel.y, wheel.angleDelta.y); wheel.accepted = true }
    }
    BoardFace {
        id: face
        objectName: "boardFaceCanvas"
        visible: preview.kind === "2d"
        anchors.fill: parent
        anchors.leftMargin: preview.rulerSize; anchors.topMargin: preview.rulerSize
        workbench: preview.backend
        options: ({side: preview.side, board_color: preview.boardColor, finish: preview.finish, show_silk: preview.silkVisible})
        ViewPointer { onDragged: (dx, dy, rotate) => face.panBy(dx, dy); onScrolled: (x, y, delta) => face.wheelZoom(x, y, delta) }
    }
    BoardOrbit {
        id: orbit
        objectName: "boardOrbitCanvas"
        visible: preview.in3D
        anchors.fill: parent
        workbench: preview.backend
        options: ({board_color: preview.boardColor, finish: preview.finish, show_silk: preview.silkVisible,
                   show_mask: preview.maskVisible, gap: preview.layerGap})
        onRenderFailed: message => {
            preview.glError = "3D 渲染失败：" + message
            preview.backend.previewFailure(preview.glError)
        }
        ViewPointer {
            onDragged: (dx, dy, rotate) => { if (rotate) orbit.orbitBy(dx, dy); else orbit.panBy(dx, dy) }
            onScrolled: (x, y, delta) => orbit.wheelZoom(x, y, delta)
        }
    }
    Text {
        anchors.centerIn: parent
        width: parent.width * 0.8; wrapMode: Text.Wrap
        visible: preview.in3D && preview.glError !== ""
        text: preview.glError; color: "white"; textFormat: Text.PlainText
    }
    Rectangle {
        visible: preview.in3D
        objectName: "orbitToolbar"
        anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 10
        width: buttons.implicitWidth + 8; height: 32
        radius: 3; color: preview.theme.panel; border.color: preview.theme.stroke
        Row {
            id: buttons
            anchors.centerIn: parent
            spacing: 1
            ActionButton { objectName: "orbitNormal"; text: "正常"; active: preview.maskVisible; height: 26; inset: 5; onClicked: preview.maskVisible = true }
            ActionButton { objectName: "orbitCopper"; text: "露铜"; active: !preview.maskVisible; height: 26; inset: 5; onClicked: preview.maskVisible = false }
            Rectangle { width: 1; height: 20; anchors.verticalCenter: parent.verticalCenter; color: preview.theme.stroke }
            Repeater {
                model: [{id: "top", text: "顶"}, {id: "bottom", text: "底"}, {id: "left", text: "左"},
                        {id: "right", text: "右"}, {id: "front", text: "前"}, {id: "back", text: "后"}]
                delegate: ActionButton {
                    required property var modelData
                    objectName: "orbitView-" + modelData.id
                    text: modelData.text; tip: text + "面"; width: 25; height: 26
                    active: orbit.viewName === modelData.id
                    onClicked: { orbit.setView(modelData.id); preview.focusView() }
                }
            }
            Rectangle { width: 1; height: 20; anchors.verticalCenter: parent.verticalCenter; color: preview.theme.stroke }
            ActionButton { glyph: "fit"; tip: "适应全部 (Home)"; width: 27; height: 26; onClicked: orbit.fit() }
            ActionButton { objectName: "orbitReset"; glyph: "rotate"; tip: "恢复默认视角"; width: 27; height: 26; onClicked: orbit.reset() }
        }
    }
}
