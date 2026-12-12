import QtQml.Models
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

Rectangle {
    id: documents
    required property Workbench backend
    required property var keys
    required property string selectedKey
    required property string displayedKey
    property bool startSelected: false
    property bool showStart: true
    property bool showOpen: false
    property bool dragEnabled: false
    property bool dropTarget: false
    property string listName: "documentTabList"
    readonly property string tabOrder: JSON.stringify(keys)
    readonly property var titles: backend.documentTitles
    readonly property bool overflow: strip.contentWidth > strip.width + 1
    signal openRequested()
    signal startRequested()
    signal documentRequested(string document)
    signal closeRequested(string document, string mode)
    signal tabContextRequested(string document, Item anchor, real x, real y)
    signal dragUpdated(string document, point scenePosition)
    signal dropRequested()
    signal dragCanceled()
    implicitHeight: 31
    color: dropTarget ? tones.selected : tones.title
    Theme { id: tones }

    function isLibrary(key) { return key.startsWith("symbol:") || key.startsWith("footprint:") }
    function glyphFor(key) {
        return key === "preview:3d" ? "cube" : key === "pcb" || key === "preview:2d" || key.startsWith("footprint:") ? "pcb" : "schematic"
    }
    function nameFor(key) {
        if (key === "pcb") return "pcbTab"
        if (key === "sheet:P1") return "schematicTab"
        if (key.startsWith("sheet:")) return "sheetTab-" + key.slice(6)
        if (key.startsWith("preview:")) return "previewTab-" + key.slice(8)
        return "libraryTab-" + key.replace(":", "-")
    }
    function closeNameFor(key) {
        if (key.startsWith("preview:")) return "closePreviewTab-" + key.slice(8)
        if (isLibrary(key)) return "closeLibraryTab-" + key.replace(":", "-")
        return "closeTab-" + key
    }
    function scrollTo(position) {
        strip.contentX = Math.max(0, Math.min(strip.contentWidth - strip.width, position))
    }
    function revealActive() {
        if (startSelected) return
        const index = keys.indexOf(displayedKey)
        const item = index >= 0 ? chips.itemAt(index) : null
        if (!item) return
        if (item.x < strip.contentX) scrollTo(item.x)
        else if (item.x + item.width > strip.contentX + strip.width)
            scrollTo(Math.min(item.x, item.x + item.width - strip.width))
    }

    component DocumentChoice: MenuItem {
        id: choice
        property string documentGlyph: ""
        property bool currentChoice: false
        implicitWidth: 226
        height: visible ? 28 : 0
        leftPadding: 8; rightPadding: 8
        contentItem: RowLayout {
            spacing: 7
            Mark { Layout.preferredWidth: 15; Layout.preferredHeight: 15; glyph: choice.documentGlyph; ink: tones.accent }
            Text {
                text: choice.text; textFormat: Text.PlainText; elide: Text.ElideRight
                color: choice.currentChoice ? tones.accent : tones.text
                font.pixelSize: 12; font.weight: choice.currentChoice ? Font.DemiBold : Font.Normal
                Layout.fillWidth: true
            }
            Rectangle { visible: choice.currentChoice; width: 5; height: 5; radius: 3; color: tones.accent }
        }
        background: Rectangle {
            color: choice.currentChoice ? tones.selected : choice.highlighted ? tones.hover : "transparent"
            radius: 4
        }
    }

    onDisplayedKeyChanged: Qt.callLater(revealActive)
    onTabOrderChanged: Qt.callLater(revealActive)
    onStartSelectedChanged: Qt.callLater(revealActive)
    RowLayout {
        anchors.fill: parent
        spacing: 0
        ActionButton {
            visible: documents.showOpen
            glyph: "open"; tip: "打开工程"; Layout.preferredWidth: 33; Layout.fillHeight: true
            onClicked: documents.openRequested()
        }
        WorkspaceTab {
            visible: documents.showStart && (documents.showOpen || documents.width >= 154)
            objectName: "startTab"
            text: "开始页"; glyph: "brand"; Layout.preferredWidth: 80; Layout.fillHeight: true
            active: documents.startSelected
            onClicked: documents.startRequested()
        }
        Flickable {
            id: strip
            objectName: documents.showOpen ? "sheetTabStrip" : "paneTabStrip-" + documents.displayedKey
            Layout.fillWidth: true; Layout.fillHeight: true; Layout.minimumWidth: 0
            contentWidth: tabs.width; contentHeight: height
            boundsBehavior: Flickable.StopAtBounds
            flickableDirection: Flickable.HorizontalFlick
            acceptedButtons: documents.dragEnabled ? Qt.NoButton : Qt.LeftButton
            clip: true
            onWidthChanged: Qt.callLater(documents.revealActive)
            onContentWidthChanged: Qt.callLater(documents.revealActive)
            WheelHandler {
                target: null
                enabled: documents.overflow
                onWheel: event => documents.scrollTo(strip.contentX - (event.angleDelta.y || event.angleDelta.x))
            }
            Row {
                id: tabs
                height: strip.height
                Repeater {
                    id: chips
                    model: JSON.parse(documents.tabOrder)
                    delegate: WorkspaceTab {
                        id: tab
                        required property string modelData
                        readonly property string fullTitle: documents.titles[modelData] || modelData
                        objectName: documents.nameFor(modelData)
                        text: fullTitle + (active && documents.backend.dirty ? " *" : "")
                        glyph: documents.glyphFor(modelData)
                        height: tabs.height
                        width: Math.min(strip.width, implicitWidth)
                        maxTextWidth: Math.max(0, Math.min(148, strip.width - (closeObjectName ? 55 : 33)))
                        active: !documents.startSelected && modelData === documents.selectedKey
                        displayed: !documents.startSelected && modelData === documents.displayedKey
                        contextEnabled: true
                        closeObjectName: strip.width >= 64 ? documents.closeNameFor(modelData) : ""
                        ToolTip.visible: hovered && !tabDrag.active
                        ToolTip.delay: 550
                        ToolTip.text: fullTitle
                        onClicked: documents.documentRequested(modelData)
                        onDoubleClicked: documents.closeRequested(modelData, "one")
                        onCloseRequested: documents.closeRequested(modelData, "one")
                        onContextRequested: (x, y) => documents.tabContextRequested(modelData, tab, x, y)
                        DragHandler {
                            id: tabDrag
                            enabled: documents.dragEnabled
                            target: null
                            acceptedButtons: Qt.LeftButton
                            grabPermissions: PointerHandler.CanTakeOverFromAnything | PointerHandler.ApprovesTakeOverByAnything
                            onActiveChanged: active ? documents.dragUpdated(tab.modelData, centroid.scenePosition) : documents.dropRequested()
                            onActiveTranslationChanged: if (active) documents.dragUpdated(tab.modelData, centroid.scenePosition)
                            onCanceled: documents.dragCanceled()
                        }
                    }
                }
            }
        }
        ActionButton {
            visible: documents.overflow && documents.width >= 174
            enabled: strip.contentX > 1
            glyph: "tabPrev"; tip: "向左滚动页签"; iconSize: 12; inset: 2
            Layout.preferredWidth: 23; Layout.fillHeight: true
            onClicked: documents.scrollTo(strip.contentX - Math.max(60, strip.width * 0.7))
        }
        ActionButton {
            visible: documents.overflow && documents.width >= 174
            enabled: strip.contentX + strip.width < strip.contentWidth - 1
            glyph: "tabNext"; tip: "向右滚动页签"; iconSize: 12; inset: 2
            Layout.preferredWidth: 23; Layout.fillHeight: true
            onClicked: documents.scrollTo(strip.contentX + Math.max(60, strip.width * 0.7))
        }
        ActionButton {
            id: listButton
            objectName: documents.listName
            visible: documents.keys.length > 0
            glyph: "down"; tip: "查看和关闭页签"; iconSize: 13; inset: 2
            Layout.preferredWidth: 27; Layout.fillHeight: true
            onClicked: listMenu.popup(listButton, listButton.width - listMenu.width, listButton.height)
            Menu {
                id: listMenu
                objectName: "documentTabListMenu"
                MenuItem { objectName: "listCloseTab"; text: "关闭标签"; enabled: documents.displayedKey !== ""; onTriggered: documents.closeRequested(documents.displayedKey, "one") }
                MenuItem { objectName: "listCloseOtherTabs"; text: "关闭其他标签"; enabled: documents.backend.documentLayout.count > 1; onTriggered: documents.closeRequested(documents.displayedKey, "others") }
                MenuItem { objectName: "listCloseAllTabs"; text: "关闭所有标签"; onTriggered: documents.closeRequested(documents.displayedKey, "all") }
                MenuSeparator {}
                DocumentChoice {
                    text: "开始页"; visible: documents.showStart
                    documentGlyph: "brand"; currentChoice: documents.startSelected
                    onTriggered: documents.startRequested()
                }
                Instantiator {
                    model: JSON.parse(documents.tabOrder)
                    delegate: DocumentChoice {
                        required property string modelData
                        text: documents.titles[modelData] || modelData
                        documentGlyph: documents.glyphFor(modelData)
                        currentChoice: !documents.startSelected && modelData === documents.displayedKey
                        onTriggered: documents.documentRequested(modelData)
                    }
                    onObjectAdded: (index, item) => listMenu.insertItem(index + 5, item)
                    onObjectRemoved: (index, item) => listMenu.removeItem(item)
                }
            }
        }
    }
    Rectangle {
        width: parent.width; height: 1; anchors.bottom: parent.bottom
        color: !documents.startSelected && (documents.selectedKey === documents.displayedKey || documents.dropTarget) && documents.displayedKey ? tones.accentBorder : tones.stroke
    }
}
