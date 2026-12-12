import QtQml.Models
import QtQuick
import QtQuick.Controls
import GenCircuit 1.0

Item {
    id: preview
    required property Workbench backend
    required property Theme theme
    required property string kind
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
    readonly property Item imageSource: drawing.item
    readonly property bool canvasFocused: visible && imageSource !== null && imageSource.activeFocus
    readonly property bool compactToolbar: width < buttons.implicitWidth + 20
    readonly property var directions: [{id: "top", text: "顶"}, {id: "bottom", text: "底"}, {id: "left", text: "左"},
                                       {id: "right", text: "右"}, {id: "front", text: "前"}, {id: "back", text: "后"}]
    signal activationRequested()
    clip: true

    function focusView() { if (imageSource) imageSource.forceActiveFocus() }
    function activate() { activationRequested(); focusView() }
    function fit() { if (imageSource) imageSource.fit() }
    function zoom(delta) {
        if (imageSource) imageSource.wheelZoom(imageSource.width / 2, imageSource.height / 2, delta)
    }
    function viewFrom(direction) { activate(); imageSource.setView(direction) }
    function setMask(show) { activate(); maskVisible = show }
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
        const width = source && source.height > 0 ? Math.min(2160, Math.floor(4096 * source.width / source.height)) : 0
        if (width < 1 || !source.grabToImage(result => backend.savePreviewImage(target, result.image),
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
    ScaleRuler { visible: preview.rulerSize > 0; x: preview.rulerSize; width: Math.max(0, parent.width - x); height: preview.rulerSize; viewport: !preview.in3D && preview.imageSource ? preview.imageSource.rulerViewport : ({}) }
    ScaleRuler { visible: preview.rulerSize > 0; y: preview.rulerSize; height: Math.max(0, parent.height - y); width: preview.rulerSize; vertical: true; viewport: !preview.in3D && preview.imageSource ? preview.imageSource.rulerViewport : ({}) }

    component ViewPointer: MouseArea {
        property point previous
        signal dragged(real dx, real dy, bool rotate)
        signal scrolled(real x, real y, real delta)
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton | Qt.MiddleButton | Qt.RightButton
        cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
        onPressed: mouse => { previous = mapToItem(null, mouse.x, mouse.y); preview.activate() }
        onPositionChanged: mouse => {
            if (!pressed) return
            const position = mapToItem(null, mouse.x, mouse.y)
            dragged(position.x - previous.x, position.y - previous.y, Boolean(pressedButtons & Qt.LeftButton))
            previous = position
        }
        onWheel: wheel => { preview.activate(); scrolled(wheel.x, wheel.y, wheel.angleDelta.y); wheel.accepted = true }
    }
    Loader {
        id: drawing
        anchors.fill: parent
        anchors.leftMargin: preview.rulerSize; anchors.topMargin: preview.rulerSize
        sourceComponent: preview.in3D ? orbitDrawing : faceDrawing
        Component {
            id: faceDrawing
            BoardFace {
                id: face
                objectName: "boardFaceCanvas"
                workbench: preview.backend
                options: ({side: preview.side, board_color: preview.boardColor, finish: preview.finish, show_silk: preview.silkVisible})
                ViewPointer { onDragged: (dx, dy, rotate) => face.panBy(dx, dy); onScrolled: (x, y, delta) => face.wheelZoom(x, y, delta) }
            }
        }
        Component {
            id: orbitDrawing
            BoardOrbit {
                id: orbit
                objectName: "boardOrbitCanvas"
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
        }
    }
    Text {
        anchors.centerIn: parent
        width: parent.width * 0.8; wrapMode: Text.Wrap
        visible: preview.in3D && preview.glError !== ""
        text: preview.glError; color: "white"; textFormat: Text.PlainText
    }
    Rectangle {
        visible: preview.in3D && !preview.compactToolbar
        objectName: "orbitToolbar"
        anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 10
        width: buttons.implicitWidth + 8; height: 32
        radius: 3; color: preview.theme.panel; border.color: preview.theme.stroke
        Row {
            id: buttons
            anchors.centerIn: parent
            spacing: 1
            ActionButton { objectName: "orbitNormal"; text: "正常"; active: preview.maskVisible; height: 26; inset: 5; onClicked: preview.setMask(true) }
            ActionButton { objectName: "orbitCopper"; text: "露铜"; active: !preview.maskVisible; height: 26; inset: 5; onClicked: preview.setMask(false) }
            Rectangle { width: 1; height: 20; anchors.verticalCenter: parent.verticalCenter; color: preview.theme.stroke }
            Repeater {
                model: preview.directions
                delegate: ActionButton {
                    required property var modelData
                    objectName: "orbitView-" + modelData.id
                    text: modelData.text; tip: text + "面"; width: 25; height: 26
                    active: preview.in3D && preview.imageSource !== null && preview.imageSource.viewName === modelData.id
                    onClicked: preview.viewFrom(modelData.id)
                }
            }
            Rectangle { width: 1; height: 20; anchors.verticalCenter: parent.verticalCenter; color: preview.theme.stroke }
            ActionButton { glyph: "fit"; tip: "适应全部 (Home)"; width: 27; height: 26; onClicked: { preview.activate(); preview.fit() } }
            ActionButton { objectName: "orbitReset"; glyph: "rotate"; tip: "恢复默认视角"; width: 27; height: 26; onClicked: preview.viewFrom("iso") }
        }
    }
    ActionButton {
        id: compactViews
        objectName: "orbitCompactViews"
        visible: preview.in3D && preview.compactToolbar
        anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 6
        glyph: "cube"; tip: "3D 视角"; width: 30; height: 28; iconSize: 16; outlined: true
        background: Rectangle { color: compactViews.hovered ? preview.theme.hover : preview.theme.panel; border.color: preview.theme.stroke; radius: 4 }
        onClicked: viewsMenu.popup(compactViews, compactViews.width - viewsMenu.width, compactViews.height)
        Menu {
            id: viewsMenu
            MenuItem { text: "显示阻焊"; checkable: true; checked: preview.maskVisible; onTriggered: preview.setMask(!preview.maskVisible) }
            MenuSeparator {}
            Instantiator {
                model: preview.directions
                delegate: MenuItem {
                    required property var modelData
                    text: modelData.text + "面"
                    checkable: true
                    checked: preview.in3D && preview.imageSource !== null && preview.imageSource.viewName === modelData.id
                    onTriggered: preview.viewFrom(modelData.id)
                }
                onObjectAdded: (index, item) => viewsMenu.insertItem(index + 2, item)
                onObjectRemoved: (index, item) => viewsMenu.removeItem(item)
            }
            MenuSeparator {}
            MenuItem { text: "适应全部"; onTriggered: { preview.activate(); preview.fit() } }
            MenuItem { text: "恢复默认视角"; onTriggered: preview.viewFrom("iso") }
        }
    }
}
