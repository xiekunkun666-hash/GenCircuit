import QtQml.Models
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs as SystemDialogs
import QtQuick.Layouts
import GenCircuit 1.0

ApplicationWindow {
    id: root
    objectName: "mainWindow"
    required property Workbench backend
    readonly property LibraryEditor libraryEditor: backend.libraryEditor
    readonly property bool homeMode: startSelected || !backend.hasProject
    readonly property bool libraryMode: !homeMode && libraryEditor.visible
    readonly property bool previewMode: !homeMode && previewKind !== ""
    readonly property bool boardMode: !homeMode && !libraryMode && !previewMode && backend.mode === "pcb"
    readonly property bool designMode: !homeMode && !libraryMode && !previewMode
    readonly property bool measureMode: boardMode && backend.activeTool === "measure"
    readonly property bool arrayMode: designMode && backend.activeTool === "array"
    readonly property bool regionMode: boardMode && backend.activeTool === "region"
    readonly property Theme colors: theme
    property bool startSelected: false
    property string previewKind: ""
    property var openPreviews: []
    property bool showRulers: true
    property bool leftOpen: true
    property bool rightOpen: true
    property real leftSize: 227
    property real rightSize: 241
    readonly property real leftMax: width * (width < 1120 && !homeMode ? 0.21 : 0.30)
    readonly property real rightMax: width * (width < 1120 ? 0.225 : 0.30)
    property real bottomSize: 222
    property string rightPage: boardMode ? "layers" : "properties"
    property string bottomPage: ""
    property string observedMode: ""
    property string observedTool: ""
    property string observedSelection: ""
    property string pendingAlignment: ""
    property bool edgeReference: false
    property bool centerReference: false
    property var deferredAction: null
    property bool allowClose: false
    property string exportKind: "gerber"
    property var placementOptions: ({file_type: "csv"})
    width: 1420
    height: 900
    minimumWidth: 1000
    minimumHeight: 660
    visible: true
    title: backend.hasProject ? backend.projectName + (backend.dirty ? " *" : "") + " — GenCircuit" : "GenCircuit"
    color: theme.app

    Theme { id: theme }

    component SmallText: Text {
        color: theme.muted
        font.pixelSize: 12
        textFormat: Text.PlainText
        elide: Text.ElideRight
        verticalAlignment: Text.AlignVCenter
    }
    component StatusBadge: Rectangle {
        property string label: ""
        property bool highlighted: false
        property bool monospaced: false
        implicitWidth: badgeText.implicitWidth + 14
        implicitHeight: 20
        radius: 5
        color: highlighted ? theme.selected : theme.panel
        border.color: highlighted ? theme.accentBorder : theme.faint
        SmallText {
            id: badgeText
            anchors.centerIn: parent
            text: parent.label
            color: parent.highlighted ? theme.blue : theme.muted
            font.pixelSize: 11
            font.family: parent.monospaced ? "Consolas" : root.font.family
            font.weight: parent.highlighted ? Font.DemiBold : Font.Normal
        }
    }
    component ModeItem: MenuItem {
        property bool boardOnly: false
        visible: !root.homeMode && !root.libraryMode && !root.previewMode && root.boardMode === boardOnly
        height: visible ? implicitHeight : 0
        enabled: visible
    }
    component LibraryItem: MenuItem {
        property string kindOnly: ""
        visible: root.libraryMode && (!kindOnly || root.libraryEditor.kind === kindOnly)
        height: visible ? implicitHeight : 0
        enabled: visible
    }

    function switchView(view) {
        startSelected = false
        previewKind = ""
        libraryEditor.hide()
        backend.setView(view)
        surface.forceActiveFocus()
    }
    function switchSheet(sheet) {
        startSelected = false
        previewKind = ""
        libraryEditor.hide()
        backend.setSheet(sheet)
        surface.forceActiveFocus()
    }
    function newLibrary(kind) {
        if (!backend.hasProject) {
            backend.createProject("未命名工程")
            resetProjectView()
        }
        startSelected = false
        libraryEntry.begin(kind, "")
    }
    function openLibrary(kind, identity) {
        stopCanvasTool()
        startSelected = false
        previewKind = ""
        if (kind === "device") {
            libraryEntry.begin(kind, identity)
        } else if (libraryEditor.open(kind, identity)) {
            leftOpen = true
            rightOpen = true
            showBottom("", false)
            librarySurface.forceActiveFocus()
        }
    }
    function pickLibraryTool(tool) {
        libraryEditor.setTool(tool)
        rightOpen = true
        librarySurface.forceActiveFocus()
    }
    function focusCanvas() {
        if (homeMode) startPage.forceActiveFocus()
        else if (previewMode) boardPreview.focusView()
        else if (libraryMode) librarySurface.forceActiveFocus()
        else surface.forceActiveFocus()
    }
    function openPreview(kind) {
        stopCanvasTool()
        startSelected = false
        libraryEditor.hide()
        surface.leave()
        surface.releaseGrab()
        showBottom("", false)
        backend.setView("pcb")
        if (!openPreviews.includes(kind)) openPreviews = [...openPreviews, kind]
        previewKind = kind
        rightOpen = true
        focusCanvas()
    }
    function closePreview(kind) {
        openPreviews = openPreviews.filter(entry => entry !== kind)
        if (previewKind === kind) switchView("pcb")
    }
    function newSheet() {
        navigator.reset()
        leftOpen = true
        sheetNameDialog.begin("")
    }
    function pickTool(tool) {
        if (tool === "array" && !arrayAction.enabled) return
        if (tool === "region" && (!boardMode || !backend.canPlaceInRegion)) return
        pendingAlignment = ""
        backend.setTool(tool)
        if (tool === "select") backend.setSelectionMode("rect")
        if (tool === "part") showBottom("library", false)
        else if (bottomPage === "library") showBottom("", false)
        if (!["select", "pan", "wire"].includes(tool)) showRight("properties")
        if (tool === "array") arrayInspector.begin()
        if (tool === "region") regionInspector.begin()
        surface.forceActiveFocus()
    }
    function stopCanvasTool() {
        if (["measure", "array", "region"].includes(backend.activeTool)) backend.setTool("select")
    }
    function finishCanvasTool() {
        if (arrayMode) arrayInspector.apply()
        else if (regionMode) regionInspector.apply()
        else surface.finish()
    }
    function chooseSelection(mode) {
        pendingAlignment = ""
        backend.setSelectionMode(mode)
        surface.forceActiveFocus()
    }
    function showRight(page) {
        rightPage = page
        rightOpen = true
    }
    function setAlignmentReference(center, enabled) {
        if (center) centerReference = enabled
        else edgeReference = enabled
    }
    function arrangeSelection(alignment, mode) {
        pendingAlignment = ""
        if (!designMode) return
        if (!alignment && mode === "array") { arrayAction.trigger(); return }
        if (!alignment && mode === "region") { pickTool("region"); return }
        const commands = alignment ? backend.alignCommands : backend.distributeCommands
        const command = commands.find(entry => entry.mode === mode)
        if (!command || backend.layoutCount < command.minimum) return
        surface.forceActiveFocus()
        if (alignment) {
            if (command.method !== "grid" && (command.method === "center" ? centerReference : edgeReference))
                pendingAlignment = mode
            else backend.alignSelection(mode, [])
        } else if (command.method.endsWith("-step")) layoutSpacingDialog.begin(mode)
        else backend.distributeSelection(mode, "")
    }
    function showBottom(page, toggle) {
        bottomPage = toggle && page === bottomPage ? "" : page
        if (bottomPage === "checks") backend.runChecks()
        else if (backend.drawerOpen) backend.closeChecks()
    }
    function locate() {
        leftOpen = true
        Qt.callLater(function() { if (root.homeMode) homeProjects.search(); else if (root.libraryMode) libraryNavigator.showSearch(); else navigator.showSearch() })
    }
    function findDesign(replace, fromResults) {
        if (!designMode) { locate(); return }
        if (boardMode || (fromResults && backend.findResult.type === "similar"))
            similarDialog.begin(fromResults ? similarDialog.sampleMode : false, fromResults)
        else findDialog.begin(replace)
    }
    function guarded(action) {
        if (backend.dirty) {
            deferredAction = action
            discardDialog.open()
        } else action()
    }
    function resetProjectView() {
        startSelected = false
        navigator.reset()
        findDialog.reset()
        similarDialog.viewKey = ""
        showBottom("", false)
        rightPage = boardMode ? "layers" : "properties"
        focusCanvas()
    }
    function newDocument(sample) {
        guarded(function() {
            if (sample) { backend.newProject(true); resetProjectView() }
            else { projectNameInput.text = "未命名工程"; newProjectDialog.open() }
        })
    }
    function createProject() {
        if (backend.createProject(projectNameInput.text)) {
            newProjectDialog.close()
            resetProjectView()
        }
    }
    function openRecent(path) {
        if (path === backend.filePath) { resumeEditor(); return }
        guarded(function() { if (backend.openRecentProject(path)) resetProjectView() })
    }
    function showStartPage() {
        stopCanvasTool()
        startSelected = true
        focusCanvas()
    }
    function resumeEditor() {
        if (backend.hasProject) { startSelected = false; focusCanvas() }
    }
    function closeDocument() {
        guarded(function() { backend.closeProject(); resetProjectView() })
    }
    function saveDocument(asCopy) {
        focusCanvas()
        if (backend.filePath && !asCopy && !backend.conflict) backend.saveProject()
        else saveDialog.open()
    }
    function openExport(kind) {
        if (kind === "cpl") placementExport.open()
        else {
            exportKind = kind
            exportDialog.open()
        }
    }
    function openStackup() {
        switchView("pcb")
        showRight("layers")
        stackupDialog.open()
    }
    function openRules() {
        switchView("pcb")
        netClassDialog.open()
    }
    function openPours() {
        switchView("pcb")
        pourManager.open()
    }

    onClosing: function(event) {
        if (backend.dirty && !allowClose) {
            event.accepted = false
            guarded(function() { allowClose = true; root.close() })
        }
    }
    onDesignModeChanged: if (!designMode) pendingAlignment = ""
    Component.onCompleted: {
        observedMode = backend.mode
        observedTool = backend.activeTool
        observedSelection = backend.selectionTitle
    }
    Connections {
        target: root.backend
        function onResetViewport() {
            root.previewKind = ""
            root.openPreviews = []
            boardPreview.resetAppearance()
            root.startSelected = false
        }
        function onSettingsChanged() {
            if (root.observedMode !== root.backend.mode) {
                root.observedMode = root.backend.mode
                root.pendingAlignment = ""
                root.rightPage = root.backend.mode === "pcb" ? "layers" : "properties"
                if (root.bottomPage === "search") root.showBottom("", false)
            }
            if (root.observedTool !== root.backend.activeTool) {
                root.observedTool = root.backend.activeTool
                root.pendingAlignment = ""
                if (!["select", "pan", "wire"].includes(root.observedTool)) root.showRight("properties")
            }
        }
        function onSelectionChanged() {
            root.pendingAlignment = ""
            const selected = root.backend.selectionTitle
            if (selected !== root.observedSelection) {
                root.observedSelection = selected
                if (selected) root.showRight("properties")
            }
        }
        function onDiagnosticsChanged() {
            if (!root.backend.drawerOpen && root.bottomPage === "checks") root.bottomPage = ""
        }
    }

    Action { id: newAction; text: "新建工程"; shortcut: StandardKey.New; onTriggered: root.newDocument(false) }
    Action { id: newSheetAction; text: "新建图页…"; enabled: backend.hasProject && !root.homeMode; onTriggered: root.newSheet() }
    Action { id: openAction; text: "打开工程…"; shortcut: StandardKey.Open; onTriggered: root.guarded(function() { openDialog.open() }) }
    Action { id: saveAction; text: "保存工程"; enabled: backend.hasProject; shortcut: StandardKey.Save; onTriggered: root.saveDocument(false) }
    Action { id: saveAsAction; text: "另存为…"; enabled: backend.hasProject; shortcut: "Ctrl+Shift+S"; onTriggered: root.saveDocument(true) }
    Action { id: undoAction; text: "撤销"; enabled: !root.homeMode && backend.canUndo; shortcut: StandardKey.Undo; onTriggered: backend.undo() }
    Action { id: redoAction; text: "重做"; enabled: !root.homeMode && backend.canRedo; shortcut: StandardKey.Redo; onTriggered: backend.redo() }
    Action { id: copyAction; text: "复制"; enabled: root.designMode && backend.canCopy; onTriggered: { backend.copySelection(); surface.forceActiveFocus() } }
    Action { id: cutAction; text: "剪切"; enabled: root.designMode && backend.canCut; onTriggered: { backend.cutSelection(); surface.forceActiveFocus() } }
    Action { id: pasteAction; text: "粘贴"; enabled: root.designMode && backend.canPaste; onTriggered: { surface.paste(); surface.forceActiveFocus() } }
    Action { id: arrayAction; text: "阵列对象…"; enabled: root.designMode && backend.canArray; onTriggered: root.pickTool("array") }
    Action { id: selectAllAction; text: "全部"; enabled: root.designMode; onTriggered: { surface.selectAll(); surface.forceActiveFocus() } }
    Action {
        id: findAction
        text: root.designMode ? (root.boardMode ? "查找…" : "查找替换…") : "查找对象"
        enabled: !root.previewMode
        shortcut: StandardKey.Find; onTriggered: root.findDesign(false, false)
    }
    Action {
        id: similarAction
        text: "查找相似对象…"; enabled: root.designMode
        shortcut: "Ctrl+Shift+F"; onTriggered: similarDialog.begin(true, false)
    }
    Action { id: fitAction; text: "适应全部"; onTriggered: if (root.previewMode) boardPreview.fit(); else if (root.libraryMode) librarySurface.fit(); else backend.fit() }
    Action { id: preview2dAction; text: "2D 预览"; onTriggered: root.openPreview("2d") }
    Action { id: preview3dAction; text: "3D 预览"; onTriggered: root.openPreview("3d") }
    Action { id: previewPngAction; text: "导出图片…"; enabled: root.previewMode && (root.previewKind === "2d" || !boardPreview.glError); onTriggered: previewPngDialog.open() }
    Action { id: syncAction; enabled: !root.homeMode && !root.libraryMode && !root.previewMode; text: "从原理图更新 PCB"; onTriggered: { root.showBottom("", false); surface.forceActiveFocus(); backend.syncBoard() } }
    Action {
        id: checkAction
        text: root.libraryMode ? "检查" + (root.libraryEditor.kind === "symbol" ? "符号" : "封装") : root.boardMode ? "运行 PCB 设计规则检查" : "运行原理图电气检查"
        shortcut: "F8"
        enabled: !root.homeMode && !root.previewMode
        onTriggered: if (root.libraryMode) root.libraryEditor.check(); else root.showBottom("checks", false)
    }
    Action { id: gerberAction; text: "导出 Gerber ZIP…"; onTriggered: root.openExport("gerber") }
    Action { id: bomAction; text: "导出 BOM CSV…"; onTriggered: root.openExport("bom") }
    Action { id: cplAction; text: "坐标文件…"; enabled: root.boardMode; onTriggered: root.openExport("cpl") }
    Action { id: rebuildPoursAction; text: "重建全部铺铜"; enabled: root.boardMode; onTriggered: backend.rebuildPours() }
    Action { id: measureAction; text: "测量距离"; enabled: root.boardMode; shortcut: "Alt+M"; onTriggered: root.pickTool("measure") }

    Shortcut { sequence: "F"; enabled: surface.activeFocus || librarySurface.activeFocus; onActivated: if (root.boardMode) backend.flipBoardView(); else fitAction.trigger() }
    Shortcut { sequence: "Home"; enabled: surface.activeFocus && root.boardMode; onActivated: fitAction.trigger() }
    Shortcut { sequence: "Home"; enabled: boardPreview.canvasFocused; onActivated: fitAction.trigger() }
    Shortcut { sequence: "Shift+F"; enabled: boardPreview.canvasFocused && root.previewKind === "2d"; onActivated: boardPreview.flipSide() }
    Shortcut { sequence: "Escape"; enabled: boardPreview.canvasFocused; onActivated: root.switchView("pcb") }
    Shortcut { sequence: "R"; enabled: surface.activeFocus; onActivated: backend.rotate() }
    Shortcut { sequence: "Delete"; enabled: surface.activeFocus; onActivated: backend.remove() }
    Shortcut { sequences: [StandardKey.Copy]; enabled: surface.activeFocus && copyAction.enabled; onActivated: copyAction.trigger() }
    Shortcut { sequences: [StandardKey.Cut]; enabled: surface.activeFocus && cutAction.enabled; onActivated: cutAction.trigger() }
    Shortcut { sequences: [StandardKey.Paste]; enabled: surface.activeFocus && pasteAction.enabled; onActivated: pasteAction.trigger() }
    Shortcut { sequences: [StandardKey.SelectAll]; enabled: surface.activeFocus && selectAllAction.enabled; onActivated: selectAllAction.trigger() }
    Shortcut { sequence: "Escape"; enabled: surface.activeFocus; onActivated: if (root.pendingAlignment) root.pendingAlignment = ""; else surface.cancel() }
    Shortcut { sequences: ["Return", "Enter"]; enabled: surface.activeFocus; onActivated: root.finishCanvasTool() }
    Shortcut { sequence: "Backspace"; enabled: surface.activeFocus; onActivated: surface.backPoint() }
    Shortcut { sequence: "W"; enabled: surface.activeFocus && !root.boardMode; onActivated: root.pickTool("wire") }
    Shortcut { sequence: "Alt+B"; enabled: surface.activeFocus && !root.boardMode; onActivated: root.pickTool("bus") }
    Shortcut { sequence: "Alt+L"; enabled: surface.activeFocus && !root.boardMode; onActivated: root.pickTool("graphic-polyline") }
    Shortcut { sequence: "Alt+A"; enabled: surface.activeFocus && !root.boardMode; onActivated: root.pickTool("graphic-arc") }
    Shortcut { sequence: "Alt+Z"; enabled: surface.activeFocus && !root.boardMode; onActivated: root.pickTool("graphic-bezier") }
    Shortcut { sequence: "Alt+R"; enabled: surface.activeFocus && !root.boardMode; onActivated: root.pickTool("graphic-rect") }
    Shortcut { sequence: "L"; enabled: surface.activeFocus && !root.boardMode; onActivated: root.pickTool("label") }
    Shortcut { sequence: "Shift+L"; enabled: surface.activeFocus && !root.boardMode; onActivated: root.pickTool("connector") }
    Shortcut { sequence: "N"; enabled: surface.activeFocus && !root.boardMode; onActivated: root.pickTool("noconnect") }
    Shortcut { sequence: "T"; enabled: surface.activeFocus; onActivated: root.pickTool(root.boardMode ? "silktext" : "text") }
    Shortcut { sequence: "F2"; enabled: surface.activeFocus && !root.boardMode; onActivated: sheetNameDialog.begin(backend.currentSheet) }
    Shortcut { sequence: "X"; enabled: surface.activeFocus && root.boardMode; onActivated: root.pickTool("route") }
    Shortcut { sequence: "Shift+P"; enabled: surface.activeFocus && root.boardMode && backend.canPlaceInRegion; onActivated: root.pickTool("region") }
    Shortcut { sequence: "V"; enabled: surface.activeFocus && root.boardMode; onActivated: surface.insertVia() }
    Shortcut { sequence: "E"; enabled: surface.activeFocus && root.boardMode; onActivated: root.pickTool("pour") }
    Shortcut { sequence: "Ctrl+M"; enabled: surface.activeFocus && root.boardMode; onActivated: measureAction.trigger() }
    Shortcut { sequence: "Shift+C"; enabled: surface.activeFocus && root.boardMode && (root.measureMode || surface.measurementInfo.count > 0); onActivated: surface.clearMeasurements() }
    Shortcut { sequence: "Ctrl+Shift+L"; enabled: surface.activeFocus && backend.layoutCount >= 2; onActivated: root.arrangeSelection(true, "left") }
    Shortcut { sequence: "Ctrl+Shift+R"; enabled: surface.activeFocus && backend.layoutCount >= 2; onActivated: root.arrangeSelection(true, "right") }
    Shortcut { sequence: "Ctrl+Shift+O"; enabled: surface.activeFocus && backend.layoutCount >= 2; onActivated: root.arrangeSelection(true, "top") }
    Shortcut { sequence: "Ctrl+Shift+B"; enabled: surface.activeFocus && backend.layoutCount >= 2; onActivated: root.arrangeSelection(true, "bottom") }
    Shortcut { sequence: "Ctrl+Shift+E"; enabled: surface.activeFocus && backend.layoutCount >= 2; onActivated: root.arrangeSelection(true, "center-x") }
    Shortcut { sequence: "Ctrl+Shift+H"; enabled: surface.activeFocus && backend.layoutCount >= 2; onActivated: root.arrangeSelection(true, "center-y") }
    Shortcut { sequence: "Ctrl+Shift+G"; enabled: surface.activeFocus && backend.layoutCount > 0; onActivated: root.arrangeSelection(true, "grid") }
    Shortcut { sequence: "Shift+B"; enabled: surface.activeFocus && root.boardMode; onActivated: rebuildPoursAction.trigger() }
    Shortcut { sequence: "R"; enabled: librarySurface.activeFocus; onActivated: root.libraryEditor.rotate() }
    Shortcut { sequence: "P"; enabled: librarySurface.activeFocus; onActivated: root.pickLibraryTool(root.libraryEditor.kind === "symbol" ? "pin" : "pad") }
    Shortcut { sequence: "Delete"; enabled: librarySurface.activeFocus; onActivated: root.libraryEditor.remove() }
    Shortcut { sequence: "Escape"; enabled: librarySurface.activeFocus; onActivated: librarySurface.cancel() }

    menuBar: MenuBar {
        implicitHeight: 40
        leftPadding: 153
        topPadding: 0; bottomPadding: 0
        spacing: 2
        background: Rectangle {
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: theme.menu }
                GradientStop { position: 1; color: theme.menuEnd }
            }
            Row {
                x: 13; anchors.verticalCenter: parent.verticalCenter; spacing: 8
                Rectangle {
                    width: 27; height: 27; radius: 8; color: "#25ffffff"; border.color: "#40ffffff"
                    Mark { width: 18; height: 18; glyph: "brand"; ink: "white"; anchors.centerIn: parent }
                }
                Text { text: "GenCircuit"; color: "white"; font.pixelSize: 16; font.weight: Font.DemiBold; anchors.verticalCenter: parent.verticalCenter }
                Rectangle { anchors.verticalCenter: parent.verticalCenter; width: 1; height: 18; color: "#48ffffff" }
            }
            Rectangle {
                visible: parent.width >= 1140
                anchors.right: parent.right; anchors.rightMargin: 13; anchors.verticalCenter: parent.verticalCenter
                height: 22; width: workspaceLabel.implicitWidth + 16; radius: 6
                color: "#1effffff"; border.color: "#40ffffff"
                Text {
                    id: workspaceLabel
                    anchors.centerIn: parent
                    text: root.homeMode ? "本地工作区" : root.previewMode ? "PCB 预览" : root.libraryMode ? "工程库" : root.boardMode ? "PCB 编辑器" : "原理图编辑器"
                    color: "#fbfdff"; font.pixelSize: 11
                }
            }
        }
        delegate: MenuBarItem {
            id: menuLabel
            objectName: "menu-" + menuLabel.text
            visible: root.homeMode ? [fileMenu, viewMenu, settingsMenu, helpMenu].includes(menuLabel.menu) :
                (root.boardMode || menuLabel.menu !== routingMenu) && (!root.previewMode || [fileMenu, viewMenu, exportMenu, settingsMenu, helpMenu].includes(menuLabel.menu))
            implicitHeight: 40
            leftPadding: 10; rightPadding: 10
            background: Item {
                Rectangle { anchors.fill: parent; anchors.topMargin: 5; anchors.bottomMargin: 5; radius: 5; color: menuLabel.highlighted || menuLabel.hovered ? theme.menuHover : "transparent" }
            }
            contentItem: SmallText { text: menuLabel.text; color: "white"; font.pixelSize: 13 }
        }
        Menu {
            id: fileMenu
            title: "文件"
            Menu {
                objectName: "fileNewMenu"
                title: "新建"
                MenuItem { action: newAction }
                MenuItem { action: newSheetAction }
                MenuSeparator {}
                MenuItem { objectName: "menuNewSymbol"; text: "符号…"; onTriggered: root.newLibrary("symbol") }
                MenuItem { objectName: "menuNewFootprint"; text: "封装…"; onTriggered: root.newLibrary("footprint") }
                MenuItem { objectName: "menuNewDevice"; text: "器件…"; onTriggered: root.newLibrary("device") }
            }
            MenuItem { action: openAction }
            MenuItem { text: "打开 LED 示例"; onTriggered: root.newDocument(true) }
            MenuSeparator {}
            MenuItem { action: saveAction }
            MenuItem { action: saveAsAction }
            Menu {
                title: "导出"
                enabled: backend.hasProject && !root.homeMode
                MenuItem { action: bomAction }
                ModeItem { boardOnly: true; action: gerberAction }
                ModeItem { objectName: "fileCplMenu"; boardOnly: true; action: cplAction }
                ModeItem { text: "导出整份原理图 PDF…"; onTriggered: root.openExport("pdf") }
            }
            MenuItem { text: "重新载入磁盘版"; enabled: backend.filePath !== ""; onTriggered: root.guarded(function() { backend.reloadProject() }) }
            MenuItem { objectName: "closeAllProjects"; text: "关闭全部"; enabled: backend.hasProject; onTriggered: root.closeDocument() }
            Menu {
                id: recentMenu
                title: "最近工程"
                Instantiator {
                    model: root.backend.recentProjects
                    delegate: MenuItem {
                        required property var modelData
                        required property int index
                        objectName: "openRecent-" + index
                        text: modelData.name
                        ToolTip.visible: hovered; ToolTip.delay: 550; ToolTip.text: modelData.path
                        onTriggered: { const path = modelData.path; Qt.callLater(() => root.openRecent(path)) }
                    }
                    onObjectAdded: (index, item) => recentMenu.insertItem(index, item)
                    onObjectRemoved: (index, item) => recentMenu.removeItem(item)
                }
                MenuItem { text: "暂无最近工程"; enabled: false; visible: !root.backend.recentProjects.length; height: visible ? implicitHeight : 0 }
                MenuSeparator { visible: root.backend.recentProjects.length > 0; height: visible ? implicitHeight : 0 }
                MenuItem { objectName: "clearRecentMenu"; text: "清除历史记录…"; enabled: root.backend.recentProjects.length > 0; onTriggered: clearRecentDialog.open() }
            }
            MenuSeparator {}
            MenuItem { text: "退出"; onTriggered: root.close() }
        }
        Menu {
            id: editMenu
            title: "编辑"
            MenuItem { action: undoAction }
            MenuItem { action: redoAction }
            MenuSeparator {}
            MenuItem { objectName: "copyObjectsMenu"; action: copyAction; visible: root.designMode; height: visible ? implicitHeight : 0 }
            MenuItem { objectName: "pasteObjectsMenu"; action: pasteAction; visible: root.designMode; height: visible ? implicitHeight : 0 }
            MenuItem { objectName: "cutObjectsMenu"; action: cutAction; visible: root.designMode; height: visible ? implicitHeight : 0 }
            MenuItem { text: "删除选中对象"; enabled: root.libraryMode ? !!root.libraryEditor.objectKey : backend.canRemove; onTriggered: if (root.libraryMode) root.libraryEditor.remove(); else backend.remove() }
            Instantiator {
                model: root.designMode ? 1 : 0
                delegate: Menu {
                    title: "选择对象"
                    MenuItem { objectName: "selectAllMenu"; action: selectAllAction }
                    MenuItem { objectName: "selectToggleMenu"; text: "切换选择"; onTriggered: root.chooseSelection("toggle") }
                    MenuSeparator {}
                    MenuItem { text: "矩形内部"; onTriggered: root.chooseSelection("inside") }
                    MenuItem { text: "矩形外部"; onTriggered: root.chooseSelection("outside") }
                    MenuItem { objectName: "selectPolygonMenu"; text: "多边形内部"; onTriggered: root.chooseSelection("polygon") }
                    MenuItem { text: "多边形外部"; onTriggered: root.chooseSelection("polygon-outside") }
                    MenuItem { objectName: "selectFenceMenu"; text: "接触到线条的"; onTriggered: root.chooseSelection("fence") }
                }
                onObjectAdded: (index, item) => {
                    let position = 0
                    while (position < editMenu.count && editMenu.itemAt(position) !== arrayMenuItem) ++position
                    editMenu.insertMenu(position, item)
                }
                onObjectRemoved: (index, item) => editMenu.removeMenu(item)
            }
            MenuItem { id: arrayMenuItem; objectName: "arrayObjectsMenu"; action: arrayAction; visible: root.designMode; height: visible ? implicitHeight : 0 }
            MenuItem { objectName: "editFindMenu"; action: findAction }
            MenuItem { objectName: "editSimilarMenu"; action: similarAction; visible: root.designMode; height: visible ? implicitHeight : 0 }
            MenuItem { objectName: "editLocateMenu"; text: "定位对象"; visible: root.designMode; height: visible ? implicitHeight : 0; onTriggered: root.locate() }
        }
        Menu {
            id: viewMenu
            title: "视图"
            MenuItem { text: "开始页"; visible: !root.homeMode; height: visible ? implicitHeight : 0; onTriggered: root.showStartPage() }
            MenuItem { text: "工程列表"; visible: root.homeMode; height: visible ? implicitHeight : 0; checkable: true; checked: root.leftOpen; onTriggered: root.leftOpen = !root.leftOpen }
            MenuItem { text: "返回编辑"; visible: root.homeMode; height: visible ? implicitHeight : 0; enabled: backend.hasProject; onTriggered: root.resumeEditor() }
            MenuItem { objectName: "menuPreview2D"; action: preview2dAction; visible: root.boardMode || root.previewMode; height: visible ? implicitHeight : 0 }
            MenuItem { objectName: "menuPreview3D"; action: preview3dAction; visible: root.boardMode || root.previewMode; height: visible ? implicitHeight : 0 }
            MenuItem { action: fitAction; visible: !root.homeMode; height: visible ? implicitHeight : 0 }
            MenuItem { text: "适应选中"; visible: root.designMode; height: visible ? implicitHeight : 0; enabled: backend.selectionCount > 0; onTriggered: surface.fitSelection() }
            MenuItem { text: "适应框选"; visible: root.designMode; height: visible ? implicitHeight : 0; onTriggered: root.chooseSelection("zoom") }
            MenuItem { text: "放大"; visible: !root.homeMode; height: visible ? implicitHeight : 0; onTriggered: if (root.previewMode) boardPreview.zoom(120); else if (root.libraryMode) librarySurface.zoom(120); else surface.zoom(120) }
            MenuItem { text: "缩小"; visible: !root.homeMode; height: visible ? implicitHeight : 0; onTriggered: if (root.previewMode) boardPreview.zoom(-120); else if (root.libraryMode) librarySurface.zoom(-120); else surface.zoom(-120) }
            MenuSeparator { visible: !root.homeMode; height: visible ? implicitHeight : 0 }
            ModeItem { objectName: "flipBoardViewMenu"; text: "翻转板子"; boardOnly: true; checkable: true; checked: backend.boardFlipped; onTriggered: { backend.flipBoardView(); surface.forceActiveFocus() } }
            MenuItem { objectName: "flipPreviewMenu"; text: "翻转板子"; visible: root.previewMode && root.previewKind === "2d"; height: visible ? implicitHeight : 0; onTriggered: { boardPreview.flipSide(); root.focusCanvas() } }
            MenuItem { text: "显示标尺"; visible: !root.homeMode && root.previewKind !== "3d"; height: visible ? implicitHeight : 0; checkable: true; checked: root.showRulers; onTriggered: root.showRulers = !root.showRulers }
            MenuItem { text: "显示网格"; visible: !root.homeMode && !root.previewMode; height: visible ? implicitHeight : 0; checkable: true; checked: root.libraryMode ? root.libraryEditor.showGrid : backend.showGrid; onTriggered: if (root.libraryMode) root.libraryEditor.toggleGrid(); else backend.toggleGrid() }
            MenuItem { text: "切换网格间距"; visible: !root.homeMode && !root.previewMode; height: visible ? implicitHeight : 0; onTriggered: if (root.libraryMode) root.libraryEditor.setGrid((root.libraryEditor.gridChoice + 1) % root.libraryEditor.gridLabels.length); else backend.cycleGrid() }
            MenuItem { text: "选择过滤"; visible: !root.homeMode && !root.previewMode; height: visible ? implicitHeight : 0; enabled: !root.libraryMode; onTriggered: root.showRight("filters") }
        }
        Menu {
            id: placementMenu
            title: "放置"
            ModeItem { text: "元件"; onTriggered: root.pickTool("part") }
            ModeItem { text: "导线"; onTriggered: root.pickTool("wire") }
            ModeItem { objectName: "placeBusMenu"; text: "总线"; onTriggered: root.pickTool("bus") }
            ModeItem { text: "网络标签"; onTriggered: root.pickTool("label") }
            ModeItem { objectName: "placePortMenu"; text: "网络端口"; onTriggered: root.pickTool("port") }
            ModeItem { text: "跨页连接标识"; onTriggered: root.pickTool("connector") }
            ModeItem { text: "非连接标识"; onTriggered: root.pickTool("noconnect") }
            ModeItem { objectName: "placeBlockMenu"; text: "复用模块 / 层次图"; onTriggered: root.pickTool("block") }
            ModeItem { objectName: "placePolylineMenu"; text: "折线"; onTriggered: root.pickTool("graphic-polyline") }
            ModeItem { objectName: "placeArcMenu"; text: "圆弧"; onTriggered: root.pickTool("graphic-arc") }
            ModeItem { objectName: "placeBezierMenu"; text: "贝塞尔曲线"; onTriggered: root.pickTool("graphic-bezier") }
            ModeItem { objectName: "placeCircleMenu"; text: "圆形"; onTriggered: root.pickTool("graphic-circle") }
            ModeItem { objectName: "placeEllipseMenu"; text: "椭形"; onTriggered: root.pickTool("graphic-ellipse") }
            ModeItem { objectName: "placeRectangleMenu"; text: "矩形"; onTriggered: root.pickTool("graphic-rect") }
            ModeItem { text: "文本"; onTriggered: root.pickTool("text") }
            ModeItem { objectName: "placeImageMenu"; text: "图片…"; onTriggered: imageDialog.open() }
            ModeItem { text: "过孔"; boardOnly: true; onTriggered: { surface.forceActiveFocus(); surface.insertVia() } }
            ModeItem { text: "板框"; boardOnly: true; onTriggered: root.pickTool("outline") }
            ModeItem { text: "挖槽区域"; boardOnly: true; onTriggered: root.pickTool("cutout") }
            ModeItem { text: "铺铜区域"; boardOnly: true; onTriggered: root.pickTool("pour") }
            ModeItem { text: "禁止区域"; boardOnly: true; onTriggered: root.pickTool("keepout") }
            ModeItem { id: pcbTextMenu; objectName: "placeSilkText"; text: "文本"; boardOnly: true; onTriggered: root.pickTool("silktext") }
            Instantiator {
                model: root.boardMode ? 1 : 0
                delegate: Menu {
                    title: "线条"
                    MenuItem { objectName: "placeSilkLine"; text: "折线"; onTriggered: root.pickTool("silkline") }
                }
                onObjectAdded: (index, item) => {
                    for (let menuIndex = 0; menuIndex < placementMenu.count; ++menuIndex) {
                        if (placementMenu.itemAt(menuIndex) === pcbTextMenu) {
                            placementMenu.insertMenu(menuIndex, item)
                            return
                        }
                    }
                    placementMenu.addMenu(item)
                }
                onObjectRemoved: (index, item) => placementMenu.removeMenu(item)
            }
            LibraryItem { objectName: "placeLibraryPin"; kindOnly: "symbol"; text: "引脚"; onTriggered: root.pickLibraryTool("pin") }
            Instantiator {
                model: root.libraryMode && root.libraryEditor.kind === "footprint" ? 1 : 0
                delegate: Menu {
                    title: "焊盘"
                    MenuItem { objectName: "placeLibraryPad"; text: "单焊盘"; onTriggered: root.pickLibraryTool("pad") }
                    MenuItem { text: "焊盘阵列…"; onTriggered: { root.leftOpen = true; libraryNavigator.showWizard() } }
                }
                onObjectAdded: (index, item) => placementMenu.insertMenu(0, item)
                onObjectRemoved: (index, item) => placementMenu.removeMenu(item)
            }
            LibraryItem { text: "直线"; onTriggered: root.pickLibraryTool("line") }
            LibraryItem { text: "矩形"; onTriggered: root.pickLibraryTool("rect") }
            LibraryItem { text: "圆形"; onTriggered: root.pickLibraryTool("circle") }
        }
        Menu {
            title: "设计"
            MenuItem { action: syncAction }
            MenuItem { action: checkAction }
            ModeItem { objectName: "schematicSettingsMenu"; text: "工程设置…"; onTriggered: sheetScopeDialog.open() }
            MenuItem { text: "交叉定位"; enabled: !root.libraryMode && backend.probeLabel !== ""; onTriggered: { backend.crossProbe(); surface.forceActiveFocus() } }
            ModeItem { text: "图层管理器…"; boardOnly: true; onTriggered: root.openStackup() }
            ModeItem { text: "网络类管理器 / 设计规则…"; boardOnly: true; onTriggered: root.openRules() }
        }
        Menu {
            id: layoutMenu
            title: "布局"
            Instantiator {
                model: root.designMode ? [true, false] : []
                delegate: LayoutToolsMenu {
                    required property bool modelData
                    backend: root.backend; alignment: modelData
                    edgeReference: root.edgeReference; centerReference: root.centerReference
                    onReferenceChanged: (center, enabled) => root.setAlignmentReference(center, enabled)
                    onRequested: mode => root.arrangeSelection(alignment, mode)
                }
                onObjectAdded: (index, item) => layoutMenu.insertMenu(index, item)
                onObjectRemoved: (index, item) => layoutMenu.removeMenu(item)
            }
            MenuItem { text: "选择 / 移动"; onTriggered: if (root.libraryMode) root.pickLibraryTool("select"); else root.pickTool("select") }
            MenuItem { text: "旋转 90°"; onTriggered: if (root.libraryMode) root.libraryEditor.rotate(); else backend.rotate() }
            ModeItem { objectName: "flipMenuItem"; text: "翻面"; boardOnly: true; enabled: visible && backend.canFlip; onTriggered: { backend.flipSelected(); surface.forceActiveFocus() } }
        }
        Menu {
            id: routingMenu
            title: "布线"
            MenuItem { text: "单线布线"; onTriggered: root.pickTool("route") }
            MenuItem { text: "放置过孔 / 换层"; onTriggered: { surface.forceActiveFocus(); surface.insertVia() } }
            MenuSeparator {}
            MenuItem { text: "切到顶层铜"; onTriggered: backend.setLayer("F.Cu") }
            MenuItem { text: "切到底层铜"; onTriggered: backend.setLayer("B.Cu") }
        }
        Menu {
            title: "工具"
            ModeItem { objectName: "measureMenuItem"; boardOnly: true; action: measureAction }
            MenuItem { text: "元件库"; onTriggered: root.showBottom("library", true) }
            MenuItem { objectName: "toolsProjectLibrary"; text: "工程库"; onTriggered: root.showBottom("projectLibrary", true) }
            MenuItem { text: "操作日志"; onTriggered: root.showBottom("log", true) }
            LibraryItem { kindOnly: "footprint"; text: "封装向导…"; onTriggered: { root.leftOpen = true; libraryNavigator.showWizard() } }
            ModeItem { text: "铺铜管理器…"; boardOnly: true; onTriggered: root.openPours() }
            ModeItem { action: rebuildPoursAction; boardOnly: true }
        }
        Menu {
            id: exportMenu
            title: "导出"
            MenuItem { objectName: "previewExportPngMenu"; action: previewPngAction; visible: root.previewMode; height: visible ? implicitHeight : 0 }
            MenuItem { action: bomAction; visible: !root.previewMode; height: visible ? implicitHeight : 0 }
            MenuItem { action: gerberAction; visible: !root.previewMode; height: visible ? implicitHeight : 0 }
            ModeItem { objectName: "cplMenuItem"; boardOnly: true; action: cplAction }
            ModeItem { text: "导出整份原理图 PDF…"; onTriggered: root.openExport("pdf") }
            ModeItem { text: "导出当前图页 PDF…"; onTriggered: root.openExport("pdf-sheet") }
        }
        Menu {
            id: settingsMenu
            title: "设置"
            MenuItem { objectName: "toolbarSettingsMenu"; text: "顶部工具栏…"; onTriggered: toolbarPreferences.begin(backend.mode) }
            MenuSeparator {}
            MenuItem {
                text: "恢复默认面板大小"
                onTriggered: { root.leftSize = 227; root.rightSize = 241; root.bottomSize = 222; root.leftOpen = true; root.rightOpen = true }
            }
        }
        Menu {
            id: helpMenu
            title: "帮助"
            MenuItem { text: "快捷键"; onTriggered: shortcutsDialog.open() }
        }
    }

    header: Item {
        implicitHeight: 42
        EditorToolbar {
            id: toolbar
            objectName: "editorToolbar"
            anchors.fill: parent
            visible: !root.homeMode && !root.libraryMode && !root.previewMode
            backend: root.backend
            design: surface
            showRulers: root.showRulers
            filtering: root.rightOpen && root.rightPage === "filters"
            onNewRequested: newAction.trigger()
            onNewSheetRequested: newSheetAction.trigger()
            onNewLibraryRequested: kind => root.newLibrary(kind)
            onOpenRequested: openAction.trigger()
            onSaveRequested: saveAction.trigger()
            onFindRequested: findAction.trigger()
            onSimilarRequested: similarAction.trigger()
            onFilterRequested: root.showRight("filters")
            onToolRequested: name => root.pickTool(name)
            onSelectionRequested: mode => root.chooseSelection(mode)
            onImageRequested: imageDialog.open()
            onSyncRequested: syncAction.trigger()
            onCheckRequested: checkAction.trigger()
            onExportRequested: kind => root.openExport(kind)
            onRulersRequested: root.showRulers = !root.showRulers
            onRulesRequested: root.openRules()
            onPoursRequested: root.openPours()
            onPreviewRequested: kind => root.openPreview(kind)
            onSettingsRequested: toolbarPreferences.begin(backend.mode)
            edgeReference: root.edgeReference; centerReference: root.centerReference
            onLayoutRequested: (alignment, mode) => root.arrangeSelection(alignment, mode)
            onReferenceChanged: (center, enabled) => root.setAlignmentReference(center, enabled)
        }
        LibraryToolbar {
            objectName: "libraryToolbar"
            anchors.fill: parent
            visible: root.libraryMode
            backend: root.backend
            drawing: librarySurface
            showRulers: root.showRulers
            onNewRequested: kind => root.newLibrary(kind)
            onOpenRequested: openAction.trigger()
            onSaveRequested: saveAction.trigger()
            onRulersRequested: root.showRulers = !root.showRulers
            onCheckRequested: checkAction.trigger()
            onWizardRequested: { root.leftOpen = true; libraryNavigator.showWizard() }
        }
        Rectangle {
            objectName: "previewToolbar"
            anchors.fill: parent
            visible: root.previewMode
            color: theme.panel
            Row {
                x: 5; anchors.verticalCenter: parent.verticalCenter; spacing: 2
                ActionButton { glyph: "open"; tip: "打开工程 (Ctrl+O)"; inset: 5; onClicked: openAction.trigger() }
                ActionButton { glyph: "save"; tip: "保存工程 (Ctrl+S)"; inset: 5; onClicked: saveAction.trigger() }
                Rectangle { width: 1; height: 22; anchors.verticalCenter: parent.verticalCenter; color: theme.stroke }
                ActionButton { glyph: "zoomIn"; visible: root.previewKind === "2d"; tip: "放大"; inset: 5; onClicked: boardPreview.zoom(120) }
                ActionButton { glyph: "zoomOut"; visible: root.previewKind === "2d"; tip: "缩小"; inset: 5; onClicked: boardPreview.zoom(-120) }
                ActionButton { glyph: "fit"; visible: root.previewKind === "2d"; tip: "适应全部 (Home)"; inset: 5; onClicked: boardPreview.fit() }
                ActionButton { objectName: "flipPreviewButton"; glyph: "flip"; visible: root.previewKind === "2d"; active: boardPreview.side === "bottom"; tip: "翻转板子 (Shift+F)"; inset: 5; onClicked: { boardPreview.flipSide(); root.focusCanvas() } }
                ActionButton { objectName: "previewExportPng"; glyph: "image"; tip: "导出图片"; inset: 5; enabled: previewPngAction.enabled; onClicked: previewPngAction.trigger() }
                ActionButton { objectName: "previewSettings"; glyph: "layers"; tip: "预览属性"; inset: 5; onClicked: root.rightOpen = !root.rightOpen }
            }
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: theme.stroke }
        }
        Rectangle {
            objectName: "startToolbar"
            anchors.fill: parent
            visible: root.homeMode
            color: theme.panel
            Row {
                x: 5; anchors.verticalCenter: parent.verticalCenter; spacing: 3
                ActionButton { objectName: "startToolbarOpen"; glyph: "open"; tip: "打开工程 (Ctrl+O)"; inset: 5; onClicked: openAction.trigger() }
                ActionButton { objectName: "startToolbarProjects"; glyph: "tree"; active: root.leftOpen; tip: "本地工程列表"; inset: 5; onClicked: root.leftOpen = !root.leftOpen }
                ActionButton { glyph: "new"; tip: "新建工程 (Ctrl+N)"; inset: 5; onClicked: newAction.trigger() }
            }
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: theme.stroke }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0
            Rectangle {
                Layout.fillHeight: true
                Layout.preferredWidth: 26
                color: theme.title
                Column {
                    width: parent.width
                    ActionButton { width: parent.width; implicitHeight: 29; glyph: "pin"; iconSize: 14; active: root.leftOpen; tip: "展开 / 收起工程面板"; onClicked: root.leftOpen = !root.leftOpen }
                    WorkspaceTab { objectName: "rail-library"; visible: !root.homeMode && !root.libraryMode && !root.previewMode; text: "常用库"; vertical: true; active: root.bottomPage === "library"; onClicked: root.showBottom("library", true) }
                    WorkspaceTab { objectName: "rail-project"; text: root.homeMode ? "所有工程" : root.libraryMode ? (root.libraryEditor.kind === "symbol" ? "引脚编辑器" : "焊盘列表") : "工程设计"; vertical: true; active: root.leftOpen; onClicked: root.leftOpen = !root.leftOpen }
                }
            }
            HomeProjects {
                id: homeProjects
                objectName: "homeProjects"
                visible: root.homeMode && root.leftOpen
                Layout.fillHeight: true
                Layout.preferredWidth: Math.min(root.leftSize, root.leftMax)
                backend: root.backend
                theme: root.colors
                onOpenRequested: path => root.openRecent(path)
                onOpenFileRequested: openAction.trigger()
            }
            ProjectNavigator {
                id: navigator
                objectName: "projectNavigator"
                visible: root.leftOpen && !root.libraryMode && !root.homeMode
                Layout.fillHeight: true
                Layout.preferredWidth: Math.min(root.leftSize, root.leftMax)
                backend: root.backend
                onViewRequested: view => root.switchView(view)
                onSheetRequested: sheet => root.switchSheet(sheet)
                onNameRequested: sheet => sheet ? sheetNameDialog.begin(sheet) : root.newSheet()
                onRemoveRequested: sheet => { removeSheetDialog.entry = sheet; removeSheetDialog.open() }
                onBlockRequested: sheet => { backend.useBlock(sheet); surface.forceActiveFocus() }
                onFocusRequested: { if (root.previewMode) root.switchView(backend.mode); else surface.forceActiveFocus() }
            }
            LibraryNavigator {
                id: libraryNavigator
                objectName: "libraryNavigator"
                visible: root.leftOpen && root.libraryMode
                Layout.fillHeight: true
                Layout.preferredWidth: Math.min(root.leftSize, root.leftMax)
                backend: root.backend
                onRootPropertiesRequested: root.pickLibraryTool("select")
                onFocusRequested: { root.rightOpen = true; librarySurface.forceActiveFocus() }
            }
            PaneGrip {
                objectName: "leftGrip"
                visible: root.leftOpen
                Layout.fillHeight: true; Layout.preferredWidth: 3
                property real startWidth: 0
                onStarted: startWidth = root.homeMode ? homeProjects.width : root.libraryMode ? libraryNavigator.width : navigator.width
                onMoved: delta => root.leftSize = Math.max(176, Math.min(root.leftMax, startWidth + delta))
            }

            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 0
                DocumentTabs {
                    objectName: "documentTabs"
                    Layout.fillWidth: true; Layout.preferredHeight: 31
                    backend: root.backend
                    startSelected: root.homeMode
                    activePreview: root.previewKind
                    previewTabs: root.openPreviews
                    onOpenRequested: openAction.trigger()
                    onStartRequested: root.showStartPage()
                    onBoardRequested: root.switchView("pcb")
                    onSheetRequested: sheet => root.switchSheet(sheet)
                    onLibraryRequested: (kind, identity) => root.openLibrary(kind, identity)
                    onCloseLibraryRequested: (kind, identity) => { root.libraryEditor.close(kind, identity); root.focusCanvas() }
                    onPreviewRequested: kind => root.openPreview(kind)
                    onClosePreviewRequested: kind => root.closePreview(kind)
                }
                Item {
                    Layout.fillWidth: true; Layout.fillHeight: true
                    clip: true
                    Rectangle {
                        visible: root.showRulers && !root.previewMode && !root.homeMode
                        width: 19; height: 19
                        color: theme.title
                        SmallText { anchors.centerIn: parent; text: root.libraryMode ? (librarySurface.rulerViewport.unit || "") : backend.displayUnit; font.pixelSize: 8 }
                    }
                    ScaleRuler {
                        objectName: "horizontalRuler"
                        visible: root.showRulers && !root.previewMode && !root.homeMode
                        x: 19; width: parent.width - x; height: 19
                        viewport: root.libraryMode ? librarySurface.rulerViewport : surface.rulerViewport
                    }
                    ScaleRuler {
                        objectName: "verticalRuler"
                        visible: root.showRulers && !root.previewMode && !root.homeMode
                        y: 19; width: 19; height: parent.height - y
                        vertical: true
                        viewport: root.libraryMode ? librarySurface.rulerViewport : surface.rulerViewport
                    }
                    DesignCanvas {
                        id: surface
                        objectName: "designCanvas"
                        visible: !root.libraryMode && !root.previewMode && !root.homeMode
                        anchors.fill: parent
                        anchors.leftMargin: root.showRulers ? 19 : 0
                        anchors.topMargin: root.showRulers ? 19 : 0
                        workbench: root.backend
                        focus: true
                        Keys.onTabPressed: event => {
                            event.accepted = backend.activeTool === "port"
                            if (event.accepted) portPlacementDialog.open()
                        }
                        Component.onCompleted: Qt.callLater(function() { root.backend.fit(); root.focusCanvas() })
                        MouseArea {
                            anchors.fill: parent
                            acceptedButtons: Qt.LeftButton | Qt.MiddleButton | Qt.RightButton
                            hoverEnabled: true
                            cursorShape: root.pendingAlignment ? Qt.CrossCursor : backend.activeTool === "pan" || (pressedButtons & Qt.MiddleButton) ? Qt.ClosedHandCursor :
                                         backend.activeTool === "select" && ["rect", "toggle"].includes(backend.selectionMode) ? Qt.ArrowCursor : Qt.CrossCursor
                            onPressed: mouse => {
                                surface.forceActiveFocus()
                                if (root.pendingAlignment && mouse.button !== Qt.MiddleButton) {
                                    if (mouse.button === Qt.RightButton || surface.alignToAt(root.pendingAlignment, mouse.x, mouse.y)) root.pendingAlignment = ""
                                    return
                                }
                                if (mouse.button === Qt.RightButton && root.measureMode) {
                                    measureMenu.popup(surface, mouse.x, mouse.y)
                                    return
                                }
                                const context = mouse.button === Qt.RightButton ? surface.schematicContext(mouse.x, mouse.y) : ""
                                if (context === "connector") connectorMenu.popup(surface, mouse.x, mouse.y)
                                else if (context === "bus") busMenu.popup(surface, mouse.x, mouse.y)
                                else if (context === "block") blockMenu.popup(surface, mouse.x, mouse.y)
                                else if (context === "edit") objectEditMenu.popup(surface, mouse.x, mouse.y)
                                else surface.press(mouse.x, mouse.y, mouse.button, mouse.modifiers)
                            }
                            onReleased: mouse => surface.release(mouse.x, mouse.y, mouse.button, mouse.modifiers)
                            onPositionChanged: mouse => surface.move(mouse.x, mouse.y, mouse.modifiers)
                            onExited: surface.leave()
                            onCanceled: surface.releaseGrab()
                            onDoubleClicked: mouse => {
                                if (["wire", "route", "bus"].includes(backend.activeTool)) surface.finish()
                                else if (backend.activeTool === "select" && backend.selectionTitle.startsWith("复用模块 / 层次图 · ")) backend.crossProbe()
                                else mouse.accepted = false
                            }
                            onWheel: event => { surface.wheelZoom(event.x, event.y, event.angleDelta.y); event.accepted = true }
                        }
                    }
                    LibraryCanvas {
                        id: librarySurface
                        objectName: "libraryCanvas"
                        visible: root.libraryMode
                        anchors.fill: parent
                        anchors.leftMargin: root.showRulers ? 19 : 0
                        anchors.topMargin: root.showRulers ? 19 : 0
                        editor: root.libraryEditor
                        MouseArea {
                            anchors.fill: parent
                            acceptedButtons: Qt.LeftButton | Qt.MiddleButton | Qt.RightButton
                            hoverEnabled: true
                            cursorShape: root.libraryEditor.activeTool === "pan" || (pressedButtons & Qt.MiddleButton) ? Qt.ClosedHandCursor :
                                root.libraryEditor.activeTool === "select" ? Qt.ArrowCursor : Qt.CrossCursor
                            onPressed: mouse => { librarySurface.forceActiveFocus(); librarySurface.press(mouse.x, mouse.y, mouse.button) }
                            onPositionChanged: mouse => librarySurface.move(mouse.x, mouse.y)
                            onReleased: mouse => librarySurface.release(mouse.x, mouse.y, mouse.button)
                            onExited: librarySurface.leave()
                            onCanceled: librarySurface.releaseGrab()
                            onWheel: event => { librarySurface.wheelZoom(event.x, event.y, event.angleDelta.y); event.accepted = true }
                        }
                    }
                    BoardPreview {
                        id: boardPreview
                        objectName: "boardPreview"
                        anchors.fill: parent
                        backend: root.backend
                        theme: root.colors
                        kind: root.previewMode ? root.previewKind : ""
                        showRulers: root.showRulers
                    }
                    StartPage {
                        id: startPage
                        objectName: "startPage"
                        visible: root.homeMode
                        anchors.fill: parent
                        backend: root.backend
                        theme: root.colors
                        onCreateRequested: newAction.trigger()
                        onOpenRequested: openAction.trigger()
                        onSampleRequested: root.newDocument(true)
                        onResumeRequested: root.resumeEditor()
                        onLibraryRequested: kind => root.newLibrary(kind)
                        onShortcutsRequested: shortcutsDialog.open()
                        onRecentRequested: path => root.openRecent(path)
                        onClearRequested: clearRecentDialog.open()
                    }
                }
            }

            PaneGrip {
                objectName: "rightGrip"
                visible: !root.homeMode && root.rightOpen
                Layout.fillHeight: true; Layout.preferredWidth: 3
                property real startWidth: 0
                onStarted: startWidth = sidebar.width
                onMoved: delta => root.rightSize = Math.max(197, Math.min(root.rightMax, startWidth - delta))
            }
            Rectangle {
                id: sidebar
                objectName: "inspectorDock"
                visible: !root.homeMode && root.rightOpen
                Layout.fillHeight: true
                Layout.preferredWidth: Math.min(root.rightSize, root.rightMax)
                color: theme.panel
                PropertyInspector {
                    anchors.fill: parent
                    visible: root.designMode && !root.measureMode && !root.arrayMode && !root.regionMode && root.rightPage === "properties"
                    backend: root.backend
                    onScopeRequested: keepoutLayersDialog.open()
                    onFocusRequested: surface.forceActiveFocus()
                }
                MeasurementInspector {
                    objectName: "measurementInspector"
                    anchors.fill: parent
                    visible: root.measureMode && root.rightPage === "properties"
                    design: surface
                    unit: backend.displayUnit
                    onExitRequested: { root.stopCanvasTool(); surface.forceActiveFocus() }
                    onFocusRequested: surface.forceActiveFocus()
                }
                ArrayInspector {
                    id: arrayInspector
                    anchors.fill: parent
                    visible: root.arrayMode && root.rightPage === "properties"
                    design: surface
                    boardMode: root.boardMode
                    onExitRequested: { root.stopCanvasTool(); surface.forceActiveFocus() }
                    onCancelRequested: { surface.cancel(); surface.forceActiveFocus() }
                    onFocusRequested: surface.forceActiveFocus()
                }
                RegionInspector {
                    id: regionInspector
                    anchors.fill: parent
                    visible: root.regionMode && root.rightPage === "properties"
                    design: surface
                    onExitRequested: { root.stopCanvasTool(); surface.forceActiveFocus() }
                    onFocusRequested: surface.forceActiveFocus()
                }
                InspectorLayers {
                    anchors.fill: parent
                    visible: root.boardMode && root.rightPage === "layers"
                    backend: root.backend
                    onStackupRequested: root.openStackup()
                    onRulesRequested: root.openRules()
                    onPoursRequested: root.openPours()
                    onFocusRequested: surface.forceActiveFocus()
                }
                SelectionFilter {
                    anchors.fill: parent
                    visible: !root.previewMode && !root.libraryMode && root.rightPage === "filters"
                    backend: root.backend
                }
                LibraryProperties {
                    objectName: "libraryInspector"
                    anchors.fill: parent
                    visible: root.libraryMode
                    editor: root.libraryEditor
                    onFocusRequested: librarySurface.forceActiveFocus()
                }
                PreviewInspector {
                    objectName: "previewInspector"
                    anchors.fill: parent
                    visible: root.previewMode
                    preview: boardPreview
                    backend: root.backend
                    theme: root.colors
                }
            }
            Rectangle {
                Layout.fillHeight: true
                Layout.preferredWidth: 26
                visible: !root.homeMode
                color: theme.title
                Column {
                    width: parent.width
                    ActionButton { width: parent.width; implicitHeight: 29; glyph: "pin"; iconSize: 14; active: root.rightOpen; tip: "展开 / 收起右侧面板"; onClicked: root.rightOpen = !root.rightOpen }
                    WorkspaceTab { objectName: "right-layers"; visible: root.boardMode; text: "图层"; vertical: true; active: root.rightOpen && root.rightPage === "layers"; onClicked: root.showRight("layers") }
                    WorkspaceTab { objectName: "right-filters"; visible: !root.libraryMode && !root.previewMode; text: "过滤"; vertical: true; active: root.rightOpen && root.rightPage === "filters"; onClicked: root.showRight("filters") }
                    WorkspaceTab { objectName: "right-properties"; text: "属性"; vertical: true; active: root.rightOpen && (root.previewMode || root.libraryMode || root.rightPage === "properties"); onClicked: if (root.previewMode) root.rightOpen = true; else root.showRight("properties") }
                }
            }
        }
        BottomDock {
            id: bottomDock
            objectName: "bottomDock"
            visible: !root.previewMode && !root.homeMode
            Layout.fillWidth: true
            backend: root.backend
            searchEnabled: root.designMode
            page: root.bottomPage
            panelHeight: Math.min(root.bottomSize, root.height * 0.45)
            onHeightRequested: value => root.bottomSize = Math.max(139, Math.min(root.height * 0.45, value))
            onPageRequested: page => root.showBottom(page, true)
            onPlaceRequested: symbol => {
                root.showBottom("", false)
                root.libraryEditor.hide()
                root.backend.useSymbol(symbol)
                root.showRight("properties")
                surface.forceActiveFocus()
            }
            onEntryRequested: (kind, identity) => root.openLibrary(kind, identity)
            onCreateEntry: kind => root.newLibrary(kind)
            onFocusRequested: root.focusCanvas()
            onSearchFitRequested: { surface.fitSelection(); root.focusCanvas() }
            onSearchEditRequested: replace => root.findDesign(replace, true)
        }
    }

    footer: Rectangle {
        height: 30
        color: theme.panelTop
        Rectangle { width: parent.width; height: 1; color: theme.stroke }
        RowLayout {
            anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8
            spacing: 8
            Rectangle { width: 5; height: 5; radius: 2.5; color: backend.statusError ? theme.error : theme.accent }
            SmallText { text: backend.statusText; color: backend.statusError ? theme.error : theme.text; Layout.fillWidth: true }
            SmallText { visible: !root.homeMode; text: root.pendingAlignment ? "点击参考对象 · Esc 取消" : root.previewMode ? (root.previewKind === "3d" ? "左键旋转 · 中键平移 · 滚轮缩放" : "拖动平移 · 滚轮缩放 · Shift+F 切换板面") : root.libraryMode ? "单击绘制或选择 · 滚轮缩放 · 中键平移" : backend.hint; Layout.fillWidth: true; Layout.preferredWidth: 275; font.pixelSize: 11 }
            StatusBadge { visible: !root.homeMode && !root.previewMode; label: root.libraryMode ? librarySurface.coordinates : backend.cursorText; monospaced: true }
            SmallText { visible: root.boardMode && backend.boardFlipped; objectName: "flippedViewStatus"; text: "底面视角"; color: theme.accent }
            StatusBadge { visible: root.designMode; label: root.boardMode ? backend.drawingLayer : backend.currentSheet; highlighted: true }
            StatusBadge { visible: root.designMode; label: backend.zoomText; monospaced: true; implicitWidth: 50 }
            SmallText { text: backend.conflict ? "磁盘冲突" : backend.filePath ? "r" + backend.revision : "OpenGL"; color: backend.conflict ? theme.error : theme.soft; font.pixelSize: 11 }
        }
    }

    Menu {
        id: measureMenu
        objectName: "measurementContext"
        onClosed: surface.forceActiveFocus()
        MenuItem {
            objectName: "measurementClearMenu"
            text: "清除测量结果"
            enabled: surface.measurementInfo.stage > 0 || surface.measurementInfo.count > 0
            onTriggered: surface.clearMeasurements()
        }
        MenuItem { text: "退出测量"; onTriggered: root.stopMeasurement() }
    }
    Menu {
        id: connectorMenu
        objectName: "connectorContext"
        onClosed: surface.forceActiveFocus()
        MenuItem {
            text: "没有同名关联标识"
            visible: !root.backend.connectorLinks.length
            enabled: false
            height: visible ? implicitHeight : 0
        }
        Instantiator {
            model: root.backend.connectorLinks
            delegate: MenuItem {
                required property var modelData
                objectName: "connector-jump-" + modelData.sheet + "-" + modelData.id
                text: "跳转到 " + modelData.title
                onTriggered: root.backend.focusObject("connector", modelData.id, modelData.sheet)
            }
            onObjectAdded: (index, item) => connectorMenu.insertItem(index + 1, item)
            onObjectRemoved: (index, item) => connectorMenu.removeItem(item)
        }
        MenuSeparator {}
        MenuItem { action: similarAction }
    }
    Menu {
        id: busMenu
        objectName: "busContext"
        onClosed: surface.forceActiveFocus()
        MenuItem { objectName: "busFanoutMenu"; text: "扇出总线分支…"; onTriggered: fanoutDialog.open() }
        MenuItem { action: similarAction }
        MenuItem { action: copyAction }
        MenuItem { text: "删除总线"; onTriggered: backend.remove() }
    }
    Menu {
        id: blockMenu
        objectName: "blockContext"
        onClosed: surface.forceActiveFocus()
        MenuItem { objectName: "blockExpandMenu"; text: "展开子图页"; onTriggered: backend.crossProbe() }
        MenuItem { action: similarAction }
        MenuItem { action: copyAction }
        MenuItem { text: "删除模块符号"; onTriggered: backend.remove() }
    }
    ToolbarPreferences { id: toolbarPreferences; anchors.centerIn: parent; backend: root.backend; onClosed: root.focusCanvas() }
    LayoutSpacingDialog { id: layoutSpacingDialog; anchors.centerIn: parent; backend: root.backend; onClosed: root.focusCanvas() }
    FindDialog { id: findDialog; anchors.centerIn: parent; backend: root.backend; onResultsRequested: root.showBottom("search", false); onClosed: root.focusCanvas() }
    SimilarDialog { id: similarDialog; anchors.centerIn: parent; backend: root.backend; onResultsRequested: root.showBottom("search", false); onClosed: root.focusCanvas() }
    Menu {
        id: objectEditMenu
        objectName: "objectEditMenu"
        onClosed: surface.forceActiveFocus()
        MenuItem { action: copyAction }
        MenuItem { action: pasteAction }
        MenuItem { action: cutAction }
        MenuItem { objectName: "objectSimilarMenu"; action: similarAction; enabled: backend.selectionCount > 0 }
        MenuItem { text: "删除选中对象"; enabled: backend.canRemove; onTriggered: backend.remove() }
    }
    BusFanoutDialog {
        id: fanoutDialog
        design: surface
        theme: root.colors
        x: root.width - width - 12
        y: Math.max(50, (parent.height - height) / 2)
        onClosed: { surface.clearFanoutPreview(); surface.forceActiveFocus() }
    }
    PortPlacementDialog { id: portPlacementDialog; anchors.centerIn: parent; backend: root.backend; onClosed: surface.forceActiveFocus() }
    LibraryEntryDialog {
        id: libraryEntry
        backend: root.backend
        onSaved: (kind, identity) => {
            if (kind === "device") {
                root.showBottom("projectLibrary", false)
                bottomDock.selectLibrary(kind, identity)
            } else root.openLibrary(kind, identity)
        }
        onClosed: root.focusCanvas()
    }
    SheetNameDialog { id: sheetNameDialog; anchors.centerIn: parent; backend: root.backend; onClosed: surface.forceActiveFocus() }
    Dialog {
        id: removeSheetDialog
        objectName: "removeSheetDialog"
        property var entry: null
        anchors.centerIn: parent
        title: "删除图页"
        width: 390
        modal: true
        contentItem: SmallText {
            text: removeSheetDialog.entry ? "删除「" + removeSheetDialog.entry.name + "」及其中所有原理图对象？" : ""
            wrapMode: Text.Wrap; elide: Text.ElideNone; color: theme.text
        }
        footer: RowLayout {
            spacing: 7
            Item { Layout.fillWidth: true }
            ActionButton { text: "取消"; outlined: true; onClicked: removeSheetDialog.close() }
            ActionButton {
                objectName: "removeSheetApply"
                text: "删除图页"; primary: true
                onClicked: if (root.backend.removeSheet(removeSheetDialog.entry.id)) removeSheetDialog.close()
            }
            Item { Layout.preferredWidth: 7 }
        }
        onClosed: surface.forceActiveFocus()
    }
    Dialog {
        id: sheetScopeDialog
        objectName: "sheetScopeDialog"
        anchors.centerIn: parent
        title: "工程设置 · 原理图"
        width: 435
        modal: true
        onOpened: globalLabels.checked = root.backend.globalLabels
        onClosed: surface.forceActiveFocus()
        contentItem: ColumnLayout {
            spacing: 6
            CheckBox { id: globalLabels; objectName: "globalLabelsToggle"; text: "普通网络标签跨页连接"; Layout.fillWidth: true }
            SmallText {
                Layout.fillWidth: true; elide: Text.ElideNone; wrapMode: Text.Wrap
                text: "关闭后，普通同名标签只连接各自图页。跨页连接标识仍会连到其他图页的同名标识。已布线的 PCB 需要重新同步并检查。"
            }
        }
        footer: RowLayout {
            spacing: 7
            Item { Layout.fillWidth: true }
            ActionButton { text: "取消"; outlined: true; onClicked: sheetScopeDialog.close() }
            ActionButton { objectName: "sheetScopeApply"; text: "应用"; primary: true; onClicked: if (root.backend.setGlobalLabels(globalLabels.checked)) sheetScopeDialog.close() }
            Item { Layout.preferredWidth: 7 }
        }
    }

    Dialog {
        id: newProjectDialog
        objectName: "newProjectDialog"
        anchors.centerIn: parent
        width: 365
        modal: true
        title: "新建工程"
        onOpened: { projectNameInput.forceActiveFocus(); projectNameInput.selectAll() }
        onClosed: root.focusCanvas()
        contentItem: ColumnLayout {
            spacing: 8
            SmallText { text: "工程名称" }
            TextField { id: projectNameInput; objectName: "projectNameInput"; Layout.fillWidth: true; selectByMouse: true; maximumLength: 120; onAccepted: if (text.trim()) root.createProject() }
        }
        footer: RowLayout {
            spacing: 7
            Item { Layout.fillWidth: true }
            ActionButton { text: "取消"; outlined: true; onClicked: newProjectDialog.close() }
            ActionButton { objectName: "createProjectConfirm"; text: "创建"; primary: true; enabled: !!projectNameInput.text.trim(); onClicked: root.createProject() }
            Item { Layout.preferredWidth: 7 }
        }
    }
    Dialog {
        id: clearRecentDialog
        objectName: "clearRecentDialog"
        anchors.centerIn: parent
        width: 374
        modal: true
        title: "清除最近工程"
        contentItem: SmallText { text: "只清除打开记录，磁盘上的工程文件会保留。"; color: theme.text; topPadding: 10; bottomPadding: 12 }
        onClosed: root.focusCanvas()
        footer: RowLayout {
            spacing: 7
            Item { Layout.fillWidth: true }
            ActionButton { objectName: "clearRecentCancel"; text: "取消"; outlined: true; onClicked: clearRecentDialog.close() }
            ActionButton { objectName: "clearRecentConfirm"; text: "清除记录"; primary: true; onClicked: { backend.clearRecentProjects(); clearRecentDialog.close() } }
            Item { Layout.preferredWidth: 7 }
        }
    }
    SystemDialogs.FileDialog {
        id: openDialog
        objectName: "openProjectDialog"
        title: "打开 GenCircuit 工程"
        nameFilters: ["GenCircuit 工程 (*.gcp)", "所有文件 (*)"]
        onAccepted: if (backend.openProject(selectedFile)) root.resetProjectView()
        onRejected: root.focusCanvas()
    }
    SystemDialogs.FileDialog {
        id: saveDialog
        objectName: "saveProjectDialog"
        title: "保存 GenCircuit 工程"
        fileMode: SystemDialogs.FileDialog.SaveFile
        defaultSuffix: "gcp"
        nameFilters: ["GenCircuit 工程 (*.gcp)"]
        onAccepted: { backend.saveProject(selectedFile); root.focusCanvas() }
        onRejected: root.focusCanvas()
    }
    SystemDialogs.FileDialog {
        id: imageDialog
        objectName: "schematicImageDialog"
        title: "放置图片"
        nameFilters: ["图片 (*.png *.jpg *.jpeg *.bmp *.webp)", "所有文件 (*)"]
        function resumeCanvas() { Qt.callLater(function() { root.requestActivate(); surface.forceActiveFocus() }) }
        onAccepted: { backend.openSchematicImage(selectedFile); resumeCanvas() }
        onRejected: resumeCanvas()
    }
    SystemDialogs.FileDialog {
        id: exportDialog
        objectName: "exportDialog"
        readonly property bool pdf: root.exportKind.startsWith("pdf")
        title: pdf ? (root.exportKind === "pdf-sheet" ? "导出当前图页 PDF" : "导出整份原理图 PDF") :
            root.exportKind === "gerber" ? "导出 Gerber ZIP" : "导出 BOM CSV"
        fileMode: SystemDialogs.FileDialog.SaveFile
        defaultSuffix: pdf ? "pdf" : root.exportKind === "gerber" ? "zip" : "csv"
        nameFilters: pdf ? ["PDF (*.pdf)"] : root.exportKind === "gerber" ? ["Gerber ZIP (*.zip)"] : ["BOM CSV (*.csv)"]
        onAccepted: { backend.exportProject(root.exportKind, selectedFile); surface.forceActiveFocus() }
    }
    PlacementExportDialog {
        id: placementExport
        backend: root.backend
        theme: root.colors
        onChooseTarget: options => { root.placementOptions = options; placementFile.open() }
        onClosed: surface.forceActiveFocus()
    }
    SystemDialogs.FileDialog {
        id: placementFile
        objectName: "placementFileDialog"
        title: "保存坐标文件"
        fileMode: SystemDialogs.FileDialog.SaveFile
        defaultSuffix: root.placementOptions.file_type
        nameFilters: [defaultSuffix.toUpperCase() + " (*." + defaultSuffix + ")"]
        onAccepted: { backend.exportPlacement(selectedFile, root.placementOptions); surface.forceActiveFocus() }
        onRejected: surface.forceActiveFocus()
    }
    SystemDialogs.FileDialog {
        id: previewPngDialog
        objectName: "previewPngDialog"
        title: "导出预览图片"
        fileMode: SystemDialogs.FileDialog.SaveFile
        defaultSuffix: "png"
        nameFilters: ["PNG (*.png)"]
        onAccepted: { boardPreview.capture(selectedFile); root.focusCanvas() }
        onRejected: root.focusCanvas()
    }
    StackupDialog { id: stackupDialog; anchors.centerIn: parent; backend: root.backend; onClosed: surface.forceActiveFocus() }
    BoardRulesDialog { id: netClassDialog; anchors.centerIn: parent; backend: root.backend; theme: root.colors; onClosed: surface.forceActiveFocus() }
    BoardPoursDialog { id: pourManager; x: 66; y: 98; backend: root.backend; theme: root.colors; onClosed: surface.forceActiveFocus() }
    KeepoutLayersDialog { id: keepoutLayersDialog; anchors.centerIn: parent; backend: root.backend; theme: root.colors; onClosed: surface.forceActiveFocus() }
    Dialog {
        id: shortcutsDialog
        anchors.centerIn: parent
        title: "快捷键"
        width: 404
        modal: true
        standardButtons: Dialog.Close
        onClosed: root.focusCanvas()
        contentItem: SmallText {
            text: "Ctrl+A  全选    Ctrl+C／X／V  复制／剪切／粘贴\nShift+点击  加选    Ctrl+拖动  复制\nCtrl+F  查找对象    F8  设计检查\nF  适应全部（原理图）／翻转板子（PCB）\nHome  PCB 适应全部    Shift+F  2D 预览切换板面\nW  导线    Alt+B  总线    Tab  放置端口参数\nL  网络标签    Shift+L  跨页标识\nAlt+L  折线    Alt+A  圆弧    Alt+Z  贝塞尔\nAlt+R  矩形    N  非连接    T  文本    F2  重命名\nX  PCB 布线    V  过孔 / 换层    E  铺铜\nAlt+M  PCB 测量距离    Shift+C  清除测量\nShift+P  PCB 元件区域分布\nCtrl+Shift+G  对齐网格    Ctrl+Shift+L  左对齐\nR  旋转    Delete  删除    Enter  确认预览 / 结束绘制\nEsc  取消    中键  平移    滚轮  缩放"
            lineHeight: 1.4
        }
    }
    Dialog {
        id: discardDialog
        objectName: "discardDialog"
        anchors.centerIn: parent
        width: 365
        modal: true
        title: "有尚未保存的改动"
        contentItem: SmallText { text: "要放弃本次改动吗？"; color: theme.text; topPadding: 10; bottomPadding: 12 }
        footer: RowLayout {
            spacing: 8
            Item { Layout.fillWidth: true }
            ActionButton { objectName: "discardCancel"; text: "取消"; outlined: true; onClicked: { root.deferredAction = null; discardDialog.close(); root.focusCanvas() } }
            ActionButton {
                objectName: "discardConfirm"
                text: "放弃改动"
                primary: true
                onClicked: {
                    const action = root.deferredAction
                    root.deferredAction = null
                    discardDialog.close()
                    if (action) action()
                }
            }
            Item { Layout.preferredWidth: 7 }
        }
    }
}
