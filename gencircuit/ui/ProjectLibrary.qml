import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

ColumnLayout {
    id: library
    objectName: "projectLibrary"
    required property Workbench backend
    signal openRequested(string kind, string identity)
    signal newRequested(string kind)
    signal placeRequested(string symbol)
    signal closeRequested()

    property string kind: "device"
    property string selectedId: ""
    readonly property var labels: ({ device: "器件", symbol: "符号", footprint: "封装" })
    readonly property bool showingDevices: kind === "device"
    readonly property var entries: backend.projectLibrary[kind] || []
    readonly property string query: search.text.trim().toLowerCase()
    readonly property var matches: library.query ? entries.filter(entry => searchable(entry).includes(library.query)) : entries
    readonly property var selected: matches.find(entry => entry.id === selectedId) || null
    readonly property string templateId: selected ? selected.symbol || (selected.pins ? selected.id : "") : ""
    readonly property string footprintId: selected ? selected.footprint || (selected.pads ? selected.id : "") : ""
    readonly property var templateInfo: selected && selected.symbol ? backend.libraryTemplates.find(row => row.id === templateId) : null
    readonly property var footprintInfo: selected && selected.footprint ? backend.libraryFootprints.find(row => row.id === footprintId) : null
    readonly property int pinCount: selected && selected.pins ? selected.pins.length : templateInfo ? templateInfo.count : -1
    readonly property int padCount: selected && selected.pads ? selected.pads.length : footprintInfo ? footprintInfo.count : -1
    readonly property bool blankPreview: selected !== null && selected.graphics !== undefined && !selected.graphics.length
                                         && (kind === "symbol" ? pinCount === 0 : padCount === 0)
    spacing: 0
    Theme { id: tones }

    onKindChanged: selectedId = ""

    function searchable(entry) {
        return [entry.name, entry.id, entry.category, entry.value, entry.symbol, entry.footprint,
                entry.prefix, ...(entry.alternates || [])].join(" ").toLowerCase()
    }

    function selectEntry(kind, identity) {
        if (labels[kind] === undefined) return
        library.kind = kind
        search.clear()
        selectedId = identity
        const position = matches.findIndex(entry => entry.id === identity)
        if (position >= 0) entryList.positionViewAtIndex(position, ListView.Contain)
    }

    component Cell: Text {
        color: tones.text
        font.pixelSize: 12
        textFormat: Text.PlainText
        elide: Text.ElideRight
        verticalAlignment: Text.AlignVCenter
    }

    component TableCells: RowLayout {
        id: cells
        required property string name
        required property string identity
        required property string detail
        required property string value
        spacing: 8
        Cell { text: cells.name; Layout.fillWidth: true; Layout.preferredWidth: 150 }
        Cell { text: cells.identity; Layout.fillWidth: true; Layout.preferredWidth: 130; color: tones.muted }
        Cell { text: cells.detail; Layout.preferredWidth: library.showingDevices ? 108 : 80 }
        Cell { text: cells.value; Layout.preferredWidth: library.showingDevices ? 88 : 56 }
    }

    component AssetPreview: ColumnLayout {
        id: card
        required property bool isFootprint
        readonly property string identity: isFootprint ? library.footprintId : library.templateId
        readonly property int terminalCount: isFootprint ? library.padCount : library.pinCount
        Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredWidth: 1
        spacing: 2
        Cell {
            Layout.fillWidth: true; Layout.preferredHeight: 20
            horizontalAlignment: Text.AlignHCenter
            color: tones.accent
            text: (card.isFootprint ? "封装" : "符号") + (card.terminalCount < 0 ? "" : " · " + card.terminalCount + (card.isFootprint ? " 个焊盘" : " 个引脚"))
        }
        Rectangle {
            Layout.fillWidth: true; Layout.fillHeight: true
            color: tones.panel; border.color: tones.stroke
            LibraryPreview {
                objectName: card.isFootprint ? "projectLibraryFootprintPreview" : "projectLibrarySymbolPreview"
                anchors.fill: parent; anchors.margins: 1
                visible: !library.blankPreview
                workbench: library.backend
                symbol: !card.isFootprint && library.showingDevices && library.selected ? library.selected.id : ""
                template: !card.isFootprint && library.kind === "symbol" ? card.identity : ""
                footprint: card.isFootprint ? card.identity : ""
            }
            Cell { anchors.centerIn: parent; text: "尚未绘制，双击列表项编辑"; color: tones.soft; visible: library.blankPreview }
        }
        Cell {
            Layout.fillWidth: true; Layout.preferredHeight: 17
            horizontalAlignment: Text.AlignHCenter
            color: tones.muted; font.pixelSize: 11
            text: card.identity
            HoverHandler { id: identityHover }
            ToolTip.visible: truncated && identityHover.hovered
            ToolTip.text: text
        }
    }

    RowLayout {
        Layout.fillWidth: true; Layout.preferredHeight: 34
        Layout.leftMargin: 6; Layout.rightMargin: 5
        spacing: 6
        Row {
            Repeater {
                model: ["device", "symbol", "footprint"]
                delegate: WorkspaceTab {
                    required property string modelData
                    objectName: "projectLibraryTab-" + modelData
                    text: library.labels[modelData]
                    active: library.kind === modelData
                    onClicked: library.kind = modelData
                }
            }
        }
        TextField {
            id: search
            objectName: "projectLibrarySearch"
            Layout.fillWidth: true; Layout.preferredHeight: 26
            leftPadding: 25; topPadding: 2; bottomPadding: 2
            placeholderText: "筛选名称、ID 或属性"
            Accessible.name: "筛选工程库"
            color: tones.text; placeholderTextColor: tones.soft; font.pixelSize: 12
            selectByMouse: true
            background: Rectangle {
                color: tones.field; radius: 2; border.color: search.activeFocus ? tones.accent : tones.stroke
                Mark { x: 5; anchors.verticalCenter: parent.verticalCenter; width: 14; height: 14; glyph: "search"; ink: tones.soft }
            }
        }
        Cell { text: library.matches.length + (library.query ? " / " + library.entries.length : "") + " 项"; color: tones.soft }
        ActionButton { objectName: "projectLibraryNew"; glyph: "plus"; text: "新建"; onClicked: library.newRequested(library.kind) }
        ActionButton { objectName: "projectLibraryEdit"; text: "编辑"; enabled: library.selected !== null; onClicked: library.openRequested(library.kind, library.selected.id) }
        ActionButton {
            objectName: "projectLibraryPlace"
            text: "放置器件"; glyph: "part"; primary: true
            visible: library.showingDevices; enabled: visible && library.selected !== null
            onClicked: library.placeRequested(library.selected.id)
        }
        ActionButton {
            objectName: "projectLibraryDelete"
            text: "删除"; enabled: library.selected !== null
            onClicked: removeDialog.begin(library.kind, library.selected)
        }
        ActionButton { objectName: "projectLibraryClose"; glyph: "close"; tip: "收起工程库"; onClicked: library.closeRequested() }
    }
    Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: tones.stroke }
    RowLayout {
        Layout.fillWidth: true; Layout.fillHeight: true
        spacing: 0
        ColumnLayout {
            Layout.fillWidth: true; Layout.fillHeight: true
            spacing: 0
            Rectangle {
                Layout.fillWidth: true; Layout.preferredHeight: 24
                color: tones.title
                TableCells {
                    anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 12
                    name: library.showingDevices ? "名称" : "标题"
                    identity: "工程 ID"
                    detail: library.showingDevices ? "分类" : library.kind === "symbol" ? "位号前缀" : "图形"
                    value: library.showingDevices ? "默认值" : library.kind === "symbol" ? "引脚" : "焊盘"
                }
            }
            ListView {
                id: entryList
                objectName: "projectLibraryList"
                Layout.fillWidth: true; Layout.fillHeight: true
                model: library.matches
                clip: true
                ScrollBar.vertical: ScrollBar {}
                Cell {
                    anchors.centerIn: parent; visible: !entryList.count; color: tones.soft
                    text: library.entries.length ? "没有匹配的" + library.labels[library.kind] : "还没有工程" + library.labels[library.kind] + "，可点击「新建」。"
                }
                delegate: ItemDelegate {
                    id: entryRow
                    required property int index
                    required property var modelData
                    objectName: "project-library-row-" + library.kind + "-" + modelData.id
                    width: ListView.view.width; height: 24
                    padding: 0; leftPadding: 8; rightPadding: 12
                    focusPolicy: Qt.NoFocus; hoverEnabled: true
                    highlighted: library.selectedId === modelData.id
                    Accessible.name: modelData.name + "，" + modelData.id
                    background: Rectangle {
                        color: entryRow.highlighted ? tones.selected : entryRow.hovered ? tones.hover : entryRow.index % 2 ? tones.panelTop : tones.panel
                    }
                    contentItem: TableCells {
                        name: entryRow.modelData.name
                        identity: entryRow.modelData.id
                        detail: entryRow.modelData.category || entryRow.modelData.prefix || String((entryRow.modelData.graphics || []).length)
                        value: entryRow.modelData.value || String((entryRow.modelData.pins || entryRow.modelData.pads || []).length)
                    }
                    onClicked: library.selectedId = modelData.id
                    onDoubleClicked: {
                        library.selectedId = modelData.id
                        library.openRequested(library.kind, modelData.id)
                    }
                }
            }
        }
        Rectangle { Layout.fillHeight: true; Layout.preferredWidth: 1; color: tones.stroke }
        Rectangle {
            Layout.preferredWidth: Math.max(215, Math.min(310, library.width * 0.32))
            Layout.fillHeight: true
            color: tones.panelTop
            Cell { anchors.centerIn: parent; visible: library.selected === null; text: "单击预览，双击编辑"; color: tones.soft }
            ColumnLayout {
                anchors.fill: parent; anchors.margins: 5
                visible: library.selected !== null
                spacing: 3
                RowLayout {
                    Layout.fillWidth: true; Layout.fillHeight: true
                    spacing: 5
                    AssetPreview { isFootprint: false; visible: library.kind !== "footprint" }
                    AssetPreview { isFootprint: true; visible: library.kind !== "symbol" }
                }
                Cell {
                    Layout.fillWidth: true; Layout.preferredHeight: 17
                    visible: text.length > 0
                    color: tones.muted; font.pixelSize: 11
                    text: library.selected && library.selected.alternates && library.selected.alternates.length
                          ? "兼容封装：" + library.selected.alternates.join("、") : ""
                    HoverHandler { id: alternatesHover }
                    ToolTip.visible: truncated && alternatesHover.hovered
                    ToolTip.text: text
                }
            }
        }
    }

    Dialog {
        id: removeDialog
        objectName: "projectLibraryDeleteDialog"
        property string targetKind: "device"
        property string targetId: ""
        property string targetName: ""
        property string problem: ""
        anchors.centerIn: Overlay.overlay
        width: 390
        title: "删除工程" + library.labels[targetKind]
        modal: true
        focus: true
        closePolicy: Popup.CloseOnEscape

        function begin(kind, entry) {
            targetKind = kind
            targetId = entry.id
            targetName = entry.name
            problem = ""
            open()
        }

        contentItem: ColumnLayout {
            spacing: 6
            Cell {
                Layout.fillWidth: true; elide: Text.ElideNone; wrapMode: Text.Wrap
                text: "确定删除「" + removeDialog.targetName + "」（" + removeDialog.targetId + "）吗？"
            }
            Cell {
                Layout.fillWidth: true; elide: Text.ElideNone; wrapMode: Text.Wrap
                text: removeDialog.problem; visible: text.length > 0; color: tones.error
            }
        }
        footer: RowLayout {
            spacing: 6
            Item { Layout.fillWidth: true }
            ActionButton { objectName: "projectLibraryDeleteCancel"; text: "取消"; outlined: true; onClicked: removeDialog.close() }
            ActionButton {
                objectName: "projectLibraryDeleteConfirm"
                text: "确认删除"; outlined: true; ink: tones.error
                onClicked: {
                    if (library.backend.removeLibrary(removeDialog.targetKind, removeDialog.targetId)) {
                        if (library.kind === removeDialog.targetKind && library.selectedId === removeDialog.targetId) library.selectedId = ""
                        removeDialog.close()
                    } else removeDialog.problem = library.backend.statusText || "删除失败，请检查是否仍在使用。"
                }
            }
            Item { Layout.preferredWidth: 6 }
        }
    }
}
