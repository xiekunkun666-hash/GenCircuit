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
    required property PanelLayout panelLayout
    readonly property LibraryEditor libraryEditor: backend.libraryEditor
    readonly property string activeDocument: backend.documentLayout.active
    readonly property string previewKind: activeDocument.startsWith("preview:") ? activeDocument.slice(8) : ""
    readonly property bool homeMode: startSelected || !backend.hasProject
    readonly property bool emptyMode: !homeMode && !activeDocument
    readonly property bool libraryMode: !homeMode && (activeDocument.startsWith("symbol:") || activeDocument.startsWith("footprint:"))
    readonly property bool previewMode: !homeMode && previewKind !== ""
    readonly property bool boardMode: designMode && backend.mode === "pcb"
    readonly property bool designMode: !homeMode && !emptyMode && !libraryMode && !previewMode
    readonly property bool splitMode: !homeMode && backend.documentLayout.multiple
    readonly property bool measureMode: boardMode && backend.activeTool === "measure"
    readonly property bool pairRouteMode: boardMode && backend.activeTool === "route-diff"
    readonly property bool copperRouteMode: boardMode && ["route", "route-diff"].includes(backend.activeTool)
    readonly property bool stretchMode: boardMode && backend.activeTool === "stretch"
    readonly property bool tuningMode: boardMode && ["tune", "tune-diff"].includes(backend.activeTool)
    readonly property bool arrayMode: designMode && backend.activeTool === "array"
    readonly property bool regionMode: boardMode && backend.activeTool === "region"
    onBoardModeChanged: {
        if (!boardMode && pcbFanout.visible) pcbFanout.close()
        if (!boardMode && pcbAutoRoute.visible) pcbAutoRoute.close()
    }
    readonly property Theme colors: theme
    readonly property BoardPreview boardPreview: previewKind === "3d" ? orbitPreview : facePreview
    readonly property bool canvasFocused: designMode && surface.activeFocus || libraryMode && librarySurface.activeFocus || previewMode && boardPreview.canvasFocused
    property bool startSelected: false
    property int arrangementStage: 0
    property string arrangementTool: ""
    property bool showToolbar: true
    property bool showRulers: true
    readonly property string panelContext: homeMode ? "home" : libraryMode ? "library" : previewMode ? "preview" : backend.mode
    readonly property var navigationPanels: ["sheets", "nets", "parts", "objects"]
    readonly property var availablePanels: {
        const bottom = ["library", "projectLibrary", "log", "checks"]
        if (homeMode) return ["homeProjects"]
        if (emptyMode) return ["sheets", "projectLibrary", "log"]
        if (libraryMode) return ["libraryNavigator", "libraryProperties", ...bottom]
        if (previewMode) return [...navigationPanels, "previewProperties"]
        return [...navigationPanels, ...(boardMode ? ["layers"] : []), "filters", "properties", ...bottom,
            ...(backend.findResult.view === backend.mode ? ["search"] : [])]
    }
    readonly property bool leftOpen: !!docks.shownIn("left")
    readonly property bool rightOpen: !!docks.shownIn("right")
    readonly property string rightPage: docks.panelSelected("right")
    readonly property string bottomPage: docks.shownIn("bottom")
    readonly property bool checksVisible: docks.shown("checks")
    property string observedMode: ""
    property string observedTool: ""
    property string observedSelection: ""
    property string pendingAlignment: ""
    property bool edgeReference: false
    property bool centerReference: false
    property var deferredAction: null
    property bool allowClose: false
    property bool customCaption: false
    property bool captionMaxHovered: false
    property bool captionMaxPressed: false
    signal captionMinimizeRequested()
    signal captionMaximizeRequested()
    signal captionCloseRequested()
    property string exportKind: "gerber"
    property var bomGrouping: backend.designatorChoices.bomFields.map(field => field.key)
    property var bomExportFields: []
    property var placementOptions: ({file_type: "csv"})
    width: 1420
    height: 900
    minimumWidth: 1000
    minimumHeight: 660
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
        visible: root.designMode && root.boardMode === boardOnly
        height: visible ? implicitHeight : 0
        enabled: visible
    }
    component LibraryItem: MenuItem {
        property string kindOnly: ""
        visible: root.libraryMode && (!kindOnly || root.libraryEditor.kind === kindOnly)
        height: visible ? implicitHeight : 0
        enabled: visible
    }
    component PadOutlineHint: Rectangle {
        id: outlineHint
        required property var outlineTool
        required property string mode
        readonly property bool editing: mode === "padoutline"
        visible: mode === "shapedpad" || editing
        anchors.top: parent.top; anchors.topMargin: 11; anchors.horizontalCenter: parent.horizontalCenter
        width: Math.max(0, Math.min(parent.width - 24, 402)); height: 48
        radius: 8; color: theme.panel; border.color: theme.accentBorder
        RowLayout {
            anchors.fill: parent; anchors.margins: 8; spacing: 8
            Rectangle {
                Layout.preferredWidth: 29; Layout.preferredHeight: 29; radius: 6; color: theme.selected
                visible: outlineHint.width > 230
                Mark { anchors.centerIn: parent; width: 18; height: 18; glyph: "shapedpad"; ink: theme.accent }
            }
            ColumnLayout {
                Layout.fillWidth: true; Layout.minimumWidth: 0; spacing: 1
                Text {
                    Layout.fillWidth: true; elide: Text.ElideRight
                    text: outlineHint.editing ? "编辑焊盘形状" : "放置异形焊盘"
                    color: theme.text; font.pixelSize: 12; font.weight: Font.DemiBold
                }
                Text {
                    Layout.fillWidth: true; elide: Text.ElideRight
                    text: outlineHint.editing ? "拖顶点 · 双击改坐标 / 加点 · Delete 删点" : "点击加点 · 右键 / Enter 闭合 · Esc 取消"
                    color: theme.muted; font.pixelSize: 11
                }
            }
            ActionButton {
                visible: !outlineHint.editing && outlineHint.width > 190
                outlined: true; Layout.preferredHeight: 27
                text: (outlineHint.outlineTool ? outlineHint.outlineTool.cornerLabel : "45°") + " · L"
                tip: "切换 45°、90°、任意角度"
                onClicked: { outlineHint.outlineTool.cycleCorner(); root.focusCanvas() }
            }
        }
    }
    component ArrangementItem: MenuItem {
        id: entry
        required property string chord
        property string glyph: ""
        contentItem: RowLayout {
            spacing: 14
            Mark { visible: !!entry.glyph; Layout.preferredWidth: 17; Layout.preferredHeight: 17; glyph: entry.glyph; ink: theme.muted }
            SmallText { text: entry.text; color: entry.enabled ? theme.text : theme.soft }
            Item { Layout.fillWidth: true }
            SmallText { text: entry.chord; font.family: "monospace"; color: entry.enabled ? theme.accent : theme.soft }
        }
        background: Rectangle { color: entry.highlighted ? theme.selected : "transparent"; radius: 4 }
    }
    component SchematicItem: ArrangementItem {
        visible: root.designMode && !root.boardMode
        height: visible ? implicitHeight : 0
        enabled: visible
    }
    component PreviewPane: BoardPreview {
        readonly property var frame: root.homeMode ? null : workspaceArea.frameFor("preview:" + kind)
        objectName: root.previewKind === kind ? "boardPreview" : "boardPreview-" + kind
        x: frame ? frame.x : 0; y: frame ? frame.y : 0
        width: frame ? frame.width : 0; height: frame ? frame.height : 0
        visible: frame !== null
        backend: root.backend
        theme: root.colors
        showRulers: root.showRulers
        onActivationRequested: root.openDocument("preview:" + kind)
    }

    function switchView(view) {
        openDocument(view === "pcb" ? "pcb" : "sheet:" + backend.currentSheet)
    }
    function switchSheet(sheet) {
        openDocument("sheet:" + sheet)
    }
    function openDocument(document) {
        if (document !== activeDocument && designMode) {
            jumpPanel.dismiss(false)
            stopCanvasTool()
            surface.leave()
            surface.releaseGrab()
        }
        if (!backend.openDocument(document)) return
        startSelected = false
        focusCanvas()
    }
    function closeTabs(document, mode) {
        const closesActive = mode === "all" || (mode === "one" && document === activeDocument) || (mode === "others" && document !== activeDocument)
        if (designMode && closesActive) stopCanvasTool()
        if (backend.documentLayout.closeTabs(document, mode)) {
            if (emptyMode) docks.reveal("sheets")
            focusCanvas()
        }
    }
    function arrangeWindows(mode) {
        resetArrangementKeys()
        backend.documentLayout.arrange(mode)
        focusCanvas()
    }
    function resetArrangementKeys() {
        const waiting = arrangementStage !== 0
        arrangementStage = 0
        if (arrangementTimer) arrangementTimer.stop()
        return waiting
    }
    function startArrangementKeys() {
        if (boardMode && ["route", "route-diff"].includes(backend.activeTool)) { surface.insertVia(); return }
        arrangementStage = 1
        arrangementTool = backend.activeTool
        arrangementTimer.restart()
    }
    function finishArrangementKeys(allowVia) {
        const via = allowVia && arrangementStage === 1 && surface.activeFocus && boardMode && backend.activeTool === arrangementTool
        resetArrangementKeys()
        if (via) surface.insertVia()
    }
    function activateSplitCanvas(document, position, modifiers, delta) {
        openDocument(document)
        Qt.callLater(function() {
            if (!root.splitMode || root.activeDocument !== document) return
            const canvas = root.libraryMode ? librarySurface : surface
            const ruler = canvas.rulerViewport
            if (!ruler.scale || Math.min(canvas.width, canvas.height) < 40) return
            const x = ruler.x + position.x * ruler.scale * (ruler.xDirection || 1)
            const y = ruler.y + position.y * ruler.scale
            if (x < 0 || y < 0 || x >= canvas.width || y >= canvas.height) return
            if (delta) canvas.wheelZoom(x, y, delta)
            else {
                canvas.press(x, y, Qt.LeftButton, modifiers)
                if (root.libraryMode) canvas.release(x, y, Qt.LeftButton)
                else canvas.release(x, y, Qt.LeftButton, modifiers)
            }
        })
    }
    function showTabContext(document, anchor, x, y) {
        windowTabMenu.document = document
        windowTabMenu.splittable = backend.documentLayout.canSplit(document)
        windowTabMenu.popup(anchor, x, y)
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
        if (kind === "device") libraryEntry.begin(kind, identity)
        else openDocument(kind + ":" + identity)
    }
    function pickLibraryTool(tool) {
        libraryEditor.setTool(tool)
        docks.reveal("libraryProperties")
        librarySurface.forceActiveFocus()
    }
    function showLibraryWizard() {
        docks.reveal("libraryNavigator")
        libraryNavigator.showWizard()
    }
    function focusCanvas() {
        if (homeMode) startPage.forceActiveFocus()
        else if (previewMode) boardPreview.focusView()
        else if (libraryMode) librarySurface.forceActiveFocus()
        else if (emptyMode) emptyWorkspace.forceActiveFocus()
        else surface.forceActiveFocus()
    }
    function resumeCanvas() {
        Qt.callLater(function() {
            if (!root.visible) return
            root.requestActivate()
            root.focusCanvas()
        })
    }
    function openPreview(kind) {
        openDocument("preview:" + kind)
    }
    function newSheet() {
        resetNavigation()
        docks.reveal("sheets")
        sheetNameDialog.begin("")
    }
    function pickTool(tool) {
        if (tool === "array" && !arrayAction.enabled) return
        if (tool === "region" && (!boardMode || !backend.canPlaceInRegion)) return
        if (tool !== "select" && pcbFanout.visible) pcbFanout.close()
        pendingAlignment = ""
        if (tool === "stretch") surface.startStretch()
        else backend.setTool(tool)
        if (tool === "select") backend.setSelectionMode("rect")
        if (tool === "part") { bottomDock.showParts(); showBottom("library", false) }
        else if (bottomPage === "library") docks.dismiss("library")
        if (!["select", "pan", "wire"].includes(tool)) showRight("properties")
        if (tool === "array") arrayInspector.begin()
        if (tool === "region") regionInspector.begin()
        surface.forceActiveFocus()
    }
    function openTablePlacement() {
        if (!designMode || boardMode) return
        resetArrangementKeys()
        pendingAlignment = ""
        jumpPanel.dismiss(false)
        tablePlacementDialog.begin()
    }
    function tableCommand(command) {
        surface.forceActiveFocus()
        if (command === "merge" && surface.tableTool.info.mergeWarn) tableMergeDialog.open()
        else surface.tableTool.command(command)
    }
    function removeDesignObject() {
        if (surface.tableTool.cellMode) surface.tableTool.command("clearText")
        else if (backend.activeTool === "padoutline") surface.padOutline.deleteVertex()
        else backend.remove()
    }
    function stopCanvasTool() {
        if (["measure", "array", "region", "transfer"].includes(backend.activeTool)) backend.setTool("select")
    }
    function finishCanvasTool() {
        if (arrayMode) arrayInspector.apply()
        else if (regionMode) regionInspector.apply()
        else surface.finish()
    }
    function clearRoutes(scope) {
        if (pcbFanout.visible) pcbFanout.close()
        if (surface.routeBatch.prepareClear(scope)) clearRoutingDialog.open()
        else focusCanvas()
    }
    function openAutoRoute(scope) {
        if (pcbFanout.visible) pcbFanout.close()
        if (pcbAutoRoute.visible) pcbAutoRoute.close()
        if (pcbSketchRoute.visible) pcbSketchRoute.close()
        pickTool("select")
        pcbAutoRoute.begin(scope)
    }
    function openSketchRoute() {
        if (pcbFanout.visible) pcbFanout.close()
        if (pcbAutoRoute.visible) pcbAutoRoute.close()
        if (pcbSketchRoute.visible) pcbSketchRoute.close()
        pickTool("select")
        pcbSketchRoute.begin()
    }
    function chooseSelection(mode) {
        pendingAlignment = ""
        backend.setSelectionMode(mode)
        surface.forceActiveFocus()
    }
    function showRight(page) {
        docks.reveal(page)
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
        if (!page) panelLayout.setExpanded("bottom", panelContext, false)
        else if (toggle && docks.shown(page)) docks.dismiss(page)
        else {
            const alreadyChecking = page === "checks" && checksVisible
            docks.reveal(page)
            if (alreadyChecking) backend.runChecks()
        }
    }
    function syncCheckPanel() {
        if (checksVisible && !backend.drawerOpen) backend.runChecks()
        else if (!checksVisible && backend.drawerOpen) backend.closeChecks()
    }
    function resetNavigation() {
        for (let index = 0; index < navigationViews.count; ++index) navigationViews.itemAt(index)?.navigator.reset()
    }
    function locate() {
        const panel = homeMode ? "homeProjects" : libraryMode ? "libraryNavigator" : emptyMode ? "sheets" : "objects"
        docks.reveal(panel)
        Qt.callLater(function() {
            if (root.homeMode) homeProjects.search()
            else if (root.libraryMode) libraryNavigator.showSearch()
            else navigationViews.itemAt(root.emptyMode ? 0 : 3)?.navigator.showSearch()
        })
    }
    function findDesign(replace, fromResults) {
        if (!designMode) { locate(); return }
        jumpPanel.dismiss(false)
        if (boardMode || (fromResults && backend.findResult.type === "similar"))
            similarDialog.begin(fromResults ? similarDialog.sampleMode : false, fromResults)
        else findDialog.begin(replace)
    }
    function revealJump(row) {
        if (!row) { surface.clearJumpMarker(); return }
        if (row.sheet) backend.setSheet(row.sheet)
        if (row.at) surface.jumpTo(row.at[0], row.at[1], row.kind === "part" || row.kind === "net")
    }
    function openJump(kind, sheet) {
        if (!designMode) return
        if (kind === "part" || kind === "net") { jumpPanel.begin(kind === "net" ? "net" : "ref"); return }
        jumpPanel.dismiss(false)
        if (kind === "point") { jumpCoordinateDialog.begin(); return }
        const report = backend.jumpTargets(kind === "sheet" ? {kind: kind, sheet: sheet} : {kind: kind})
        if (report.count) revealJump(report.rows[0])
        Qt.callLater(root.focusCanvas)
    }
    function guarded(action) {
        if (backend.dirty) {
            deferredAction = action
            discardDialog.open()
        } else action()
    }
    function resetProjectView() {
        startSelected = false
        resetNavigation()
        findDialog.clearQuery()
        similarDialog.viewKey = ""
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
        else if (kind === "bom") bomDialog.begin(false, bomGrouping, bomExportFields.length > 0)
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
        boardRulesDialog.open()
    }
    function openNetGroup(kind, identity) {
        const view = boardMode ? "pcb" : "schematic"
        if (kind === "diffpair") diffPairDialog.begin(view, identity)
        else netGroupDialog.begin(view, kind, identity)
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
    onDesignModeChanged: if (!designMode) {
        pendingAlignment = ""
        if (jumpPanel) jumpPanel.dismiss(false)
    }
    onActiveDocumentChanged: resetArrangementKeys()
    onCanvasFocusedChanged: if (!canvasFocused) resetArrangementKeys()
    onChecksVisibleChanged: Qt.callLater(root.syncCheckPanel)
    Component.onCompleted: {
        observedMode = backend.mode
        observedTool = backend.activeTool
        observedSelection = backend.selectionTitle
        Qt.callLater(root.syncCheckPanel)
    }
    Connections {
        target: root.backend
        function onResetViewport() {
            jumpPanel.dismiss(false)
            facePreview.resetAppearance()
            orbitPreview.resetAppearance()
            librarySurface.reset()
            root.startSelected = false
            Qt.callLater(root.syncCheckPanel)
        }
        function onSettingsChanged() {
            if (root.observedMode !== root.backend.mode) {
                jumpPanel.dismiss(false)
                root.observedMode = root.backend.mode
                root.pendingAlignment = ""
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
                if (selected && !root.panelLayout.state.hidden.includes("properties")) root.showRight("properties")
            }
        }
    }

    Action { id: newAction; text: "新建工程"; shortcut: StandardKey.New; onTriggered: root.newDocument(false) }
    Action { id: newSheetAction; text: "新建图页…"; enabled: backend.hasProject && !root.homeMode; onTriggered: root.newSheet() }
    Action { id: openAction; text: "打开工程…"; shortcut: StandardKey.Open; onTriggered: root.guarded(function() { openDialog.open() }) }
    Action { id: saveAction; text: "保存工程"; enabled: backend.hasProject; shortcut: StandardKey.Save; onTriggered: root.saveDocument(false) }
    Action { id: saveAsAction; text: "另存为…"; enabled: backend.hasProject; shortcut: "Ctrl+Shift+S"; onTriggered: root.saveDocument(true) }
    Action { id: undoAction; text: "撤销"; enabled: !root.homeMode && backend.canUndo; shortcut: StandardKey.Undo; onTriggered: backend.undo() }
    Action { id: redoAction; text: "重做"; enabled: !root.homeMode && backend.canRedo; shortcut: StandardKey.Redo; onTriggered: backend.redo() }
    Action {
        id: copyAction; text: "复制"
        enabled: root.libraryMode ? root.libraryEditor.canCopy : root.designMode && backend.canCopy
        onTriggered: {
            if (root.libraryMode) root.libraryEditor.copySelection()
            else if (surface.tableTool.cellMode) surface.tableTool.copy(false)
            else backend.copySelection()
            root.focusCanvas()
        }
    }
    Action {
        id: cutAction; text: "剪切"
        enabled: root.libraryMode ? root.libraryEditor.canCopy : root.designMode && backend.canCut
        onTriggered: {
            if (root.libraryMode) root.libraryEditor.cutSelection()
            else if (surface.tableTool.cellMode) surface.tableTool.copy(true)
            else backend.cutSelection()
            root.focusCanvas()
        }
    }
    Action { id: pasteAction; text: "粘贴"; enabled: root.libraryMode ? root.libraryEditor.canPaste : root.designMode && (surface.tableTool.cellMode ? surface.tableTool.canPaste : backend.canPaste); onTriggered: { if (root.libraryMode) librarySurface.paste(); else surface.paste(); root.focusCanvas() } }
    Action { id: arrayAction; text: "阵列对象…"; enabled: root.designMode && backend.canArray; onTriggered: root.pickTool("array") }
    Action {
        id: transferLayoutAction
        text: "布局传递"
        enabled: root.designMode && !root.boardMode && backend.canTransferLayout
        onTriggered: {
            root.resetArrangementKeys()
            root.pendingAlignment = ""
            jumpPanel.dismiss(false)
            backend.beginLayoutTransfer()
            root.focusCanvas()
        }
    }
    Action { id: selectAllAction; text: "全部"; enabled: root.designMode || root.libraryMode; onTriggered: { if (root.libraryMode) root.libraryEditor.selectAll(); else surface.selectAll(); root.focusCanvas() } }
    Action {
        id: findAction
        text: root.designMode ? (root.boardMode ? "查找…" : "查找替换…") : "查找对象"
        enabled: !root.previewMode
        shortcut: StandardKey.Find; onTriggered: root.findDesign(false, false)
    }
    Action {
        id: similarAction
        text: "查找相似对象…"; enabled: root.designMode
        shortcut: "Ctrl+Shift+F"; onTriggered: { jumpPanel.dismiss(false); similarDialog.begin(true, false) }
    }
    Action { id: fitAction; text: "适应全部"; onTriggered: if (root.previewMode) boardPreview.fit(); else if (root.libraryMode) librarySurface.fit(); else backend.fit() }
    Action { id: preview2dAction; text: "2D 预览"; onTriggered: root.openPreview("2d") }
    Action { id: preview3dAction; text: "3D 预览"; onTriggered: root.openPreview("3d") }
    Action { id: previewPngAction; text: "导出图片…"; enabled: root.previewMode && !root.boardPreview.glError; onTriggered: { previewPngDialog.sourcePreview = root.boardPreview; previewPngDialog.open() } }
    Action {
        id: syncAction
        enabled: root.designMode && !syncDialog.visible
        text: root.boardMode ? "从原理图导入变更" : "更新/转换原理图到PCB"
        shortcut: "Alt+I"
        onTriggered: { jumpPanel.dismiss(false); syncDialog.begin("pcb") }
    }
    Action {
        id: syncBackAction
        enabled: root.designMode && !syncDialog.visible
        text: root.boardMode ? "更新PCB到原理图" : "从PCB导入变更"
        onTriggered: { jumpPanel.dismiss(false); syncDialog.begin("schematic") }
    }
    Action {
        id: checkAction
        text: root.libraryMode ? "检查" + (root.libraryEditor.kind === "symbol" ? "符号" : "封装") : root.boardMode ? "运行 PCB 设计规则检查" : "运行原理图电气检查"
        shortcut: "F8"
        enabled: root.designMode || root.libraryMode
        onTriggered: if (root.libraryMode) root.libraryEditor.check(); else root.showBottom("checks", false)
    }
    Action { id: gerberAction; text: "导出 Gerber ZIP…"; onTriggered: root.openExport("gerber") }
    Action { id: bomAction; text: "导出 BOM…"; enabled: backend.hasProject; onTriggered: root.openExport("bom") }
    Action { id: cplAction; text: "坐标文件…"; enabled: root.boardMode; onTriggered: root.openExport("cpl") }
    Action { id: rebuildPoursAction; text: "重建全部铺铜"; enabled: root.boardMode; onTriggered: backend.rebuildPours() }
    Action { id: measureAction; text: "测量距离"; enabled: root.boardMode; shortcut: "Alt+M"; onTriggered: root.pickTool("measure") }

    Shortcut { sequence: "F"; enabled: surface.activeFocus || librarySurface.activeFocus; onActivated: if (root.boardMode) backend.flipBoardView(); else fitAction.trigger() }
    Shortcut { sequence: "Home"; enabled: surface.activeFocus && root.boardMode; onActivated: fitAction.trigger() }
    Shortcut { sequence: "Home"; enabled: root.previewMode && boardPreview.canvasFocused; onActivated: fitAction.trigger() }
    Shortcut { sequence: "Shift+F"; enabled: root.previewMode && boardPreview.canvasFocused && root.previewKind === "2d"; onActivated: boardPreview.flipSide() }
    Shortcut { sequence: "Escape"; enabled: root.previewMode && boardPreview.canvasFocused; onActivated: if (!root.resetArrangementKeys()) root.switchView("pcb") }
    Shortcut { sequence: "R"; enabled: surface.activeFocus; onActivated: backend.rotate() }
    Shortcut { sequence: "Delete"; enabled: surface.activeFocus; onActivated: root.removeDesignObject() }
    Shortcut { sequences: [StandardKey.Copy]; enabled: root.canvasFocused && copyAction.enabled; onActivated: copyAction.trigger() }
    Shortcut { sequences: [StandardKey.Cut]; enabled: root.canvasFocused && cutAction.enabled; onActivated: cutAction.trigger() }
    Shortcut { sequences: [StandardKey.Paste]; enabled: root.canvasFocused && pasteAction.enabled; onActivated: pasteAction.trigger() }
    Shortcut { sequences: [StandardKey.SelectAll]; enabled: root.canvasFocused && selectAllAction.enabled; onActivated: selectAllAction.trigger() }
    Shortcut {
        sequence: "Escape"; enabled: surface.activeFocus
        onActivated: {
            if (root.resetArrangementKeys()) return
            if (pcbFanout.visible) pcbFanout.close()
            else if (jumpPanel.visible) jumpPanel.dismiss(true)
            else if (root.pendingAlignment) root.pendingAlignment = ""
            else surface.cancel()
        }
    }
    Shortcut { sequences: ["Return", "Enter"]; enabled: surface.activeFocus; onActivated: if (surface.tableTool.cellMode) surface.tableTool.startEdit(); else root.finishCanvasTool() }
    Shortcut { sequence: "Backspace"; enabled: surface.activeFocus; onActivated: surface.backPoint() }
    Shortcut { sequence: "S"; enabled: (surface.activeFocus || librarySurface.activeFocus) && !root.homeMode; onActivated: docks.toggleZone("bottom") }
    Shortcut {
        sequence: "W"
        enabled: root.canvasFocused && (root.arrangementStage === 1 || (root.arrangementStage === 0 && surface.activeFocus && !pcbFanout.visible))
        onActivated: {
            if (root.arrangementStage === 1) { root.arrangementStage = 2; arrangementTimer.restart() }
            else root.pickTool(root.boardMode ? "route" : "wire")
        }
    }
    Shortcut { sequence: "Alt+B"; enabled: surface.activeFocus && !root.boardMode; onActivated: root.pickTool("bus") }
    Shortcut { sequence: "Alt+J"; enabled: surface.activeFocus && !root.boardMode; onActivated: root.pickTool("junction") }
    Shortcut { sequence: "Alt+L"; enabled: surface.activeFocus && !root.boardMode; onActivated: root.pickTool("graphic-polyline") }
    Shortcut { sequence: "Alt+A"; enabled: surface.activeFocus && !root.boardMode; onActivated: root.pickTool("graphic-arc") }
    Shortcut { sequence: "Alt+Z"; enabled: surface.activeFocus && !root.boardMode; onActivated: root.pickTool("graphic-bezier") }
    Shortcut { sequence: "Alt+C"; enabled: surface.activeFocus && !root.boardMode; onActivated: root.pickTool("graphic-circle") }
    Shortcut { sequence: "Alt+E"; enabled: surface.activeFocus && !root.boardMode; onActivated: root.pickTool("graphic-ellipse") }
    Shortcut { sequence: "Alt+R"; enabled: surface.activeFocus && !root.boardMode; onActivated: root.pickTool("graphic-rect") }
    Shortcut { sequence: "Alt+W"; enabled: surface.activeFocus && !root.boardMode; onActivated: root.pickTool("wire") }
    Shortcut { sequence: "Alt+N"; enabled: surface.activeFocus && !root.boardMode; onActivated: root.pickTool("label") }
    Shortcut { sequence: "Alt+T"; enabled: surface.activeFocus && !root.boardMode; onActivated: root.pickTool("text") }
    Shortcut { sequence: "Shift+F"; enabled: surface.activeFocus && !root.boardMode; onActivated: root.pickTool("part") }
    Shortcut { sequence: "L"; enabled: surface.activeFocus && !root.boardMode; onActivated: root.pickTool("label") }
    Shortcut { sequence: "L"; enabled: surface.activeFocus && backend.activeTool === "shapedpad"; onActivated: surface.padOutline.cycleCorner() }
    Shortcut { sequence: "Shift+L"; enabled: surface.activeFocus && !root.boardMode; onActivated: root.pickTool("connector") }
    Shortcut { sequence: "J"; enabled: surface.activeFocus && root.designMode; onActivated: quickJumpMenu.popup(surface, 12, 12) }
    Shortcut {
        sequence: "P"; enabled: surface.activeFocus && (jumpPanel.visible || root.boardMode)
        onActivated: if (jumpPanel.visible) jumpPanel.step(-1); else root.pickTool("pad")
    }
    Shortcut { sequence: "N"; enabled: surface.activeFocus && (!root.boardMode || jumpPanel.visible); onActivated: if (jumpPanel.visible) jumpPanel.step(1); else root.pickTool("noconnect") }
    Shortcut {
        sequence: "T"; enabled: root.canvasFocused && (root.arrangementStage === 2 || surface.activeFocus)
        onActivated: {
            if (root.arrangementStage === 2) root.arrangeWindows("grid")
            else if (root.copperRouteMode) surface.routeToLayer("F.Cu")
            else { root.resetArrangementKeys(); root.pickTool(root.boardMode ? "silktext" : "text") }
        }
    }
    Shortcut { sequence: "F2"; enabled: surface.activeFocus && !root.boardMode; onActivated: if (surface.tableTool.cellMode) surface.tableTool.startEdit(); else sheetNameDialog.begin(backend.currentSheet) }
    Shortcut { sequence: "X"; enabled: surface.activeFocus && root.boardMode; onActivated: root.pickTool("route") }
    Shortcut { sequence: "Shift+W"; enabled: surface.activeFocus && root.boardMode; onActivated: root.pickTool("stretch") }
    Shortcut { sequence: "Alt+D"; enabled: surface.activeFocus && root.boardMode; onActivated: root.pickTool("route-diff") }
    Shortcut { sequence: "Shift+A"; enabled: surface.activeFocus && root.boardMode; onActivated: root.pickTool("tune") }
    Shortcut { sequence: "Space"; enabled: surface.activeFocus && root.copperRouteMode; onActivated: surface.reverseRoute() }
    Shortcut { sequence: "B"; enabled: surface.activeFocus && root.copperRouteMode; onActivated: surface.routeToLayer("B.Cu") }
    Shortcut { sequence: "Num++"; enabled: surface.activeFocus && root.tuningMode; onActivated: surface.nudgeTuning(1) }
    Shortcut { sequence: "Num+-"; enabled: surface.activeFocus && root.tuningMode; onActivated: surface.nudgeTuning(-1) }
    Shortcut { sequence: "Ctrl+Shift+X"; enabled: surface.activeFocus && transferLayoutAction.enabled; onActivated: transferLayoutAction.trigger() }
    Shortcut { sequence: "Shift+P"; enabled: surface.activeFocus && root.boardMode && backend.canPlaceInRegion; onActivated: root.pickTool("region") }
    Shortcut {
        sequence: "V"; enabled: root.canvasFocused; autoRepeat: false
        onActivated: if (root.arrangementStage === 2) root.arrangeWindows("vertical"); else root.startArrangementKeys()
    }
    Shortcut { sequence: "H"; enabled: root.canvasFocused && root.arrangementStage === 2; onActivated: root.arrangeWindows("horizontal") }
    Shortcut { sequence: "M"; enabled: root.canvasFocused && root.arrangementStage === 2; onActivated: root.arrangeWindows("merge") }
    Timer {
        id: arrangementTimer
        interval: 1400
        onTriggered: root.finishArrangementKeys(true)
    }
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
    Shortcut { sequence: "Delete"; enabled: librarySurface.activeFocus; onActivated: if (root.libraryEditor.activeTool === "padoutline") librarySurface.padOutline.deleteVertex(); else root.libraryEditor.remove() }
    Shortcut { sequence: "L"; enabled: librarySurface.activeFocus && root.libraryEditor.activeTool === "shapedpad"; onActivated: librarySurface.padOutline.cycleCorner() }
    Shortcut { sequence: "Backspace"; enabled: librarySurface.activeFocus && root.libraryEditor.activeTool === "shapedpad"; onActivated: librarySurface.backPoint() }
    Shortcut { sequences: ["Return", "Enter"]; enabled: librarySurface.activeFocus && ["shapedpad", "padoutline"].includes(root.libraryEditor.activeTool); onActivated: librarySurface.finish() }
    Shortcut { sequence: "Escape"; enabled: librarySurface.activeFocus; onActivated: if (!root.resetArrangementKeys()) librarySurface.cancel() }

    menuBar: MenuBar {
        id: menuStrip
        implicitHeight: 40
        leftPadding: 153
        rightPadding: root.customCaption ? captionControls.width : 0
        topPadding: 0; bottomPadding: 0
        spacing: 2
        background: Rectangle {
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: theme.menu }
                GradientStop { position: 1; color: theme.menuEnd }
            }
            Item {
                objectName: "captionDragBrand"
                width: menuStrip.leftPadding; height: parent.height
                Row {
                    x: 13; anchors.verticalCenter: parent.verticalCenter; spacing: 8
                    Rectangle {
                        width: 27; height: 27; radius: 8; color: "#25ffffff"; border.color: "#40ffffff"
                        Mark { width: 18; height: 18; glyph: "brand"; ink: "white"; anchors.centerIn: parent }
                    }
                    Text { text: "GenCircuit"; color: "white"; font.pixelSize: 16; font.weight: Font.DemiBold; anchors.verticalCenter: parent.verticalCenter }
                    Rectangle { anchors.verticalCenter: parent.verticalCenter; width: 1; height: 18; color: "#48ffffff" }
                }
            }
            Item {
                id: captionGap
                objectName: "captionDragGap"
                x: menuStrip.contentItem.x + menuStrip.contentItem.implicitWidth
                width: Math.max(0, (root.customCaption ? captionControls.x : parent.width) - x)
                height: parent.height
                RowLayout {
                    anchors.fill: parent; anchors.leftMargin: 9; anchors.rightMargin: 13; spacing: 9
                    Item { Layout.fillWidth: true }
                    SmallText {
                        objectName: "captionProject"
                        visible: root.backend.hasProject && captionGap.width >= 110
                        Layout.maximumWidth: Math.min(350, captionGap.width - 40 - (workspaceBadge.visible ? workspaceBadge.width : 0))
                        text: root.backend.projectName + (root.backend.dirty ? " *" : "")
                        font.pixelSize: 12; color: "#d5e6ff"
                    }
                    Rectangle {
                        id: workspaceBadge
                        visible: captionGap.width >= (root.backend.hasProject ? 290 : 118)
                        Layout.preferredHeight: 22; Layout.preferredWidth: workspaceLabel.implicitWidth + 16; radius: 6
                        color: "#1effffff"; border.color: "#40ffffff"
                        Text {
                            id: workspaceLabel
                            anchors.centerIn: parent
                            text: root.homeMode ? "本地工作区" : root.emptyMode ? "工程工作区" : root.previewMode ? "PCB 预览" :
                                  root.libraryMode ? "工程库" : root.boardMode ? "PCB 编辑器" : "原理图编辑器"
                            color: "#fbfdff"; font.pixelSize: 11
                        }
                    }
                }
            }
            CaptionControls {
                id: captionControls
                visible: root.customCaption
                anchors.right: parent.right
                height: parent.height
                host: root
            }
        }
        delegate: MenuBarItem {
            id: menuLabel
            objectName: "menu-" + menuLabel.text
            visible: root.homeMode ? [fileMenu, viewMenu, settingsMenu, helpMenu].includes(menuLabel.menu) :
                root.emptyMode ? [fileMenu, editMenu, viewMenu, toolsMenu, settingsMenu, helpMenu].includes(menuLabel.menu) :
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
            Menu {
                objectName: "fileSaveAsMenu"
                title: "另存为"
                enabled: backend.hasProject && !root.homeMode
                MenuItem { action: saveAsAction }
                MenuItem { objectName: "saveReuseModuleMenu"; text: "复用模块另存为…"; onTriggered: reuseDialog.begin("save", backend.currentSheet) }
            }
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
            MenuItem { objectName: "copyObjectsMenu"; action: copyAction; visible: root.designMode || root.libraryMode; height: visible ? implicitHeight : 0 }
            MenuItem { objectName: "pasteObjectsMenu"; action: pasteAction; visible: root.designMode || root.libraryMode; height: visible ? implicitHeight : 0 }
            MenuItem { objectName: "cutObjectsMenu"; action: cutAction; visible: root.designMode || root.libraryMode; height: visible ? implicitHeight : 0 }
            MenuItem { text: surface.tableTool.cellMode ? "清除单元格文字" : "删除选中对象"; enabled: root.libraryMode ? root.libraryEditor.canCopy : root.designMode && backend.canRemove; onTriggered: if (root.libraryMode) root.libraryEditor.remove(); else root.removeDesignObject() }
            MenuItem { action: selectAllAction; text: "全选"; visible: root.libraryMode; height: visible ? implicitHeight : 0 }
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
            Instantiator {
                model: root.designMode ? 1 : 0
                delegate: JumpMenu { objectName: "editJump"; backend: root.backend; onRequested: (kind, sheet) => root.openJump(kind, sheet) }
                onObjectAdded: (index, item) => {
                    let position = 0
                    while (position < editMenu.count && editMenu.itemAt(position) !== editLocateItem) ++position
                    editMenu.insertMenu(position, item)
                }
                onObjectRemoved: (index, item) => editMenu.removeMenu(item)
            }
            MenuItem { id: editLocateItem; objectName: "editLocateMenu"; text: "定位对象"; visible: root.designMode; height: visible ? implicitHeight : 0; onTriggered: root.locate() }
        }
        Menu {
            id: viewMenu
            title: "视图"
            MenuItem { text: "开始页"; visible: !root.homeMode; height: visible ? implicitHeight : 0; onTriggered: root.showStartPage() }
            MenuItem { text: "工程列表"; visible: root.homeMode; height: visible ? implicitHeight : 0; checkable: true; checked: docks.shown("homeProjects"); onTriggered: docks.toggleZone("left") }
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
            MenuSeparator { visible: !root.homeMode; height: visible ? implicitHeight : 0 }
            MenuItem { text: "顶部工具栏"; visible: !root.homeMode; height: visible ? implicitHeight : 0; checkable: true; checked: root.showToolbar; onTriggered: root.showToolbar = !root.showToolbar }
            MenuItem { text: "左侧面板"; visible: !root.homeMode; height: visible ? implicitHeight : 0; checkable: true; checked: root.leftOpen; enabled: docks.hasPanels("left"); onTriggered: docks.toggleZone("left") }
            MenuItem { text: "右侧面板"; visible: !root.homeMode; height: visible ? implicitHeight : 0; checkable: true; checked: root.rightOpen; enabled: docks.hasPanels("right"); onTriggered: docks.toggleZone("right") }
            MenuItem { text: "底部面板"; visible: !root.homeMode; height: visible ? implicitHeight : 0; checkable: true; checked: root.bottomPage !== ""; enabled: docks.hasPanels("bottom"); onTriggered: docks.toggleZone("bottom") }
            Menu {
                id: panelVisibilityMenu
                title: "面板"
                objectName: "panelVisibilityMenu"
                Instantiator {
                    model: root.availablePanels
                    delegate: MenuItem {
                        required property string modelData
                        objectName: "view-panel-" + modelData
                        text: docks.titleFor(modelData)
                        checkable: true
                        checked: !root.panelLayout.state.hidden.includes(modelData)
                        onTriggered: {
                            if (root.panelLayout.state.hidden.includes(modelData)) docks.reveal(modelData)
                            else root.panelLayout.hidePanel(modelData)
                        }
                    }
                    onObjectAdded: (index, item) => panelVisibilityMenu.insertItem(index, item)
                    onObjectRemoved: (index, item) => panelVisibilityMenu.removeItem(item)
                }
            }
            MenuItem { objectName: "resetPanelLayout"; text: "恢复默认面板布局"; onTriggered: root.panelLayout.reset() }
            Menu {
                objectName: "windowArrangementMenu"
                title: "窗口排列"
                enabled: !root.homeMode && !root.emptyMode
                ArrangementItem { objectName: "tileHorizontal"; text: "水平平铺"; chord: "V W H"; enabled: backend.documentLayout.count > 1; onTriggered: root.arrangeWindows("horizontal") }
                ArrangementItem { objectName: "tileVertical"; text: "垂直平铺"; chord: "V W V"; enabled: backend.documentLayout.count > 1; onTriggered: root.arrangeWindows("vertical") }
                ArrangementItem { objectName: "tileAll"; text: "平铺所有"; chord: "V W T"; enabled: backend.documentLayout.count > 1; onTriggered: root.arrangeWindows("grid") }
                ArrangementItem { objectName: "mergeWindows"; text: "合并所有"; chord: "V W M"; enabled: backend.documentLayout.multiple; onTriggered: root.arrangeWindows("merge") }
            }
        }
        Menu {
            id: placementMenu
            title: "放置"
            SchematicItem { text: "器件…"; glyph: "part"; chord: "Shift+F"; onTriggered: root.pickTool("part") }
            MenuSeparator { visible: root.designMode && !root.boardMode; height: visible ? implicitHeight : 0 }
            SchematicItem { text: "导线"; glyph: "wire"; chord: "Alt+W"; onTriggered: root.pickTool("wire") }
            SchematicItem { objectName: "placeBusMenu"; text: "总线"; glyph: "bus"; chord: "Alt+B"; onTriggered: root.pickTool("bus") }
            SchematicItem { objectName: "placeLabelMenu"; text: "网络标签"; glyph: "label"; chord: "Alt+N"; onTriggered: root.pickTool("label") }
            SchematicItem { id: shortPlacement; objectName: "placeShortMenu"; text: "短接符"; glyph: "short"; chord: ""; onTriggered: root.pickTool("short") }
            Instantiator {
                model: root.designMode && !root.boardMode ? 1 : 0
                delegate: PowerMenu {
                    objectName: "powerPlacementSubmenu"
                    styles: root.backend.powerStyles
                    onPicked: style => { root.backend.setPowerStyle(style); root.pickTool("power") }
                }
                onObjectAdded: (index, menu) => {
                    for (let position = 0; position < placementMenu.count; ++position) {
                        if (placementMenu.itemAt(position) === shortPlacement) {
                            placementMenu.insertMenu(position + 1, menu)
                            const entry = placementMenu.itemAt(position + 1)
                            entry.objectName = "placePowerMenu"
                            entry.icon.source = Qt.resolvedUrl("power-vcc.svg")
                            entry.icon.width = 17
                            entry.icon.height = 17
                            return
                        }
                    }
                }
                onObjectRemoved: (index, menu) => placementMenu.removeMenu(menu)
            }
            SchematicItem { objectName: "placePortMenu"; text: "网络端口"; glyph: "port"; chord: ""; onTriggered: root.pickTool("port") }
            SchematicItem { text: "跨页连接标识"; glyph: "connector"; chord: "Shift+L"; onTriggered: root.pickTool("connector") }
            SchematicItem { objectName: "placeNoConnectMenu"; text: "非连接标识"; glyph: "noconnect"; chord: ""; onTriggered: root.pickTool("noconnect") }
            SchematicItem { objectName: "placeJunctionMenu"; text: "连接点标识"; glyph: "junction"; chord: "Alt+J"; onTriggered: root.pickTool("junction") }
            SchematicItem { objectName: "placeDiffMarkerMenu"; text: "差分对标识"; glyph: "diffmarker"; chord: ""; onTriggered: root.pickTool("diffmarker") }
            SchematicItem { objectName: "placeSchematicTestpoint"; text: "测试点"; glyph: "probe"; chord: ""; onTriggered: root.pickTool("schematic-testpoint") }
            SchematicItem { objectName: "placeMaskRegion"; text: "屏蔽区域"; glyph: "mask"; chord: ""; onTriggered: root.pickTool("mask") }
            SchematicItem { objectName: "placePartShield"; text: "元件屏蔽…"; glyph: "shield"; chord: ""; onTriggered: partShieldDialog.begin() }
            SchematicItem { objectName: "placeBlockMenu"; text: "复用模块 / 层次图"; glyph: "block"; chord: ""; onTriggered: reuseDialog.begin("new", backend.currentSheet) }
            MenuSeparator { visible: root.designMode && !root.boardMode; height: visible ? implicitHeight : 0 }
            SchematicItem { objectName: "placePolylineMenu"; text: "折线"; glyph: "polyline"; chord: "Alt+L"; onTriggered: root.pickTool("graphic-polyline") }
            SchematicItem { objectName: "placeArcMenu"; text: "圆弧"; glyph: "arc"; chord: "Alt+A"; onTriggered: root.pickTool("graphic-arc") }
            SchematicItem { objectName: "placeBezierMenu"; text: "贝塞尔曲线"; glyph: "bezier"; chord: "Alt+Z"; onTriggered: root.pickTool("graphic-bezier") }
            SchematicItem { objectName: "placeCircleMenu"; text: "圆形"; glyph: "circle"; chord: "Alt+C"; onTriggered: root.pickTool("graphic-circle") }
            SchematicItem { objectName: "placeEllipseMenu"; text: "椭形"; glyph: "ellipse"; chord: "Alt+E"; onTriggered: root.pickTool("graphic-ellipse") }
            SchematicItem { objectName: "placeRectangleMenu"; text: "矩形"; glyph: "rect"; chord: "Alt+R"; onTriggered: root.pickTool("graphic-rect") }
            SchematicItem { text: "文本"; glyph: "text"; chord: "Alt+T"; onTriggered: root.pickTool("text") }
            SchematicItem { objectName: "placeImageMenu"; text: "图片…"; glyph: "image"; chord: ""; onTriggered: imageDialog.open() }
            SchematicItem { objectName: "placeTableMenu"; text: "表格…"; glyph: "table"; chord: ""; onTriggered: root.openTablePlacement() }
            ModeItem { text: "过孔"; boardOnly: true; onTriggered: { surface.forceActiveFocus(); surface.insertVia() } }
            ArrangementItem { objectName: "placePadMenu"; text: "焊盘"; chord: "P"; visible: root.boardMode; height: visible ? implicitHeight : 0; enabled: visible; onTriggered: root.pickTool("pad") }
            ModeItem { objectName: "placeShapedPadMenu"; text: "异形焊盘"; boardOnly: true; onTriggered: root.pickTool("shapedpad") }
            ModeItem { text: "板框"; boardOnly: true; onTriggered: root.pickTool("outline") }
            ModeItem { text: "禁止区域"; boardOnly: true; onTriggered: root.pickTool("keepout") }
            ModeItem { text: "挖槽区域"; boardOnly: true; onTriggered: root.pickTool("cutout") }
            ModeItem { text: "铺铜区域"; boardOnly: true; onTriggered: root.pickTool("pour") }
            ModeItem { id: pcbTextMenu; objectName: "placeSilkText"; text: "文本"; boardOnly: true; onTriggered: root.pickTool("silktext") }
            Instantiator {
                model: root.boardMode ? ["线条", "测试点"] : []
                delegate: Menu {
                    id: pcbSubmenu
                    required property string modelData
                    readonly property bool isProbe: modelData === "测试点"
                    title: modelData
                    MenuItem { objectName: pcbSubmenu.isProbe ? "" : "placeSilkLine"; text: "折线"; visible: !pcbSubmenu.isProbe; height: visible ? implicitHeight : 0; onTriggered: root.pickTool("silkline") }
                    MenuItem { objectName: pcbSubmenu.isProbe ? "" : "placeSilkRectangle"; text: "矩形"; visible: !pcbSubmenu.isProbe; height: visible ? implicitHeight : 0; onTriggered: { backend.setSilkShapeKind("rect"); root.pickTool("silkshape") } }
                    MenuItem { objectName: pcbSubmenu.isProbe ? "" : "placeSilkCircle"; text: "圆形"; visible: !pcbSubmenu.isProbe; height: visible ? implicitHeight : 0; onTriggered: { backend.setSilkShapeKind("circle"); root.pickTool("silkshape") } }
                    MenuItem { objectName: pcbSubmenu.isProbe ? "placeTestpointSingle" : ""; text: "单个"; visible: pcbSubmenu.isProbe; height: visible ? implicitHeight : 0; onTriggered: root.pickTool("testpoint") }
                    MenuItem { objectName: pcbSubmenu.isProbe ? "placeTestpointAuto" : ""; text: "自动…"; visible: pcbSubmenu.isProbe; height: visible ? implicitHeight : 0; onTriggered: testpointAuto.begin() }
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
                    MenuItem { text: "焊盘阵列…"; onTriggered: root.showLibraryWizard() }
                }
                onObjectAdded: (index, item) => placementMenu.insertMenu(0, item)
                onObjectRemoved: (index, item) => placementMenu.removeMenu(item)
            }
            LibraryItem { objectName: "placeLibraryShapedPad"; kindOnly: "footprint"; text: "异形焊盘"; onTriggered: root.pickLibraryTool("shapedpad") }
            LibraryItem { text: "直线"; onTriggered: root.pickLibraryTool("line") }
            LibraryItem { text: "矩形"; onTriggered: root.pickLibraryTool("rect") }
            LibraryItem { text: "圆形"; onTriggered: root.pickLibraryTool("circle") }
        }
        Menu {
            title: "设计"
            MenuItem { objectName: "syncForwardMenu"; action: syncAction; visible: root.designMode; height: visible ? implicitHeight : 0 }
            MenuItem { objectName: "syncReverseMenu"; action: syncBackAction; visible: root.designMode; height: visible ? implicitHeight : 0 }
            ModeItem { objectName: "reusePcbLayoutMenu"; text: "从复用模板更新布局布线…"; boardOnly: true; onTriggered: reuseDialog.begin("layout", "") }
            MenuSeparator { visible: root.designMode; height: visible ? implicitHeight : 0 }
            ModeItem { objectName: "boardRulesMenu"; text: "设计规则…"; boardOnly: true; onTriggered: root.openRules() }
            MenuItem { objectName: "checkDesignMenu"; action: checkAction }
            MenuItem { objectName: "designatorMenu"; text: "分配位号…"; visible: root.designMode; height: visible ? implicitHeight : 0; onTriggered: designatorDialog.begin(root.bomGrouping) }
            ModeItem { objectName: "schematicPcbWidthsMenu"; text: "PCB 设计规则…"; visible: root.designMode && !root.boardMode; height: visible ? implicitHeight : 0; onTriggered: schematicWidthsDialog.open() }
            MenuItem { objectName: "crossProbeMenu"; text: "交叉定位"; enabled: !root.libraryMode && backend.probeLabel !== ""; onTriggered: { backend.crossProbe(); surface.forceActiveFocus() } }
            ArrangementItem { objectName: "transferLayoutMenu"; action: transferLayoutAction; chord: "Ctrl+Shift+X"; visible: root.designMode && !root.boardMode; height: visible ? implicitHeight : 0 }
            MenuSeparator { visible: root.designMode; height: visible ? implicitHeight : 0 }
            MenuItem { objectName: "netClassManagerMenu"; text: "网络类管理器…"; visible: root.designMode; height: visible ? implicitHeight : 0; onTriggered: root.openNetGroup("netclass", "") }
            MenuItem { objectName: "diffPairManagerMenu"; text: "差分对管理器…"; visible: root.designMode; height: visible ? implicitHeight : 0; onTriggered: root.openNetGroup("diffpair", "") }
            MenuItem { objectName: "lengthGroupManagerMenu"; text: "等长网络组管理器…"; visible: root.designMode; height: visible ? implicitHeight : 0; onTriggered: root.openNetGroup("lengthgroup", "") }
            MenuSeparator { visible: root.designMode; height: visible ? implicitHeight : 0 }
            ModeItem { text: "图层管理器…"; boardOnly: true; onTriggered: root.openStackup() }
            ModeItem { objectName: "schematicSettingsMenu"; text: "工程设置…"; onTriggered: sheetScopeDialog.open() }
        }
        Menu {
            id: routingMenu
            title: "布线"
            delegate: MenuItem { objectName: subMenu ? subMenu.objectName + "Entry" : "" }
            MenuItem { objectName: "routeSingleMenu"; text: "单路布线"; onTriggered: root.pickTool("route") }
            MenuItem { objectName: "routeStretchMenu"; text: "拉伸导线"; onTriggered: root.pickTool("stretch") }
            MenuItem { objectName: "routePairMenu"; text: "差分对布线"; onTriggered: root.pickTool("route-diff") }
            MenuItem { objectName: "tuneSingleMenu"; text: "等长调节"; onTriggered: root.pickTool("tune") }
            MenuItem { objectName: "tunePairMenu"; text: "差分对等长调节"; onTriggered: root.pickTool("tune-diff") }
            Menu {
                objectName: "autoRouteMenu"
                title: "自动布线"
                MenuItem { objectName: "autoRouteAllMenu"; text: "所有网络"; visible: root.boardMode; height: visible ? implicitHeight : 0; onTriggered: root.openAutoRoute("all") }
                MenuItem { objectName: "autoRouteSelectedMenu"; text: "所选网络"; visible: root.boardMode; height: visible ? implicitHeight : 0; onTriggered: root.openAutoRoute("selected") }
                MenuItem { objectName: "autoRouteDevicesMenu"; text: "所选器件网络"; visible: root.boardMode; height: visible ? implicitHeight : 0; onTriggered: root.openAutoRoute("devices") }
                MenuSeparator { visible: root.boardMode; height: visible ? implicitHeight : 0 }
                MenuItem { objectName: "autoRouteSettingsMenu"; text: "自动布线设置…"; visible: root.boardMode; height: visible ? implicitHeight : 0; onTriggered: root.openAutoRoute("all") }
            }
            MenuItem { objectName: "sketchAutoRouteMenu"; text: "草图自动布线"; visible: root.boardMode; height: visible ? implicitHeight : 0; onTriggered: root.openSketchRoute() }
            MenuSeparator { visible: root.boardMode; height: visible ? implicitHeight : 0 }
            MenuItem { objectName: "exportDsnMenu"; text: "导出自动布线文件 (DSN)…"; visible: root.boardMode; height: visible ? implicitHeight : 0; onTriggered: root.openExport("dsn") }
            MenuItem { objectName: "importSesMenu"; text: "导入自动布线结果 (SES)…"; visible: root.boardMode; height: visible ? implicitHeight : 0; onTriggered: sesImportDialog.open() }
            MenuItem { objectName: "pcbFanoutMenu"; text: "扇出布线…"; onTriggered: { root.pickTool("select"); pcbFanout.begin() } }
            MenuSeparator {}
            RoutingModeMenu { objectName: "routeModeMenu"; selectedMode: backend.routeMode; onRequested: mode => { backend.setRouteMode(mode); root.focusCanvas() } }
            Menu {
                objectName: "routeAngleMenu"
                title: "布线角度"
                MenuItem { text: "线条 45°"; checkable: true; checked: backend.angleChoice === 0; onTriggered: backend.setAngleChoice(0) }
                MenuItem { text: "线条 90°"; checkable: true; checked: backend.angleChoice === 1; onTriggered: backend.setAngleChoice(1) }
                MenuItem { text: "任意角度"; checkable: true; checked: backend.angleChoice === 2; onTriggered: backend.setAngleChoice(2) }
            }
            MenuItem { objectName: "routeWidthRulesMenu"; text: "布线宽度…"; onTriggered: boardRulesDialog.open() }
            MenuSeparator {}
            MenuItem { objectName: "removeLoopMenu"; text: "移除回路"; checkable: true; checked: backend.removeRouteLoop; onTriggered: { backend.setRemoveRouteLoop(checked); root.focusCanvas() } }
            ClearRoutingMenu { objectName: "clearRoutingMenu"; hasSelection: backend.selectedRouting; onRequested: scope => root.clearRoutes(scope) }
            MenuSeparator {}
            MenuItem { text: "放置过孔 / 换层"; onTriggered: { surface.forceActiveFocus(); surface.insertVia() } }
            MenuItem { text: "切到顶层铜"; onTriggered: if (root.copperRouteMode) surface.routeToLayer("F.Cu"); else backend.setLayer("F.Cu") }
            MenuItem { text: "切到底层铜"; onTriggered: if (root.copperRouteMode) surface.routeToLayer("B.Cu"); else backend.setLayer("B.Cu") }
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
            id: toolsMenu
            title: "工具"
            ModeItem { objectName: "measureMenuItem"; boardOnly: true; action: measureAction }
            MenuItem { text: "元件库"; visible: !root.emptyMode; height: visible ? implicitHeight : 0; onTriggered: root.showBottom("library", true) }
            MenuItem { objectName: "toolsProjectLibrary"; text: "工程库"; onTriggered: root.showBottom("projectLibrary", true) }
            MenuItem { text: "操作日志"; onTriggered: root.showBottom("log", true) }
            LibraryItem { kindOnly: "footprint"; text: "封装向导…"; onTriggered: root.showLibraryWizard() }
            ModeItem { text: "铺铜管理器…"; boardOnly: true; onTriggered: root.openPours() }
            ModeItem { action: rebuildPoursAction; boardOnly: true }
        }
        Menu {
            id: exportMenu
            title: "导出"
            MenuItem { objectName: "previewExportPngMenu"; action: previewPngAction; visible: root.previewMode; height: visible ? implicitHeight : 0 }
            MenuItem { objectName: "exportBomMenu"; action: bomAction; visible: !root.previewMode; height: visible ? implicitHeight : 0 }
            MenuItem { action: gerberAction; visible: !root.previewMode; height: visible ? implicitHeight : 0 }
            ModeItem { objectName: "cplMenuItem"; boardOnly: true; action: cplAction }
            ModeItem { objectName: "exportTestpointsMenu"; text: "导出测试点报告…"; boardOnly: true; onTriggered: testpointReport.begin() }
            ModeItem { text: "导出整份原理图 PDF…"; onTriggered: root.openExport("pdf") }
            ModeItem { text: "导出当前图页 PDF…"; onTriggered: root.openExport("pdf-sheet") }
        }
        Menu {
            id: settingsMenu
            title: "设置"
            ModeItem { objectName: "wireNetworkSettingsMenu"; text: "原理图设置…"; visible: root.designMode && !root.boardMode; height: visible ? implicitHeight : 0; onTriggered: sheetScopeDialog.open() }
            MenuItem { objectName: "toolbarSettingsMenu"; text: "顶部工具栏…"; onTriggered: toolbarPreferences.begin(backend.mode) }
            MenuSeparator {}
            MenuItem {
                text: "恢复默认面板布局"
                onTriggered: root.panelLayout.reset()
            }
        }
        Menu {
            id: helpMenu
            title: "帮助"
            MenuItem { text: "快捷键"; onTriggered: shortcutsDialog.open() }
        }
    }

    header: Item {
        visible: root.showToolbar && !root.emptyMode
        implicitHeight: 42
        EditorToolbar {
            id: toolbar
            objectName: "editorToolbar"
            anchors.fill: parent
            visible: root.designMode
            backend: root.backend
            design: surface
            showRulers: root.showRulers
            filtering: docks.shown("filters")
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
            onTableRequested: root.openTablePlacement()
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
            onWizardRequested: root.showLibraryWizard()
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
                ActionButton {
                    objectName: "previewSettings"; glyph: "layers"; tip: "预览属性"; inset: 5
                    onClicked: if (docks.shown("previewProperties")) docks.dismiss("previewProperties"); else docks.reveal("previewProperties")
                }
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
                ActionButton { objectName: "startToolbarProjects"; glyph: "tree"; active: root.leftOpen; tip: "本地工程列表"; inset: 5; onClicked: docks.toggleZone("left") }
                ActionButton { glyph: "new"; tip: "新建工程 (Ctrl+N)"; inset: 5; onClicked: newAction.trigger() }
            }
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: theme.stroke }
        }
    }

    DockWorkspace {
        id: docks
        objectName: "dockWorkspace"
        anchors.fill: parent
        layout: root.panelLayout
        context: root.panelContext
        available: root.availablePanels
        leftCaption: root.homeMode ? "所有工程" : root.libraryMode ? (root.libraryEditor.kind === "symbol" ? "引脚编辑器" : "焊盘列表") : "工程设计"
        Item {
            anchors.fill: parent
            ColumnLayout {
                anchors.fill: parent
                spacing: 0
                DocumentTabs {
                    objectName: "documentTabs"
                    visible: !root.splitMode
                    Layout.fillWidth: true; Layout.preferredHeight: 31
                    backend: root.backend
                    startSelected: root.homeMode
                    keys: backend.documentLayout.tabKeys
                    selectedKey: root.activeDocument
                    displayedKey: root.activeDocument
                    showOpen: true
                    onOpenRequested: openAction.trigger()
                    onStartRequested: root.showStartPage()
                    onDocumentRequested: document => root.openDocument(document)
                    onCloseRequested: (document, mode) => root.closeTabs(document, mode)
                    onTabContextRequested: (document, anchor, x, y) => root.showTabContext(document, anchor, x, y)
                }
                SplitWorkspace {
                    id: workspaceArea
                    objectName: "workspaceArea"
                    Layout.fillWidth: true; Layout.fillHeight: true
                    clip: true
                    backend: root.backend
                    design: surface
                    libraryDrawing: librarySurface
                    split: root.splitMode
                    showRulers: root.showRulers
                    previews: [PreviewPane { id: facePreview; kind: "2d" }, PreviewPane { id: orbitPreview; kind: "3d" }]
                    onDocumentRequested: document => root.openDocument(document)
                    onCanvasRequested: (document, position, modifiers, delta) => root.activateSplitCanvas(document, position, modifiers, delta)
                    onCloseRequested: (document, mode) => root.closeTabs(document, mode)
                    onStartRequested: root.showStartPage()
                    onTabContextRequested: (document, anchor, x, y) => root.showTabContext(document, anchor, x, y)
                    Rectangle {
                        visible: root.showRulers && (root.designMode || root.libraryMode)
                        width: 19; height: 19
                        color: theme.title
                        SmallText { anchors.centerIn: parent; text: root.libraryMode ? (librarySurface.rulerViewport.unit || "") : backend.displayUnit; font.pixelSize: 8 }
                    }
                    ScaleRuler {
                        objectName: "horizontalRuler"
                        visible: root.showRulers && (root.designMode || root.libraryMode)
                        x: 19; width: Math.max(0, parent.width - x); height: 19
                        viewport: root.libraryMode ? librarySurface.rulerViewport : surface.rulerViewport
                    }
                    ScaleRuler {
                        objectName: "verticalRuler"
                        visible: root.showRulers && (root.designMode || root.libraryMode)
                        y: 19; width: 19; height: Math.max(0, parent.height - y)
                        vertical: true
                        viewport: root.libraryMode ? librarySurface.rulerViewport : surface.rulerViewport
                    }
                    DesignCanvas {
                        id: surface
                        objectName: "designCanvas"
                        visible: root.designMode
                        anchors.fill: parent
                        anchors.leftMargin: root.showRulers ? 19 : 0
                        anchors.topMargin: root.showRulers ? 19 : 0
                        workbench: root.backend
                        focus: true
                        onSignalTextRequested: signalDialog.begin("text")
                        onWireNameRequested: (kind, identity) => wireNameDialog.begin(kind, identity)
                        onDiffPairRequested: diffPairDialog.begin("pcb", "")
                        Connections {
                            target: surface.padOutline
                            function onConfigureRequested(data) { shapedPadDialog.begin(surface.padOutline, data) }
                            function onVertexRequested(index, x, y) { padVertexDialog.begin(surface.padOutline, index, x, y) }
                        }
                        Keys.onTabPressed: event => {
                            if (surface.tableTool.cellMode) surface.tableTool.step("next")
                            else if (root.tuningMode) tuningSettings.begin(backend.activeTool === "tune-diff")
                            else if (backend.activeTool === "port") portPlacementDialog.open()
                            else if (backend.activeTool === "wire") wireNameDialog.begin("wire", "")
                            else if (backend.activeTool === "part-shield") partShieldDialog.begin()
                            else if (backend.activeTool === "table") root.openTablePlacement()
                            else { event.accepted = false; return }
                            event.accepted = true
                        }
                        Keys.onBacktabPressed: event => {
                            event.accepted = surface.tableTool.cellMode
                            if (event.accepted) surface.tableTool.step("previous")
                        }
                        Keys.onPressed: event => {
                            if (!surface.tableTool.cellMode) return
                            const direction = event.key === Qt.Key_Up ? "up" : event.key === Qt.Key_Down ? "down" :
                                              event.key === Qt.Key_Left ? "left" : event.key === Qt.Key_Right ? "right" : ""
                            if (direction) { event.accepted = true; surface.tableTool.step(direction) }
                        }
                        Component.onCompleted: Qt.callLater(function() { root.backend.fit(); root.focusCanvas() })
                        MouseArea {
                            anchors.fill: parent
                            acceptedButtons: Qt.LeftButton | Qt.MiddleButton | Qt.RightButton
                            hoverEnabled: true
                            cursorShape: backend.activeTool === "pan" || (pressedButtons & Qt.MiddleButton) ? Qt.ClosedHandCursor :
                                         root.pendingAlignment || surface.routeBatch.picking ? Qt.CrossCursor :
                                         surface.tableTool.cursorKind === "row" ? Qt.SizeVerCursor : surface.tableTool.cursorKind === "column" ? Qt.SizeHorCursor :
                                         surface.tableTool.cursorKind === "diagonal-back" ? Qt.SizeFDiagCursor : surface.tableTool.cursorKind === "diagonal-forward" ? Qt.SizeBDiagCursor :
                                         ["pick-row", "pick-column"].includes(surface.tableTool.cursorKind) ? Qt.PointingHandCursor : surface.tableTool.cursorKind === "move" ? Qt.SizeAllCursor :
                                         surface.routingInfo.handle ? Qt.SizeAllCursor :
                                         backend.activeTool === "select" && ["rect", "toggle"].includes(backend.selectionMode) ? Qt.ArrowCursor : Qt.CrossCursor
                            onPressed: mouse => {
                                surface.forceActiveFocus()
                                if (root.arrangementStage) root.finishArrangementKeys(mouse.button === Qt.LeftButton)
                                if (root.pendingAlignment && mouse.button !== Qt.MiddleButton) {
                                    if (mouse.button === Qt.RightButton || surface.alignToAt(root.pendingAlignment, mouse.x, mouse.y)) root.pendingAlignment = ""
                                    return
                                }
                                if (mouse.button === Qt.RightButton && root.measureMode) {
                                    measureMenu.popup(surface, mouse.x, mouse.y)
                                    return
                                }
                                if (mouse.button === Qt.RightButton && (root.tuningMode || root.copperRouteMode || root.stretchMode)) {
                                    surface.move(mouse.x, mouse.y, mouse.modifiers)
                                    if (mouse.modifiers & Qt.ControlModifier) surface.finish()
                                    else if (root.tuningMode) tuningContext.popup(surface, mouse.x, mouse.y)
                                    else routeContext.popup(surface, mouse.x, mouse.y)
                                    return
                                }
                                const context = mouse.button === Qt.RightButton ? surface.schematicContext(mouse.x, mouse.y) : ""
                                if (context === "connector") connectorMenu.popup(surface, mouse.x, mouse.y)
                                else if (context === "bus") busMenu.popup(surface, mouse.x, mouse.y)
                                else if (context === "block") blockMenu.popup(surface, mouse.x, mouse.y)
                                else if (context === "table-cell") tableCellsMenu.popup(surface, mouse.x, mouse.y)
                                else if (context === "table-object") tableObjectMenu.popup(surface, mouse.x, mouse.y)
                                else if (context === "edit") objectEditMenu.popup(surface, mouse.x, mouse.y)
                                else surface.press(mouse.x, mouse.y, mouse.button, mouse.modifiers)
                            }
                            onReleased: mouse => surface.release(mouse.x, mouse.y, mouse.button, mouse.modifiers)
                            onPositionChanged: mouse => surface.move(mouse.x, mouse.y, mouse.modifiers)
                            onExited: surface.leave()
                            onCanceled: surface.releaseGrab()
                            onDoubleClicked: mouse => {
                                if (backend.activeTool === "padoutline" && mouse.button === Qt.LeftButton) surface.editOutlineAt(mouse.x, mouse.y)
                                else if (mouse.button === Qt.LeftButton && surface.editTableAt(mouse.x, mouse.y)) mouse.accepted = true
                                else if (mouse.button === Qt.LeftButton && !(mouse.modifiers & Qt.ControlModifier) && surface.connectCrossingAt(mouse.x, mouse.y)) mouse.accepted = true
                                else if (mouse.button === Qt.LeftButton && surface.activateSignalAt(mouse.x, mouse.y, !!(mouse.modifiers & Qt.ControlModifier))) mouse.accepted = true
                                else if (mouse.button === Qt.LeftButton && !(mouse.modifiers & Qt.ControlModifier) && surface.nameWireAt(mouse.x, mouse.y)) mouse.accepted = true
                                else if (["wire", "route", "bus"].includes(backend.activeTool)) surface.finish()
                                else if (backend.activeTool === "select" && backend.selectionTitle.startsWith("复用模块 / 层次图 · ")) backend.crossProbe()
                                else mouse.accepted = false
                            }
                            onWheel: event => { surface.wheelZoom(event.x, event.y, event.angleDelta.y); event.accepted = true }
                        }
                        TableTools { tool: surface.tableTool; z: 2; onFocusRequested: surface.forceActiveFocus(); onCommandRequested: command => root.tableCommand(command) }
                        TableCellEditor { design: surface; z: 3; onFocusRequested: surface.forceActiveFocus() }
                        Rectangle {
                            visible: backend.currentSheetMasked
                            objectName: "maskedSheetBanner"
                            anchors.horizontalCenter: parent.horizontalCenter; anchors.top: parent.top; anchors.topMargin: 11
                            width: Math.max(0, Math.min(parent.width - 32, maskedHint.implicitWidth + 24))
                            height: 29; radius: 5; color: theme.panel; border.color: theme.accentBorder
                            Text {
                                id: maskedHint
                                anchors.fill: parent; anchors.leftMargin: 10; anchors.rightMargin: 10
                                text: "上级模块已被屏蔽 · 此图页不参与网表、BOM 或 PCB"
                                color: theme.muted; font.pixelSize: 12; elide: Text.ElideRight; verticalAlignment: Text.AlignVCenter
                            }
                        }
                        Rectangle {
                            id: transferBanner
                            objectName: "layoutTransferBanner"
                            readonly property var info: surface.transferInfo
                            readonly property bool blocked: !!info.error
                            visible: ["transfer", "module-layout"].includes(backend.activeTool) && !!info.count
                            anchors.top: parent.top; anchors.horizontalCenter: parent.horizontalCenter; anchors.topMargin: 12
                            width: Math.max(0, Math.min(parent.width - 20, 420))
                            height: transferRow.implicitHeight + 16
                            radius: 9; color: theme.panel; border.color: blocked ? "#e3959e" : theme.accentBorder
                            RowLayout {
                                id: transferRow
                                anchors.fill: parent; anchors.leftMargin: 11; anchors.rightMargin: 9
                                spacing: 9
                                Rectangle {
                                    Layout.preferredWidth: 30; Layout.preferredHeight: 30; radius: 7
                                    color: theme.selected; visible: transferBanner.width >= 205
                                    Mark { glyph: "jump"; ink: theme.accent; width: 18; height: 18; anchors.centerIn: parent }
                                }
                                ColumnLayout {
                                    Layout.fillWidth: true; Layout.minimumWidth: 0; spacing: 2
                                    Label {
                                        Layout.fillWidth: true; elide: Text.ElideRight; color: theme.text; font.weight: Font.DemiBold
                                        text: transferBanner.info.title || ("布局传递 · " + (transferBanner.info.count || 0) + " 个元件")
                                    }
                                    Label {
                                        Layout.fillWidth: true; elide: Text.ElideRight; font.pixelSize: 11
                                        color: transferBanner.blocked ? "#a92e47" : theme.muted
                                        text: transferBanner.info.error || "移动鼠标预览 · 点击放置 · Esc 取消"
                                    }
                                }
                                ActionButton {
                                    visible: transferBanner.width >= 160; outlined: true; text: "取消"
                                    onClicked: { surface.cancel(); root.focusCanvas() }
                                }
                            }
                        }
                        PadOutlineHint { outlineTool: surface.padOutline; mode: backend.activeTool }
                        RoutingHint { info: surface.routingInfo; tones: theme }
                        JumpPanel {
                            id: jumpPanel
                            anchors.top: parent.top; anchors.right: parent.right; anchors.margins: 10
                            backend: root.backend; boardMode: root.boardMode
                            onTargetRequested: row => root.revealJump(row)
                            onDismissed: restoreFocus => { surface.clearJumpMarker(); if (restoreFocus) root.focusCanvas() }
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
                        Connections {
                            target: librarySurface.padOutline
                            function onConfigureRequested(data) { shapedPadDialog.begin(librarySurface.padOutline, data) }
                            function onVertexRequested(index, x, y) { padVertexDialog.begin(librarySurface.padOutline, index, x, y) }
                        }
                        MouseArea {
                            anchors.fill: parent
                            acceptedButtons: Qt.LeftButton | Qt.MiddleButton | Qt.RightButton
                            hoverEnabled: true
                            cursorShape: root.libraryEditor.activeTool === "pan" || (pressedButtons & Qt.MiddleButton) ? Qt.ClosedHandCursor :
                                root.libraryEditor.activeTool === "select" ? Qt.ArrowCursor : Qt.CrossCursor
                            onPressed: mouse => {
                                librarySurface.forceActiveFocus()
                                if (mouse.button === Qt.RightButton && librarySurface.editContext(mouse.x, mouse.y))
                                    libraryEditMenu.popup(librarySurface, mouse.x, mouse.y)
                                else librarySurface.press(mouse.x, mouse.y, mouse.button, mouse.modifiers)
                            }
                            onPositionChanged: mouse => librarySurface.move(mouse.x, mouse.y)
                            onReleased: mouse => librarySurface.release(mouse.x, mouse.y, mouse.button)
                            onDoubleClicked: mouse => {
                                if (root.libraryEditor.activeTool === "padoutline" && mouse.button === Qt.LeftButton) librarySurface.editOutlineAt(mouse.x, mouse.y)
                                else mouse.accepted = false
                            }
                            onExited: librarySurface.leave()
                            onCanceled: librarySurface.releaseGrab()
                            onWheel: event => { librarySurface.wheelZoom(event.x, event.y, event.angleDelta.y); event.accepted = true }
                        }
                        PadOutlineHint { outlineTool: librarySurface.padOutline; mode: root.libraryEditor.activeTool }
                    }
                    Rectangle {
                        id: emptyWorkspace
                        objectName: "emptyWorkspace"
                        visible: root.emptyMode
                        anchors.fill: parent
                        color: theme.app
                        ColumnLayout {
                            anchors.centerIn: parent
                            spacing: 10
                            Rectangle {
                                Layout.alignment: Qt.AlignHCenter
                                width: 48; height: 48; radius: 13; color: theme.selected; border.color: theme.accentBorder
                                Mark { anchors.centerIn: parent; width: 24; height: 24; glyph: "schematic"; ink: theme.accent }
                            }
                            Label { Layout.alignment: Qt.AlignHCenter; text: "没有打开的文档"; font.pixelSize: 18; font.weight: Font.DemiBold; color: theme.text }
                            Label { Layout.alignment: Qt.AlignHCenter; text: "在左侧工程树中打开 PCB 或图页。"; color: theme.muted }
                            RowLayout {
                                Layout.alignment: Qt.AlignHCenter
                                spacing: 8
                                ActionButton { glyph: "schematic"; text: "打开原理图"; primary: true; onClicked: root.switchView("schematic") }
                                ActionButton { glyph: "pcb"; text: "打开 PCB1"; outlined: true; onClicked: root.switchView("pcb") }
                            }
                        }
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

        }

        DockPanel {
            workspace: docks; panelKey: "homeProjects"
            HomeProjects {
                id: homeProjects
                objectName: "homeProjects"
                anchors.fill: parent
                backend: root.backend
                theme: root.colors
                onOpenRequested: path => root.openRecent(path)
                onOpenFileRequested: openAction.trigger()
            }
        }
        Repeater {
            id: navigationViews
            model: root.navigationPanels
            Item {
                required property string modelData
                required property int index
                readonly property ProjectNavigator navigator: projectNavigator
                id: navigationEntry
                DockPanel {
                    workspace: docks; panelKey: navigationEntry.modelData
                    ProjectNavigator {
                        id: projectNavigator
                        objectName: "projectNavigator"
                        anchors.fill: parent
                        page: navigationEntry.index
                        backend: root.backend
                        onViewRequested: view => root.switchView(view)
                        onSheetRequested: sheet => root.switchSheet(sheet)
                        onNameRequested: sheet => sheet ? sheetNameDialog.begin(sheet) : root.newSheet()
                        onRemoveRequested: sheet => { removeSheetDialog.entry = sheet; removeSheetDialog.open() }
                        onNetNameRequested: name => pcbNetDialog.begin(name, false)
                        onGroupRequested: (kind, identity) => root.openNetGroup(kind, identity)
                        onBlockRequested: sheet => { root.switchView("schematic"); backend.useBlock(sheet); surface.forceActiveFocus() }
                        onFocusRequested: { if (!root.designMode) root.switchView(backend.mode); else surface.forceActiveFocus() }
                    }
                }
            }
        }
        DockPanel {
            workspace: docks; panelKey: "libraryNavigator"
            LibraryNavigator {
                id: libraryNavigator
                objectName: "libraryNavigator"
                anchors.fill: parent
                backend: root.backend
                onRootPropertiesRequested: root.pickLibraryTool("select")
                onFocusRequested: { docks.reveal("libraryProperties"); librarySurface.forceActiveFocus() }
            }
        }
        DockPanel {
            workspace: docks; panelKey: "properties"
            PropertyInspector {
                anchors.fill: parent
                visible: !root.measureMode && !root.arrayMode && !root.regionMode
                backend: root.backend
                onScopeRequested: keepoutLayersDialog.open()
                onPadNetRequested: pcbNetDialog.begin("", true)
                tableTool: surface.tableTool
                onTableSetupRequested: root.openTablePlacement()
                onShieldRequested: partShieldDialog.begin()
                onSignalLinkRequested: signalDialog.begin("link")
                onSignalTextRequested: signalDialog.begin("text")
                onFocusRequested: surface.forceActiveFocus()
            }
            MeasurementInspector {
                objectName: "measurementInspector"
                anchors.fill: parent
                visible: root.measureMode
                design: surface
                unit: backend.displayUnit
                onExitRequested: { root.stopCanvasTool(); surface.forceActiveFocus() }
                onFocusRequested: surface.forceActiveFocus()
            }
            ArrayInspector {
                id: arrayInspector
                anchors.fill: parent
                visible: root.arrayMode
                design: surface
                boardMode: root.boardMode
                onExitRequested: { root.stopCanvasTool(); surface.forceActiveFocus() }
                onCancelRequested: { surface.cancel(); surface.forceActiveFocus() }
                onFocusRequested: surface.forceActiveFocus()
            }
            RegionInspector {
                id: regionInspector
                anchors.fill: parent
                visible: root.regionMode
                design: surface
                onExitRequested: { root.stopCanvasTool(); surface.forceActiveFocus() }
                onFocusRequested: surface.forceActiveFocus()
            }
        }
        DockPanel {
            workspace: docks; panelKey: "layers"
            InspectorLayers {
                anchors.fill: parent
                backend: root.backend
                onStackupRequested: root.openStackup()
                onRulesRequested: root.openNetGroup("netclass", "")
                onPoursRequested: root.openPours()
                onFocusRequested: surface.forceActiveFocus()
            }
        }
        DockPanel {
            workspace: docks; panelKey: "filters"
            SelectionFilter { anchors.fill: parent; backend: root.backend }
        }
        DockPanel {
            workspace: docks; panelKey: "libraryProperties"
            LibraryProperties {
                objectName: "libraryInspector"
                anchors.fill: parent
                editor: root.libraryEditor
                onFocusRequested: librarySurface.forceActiveFocus()
            }
        }
        DockPanel {
            workspace: docks; panelKey: "previewProperties"
            Repeater {
                model: [facePreview, orbitPreview]
                delegate: PreviewInspector {
                    required property BoardPreview modelData
                    objectName: "previewInspector"
                    anchors.fill: parent
                    preview: modelData
                    visible: root.previewMode && root.boardPreview === modelData
                    backend: root.backend
                    theme: root.colors
                }
            }
        }
        BottomDock {
            id: bottomDock
            workspace: docks
            backend: root.backend
            onPlaceRequested: symbol => {
                if (["library", "projectLibrary"].includes(root.bottomPage)) root.showBottom("", false)
                root.switchView("schematic")
                root.backend.useSymbol(symbol)
                root.showRight("properties")
                surface.forceActiveFocus()
            }
            onModuleRequested: path => {
                if (!backend.hasProject) return
                root.switchView("schematic")
                if (backend.useModule(path)) {
                    docks.dismiss("library")
                    root.showRight("properties")
                    root.resumeCanvas()
                }
            }
            onModuleImportRequested: moduleOpenDialog.open()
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
            SmallText {
                visible: !root.homeMode && !root.emptyMode
                text: root.arrangementStage === 1 ? "窗口排列：按 W" : root.arrangementStage === 2 ? "水平 H · 垂直 V · 平铺 T · 合并 M" :
                      root.pendingAlignment ? "点击参考对象 · Esc 取消" : root.previewMode ?
                      (root.previewKind === "3d" ? "左键旋转 · 中键平移 · 滚轮缩放" : "拖动平移 · 滚轮缩放 · Shift+F 切换板面") :
                      root.libraryMode ? (root.libraryEditor.activeTool === "paste" ? "移动鼠标预览 · 点击粘贴 · Esc 取消" :
                                          "拖动框选 · Shift 加选 · 滚轮缩放 · 中键平移") :
                      surface.tableTool.cellMode ? "方向键 / Tab 切格 · F2 编辑 · Esc 选中整表" : backend.hint
                Layout.fillWidth: true; Layout.preferredWidth: 275; font.pixelSize: 11
            }
            StatusBadge { visible: root.designMode || root.libraryMode; label: root.libraryMode ? librarySurface.coordinates : backend.cursorText; monospaced: true }
            SmallText { visible: root.boardMode && backend.boardFlipped; objectName: "flippedViewStatus"; text: "底面视角"; color: theme.accent }
            StatusBadge { visible: root.designMode; label: root.boardMode ? backend.drawingLayer : backend.currentSheet; highlighted: true }
            StatusBadge { visible: root.designMode; label: backend.zoomText; monospaced: true; implicitWidth: 50 }
            SmallText { text: backend.conflict ? "磁盘冲突" : backend.filePath ? "r" + backend.revision : "OpenGL"; color: backend.conflict ? theme.error : theme.soft; font.pixelSize: 11 }
        }
    }

    JumpMenu {
        id: quickJumpMenu
        objectName: "quickJump"
        backend: root.backend
        onRequested: (kind, sheet) => root.openJump(kind, sheet)
    }
    JumpCoordinateDialog {
        id: jumpCoordinateDialog
        anchors.centerIn: parent
        backend: root.backend
        onTargetRequested: row => root.revealJump(row)
        onClosed: root.focusCanvas()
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
        id: tuningContext
        objectName: "tuningContext"
        onClosed: if (!tuningSettings.visible) surface.forceActiveFocus()
        MenuItem { objectName: "tuningSettingsMenu"; text: "等长调节设置…"; onTriggered: tuningSettings.begin(backend.activeTool === "tune-diff") }
        MenuItem { text: "应用调节"; enabled: !!surface.routingInfo.ready; onTriggered: surface.finish() }
        MenuItem { text: "取消"; onTriggered: surface.cancel() }
    }
    Menu {
        id: routeContext
        objectName: "routeContext"
        delegate: MenuItem { objectName: subMenu ? subMenu.objectName + "Entry" : "" }
        onClosed: surface.forceActiveFocus()
        MenuItem { objectName: "routeContextFinish"; text: root.stretchMode ? "应用拉伸" : "完成布线"; enabled: !!surface.routingInfo.ready; onTriggered: surface.finish() }
        MenuItem { text: root.pairRouteMode ? "成对换层" : "放过孔 / 换层"; visible: root.copperRouteMode; height: visible ? implicitHeight : 0; enabled: !!surface.routingInfo.active; onTriggered: surface.insertVia() }
        RoutingModeMenu { objectName: "routeContextMode"; selectedMode: backend.routeMode; onRequested: mode => backend.setRouteMode(mode) }
        MenuItem { objectName: "removeLoopContext"; text: "移除回路"; visible: root.copperRouteMode; height: visible ? implicitHeight : 0;
            checkable: true; checked: backend.removeRouteLoop; onTriggered: backend.setRemoveRouteLoop(checked) }
        MenuItem { text: "取消"; onTriggered: surface.cancel() }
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
    Menu {
        id: windowTabMenu
        objectName: "windowTabMenu"
        property string document: ""
        property bool splittable: false
        function divide(sideBySide) {
            if (!backend.documentLayout.canSplit(document)) return
            root.openDocument(document)
            backend.documentLayout.split(document, sideBySide)
            root.focusCanvas()
        }
        onClosed: root.focusCanvas()
        MenuItem { objectName: "closeDocumentTab"; text: "关闭标签"; onTriggered: root.closeTabs(windowTabMenu.document, "one") }
        MenuItem { objectName: "closeOtherDocumentTabs"; text: "关闭其他标签"; enabled: backend.documentLayout.count > 1; onTriggered: root.closeTabs(windowTabMenu.document, "others") }
        MenuItem { objectName: "closeAllDocumentTabs"; text: "关闭所有标签"; onTriggered: root.closeTabs(windowTabMenu.document, "all") }
        MenuSeparator {}
        MenuItem { objectName: "splitHorizontal"; text: "水平分割"; enabled: windowTabMenu.splittable; onTriggered: windowTabMenu.divide(false) }
        MenuItem { objectName: "splitVertical"; text: "垂直分割"; enabled: windowTabMenu.splittable; onTriggered: windowTabMenu.divide(true) }
        MenuSeparator {}
        MenuItem { objectName: "tabTileAll"; text: "平铺所有"; enabled: backend.documentLayout.count > 1; onTriggered: { root.openDocument(windowTabMenu.document); root.arrangeWindows("grid") } }
        MenuItem { objectName: "tabMergeAll"; text: "合并所有"; enabled: backend.documentLayout.multiple; onTriggered: root.arrangeWindows("merge") }
    }
    ToolbarPreferences { id: toolbarPreferences; anchors.centerIn: parent; backend: root.backend; onClosed: root.focusCanvas() }
    LayoutSpacingDialog { id: layoutSpacingDialog; anchors.centerIn: parent; backend: root.backend; onClosed: root.focusCanvas() }
    FindDialog { id: findDialog; anchors.centerIn: parent; backend: root.backend; onResultsRequested: root.showBottom("search", false); onClosed: root.focusCanvas() }
    SimilarDialog { id: similarDialog; anchors.centerIn: parent; backend: root.backend; onResultsRequested: root.showBottom("search", false); onClosed: root.focusCanvas() }
    PcbNetDialog { id: pcbNetDialog; anchors.centerIn: parent; backend: root.backend; onClosed: root.focusCanvas() }
    ShapedPadDialog { id: shapedPadDialog; anchors.centerIn: parent; onClosed: root.focusCanvas() }
    PadVertexDialog { id: padVertexDialog; anchors.centerIn: parent; onClosed: root.focusCanvas() }
    SignalDialog { id: signalDialog; anchors.centerIn: parent; backend: root.backend; onClosed: root.focusCanvas() }
    PartShieldDialog {
        id: partShieldDialog
        anchors.centerIn: parent
        backend: root.backend
        onPickingRequested: root.pickTool("part-shield")
        onClosed: root.focusCanvas()
    }
    Menu {
        id: libraryEditMenu
        objectName: "libraryEditMenu"
        onClosed: root.focusCanvas()
        MenuItem { objectName: "libraryCopyMenu"; action: copyAction }
        MenuItem { objectName: "libraryPasteMenu"; action: pasteAction }
        MenuItem { action: cutAction }
        MenuItem { text: "删除选中对象"; enabled: root.libraryEditor.canCopy; onTriggered: root.libraryEditor.remove() }
    }
    Menu {
        id: objectEditMenu
        objectName: "objectEditMenu"
        delegate: MenuItem {
            objectName: subMenu ? subMenu.objectName + "Entry" : ""
            visible: !subMenu || (root.boardMode && backend.selectedRouting)
            height: visible ? implicitHeight : 0
        }
        onClosed: surface.forceActiveFocus()
        MenuItem { action: copyAction }
        MenuItem { action: pasteAction }
        MenuItem { action: cutAction }
        MenuItem { objectName: "objectTransferLayoutMenu"; action: transferLayoutAction; visible: transferLayoutAction.enabled; height: visible ? implicitHeight : 0 }
        MenuItem { objectName: "wireContextName"; text: "编辑导线名称…"; visible: !!backend.wireContext.id; height: visible ? implicitHeight : 0; onTriggered: wireNameDialog.begin("wire", backend.wireContext.id) }
        MenuItem { objectName: "wireContextSelectNet"; text: "选择网络"; visible: !!backend.wireContext.net; height: visible ? implicitHeight : 0; onTriggered: backend.actOnWireNetwork("select") }
        MenuItem { objectName: "wireContextHighlight"; text: "高亮网络"; visible: !!backend.wireContext.net; height: visible ? implicitHeight : 0; onTriggered: backend.actOnWireNetwork("highlight") }
        MenuItem { objectName: "wireContextClearHighlight"; text: "取消高亮网络"; visible: !!backend.wireContext.net; height: visible ? implicitHeight : 0; onTriggered: backend.focusNet("") }
        MenuItem { objectName: "objectJumpGraphicLink"; text: "跳转至关联…"; visible: !!backend.graphicSignal.id; height: visible ? implicitHeight : 0; enabled: !!backend.graphicSignal.link; onTriggered: backend.jumpGraphicLink() }
        MenuItem { objectName: "objectCopySignalImage"; text: "复制为图片"; visible: !!backend.graphicSignal.id; height: visible ? implicitHeight : 0; onTriggered: backend.copySignalImage(true) }
        MenuItem { objectName: "maskContextToggle"; text: backend.maskInfo.enabled ? "收起屏蔽区域" : "展开屏蔽区域"; visible: !!backend.maskInfo.id; height: visible ? implicitHeight : 0; onTriggered: backend.toggleMask() }
        MenuItem { objectName: "partContextShield"; text: "元件屏蔽…"; visible: !root.boardMode && backend.shieldDraft.selected > 0; height: visible ? implicitHeight : 0; onTriggered: partShieldDialog.begin() }
        MenuItem { objectName: "objectPickPadNet"; text: "拾取网络"; visible: backend.canPickPadNet; height: visible ? implicitHeight : 0; onTriggered: backend.beginPadNetPick() }
        ClearRoutingMenu { objectName: "clearRoutingContext"; hasSelection: backend.selectedRouting; onRequested: scope => root.clearRoutes(scope) }
        MenuItem { objectName: "objectSimilarMenu"; action: similarAction; enabled: backend.selectionCount > 0 }
        MenuItem { text: "删除选中对象"; enabled: backend.canRemove; onTriggered: backend.remove() }
    }
    Menu {
        id: tableObjectMenu
        objectName: "tableObjectMenu"
        onClosed: surface.forceActiveFocus()
        MenuItem { text: "适应选中"; onTriggered: surface.fitSelection() }
        MenuItem { action: cutAction }
        MenuItem { action: copyAction }
        MenuItem { action: pasteAction }
        MenuItem { text: "删除"; onTriggered: root.removeDesignObject() }
        MenuSeparator {}
        MenuItem { text: "属性"; onTriggered: root.showRight("properties") }
    }
    Menu {
        id: tableCellsMenu
        objectName: "tableCellsMenu"
        readonly property var status: surface.tableTool.info
        onClosed: surface.forceActiveFocus()
        MenuItem { action: pasteAction }
        MenuItem { objectName: "pasteTableTextOnly"; text: "粘贴为纯文本"; enabled: surface.tableTool.canPaste; onTriggered: surface.tableTool.paste(true) }
        MenuItem { text: "适应选中"; onTriggered: surface.fitSelection() }
        MenuItem { action: cutAction }
        MenuItem { action: copyAction }
        MenuSeparator {}
        MenuItem { text: "选中行"; onTriggered: root.tableCommand("selectRow") }
        MenuItem { text: "选中列"; onTriggered: root.tableCommand("selectColumn") }
        Menu {
            title: "添加"
            MenuItem { text: "在上方插入行"; enabled: !!tableCellsMenu.status.addRows; onTriggered: root.tableCommand("above") }
            MenuItem { text: "在下方插入行"; enabled: !!tableCellsMenu.status.addRows; onTriggered: root.tableCommand("below") }
            MenuItem { text: "在左侧插入列"; enabled: !!tableCellsMenu.status.addColumns; onTriggered: root.tableCommand("left") }
            MenuItem { text: "在右侧插入列"; enabled: !!tableCellsMenu.status.addColumns; onTriggered: root.tableCommand("right") }
        }
        Menu {
            title: "删除"
            MenuItem { text: "删除选中行"; enabled: !!tableCellsMenu.status.deleteRows; onTriggered: root.tableCommand("deleteRows") }
            MenuItem { text: "删除选中列"; enabled: !!tableCellsMenu.status.deleteColumns; onTriggered: root.tableCommand("deleteColumns") }
        }
        Menu {
            title: "清除"
            MenuItem { text: "文字内容"; onTriggered: root.tableCommand("clearText") }
            MenuItem { text: "单元格和文字格式"; onTriggered: root.tableCommand("clearStyle") }
            MenuItem { text: "内容和格式"; onTriggered: root.tableCommand("clearAll") }
        }
        MenuItem { text: "合并单元格"; enabled: !!tableCellsMenu.status.merge; onTriggered: root.tableCommand("merge") }
        MenuItem { text: "拆分单元格"; enabled: !!tableCellsMenu.status.split; onTriggered: root.tableCommand("split") }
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
    TablePlacementDialog { id: tablePlacementDialog; anchors.centerIn: parent; tool: surface.tableTool; onClosed: surface.forceActiveFocus() }
    Dialog {
        id: tableMergeDialog
        objectName: "tableConfirmMerge"
        anchors.centerIn: parent
        title: "合并单元格"
        modal: true
        width: Math.min(378, parent.width - 28)
        contentItem: Label { wrapMode: Text.Wrap; text: "合并只保留左上角单元格的内容和样式。确认合并吗？" }
        footer: RowLayout {
            Item { Layout.fillWidth: true }
            ActionButton { text: "取消"; outlined: true; onClicked: tableMergeDialog.close() }
            ActionButton { objectName: "tableMergeConfirm"; text: "确认"; solid: true; onClicked: { surface.tableTool.command("merge"); tableMergeDialog.close() } }
            Item { Layout.preferredWidth: 8 }
        }
        onClosed: surface.forceActiveFocus()
    }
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
        title: "原理图设置 · 通用"
        width: Math.min(480, parent.width - 30)
        modal: true
        onOpened: {
            globalLabels.checked = root.backend.globalLabels
            wireMode.currentIndex = root.backend.wireNetworkMode === "flexible" ? 1 : 0
        }
        onClosed: surface.forceActiveFocus()
        contentItem: ColumnLayout {
            spacing: 6
            CheckBox { id: globalLabels; objectName: "globalLabelsToggle"; text: "普通网络标签跨页连接"; Layout.fillWidth: true }
            SmallText {
                Layout.fillWidth: true; elide: Text.ElideNone; wrapMode: Text.Wrap
                text: "关闭后，普通同名标签只连接各自图页。跨页连接标识仍会连到其他图页的同名标识。已布线的 PCB 需要重新同步并检查。"
            }
            RowLayout {
                Layout.fillWidth: true; Layout.topMargin: 8; spacing: 10
                SmallText { text: "导线多网络"; color: root.colors.text }
                ComboBox { id: wireMode; objectName: "wireNetworkMode"; Layout.fillWidth: true; model: ["严谨模式", "灵活模式"] }
            }
            SmallText {
                Layout.fillWidth: true; elide: Text.ElideNone; wrapMode: Text.Wrap
                text: wireMode.currentIndex === 1 ? "同一根导线保留多个名称，这些网名电气上视为同一网络。" : "不同名称的网络相接时，先选保留的网名，或改放短接符。"
            }
        }
        footer: RowLayout {
            spacing: 7
            Item { Layout.fillWidth: true }
            ActionButton { text: "取消"; outlined: true; onClicked: sheetScopeDialog.close() }
            ActionButton { objectName: "sheetScopeApply"; text: "应用"; primary: true; onClicked: if (root.backend.saveSchematicSettings(globalLabels.checked, wireMode.currentIndex === 1 ? "flexible" : "strict")) sheetScopeDialog.close() }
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
        onAccepted: { if (backend.openProject(selectedFile)) root.resetProjectView(); root.resumeCanvas() }
        onRejected: root.resumeCanvas()
    }
    SystemDialogs.FileDialog {
        id: saveDialog
        objectName: "saveProjectDialog"
        title: "保存 GenCircuit 工程"
        fileMode: SystemDialogs.FileDialog.SaveFile
        defaultSuffix: "gcp"
        nameFilters: ["GenCircuit 工程 (*.gcp)"]
        onAccepted: { backend.saveProject(selectedFile); root.resumeCanvas() }
        onRejected: root.resumeCanvas()
    }
    SystemDialogs.FileDialog {
        id: imageDialog
        objectName: "schematicImageDialog"
        title: "放置图片"
        nameFilters: ["图片 (*.png *.jpg *.jpeg *.bmp *.webp)", "所有文件 (*)"]
        onAccepted: { backend.openSchematicImage(selectedFile); root.resumeCanvas() }
        onRejected: root.resumeCanvas()
    }
    ModuleDialog {
        id: reuseDialog
        objectName: "reuseDialog"
        backend: root.backend
        onDestinationRequested: moduleSaveDialog.open()
        onDrawingRequested: { root.showRight("properties"); root.resumeCanvas() }
        onClosed: root.focusCanvas()
    }
    SystemDialogs.FileDialog {
        id: moduleOpenDialog
        objectName: "reuseModuleOpenDialog"
        title: "导入复用模块到本地库"
        nameFilters: ["GenCircuit 复用模块 (*.gcm)"]
        onAccepted: { backend.registerModule(selectedFile); root.resumeCanvas() }
        onRejected: root.resumeCanvas()
    }
    SystemDialogs.FileDialog {
        id: moduleSaveDialog
        objectName: "reuseModuleSaveDialog"
        title: "复用模块另存为"
        fileMode: SystemDialogs.FileDialog.SaveFile
        defaultSuffix: "gcm"
        nameFilters: ["GenCircuit 复用模块 (*.gcm)"]
        onAccepted: {
            if (backend.saveModule(selectedFile)) { bottomDock.showModules(); root.showBottom("library", false) }
            root.resumeCanvas()
        }
        onRejected: { backend.cancelModuleExport(); root.resumeCanvas() }
    }
    SystemDialogs.FileDialog {
        id: exportDialog
        objectName: "exportDialog"
        readonly property bool pdf: root.exportKind.startsWith("pdf")
        title: pdf ? (root.exportKind === "pdf-sheet" ? "导出当前图页 PDF" : "导出整份原理图 PDF") :
            root.exportKind === "gerber" ? "导出 Gerber ZIP" : root.exportKind === "dsn" ? "导出自动布线 DSN" : "导出 BOM CSV"
        fileMode: SystemDialogs.FileDialog.SaveFile
        defaultSuffix: pdf ? "pdf" : root.exportKind === "gerber" ? "zip" : root.exportKind === "dsn" ? "dsn" : "csv"
        nameFilters: pdf ? ["PDF (*.pdf)"] : root.exportKind === "gerber" ? ["Gerber ZIP (*.zip)"] :
            root.exportKind === "dsn" ? ["Specctra DSN (*.dsn)"] : ["BOM CSV (*.csv)"]
        onAccepted: { backend.exportProject(root.exportKind, selectedFile, root.bomExportFields); root.resumeCanvas() }
        onRejected: root.resumeCanvas()
    }
    SystemDialogs.FileDialog {
        id: sesImportDialog
        objectName: "importSesDialog"
        title: "导入自动布线 SES 结果"
        nameFilters: ["Specctra 会话 (*.ses)", "所有文件 (*)"]
        onAccepted: { backend.importRouteSession(selectedFile); root.resumeCanvas() }
        onRejected: root.resumeCanvas()
    }
    Connections {
        target: root.backend
        function onWireMergeRequested(conflict) {
            if (sheetScopeDialog.visible) sheetScopeDialog.close()
            Qt.callLater(function() { wireMergeDialog.begin(conflict) })
        }
    }
    WireMergeDialog {
        id: wireMergeDialog
        onDecided: (choice, name) => { backend.answerWireMerge(choice, name); root.resumeCanvas() }
    }
    WireNameDialog { id: wireNameDialog; backend: root.backend; onClosed: root.resumeCanvas() }
    DiffPairDialog { id: diffPairDialog; backend: root.backend; anchors.centerIn: parent; onClosed: root.resumeCanvas() }
    NetGroupDialog { id: netGroupDialog; backend: root.backend; onClosed: root.resumeCanvas() }
    SchematicWidthsDialog { id: schematicWidthsDialog; backend: root.backend; onClosed: root.resumeCanvas() }
    SyncDialog {
        id: syncDialog
        anchors.centerIn: parent
        backend: root.backend
        onWarningsReported: root.showBottom("log", false)
        onLocateRequested: target => { backend.focusSyncChange(target); root.focusCanvas() }
        onExportRequested: syncReportFile.open()
        onClosed: root.resumeCanvas()
    }
    SystemDialogs.FileDialog {
        id: syncReportFile
        objectName: "syncReportFileDialog"
        title: "导出变更报告"
        fileMode: SystemDialogs.FileDialog.SaveFile
        defaultSuffix: "csv"
        nameFilters: ["CSV 表格 (*.csv)"]
        onAccepted: syncDialog.failure = backend.exportSyncReport(selectedFile, syncDialog.selectedKeys)
    }
    DesignatorDialog {
        id: designatorDialog
        anchors.centerIn: parent
        backend: root.backend
        onBomGroupingRequested: bomDialog.begin(true, root.bomGrouping, true)
        onClosed: root.focusCanvas()
    }
    BomDialog {
        id: bomDialog
        anchors.centerIn: parent
        backend: root.backend
        onGroupingChosen: fields => { root.bomGrouping = fields; designatorDialog.setGrouping(fields) }
        onTargetRequested: (fields, configured) => {
            root.bomGrouping = configured
            root.bomExportFields = fields
            root.exportKind = "bom"
            Qt.callLater(exportDialog.open)
        }
        onClosed: if (!configureOnly) root.focusCanvas()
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
        onAccepted: { backend.exportPlacement(selectedFile, root.placementOptions); root.resumeCanvas() }
        onRejected: root.resumeCanvas()
    }
    TestpointDialog {
        id: testpointAuto
        anchors.centerIn: parent
        backend: root.backend
        onGenerated: { root.pickTool("select"); root.showBottom("log", false) }
        onClosed: root.focusCanvas()
    }
    TestpointExportDialog {
        id: testpointReport
        anchors.centerIn: parent
        backend: root.backend
        onClosed: root.resumeCanvas()
    }
    PcbFanoutDialog {
        id: pcbFanout
        parent: root.contentItem
        tool: surface.routeBatch
        onFocusCanvas: if (!clearRoutingDialog.visible && !boardRulesDialog.visible) root.focusCanvas()
        onRulesRequested: boardRulesDialog.open()
    }
    PcbAutoRouteDialog {
        id: pcbAutoRoute
        parent: root.contentItem
        tool: surface.autoRoute
        onFocusCanvas: root.focusCanvas()
    }
    PcbSketchRouteDialog {
        id: pcbSketchRoute
        parent: root.contentItem
        tool: surface.sketchRoute
        onFocusCanvas: root.focusCanvas()
    }
    Dialog {
        id: clearRoutingDialog
        objectName: "clearRoutingDialog"
        title: "清除全部布线"
        anchors.centerIn: parent
        width: 406
        modal: true
        onClosed: { surface.routeBatch.invalidate(); root.focusCanvas() }
        contentItem: Label {
            text: "将清除 " + (surface.routeBatch.report.tracks || 0) + " 条走线、" + (surface.routeBatch.report.vias || 0) + " 个过孔。\n可以撤销这次操作。"
            color: theme.text; lineHeight: 1.3; wrapMode: Text.WordWrap; padding: 10
        }
        footer: RowLayout {
            spacing: 7
            Item { Layout.fillWidth: true }
            ActionButton { objectName: "clearRoutingConfirm"; text: "清除"; solid: true; onClicked: { surface.routeBatch.applyClear(); clearRoutingDialog.close() } }
            ActionButton { objectName: "clearRoutingCancel"; text: "取消"; outlined: true; onClicked: clearRoutingDialog.close() }
            Item { Layout.preferredWidth: 7 }
        }
    }
    SystemDialogs.FileDialog {
        id: previewPngDialog
        objectName: "previewPngDialog"
        property BoardPreview sourcePreview
        title: "导出预览图片"
        fileMode: SystemDialogs.FileDialog.SaveFile
        defaultSuffix: "png"
        nameFilters: ["PNG (*.png)"]
        onAccepted: { if (sourcePreview) sourcePreview.capture(selectedFile); root.resumeCanvas() }
        onRejected: root.resumeCanvas()
    }
    StackupDialog { id: stackupDialog; anchors.centerIn: parent; backend: root.backend; onClosed: surface.forceActiveFocus() }
    BoardRulesDialog { id: boardRulesDialog; anchors.centerIn: parent; backend: root.backend; theme: root.colors; onClosed: root.resumeCanvas() }
    TuningDialog { id: tuningSettings; design: surface; tones: theme; onClosed: root.resumeCanvas() }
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
            text: "Ctrl+A  全选    Ctrl+C／X／V  复制／剪切／粘贴\nShift+点击  加选    Ctrl+拖动  复制\nCtrl+F  查找    Ctrl+Shift+F  查找相似对象\nJ  跳转    P／N  上一个／下一个    F8  设计检查\nF  适应全部（原理图）／翻转板子（PCB）\nHome  PCB 适应全部    Shift+F  放置器件／2D 预览切换板面\nV、W、H／V／T／M  水平／垂直／平铺／合并\nAlt+W  导线    Alt+B  总线    Tab  放置端口参数\nAlt+N  网络标签    Shift+L  跨页标识    Alt+J  连接点\nAlt+L  折线    Alt+A  圆弧    Alt+Z  贝塞尔\nAlt+R/C/E  矩形／圆形／椭形    Ctrl+双击  跳转关联框图\nN  非连接    Alt+T  文本    F2  重命名\nCtrl+Shift+X  原理图 → PCB 布局传递\nX  单路布线    Alt+D  差分对布线    Shift+A  等长调节\n差分布线：空格 换走向    T/B 顶/底层    V  换层\n等长调节：Tab 设置    小键盘 +/− 微调间距    E  铺铜\nAlt+M  PCB 测量距离    Shift+C  清除测量\nShift+P  PCB 元件区域分布\nCtrl+Shift+G  对齐网格    Ctrl+Shift+L  左对齐\nR  旋转    Delete  删除    Enter  确认预览 / 结束绘制\nEsc  取消    中键  平移    滚轮  缩放"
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
