import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

Rectangle {
    id: documents
    required property Workbench backend
    readonly property bool boardMode: backend.mode === "pcb"
    readonly property LibraryEditor libraryEditor: backend.libraryEditor
    property bool startSelected: false
    property string activePreview: ""
    property var previewTabs: []
    signal openRequested()
    signal startRequested()
    signal boardRequested()
    signal sheetRequested(string sheet)
    signal libraryRequested(string kind, string identity)
    signal closeLibraryRequested(string kind, string identity)
    signal previewRequested(string kind)
    signal closePreviewRequested(string kind)
    implicitHeight: 31
    color: tones.title
    Theme { id: tones }

    function revealActive() {
        if (startSelected) return
        if (activePreview) {
            for (let index = 0; index < previews.count; ++index) {
                const tab = previews.itemAt(index)
                if (tab && tab.modelData === activePreview) bringIntoView(tab)
            }
            return
        }
        if (libraryEditor.visible) {
            for (let index = 0; index < libraryTabs.count; ++index) {
                const tab = libraryTabs.itemAt(index)
                if (tab && tab.active) bringIntoView(tab)
            }
            return
        }
        if (boardMode) return
        for (let index = 0; index < pageTabs.count; ++index) {
            const tab = pageTabs.itemAt(index)
            if (!tab || !tab.active) continue
            bringIntoView(tab)
            return
        }
    }

    onActivePreviewChanged: Qt.callLater(revealActive)
    function bringIntoView(tab) {
        if (tab.x < strip.contentX) strip.contentX = tab.x
        else if (tab.x + tab.width > strip.contentX + strip.width)
            strip.contentX = Math.min(tab.x, tab.x + tab.width - strip.width)
    }

    Connections {
        target: documents.backend
        function onSettingsChanged() { Qt.callLater(documents.revealActive) }
        function onDocumentChanged() { Qt.callLater(documents.revealActive) }
    }
    Connections {
        target: documents.libraryEditor
        function onChanged() { Qt.callLater(documents.revealActive) }
    }
    RowLayout {
        anchors.fill: parent
        spacing: 0
        ActionButton { glyph: "open"; tip: "打开工程"; implicitWidth: 34; Layout.fillHeight: true; onClicked: documents.openRequested() }
        WorkspaceTab { objectName: "startTab"; text: "开始页"; glyph: "brand"; Layout.preferredWidth: 86; active: documents.startSelected; onClicked: documents.startRequested() }
        WorkspaceTab { objectName: "pcbTab"; visible: documents.backend.hasProject; text: "PCB1" + (active && documents.backend.dirty ? " *" : ""); glyph: "pcb"; Layout.preferredWidth: 122; active: !documents.startSelected && documents.boardMode && !documents.libraryEditor.visible && !documents.activePreview; onClicked: documents.boardRequested() }
        Flickable {
            id: strip
            objectName: "sheetTabStrip"
            Layout.fillWidth: true; Layout.fillHeight: true; Layout.minimumWidth: 90
            contentWidth: tabs.width; contentHeight: height
            boundsBehavior: Flickable.StopAtBounds
            flickableDirection: Flickable.HorizontalFlick
            clip: true
            ScrollBar.horizontal: ScrollBar { policy: ScrollBar.AsNeeded; height: 5 }
            onWidthChanged: Qt.callLater(documents.revealActive)
            WheelHandler {
                target: null
                enabled: strip.contentWidth > strip.width
                onWheel: event => {
                    const amount = event.angleDelta.y || event.angleDelta.x
                    strip.contentX = Math.max(0, Math.min(strip.contentWidth - strip.width, strip.contentX - amount))
                }
            }
            Row {
                id: tabs
                height: strip.height
                Repeater {
                    id: pageTabs
                    model: documents.backend.hasProject ? documents.backend.sheetRows : []
                    delegate: WorkspaceTab {
                        id: tab
                        required property var modelData
                        readonly property string fullTitle: modelData.id === modelData.name ? modelData.name : modelData.id + " · " + modelData.name
                        objectName: modelData.id === "P1" ? "schematicTab" : "sheetTab-" + modelData.id
                        text: fullTitle + (active && documents.backend.dirty ? " *" : "")
                        glyph: "schematic"
                        maxTextWidth: 138
                        active: !documents.startSelected && !documents.boardMode && !documents.libraryEditor.visible && !documents.activePreview && modelData.id === documents.backend.currentSheet
                        width: Math.min(180, Math.max(95, implicitWidth))
                        height: tabs.height
                        ToolTip.visible: hovered
                        ToolTip.delay: 500
                        ToolTip.text: fullTitle
                        onClicked: documents.sheetRequested(modelData.id)
                    }
                }
                Repeater {
                    id: libraryTabs
                    model: documents.libraryEditor.tabs
                    delegate: Row {
                        id: libraryTab
                        required property var modelData
                        readonly property bool active: !documents.startSelected && documents.libraryEditor.kind === modelData.kind && documents.libraryEditor.identity === modelData.id
                        height: tabs.height
                        WorkspaceTab {
                            objectName: "libraryTab-" + libraryTab.modelData.kind + "-" + libraryTab.modelData.id
                            text: libraryTab.modelData.name + (active && documents.backend.dirty ? " *" : "")
                            glyph: libraryTab.modelData.kind === "symbol" ? "schematic" : "pcb"
                            height: parent.height; maxTextWidth: 128
                            active: libraryTab.active
                            ToolTip.visible: hovered; ToolTip.delay: 500
                            ToolTip.text: libraryTab.modelData.label + " · " + libraryTab.modelData.name
                            onClicked: documents.libraryRequested(libraryTab.modelData.kind, libraryTab.modelData.id)
                        }
                        ActionButton {
                            objectName: "closeLibraryTab-" + libraryTab.modelData.kind + "-" + libraryTab.modelData.id
                            width: 20; height: parent.height; inset: 1; iconSize: 11; glyph: "close"; tip: "关闭此编辑页"
                            onClicked: documents.closeLibraryRequested(libraryTab.modelData.kind, libraryTab.modelData.id)
                        }
                    }
                }
                Repeater {
                    id: previews
                    model: documents.previewTabs
                    delegate: Row {
                        id: previewTab
                        required property string modelData
                        height: tabs.height
                        WorkspaceTab {
                            objectName: "previewTab-" + previewTab.modelData
                            text: previewTab.modelData.toUpperCase() + " 预览"
                            glyph: previewTab.modelData === "3d" ? "cube" : "pcb"
                            height: parent.height
                            active: !documents.startSelected && documents.activePreview === previewTab.modelData
                            onClicked: documents.previewRequested(previewTab.modelData)
                        }
                        ActionButton {
                            objectName: "closePreviewTab-" + previewTab.modelData
                            glyph: "close"; tip: "关闭预览"
                            width: 20; height: parent.height; inset: 1; iconSize: 11
                            onClicked: documents.closePreviewRequested(previewTab.modelData)
                        }
                    }
                }
            }
        }
        Text {
            Layout.preferredWidth: Math.min(implicitWidth + 12, 146)
            Layout.maximumWidth: documents.width < 440 ? 0 : 146
            Layout.fillHeight: true
            visible: documents.width >= 440
            rightPadding: 7
            horizontalAlignment: Text.AlignRight; verticalAlignment: Text.AlignVCenter
            text: documents.startSelected ? "本地工作区" : documents.activePreview ? "PCB1 · " + documents.activePreview.toUpperCase() + " 预览" :
                 documents.libraryEditor.visible ? (documents.libraryEditor.kind === "symbol" ? "符号编辑器" : "封装编辑器") :
                documents.boardMode ? documents.backend.counts.copper + " 层铜板 · " + documents.backend.counts.size :
                documents.backend.counts.sheets + " 图页 · " + documents.backend.counts.nets + " 个网络"
            elide: Text.ElideRight; color: tones.muted; font.pixelSize: 11
        }
    }
    Rectangle { width: parent.width; height: 1; anchors.bottom: parent.bottom; color: tones.stroke }
}
