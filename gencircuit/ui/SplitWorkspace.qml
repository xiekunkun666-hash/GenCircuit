import QtQuick
import QtQuick.Controls
import GenCircuit 1.0

Item {
    id: workspace
    default property alias content: viewport.data
    property alias previews: previewArea.data
    required property Workbench backend
    required property DesignCanvas design
    required property LibraryCanvas libraryDrawing
    required property bool split
    required property bool showRulers
    readonly property int railHeight: 31
    readonly property string current: backend.documentLayout.active
    property var frames: ({groups: [], grips: []})
    property string dragged: ""
    property point dragPoint
    readonly property string target: dragged ? groupAt(dragPoint) : ""
    signal documentRequested(string document)
    signal canvasRequested(string document, point position, int modifiers, real delta)
    signal closeRequested(string document, string mode)
    signal startRequested()
    signal tabContextRequested(string document, Item anchor, real x, real y)

    property Theme tones: Theme {}

    function frameFor(document) {
        if (!document) return null
        if (!split) return document === current ? Qt.rect(0, 0, width, height) : null
        const group = frames.groups.find(bounds => bounds.current === document)
        if (!group) return null
        const offset = Math.min(railHeight, group.height)
        return Qt.rect(group.x, group.y + offset, group.width, group.height - offset)
    }
    function refresh() {
        frames = split && backend ? backend.documentLayout.frames(width, height) : {groups: [], grips: []}
    }
    function groupAt(position) {
        const group = frames.groups.find(bounds => position.x >= bounds.x && position.x < bounds.x + bounds.width &&
                                                  position.y >= bounds.y && position.y < bounds.y + bounds.height)
        return group ? group.current : ""
    }
    function dragTo(document, scenePosition) {
        dragPoint = mapFromItem(null, scenePosition.x, scenePosition.y)
        dragged = document
    }
    function drop() {
        const source = dragged
        const destination = target
        dragged = ""
        if (source && destination && backend.documentLayout.moveTab(source, destination)) documentRequested(source)
    }
    onSplitChanged: { dragged = ""; refresh() }
    onWidthChanged: refresh()
    onHeightChanged: refresh()
    Component.onCompleted: refresh()

    property Connections layoutEvents: Connections {
        target: workspace.backend.documentLayout
        function onChanged() { workspace.refresh() }
    }

    property Item paneLayer: Item {
        parent: workspace
        anchors.fill: parent
        visible: workspace.split
        Repeater {
            model: workspace.frames.groups.length
            delegate: Item {
                id: pane
                required property int index
                readonly property var group: workspace.frames.groups[index] || {}
                readonly property string document: group.current || ""
                readonly property bool active: document === workspace.current
                readonly property bool previewDocument: document.startsWith("preview:")
                readonly property bool libraryDocument: document.startsWith("symbol:") || document.startsWith("footprint:")
                objectName: "splitPane-" + document
                x: group.x || 0; y: group.y || 0; width: group.width || 0; height: group.height || 0
                clip: true

                DocumentTabs {
                    id: rail
                    width: parent.width; height: Math.min(workspace.railHeight, parent.height)
                    backend: workspace.backend
                    keys: pane.group.tabs || []
                    selectedKey: workspace.current
                    displayedKey: pane.document
                    showStart: pane.index === 0
                    dragEnabled: true
                    dropTarget: workspace.target === pane.document
                    listName: "paneTabs-" + pane.document
                    onStartRequested: workspace.startRequested()
                    onDocumentRequested: document => workspace.documentRequested(document)
                    onCloseRequested: (document, mode) => workspace.closeRequested(document, mode)
                    onTabContextRequested: (document, anchor, x, y) => workspace.tabContextRequested(document, anchor, x, y)
                    onDragUpdated: (document, position) => workspace.dragTo(document, position)
                    onDropRequested: workspace.drop()
                    onDragCanceled: workspace.dragged = ""
                }

                Rectangle {
                    id: reference
                    readonly property var ruler: drawing.item ? drawing.item.rulerViewport : ({})
                    function sendPointer(x, y, modifiers, delta) {
                        if (!ruler.scale) { workspace.documentRequested(pane.document); return }
                        const position = Qt.point((x - ruler.x) / ruler.scale / (ruler.xDirection || 1), (y - ruler.y) / ruler.scale)
                        workspace.canvasRequested(pane.document, position, modifiers, delta)
                    }
                    anchors.fill: parent; anchors.topMargin: rail.height
                    visible: !pane.active && !pane.previewDocument
                    color: pane.document === "pcb" || pane.document.startsWith("footprint:") ? "#181f2d" : "#fcfdff"
                    Rectangle {
                        visible: workspace.showRulers
                        width: 19; height: 19; color: workspace.tones.title
                        Text { anchors.centerIn: parent; font.pixelSize: 8; color: workspace.tones.muted; text: reference.ruler.unit || "" }
                    }
                    ScaleRuler {
                        visible: workspace.showRulers
                        x: 19; width: Math.max(0, parent.width - x); height: 19
                        viewport: reference.ruler
                    }
                    ScaleRuler {
                        visible: workspace.showRulers
                        y: 19; width: 19; height: Math.max(0, parent.height - y)
                        vertical: true; viewport: reference.ruler
                    }
                    Loader {
                        id: drawing
                        anchors.fill: parent
                        anchors.leftMargin: workspace.showRulers ? 19 : 0
                        anchors.topMargin: workspace.showRulers ? 19 : 0
                        active: !pane.previewDocument
                        sourceComponent: pane.libraryDocument ? libraryReference : designReference
                        Component {
                            id: designReference
                            ReferenceCanvas {
                                id: mirror
                                objectName: "referenceCanvas-" + pane.document
                                source: workspace.design
                                document: pane.document
                                Connections {
                                    target: workspace.backend
                                    function onDocumentChanged() { mirror.redraw() }
                                    function onSettingsChanged() { mirror.redraw() }
                                }
                            }
                        }
                        Component {
                            id: libraryReference
                            LibraryReferenceCanvas {
                                id: mirror
                                objectName: "referenceCanvas-" + pane.document
                                source: workspace.libraryDrawing
                                document: pane.document
                                Connections {
                                    target: workspace.backend.libraryEditor
                                    function onChanged() { mirror.redraw() }
                                }
                            }
                        }
                    }
                    MouseArea {
                        anchors.fill: drawing
                        onClicked: mouse => reference.sendPointer(mouse.x, mouse.y, mouse.modifiers, 0)
                        onWheel: event => {
                            if (event.angleDelta.y) reference.sendPointer(event.x, event.y, 0, event.angleDelta.y)
                        }
                    }
                }
            }
        }
        Repeater {
            model: workspace.frames.grips.length
            delegate: PaneGrip {
                required property int index
                readonly property var boundary: workspace.frames.grips[index] || {}
                objectName: "workspaceGrip-" + (boundary.path || "root")
                x: boundary.x || 0; y: boundary.y || 0; width: boundary.width || 0; height: boundary.height || 0
                vertical: boundary.vertical !== false
                property real startRatio: 0.5
                property real startSpan: 1
                onStarted: { startRatio = boundary.ratio; startSpan = Math.max(1, boundary.span) }
                onMoved: delta => workspace.backend.documentLayout.setRatio(boundary.path, Math.max(0.001, Math.min(0.999, startRatio + delta / startSpan)))
            }
        }
    }

    property Item activeView: Item {
        id: viewport
        parent: workspace
        readonly property var frame: workspace.frameFor(workspace.current)
        x: frame ? frame.x : 0
        y: frame ? frame.y : 0
        width: frame ? frame.width : workspace.width
        height: frame ? frame.height : workspace.height
        z: 1
        clip: true
    }

    property Item previewLayer: Item {
        id: previewArea
        parent: workspace
        anchors.fill: parent
        z: 2
    }
}
