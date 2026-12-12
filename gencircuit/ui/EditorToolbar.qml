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
    signal newRequested()
    signal newSheetRequested()
    signal newLibraryRequested(string kind)
    signal openRequested()
    signal saveRequested()
    signal findRequested()
    signal filterRequested()
    signal toolRequested(string name)
    signal selectionRequested(string mode)
    signal imageRequested()
    signal syncRequested()
    signal checkRequested()
    signal exportRequested(string kind)
    signal rulersRequested()
    signal rulesRequested()
    signal poursRequested()
    signal previewRequested(string kind)
    signal settingsRequested()
    implicitHeight: 42
    color: tones.panelTop
    clip: true
    Theme { id: tones }

    function isChoice(key) { return ["gridChoice", "unitChoice", "routeAngle"].includes(key) }
    function metrics(key, compact) {
        switch (key) {
        case "space": return 0
        case "divider": return compact ? 6 : 13
        case "gridChoice": return compact ? 48 : 74
        case "unitChoice": return compact ? 48 : 58
        case "routeAngle": return compact ? 55 : 81
        case "pcbPreviewButton": return compact ? 37 : 52
        case "checkButton": return compact ? 34 : 45
        case "gerberButton": return compact ? 23 : 79
        case "cplButton": return compact ? 23 : 62
        case "pdfButton": return compact ? 47 : 62
        case "bomButton": return compact ? 23 : 66
        default: return compact ? 21 : 30
        }
    }
    function arrange(items, extent) {
        const available = Math.max(0, extent - 52)
        const fullWidth = items.reduce((total, item) => total + metrics(item.key, false), 0)
        const compact = fullWidth > available
        const total = compact ? items.reduce((sum, item) => sum + metrics(item.key, true), 0) : fullWidth
        const ending = total <= available ? available : Math.max(0, available - 33)
        let widthUsed = 0, end = items.length
        for (let index = 0; index < items.length; ++index) {
            const span = metrics(items[index].key, compact)
            if (widthUsed + span > ending) { end = index; break }
            widthUsed += span
        }
        const hasOverflow = end < items.length
        while (end > 0 && ["space", "divider"].includes(items[end - 1].key)) {
            --end
            widthUsed -= metrics(items[end].key, compact)
        }
        const visible = items.slice(0, end).map(item => ({key: item.key, glyph: item.glyph, label: item.label, shortcut: item.shortcut,
            span: item.key === "space" ? Math.max(9, ending - widthUsed) : metrics(item.key, compact)}))
        if (!hasOverflow) {
            const nominalWidth = visible.reduce((sum, item) => sum + item.span, 0)
            if (nominalWidth > available) {
                const space = visible.find(item => item.key === "space")
                if (space) space.span = Math.max(0, space.span - (nominalWidth - available))
            }
        }
        return {visible: visible, hidden: items.slice(end).filter(item => item.key !== "divider" && item.key !== "space"), compact: compact}
    }
    function titleFor(key) {
        switch (key) {
        case "pcbPreviewButton": return layout.compact ? "2D▾" : "2D ▾"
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
        case "editCopy": return backend.canCopy
        case "editCut": return backend.canCut
        case "editPaste": return backend.canPaste
        case "zoomSelection": return backend.selectionCount > 0
        case "flipButton": return backend.canFlip
        default: return true
        }
    }
    function active(key) {
        switch (key) {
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
        case "editCopy": backend.copySelection(); design.forceActiveFocus(); break
        case "editCut": backend.cutSelection(); design.forceActiveFocus(); break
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
        case "tool-via": design.forceActiveFocus(); design.insertVia(); break
        case "syncButton": syncRequested(); break
        case "checkButton": checkRequested(); break
        case "rotateButton": backend.rotate(); break
        case "flipButton": backend.flipSelected(); break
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
                            iconSize: toolbar.layout.compact ? 16 : 18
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
                            padding: 0; leftPadding: 7; rightPadding: 15
                            font.pixelSize: 11
                            background: Rectangle {
                                anchors.fill: parent; anchors.margins: 2
                                radius: 5
                                border.color: input.hovered || input.pressed ? tones.accentBorder : tones.stroke
                                color: input.pressed ? tones.selected : tones.panel
                            }
                            indicator: Mark {
                                glyph: "down"; ink: tones.muted; width: 11; height: 11
                                x: input.width - width - 5; anchors.verticalCenter: parent.verticalCenter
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
