import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

Rectangle {
    id: navigator
    required property Workbench backend
    signal viewRequested(string view)
    signal sheetRequested(string sheet)
    signal nameRequested(string sheet)
    signal removeRequested(var sheet)
    signal blockRequested(string sheet)
    signal focusRequested()
    signal netNameRequested(string name)
    required property int page
    property bool expanded: true
    color: tones.panel
    Theme { id: tones }

    function showSearch() {
        search.forceActiveFocus()
        search.selectAll()
    }

    function reset() {
        expanded = true
        search.clear()
    }

    function activate(row) {
        if (row.kind === "project") expanded = !expanded
        else if (row.kind === "view") viewRequested(row.id)
        else if (row.kind === "sheet") sheetRequested(row.id)
        else {
            focusRequested()
            if (page === 1) backend.focusNet(row.id)
            else backend.focusObject(row.kind, row.id, row.sheet)
        }
    }

    readonly property var entries: {
        const query = search.text.trim().toLowerCase()
        let items
        if (page === 0) {
            items = [{kind: "project", id: "root", name: backend.projectName, detail: "", glyph: "open"}]
            if (expanded || query) {
                items.push({kind: "view", id: "pcb", name: "PCB1", detail: "PCB", glyph: "pcb"})
                const children = {}
                for (const sheet of backend.sheetRows) {
                    const key = "page-" + sheet.parent
                    if (!(key in children)) children[key] = []
                    children[key].push(sheet)
                }
                const pending = (children["page-"] || []).slice().reverse().map(sheet => ({sheet: sheet, depth: 0}))
                while (pending.length) {
                    const item = pending.pop(), sheet = item.sheet
                    items.push({kind: "sheet", id: sheet.id, name: (sheet.index + 1) + ". " + sheet.name, detail: "",
                                glyph: sheet.parent ? "block" : "schematic", entry: sheet, depth: item.depth})
                    for (const child of (children["page-" + sheet.id] || []).slice().reverse())
                        pending.push({sheet: child, depth: item.depth + 1})
                }
            }
        } else if (page === 1) items = backend.navigatorNets
        else {
            items = backend.navigatorObjects
            if (page === 2) items = items.filter(row => (row.kind === "part" && !row.masked) || row.kind === "placement")
        }
        return items.filter(row => (row.name + " " + row.detail + " " + row.id).toLowerCase().includes(query))
    }

    Menu {
        id: pageMenu
        objectName: "sheetContext"
        property var entry: null
        MenuItem { text: "新建图页…"; onTriggered: navigator.nameRequested("") }
        MenuSeparator { visible: pageMenu.entry !== null; height: visible ? implicitHeight : 0 }
        MenuItem {
            objectName: "sheetRenameMenu"
            visible: pageMenu.entry !== null; height: visible ? implicitHeight : 0
            text: "重命名…"; onTriggered: navigator.nameRequested(pageMenu.entry.id)
        }
        MenuItem {
            objectName: "sheetMoveUpMenu"
            visible: pageMenu.entry !== null; height: visible ? implicitHeight : 0
            enabled: visible && pageMenu.entry.index > 0
            text: "上移"; onTriggered: navigator.backend.moveSheet(pageMenu.entry.id, -1)
        }
        MenuItem {
            objectName: "sheetMoveDownMenu"
            visible: pageMenu.entry !== null; height: visible ? implicitHeight : 0
            enabled: visible && pageMenu.entry.index + 1 < navigator.backend.sheetRows.length
            text: "下移"; onTriggered: navigator.backend.moveSheet(pageMenu.entry.id, 1)
        }
        MenuItem {
            objectName: "sheetPlaceBlockMenu"
            visible: pageMenu.entry !== null && navigator.backend.mode === "schematic" && pageMenu.entry.id !== navigator.backend.currentSheet
            height: visible ? implicitHeight : 0
            text: "放置模块符号"; onTriggered: navigator.blockRequested(pageMenu.entry.id)
        }
        MenuItem {
            objectName: "sheetRemoveMenu"
            visible: pageMenu.entry !== null; height: visible ? implicitHeight : 0
            enabled: visible && !pageMenu.entry.parent && navigator.backend.sheetRows.length > 1
            text: "删除图页…"; onTriggered: navigator.removeRequested(pageMenu.entry)
        }
    }

    Menu {
        id: netMenu
        property string netName: ""
        MenuItem { objectName: "renamePcbNet"; text: "重命名网络…"; onTriggered: navigator.netNameRequested(netMenu.netName) }
        MenuItem { objectName: "removePcbNet"; text: "移除本地网络"; onTriggered: navigator.backend.editPcbNet("remove", netMenu.netName, "", false) }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        RowLayout {
            Layout.fillWidth: true
            Layout.margins: 8
            spacing: 5
            TextField {
                id: search
                objectName: "navigatorSearch"
                Layout.fillWidth: true
                Layout.preferredHeight: 29
                leftPadding: 25
                selectByMouse: true
                placeholderText: ["查找图页", "查找网络", "查找元件", "查找对象"][navigator.page]
                font.pixelSize: 12
                background: Rectangle {
                    color: search.activeFocus ? tones.field : tones.panelTop
                    border.color: search.activeFocus ? tones.accent : tones.stroke
                    radius: 6
                    Mark { x: 5; width: 15; height: 15; anchors.verticalCenter: parent.verticalCenter; glyph: "search"; ink: tones.soft }
                }
                onAccepted: if (navigator.entries.length) navigator.activate(navigator.entries[0])
            }
            ActionButton {
                objectName: "clearNet"
                implicitWidth: 27; implicitHeight: 27
                visible: navigator.page === 1 && navigator.backend.highlightedNet !== ""
                glyph: "close"; tip: "取消网络高亮"; onClicked: navigator.backend.focusNet("")
            }
            ActionButton {
                objectName: "newSheetButton"
                implicitWidth: 27; implicitHeight: 27
                visible: navigator.page === 0
                glyph: "plus"; tip: "新建图页"; onClicked: navigator.nameRequested("")
            }
            ActionButton {
                objectName: "addPcbNet"
                implicitWidth: 27; implicitHeight: 27
                visible: navigator.page === 1 && navigator.backend.mode === "pcb"
                glyph: "plus"; tip: "新建 PCB 网络"; onClicked: navigator.netNameRequested("")
            }
        }
        ListView {
            id: list
            objectName: "navigatorList"
            Layout.fillWidth: true
            Layout.fillHeight: true
            model: navigator.entries
            clip: true
            ScrollBar.vertical: ScrollBar {}
            Text { anchors.centerIn: parent; text: search.text ? "没有匹配的结果" : "暂无对象"; color: tones.soft; font.pixelSize: 12; visible: !list.count }
            delegate: ItemDelegate {
                id: row
                required property var modelData
                objectName: "nav-item-" + modelData.id
                readonly property bool projectRow: modelData.kind === "project"
                readonly property bool viewRow: modelData.kind === "view"
                readonly property bool sheetRow: modelData.kind === "sheet"
                readonly property bool current: viewRow ? modelData.id === navigator.backend.mode :
                    sheetRow ? navigator.backend.mode === "schematic" && modelData.id === navigator.backend.currentSheet :
                    navigator.page === 1 ? modelData.id === navigator.backend.highlightedNet : !projectRow &&
                    (!modelData.sheet || modelData.sheet === navigator.backend.currentSheet) &&
                    navigator.backend.selectedObject[0] === modelData.kind && navigator.backend.selectedObject[1] === modelData.id
                width: ListView.view.width
                height: 28
                leftPadding: sheetRow ? 27 + 12 * Math.min(modelData.depth, 4) : viewRow ? 27 : 9
                rightPadding: 16
                padding: 0
                focusPolicy: Qt.NoFocus
                Accessible.name: modelData.name
                background: Item {
                    Rectangle {
                        anchors.fill: parent; anchors.leftMargin: 5; anchors.rightMargin: 6
                        anchors.topMargin: 1; anchors.bottomMargin: 1
                        radius: 5; color: row.current ? tones.selected : row.hovered ? tones.hover : "transparent"
                        Rectangle { visible: row.current; width: 2; height: 13; radius: 1; x: 3; anchors.verticalCenter: parent.verticalCenter; color: tones.accent }
                    }
                }
                contentItem: RowLayout {
                    spacing: 5
                    Mark {
                        visible: row.projectRow
                        Layout.preferredWidth: 12; Layout.preferredHeight: 12
                        glyph: navigator.expanded ? "down" : "arrow"; ink: tones.soft
                    }
                    Mark { Layout.preferredWidth: 15; Layout.preferredHeight: 15; glyph: row.modelData.glyph; ink: row.current || row.viewRow || row.sheetRow ? tones.accent : tones.muted }
                    Text {
                        text: row.modelData.name
                        color: row.current ? tones.accent : tones.text
                        font.pixelSize: 12
                        font.weight: row.projectRow || row.current ? Font.DemiBold : Font.Normal
                        textFormat: Text.PlainText
                        elide: Text.ElideRight
                        Layout.fillWidth: row.modelData.detail === ""
                        Layout.maximumWidth: row.modelData.detail === "" ? Infinity : 100
                    }
                    Text {
                        visible: row.modelData.detail !== ""
                        Layout.fillWidth: true
                        text: row.modelData.detail
                        color: tones.soft
                        font.pixelSize: 11
                        textFormat: Text.PlainText
                        elide: Text.ElideRight
                        horizontalAlignment: navigator.page === 1 ? Text.AlignRight : Text.AlignLeft
                    }
                }
                TapHandler {
                    enabled: row.sheetRow || row.projectRow || (navigator.page === 1 && !!row.modelData.local)
                    acceptedButtons: Qt.RightButton
                    onTapped: {
                        if (navigator.page === 1) { netMenu.netName = row.modelData.id; netMenu.popup() }
                        else { pageMenu.entry = row.sheetRow ? row.modelData.entry : null; pageMenu.popup() }
                    }
                }
                onClicked: navigator.activate(modelData)
            }
        }
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 23
            color: tones.panelTop
            Rectangle { width: parent.width; height: 1; color: tones.stroke }
            Text {
                anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8
                verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight; font.pixelSize: 11; color: tones.soft
                text: navigator.page === 0 ? navigator.backend.fileName : navigator.entries.length + " 项"
                textFormat: Text.PlainText
            }
        }
    }
}
