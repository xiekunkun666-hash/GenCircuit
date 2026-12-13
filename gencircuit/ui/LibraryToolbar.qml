import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

Rectangle {
    id: toolbar
    required property Workbench backend
    required property LibraryCanvas drawing
    readonly property LibraryEditor editor: backend.libraryEditor
    readonly property bool footprintMode: editor.kind === "footprint"
    property bool showRulers: true
    signal newRequested(string kind)
    signal openRequested()
    signal saveRequested()
    signal rulersRequested()
    signal checkRequested()
    signal wizardRequested()
    implicitHeight: 37
    color: tones.panel
    Theme { id: tones }

    function choose(tool) {
        editor.setTool(tool)
        drawing.forceActiveFocus()
    }

    component Tool: ActionButton { implicitWidth: 29; implicitHeight: 29; inset: 4; iconSize: 18 }
    component Gap: Rectangle {
        Layout.preferredWidth: 1; Layout.preferredHeight: 22
        Layout.leftMargin: 4; Layout.rightMargin: 4
        color: tones.stroke
    }

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 5; anchors.rightMargin: 5
        spacing: 1
        Tool {
            id: createButton
            objectName: "libraryFileNew"; glyph: "new"; tip: "新建符号、封装或器件"
            onClicked: createMenu.popup(createButton, 0, createButton.height)
            Menu {
                id: createMenu
                MenuItem { objectName: "libraryToolbarNewSymbol"; text: "符号…"; onTriggered: toolbar.newRequested("symbol") }
                MenuItem { objectName: "libraryToolbarNewFootprint"; text: "封装…"; onTriggered: toolbar.newRequested("footprint") }
                MenuItem { objectName: "libraryToolbarNewDevice"; text: "器件…"; onTriggered: toolbar.newRequested("device") }
            }
        }
        Tool { glyph: "open"; tip: "打开工程"; onClicked: toolbar.openRequested() }
        Tool { glyph: "save"; tip: "保存工程 (Ctrl+S)"; onClicked: toolbar.saveRequested() }
        Tool { glyph: "undo"; tip: "撤销"; enabled: toolbar.backend.canUndo; onClicked: toolbar.backend.undo() }
        Tool { glyph: "redo"; tip: "重做"; enabled: toolbar.backend.canRedo; onClicked: toolbar.backend.redo() }
        Gap {}
        Tool { objectName: "libraryTool-select"; glyph: "select"; tip: "选择 / 移动"; active: toolbar.editor.activeTool === "select"; onClicked: toolbar.choose("select") }
        Tool { glyph: "pan"; tip: "平移"; active: toolbar.editor.activeTool === "pan"; onClicked: toolbar.choose("pan") }
        Tool { glyph: "zoomIn"; tip: "放大"; onClicked: toolbar.drawing.zoom(120) }
        Tool { glyph: "zoomOut"; tip: "缩小"; onClicked: toolbar.drawing.zoom(-120) }
        Tool { objectName: "libraryZoomFit"; glyph: "fit"; tip: "适应全部 (F)"; onClicked: toolbar.drawing.fit() }
        Tool { glyph: "ruler"; tip: "标尺"; active: toolbar.showRulers; onClicked: toolbar.rulersRequested() }
        ComboBox {
            objectName: "libraryGridChoice"
            Layout.preferredWidth: 64; Layout.preferredHeight: 27
            model: toolbar.editor.gridLabels; currentIndex: toolbar.editor.gridChoice
            font.pixelSize: 12
            Accessible.name: "库画布网格间距"
            onActivated: index => { toolbar.editor.setGrid(index); toolbar.drawing.forceActiveFocus() }
        }
        Text { text: toolbar.footprintMode ? "mm" : "u"; color: tones.muted; font.pixelSize: 11; leftPadding: 4; rightPadding: 4 }
        Tool { glyph: "grid"; tip: "显示网格"; active: toolbar.editor.showGrid; onClicked: toolbar.editor.toggleGrid() }
        Gap {}
        Tool { objectName: "libraryTool-pin"; visible: !toolbar.footprintMode; glyph: "terminal"; tip: "放置引脚 (P)"; active: toolbar.editor.activeTool === "pin"; onClicked: toolbar.choose("pin") }
        Tool { objectName: "libraryTool-pad"; visible: toolbar.footprintMode; glyph: "via"; tip: "放置单焊盘 (P)"; active: toolbar.editor.activeTool === "pad"; onClicked: toolbar.choose("pad") }
        Tool { objectName: "libraryTool-shapedpad"; visible: toolbar.footprintMode; glyph: "shapedpad"; tip: "异形焊盘"; active: toolbar.editor.activeTool === "shapedpad"; onClicked: toolbar.choose("shapedpad") }
        Tool { objectName: "libraryTool-line"; glyph: "line"; tip: toolbar.footprintMode ? "顶层丝印 · 直线" : "放置直线"; active: toolbar.editor.activeTool === "line"; onClicked: toolbar.choose("line") }
        Tool { objectName: "libraryTool-rect"; glyph: "outline"; tip: toolbar.footprintMode ? "顶层丝印 · 矩形" : "放置矩形"; active: toolbar.editor.activeTool === "rect"; onClicked: toolbar.choose("rect") }
        Tool { objectName: "libraryTool-circle"; glyph: "circle"; tip: toolbar.footprintMode ? "顶层丝印 · 圆形" : "放置圆形"; active: toolbar.editor.activeTool === "circle"; onClicked: toolbar.choose("circle") }
        Gap {}
        Tool { glyph: "rotate"; tip: "旋转引脚或焊盘 (R)"; onClicked: toolbar.editor.rotate() }
        ActionButton { objectName: "libraryToolbarCheck"; text: "检查"; glyph: "check"; tip: "检查引脚或焊盘 (F8)"; onClicked: toolbar.checkRequested() }
        ActionButton { visible: toolbar.footprintMode; text: "封装向导"; tip: "生成直列或双列焊盘"; onClicked: toolbar.wizardRequested() }
        Item { Layout.fillWidth: true }
    }
    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: tones.stroke }
}
