import QtQml.Models
import QtQuick
import QtQuick.Controls
import GenCircuit 1.0

Rectangle {
    id: toolbar
    required property Workbench backend
    required property DesignCanvas design
    readonly property bool boardMode: backend.mode === "pcb"
    readonly property var commands: {
        const order = backend.toolbarOrders[backend.mode]
        return order ? backend.toolbarItems(backend.mode) : []
    }
    readonly property var layout: arrange(commands, width)
    property bool showRulers: true
    property bool filtering: false
    property bool edgeReference: false
    property bool centerReference: false
    signal newRequested()
    signal newSheetRequested()
    signal newLibraryRequested(string kind)
    signal openRequested()
    signal saveRequested()
    signal findRequested()
    signal similarRequested()
    signal filterRequested()
    signal toolRequested(string name)
    signal selectionRequested(string mode)
    signal imageRequested()
    signal tableRequested()
    signal syncRequested()
    signal checkRequested()
    signal exportRequested(string kind)
    signal rulersRequested()
    signal rulesRequested()
    signal poursRequested()
    signal previewRequested(string kind)
    signal settingsRequested()
    signal layoutRequested(bool alignment, string mode)
    signal referenceChanged(bool center, bool enabled)
    implicitHeight: 42
    color: tones.panelTop
    clip: true
    Theme { id: tones }

    function isChoice(key) { return ["gridChoice", "unitChoice", "routeAngle"].includes(key) }
    function metrics(key, density) {
        switch (key) {
        case "space": return 0
        case "divider": return [13, 10, boardMode ? 3 : 4][density]
        case "gridChoice": return [74, 61, 44][density]
        case "unitChoice": return [58, 52, 38][density]
        case "routeAngle": return [81, 68, 40][density]
        case "pcbPreviewButton": return [52, 44, 32][density]
        case "tool-power": return [42, 36, 31][density]
        case "checkButton": return [45, 39, boardMode ? 30 : 33][density]
        case "gerberButton": return [79, 65, 22][density]
        case "cplButton": return [62, 52, 22][density]
        case "pdfButton": return [62, 55, 45][density]
        case "bomButton": return [66, 58, 22][density]
        default: return [30, 26, 17][density]
        }
    }
    function arrange(items, extent) {
        const available = Math.max(0, extent - 52)
        let density = 0, total = 0
        for (; density <= 2; ++density) {
            total = items.reduce((sum, item) => sum + metrics(item.key, density), 0)
            if (total <= available || density === 2) break
        }
        const ending = total <= available ? available : Math.max(0, available - 33)
        let widthUsed = 0, end = items.length
        for (let index = 0; index < items.length; ++index) {
            const span = metrics(items[index].key, density)
            if (widthUsed + span > ending) { end = index; break }
            widthUsed += span
        }
        const hasOverflow = end < items.length
        while (end > 0 && ["space", "divider"].includes(items[end - 1].key)) {
            --end
            widthUsed -= metrics(items[end].key, density)
        }
        const visible = items.slice(0, end).map(item => ({key: item.key, glyph: item.glyph, label: item.label, shortcut: item.shortcut,
            span: item.key === "space" ? Math.max(9, ending - widthUsed) : metrics(item.key, density)}))
        if (!hasOverflow) {
            const nominalWidth = visible.reduce((sum, item) => sum + item.span, 0)
            if (nominalWidth > available) {
                const space = visible.find(item => item.key === "space")
                if (space) space.span = Math.max(0, space.span - (nominalWidth - available))
            }
        }
        return {visible: visible, hidden: items.slice(end).filter(item => item.key !== "divider" && item.key !== "space"), density: density, compact: density === 2}
    }
    function titleFor(key) {
        switch (key) {
        case "pcbPreviewButton": return layout.compact ? "2D▾" : "2D ▾"
        case "tool-power": return "▾"
        case "checkButton": return boardMode ? "DRC" : "ERC"
        case "pdfButton": return "PDF"
        case "gerberButton": return layout.compact ? "" : "Gerber"
        case "cplButton": return layout.compact ? "" : "坐标"
        case "bomButton": return layout.compact ? "" : "BOM"
        default: return ""
        }
    }
    function allowed(key) {
        switch (key) {
        case "editUndo": return backend.canUndo
        case "editRedo": return backend.canRedo
        case "arrayButton": return backend.canArray
        case "editCopy": return backend.canCopy
        case "editCut": return backend.canCut
        case "editPaste": return design.tableTool.cellMode ? design.tableTool.canPaste : backend.canPaste
        case "zoomSelection": return backend.selectionCount > 0
        case "flipButton": return backend.canFlip
        case "alignButton": return backend.layoutCount > 0
        case "distributeButton": return backend.layoutCount > 1 || backend.canArray
        default: return true
        }
    }
    function active(key) {
        switch (key) {
        case "arrayButton": return backend.activeTool === "array"
        case "filterButton": return filtering
        case "rulerButton": return showRulers
        case "gridButton": return backend.showGrid
        case "flipBoardViewButton": return backend.boardFlipped
        case "zoomArea": return backend.selectionMode === "zoom"
        default: return key === "tool-" + backend.activeTool
        }
    }
    function choices(key) {
        if (key === "unitChoice") return ["mm", "mil"]
        if (key === "routeAngle") return layout.compact ? ["45°", "90°", "任意"] : ["线条 45°", "线条 90°", "任意角度"]
        return backend.gridChoices
    }
    function choiceIndex(key) {
        if (key === "unitChoice") return backend.displayUnit === "mil" ? 1 : 0
        if (key === "routeAngle") return backend.angleChoice
        return backend.gridChoice
    }
    function setChoice(key, index) {
        if (key === "unitChoice") backend.setDisplayUnit(choices(key)[index])
        else if (key === "routeAngle") backend.setAngleChoice(index)
        else backend.setGridChoice(index)
        design.forceActiveFocus()
    }
    function run(key, anchor) {
        switch (key) {
        case "fileNew": createMenu.popup(anchor, 0, anchor.height + 4); break
        case "fileOpen": openRequested(); break
        case "fileSave": saveRequested(); break
        case "editUndo": backend.undo(); break
        case "editRedo": backend.redo(); break
        case "arrayButton": toolRequested("array"); break
        case "similarButton": similarRequested(); break
        case "editCopy": if (design.tableTool.cellMode) design.tableTool.copy(false); else backend.copySelection(); design.forceActiveFocus(); break
        case "editCut": if (design.tableTool.cellMode) design.tableTool.copy(true); else backend.cutSelection(); design.forceActiveFocus(); break
        case "editPaste": design.paste(); design.forceActiveFocus(); break
        case "selectAllButton": design.selectAll(); design.forceActiveFocus(); break
        case "filterButton": filterRequested(); break
        case "findButton": findRequested(); break
        case "pcbPreviewButton": previewMenu.popup(anchor, 0, anchor.height + 4); break
        case "zoomIn": design.zoom(120); break
        case "zoomOut": design.zoom(-120); break
        case "zoomFit": backend.fit(); break
        case "zoomSelection": design.fitSelection(); break
        case "zoomArea": selectionRequested("zoom"); break
        case "flipBoardViewButton": backend.flipBoardView(); design.forceActiveFocus(); break
        case "rulerButton": rulersRequested(); break
        case "gridButton": backend.toggleGrid(); break
        case "tool-graphic-image": imageRequested(); break
        case "tool-table": tableRequested(); break
        case "tool-power": powerMenu.popup(anchor, 0, anchor.height + 4); break
        case "tool-via": design.forceActiveFocus(); design.insertVia(); break
        case "syncButton": syncRequested(); break
        case "checkButton": checkRequested(); break
        case "rotateButton": backend.rotate(); break
        case "flipButton": backend.flipSelected(); break
        case "alignButton": alignMenu.popup(anchor, 0, anchor.height + 4); break
        case "distributeButton": distributeMenu.popup(anchor, 0, anchor.height + 4); break
        case "toolbarRules": rulesRequested(); break
        case "toolbarPours": poursRequested(); break
        case "gerberButton": exportRequested("gerber"); break
        case "cplButton": exportRequested("cpl"); break
        case "pdfButton": exportRequested("pdf"); break
        case "bomButton": exportRequested("bom"); break
        default:
            if (key.startsWith("tool-")) toolRequested(key.slice(5))
            else if (isChoice(key)) {
                choiceMenu.key = key
                choiceMenu.popup(anchor, 0, anchor.height + 4)
            }
        }
    }

    Row {
        x: 8
        anchors.verticalCenter: parent.verticalCenter
        height: 32
        Repeater {
            model: toolbar.layout.visible
            delegate: Item {
                id: cell
                required property var modelData
                readonly property string key: modelData.key
                readonly property bool button: key !== "divider" && key !== "space" && !toolbar.isChoice(key)
                width: modelData.span
                height: 32
                Rectangle {
                    visible: cell.key === "divider" || (cell.key === "space" && cell.width > 10)
                    x: cell.key === "space" ? cell.width - 6 : Math.floor((cell.width - 1) / 2)
                    anchors.verticalCenter: parent.verticalCenter
                    width: 1; height: 23; color: tones.stroke
                }
                Loader {
                    active: cell.button || toolbar.isChoice(cell.key)
                    anchors.fill: parent
                    anchors.margins: toolbar.layout.compact ? 0 : 1
                    sourceComponent: cell.button ? tool : choice
                    Component {
                        id: tool
                        ActionButton {
                            id: commandButton
                            objectName: cell.key
                            glyph: ["checkButton", "pcbPreviewButton"].includes(cell.key) ? "" : cell.modelData.glyph
                            text: toolbar.titleFor(cell.key)
                            tip: cell.modelData.label + (cell.modelData.shortcut ? "  ·  " + cell.modelData.shortcut : "")
                            enabled: toolbar.allowed(cell.key)
                            active: toolbar.active(cell.key)
                            inset: 2
                            iconSize: [18, 17, 15][toolbar.layout.density]
                            onClicked: toolbar.run(cell.key, commandButton)
                        }
                    }
                    Component {
                        id: choice
                        ComboBox {
                            id: input
                            objectName: cell.key
                            Accessible.name: cell.modelData.label
                            model: toolbar.choices(cell.key)
                            currentIndex: toolbar.choiceIndex(cell.key)
                            padding: 0
                            leftPadding: toolbar.layout.compact ? 5 : 7
                            rightPadding: toolbar.layout.compact ? 12 : 15
                            font.pixelSize: 11
                            contentItem: Text {
                                text: input.displayText; font: input.font; color: tones.text
                                verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight
                            }
                            background: Rectangle {
                                anchors.fill: parent; anchors.margins: 2
                                radius: 5
                                border.color: input.hovered || input.pressed ? tones.accentBorder : tones.stroke
                                color: input.pressed ? tones.selected : tones.panel
                            }
                            indicator: Mark {
                                glyph: "down"; ink: tones.muted; width: 11; height: 11
                                x: input.width - width - (toolbar.layout.compact ? 3 : 5); anchors.verticalCenter: parent.verticalCenter
                            }
                            popup.y: height + 4
                            onActivated: index => toolbar.setChoice(cell.key, index)
                        }
                    }
                }
            }
        }
    }
    ActionButton {
        id: settingsButton
        objectName: "toolbarSettingsButton"
        width: 30; height: 30; iconSize: 18; inset: 2
        anchors.right: parent.right; anchors.rightMargin: 7; anchors.verticalCenter: parent.verticalCenter
        glyph: "settings"; tip: "设置顶部工具栏"; onClicked: toolbar.settingsRequested()
    }
    Rectangle { anchors.right: settingsButton.left; anchors.rightMargin: 4; anchors.verticalCenter: parent.verticalCenter; width: 1; height: 23; color: tones.stroke }
    ActionButton {
        id: overflowButton
        objectName: "toolbarOverflow"
        visible: toolbar.layout.hidden.length > 0
        width: 29; height: 30; iconSize: 17; inset: 2
        anchors.right: settingsButton.left; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter
        glyph: "more"; tip: "更多工具"; onClicked: overflowMenu.popup(overflowButton, 0, overflowButton.height + 4)
    }
    Menu {
        id: createMenu
        MenuItem { text: "新建工程"; onTriggered: toolbar.newRequested() }
        MenuItem { text: "新建图页…"; objectName: "toolbarNewSheet"; onTriggered: toolbar.newSheetRequested() }
        MenuSeparator {}
        MenuItem { text: "符号…"; objectName: "toolbarNewSymbol"; onTriggered: toolbar.newLibraryRequested("symbol") }
        MenuItem { text: "封装…"; objectName: "toolbarNewFootprint"; onTriggered: toolbar.newLibraryRequested("footprint") }
        MenuItem { text: "器件…"; objectName: "toolbarNewDevice"; onTriggered: toolbar.newLibraryRequested("device") }
    }
    Menu {
        id: previewMenu
        MenuItem { objectName: "toolbarPreview2D"; text: "2D 预览"; onTriggered: toolbar.previewRequested("2d") }
        MenuItem { objectName: "toolbarPreview3D"; text: "3D 预览"; onTriggered: toolbar.previewRequested("3d") }
    }
    PowerMenu {
        id: powerMenu
        styles: toolbar.backend.powerStyles
        prefix: "toolbarPower-"
        onPicked: style => { toolbar.backend.setPowerStyle(style); toolbar.toolRequested("power") }
    }
    LayoutToolsMenu {
        id: alignMenu
        backend: toolbar.backend; alignment: true
        edgeReference: toolbar.edgeReference; centerReference: toolbar.centerReference
        onReferenceChanged: (center, enabled) => toolbar.referenceChanged(center, enabled)
        onRequested: mode => toolbar.layoutRequested(true, mode)
    }
    LayoutToolsMenu {
        id: distributeMenu
        backend: toolbar.backend; alignment: false
        onRequested: mode => toolbar.layoutRequested(false, mode)
    }
    Menu {
        id: overflowMenu
        Instantiator {
            model: toolbar.layout.hidden
            delegate: MenuItem {
                required property var modelData
                objectName: "overflow-" + modelData.key
                text: modelData.label
                enabled: toolbar.allowed(modelData.key)
                onTriggered: { const key = modelData.key; Qt.callLater(() => toolbar.run(key, overflowButton)) }
            }
            onObjectAdded: (index, item) => overflowMenu.insertItem(index, item)
            onObjectRemoved: (index, item) => overflowMenu.removeItem(item)
        }
    }
    Menu {
        id: choiceMenu
        property string key: "gridChoice"
        Instantiator {
            model: toolbar.choices(choiceMenu.key)
            delegate: MenuItem {
                required property int index
                required property string modelData
                text: modelData
                checkable: true
                checked: index === toolbar.choiceIndex(choiceMenu.key)
                onTriggered: toolbar.setChoice(choiceMenu.key, index)
            }
            onObjectAdded: (index, item) => choiceMenu.insertItem(index, item)
            onObjectRemoved: (index, item) => choiceMenu.removeItem(item)
        }
    }
    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: tones.stroke }
}
