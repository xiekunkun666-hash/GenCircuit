import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs as SystemDialogs
import QtQuick.Layouts
import GenCircuit 1.0

Dialog {
    id: preferences
    objectName: "toolbarPreferences"
    required property Workbench backend
    property string view: "schematic"
    property var draft: ({schematic: [], pcb: []})
    property string sourceKey: ""
    property int selectedIndex: -1
    property string message: ""
    property bool messageError: false
    readonly property var assigned: draft[view]
    readonly property var choices: backend.toolbarOptions(view)
    readonly property var choicesByKey: {
        const result = {}
        for (const item of choices) result[item.key] = item
        return result
    }
    readonly property var available: choices.filter(item => (item.key === "divider" || !assigned.includes(item.key)) &&
        (item.label + " " + item.shortcut).toLowerCase().includes(query.text.trim().toLowerCase()))
    title: "顶部工具栏"
    width: Math.min(parent ? parent.width - 36 : 792, 792)
    height: Math.min(parent ? parent.height - 32 : 566, 566)
    modal: true
    padding: 20
    Theme { id: tones }

    function begin(initialView) {
        draft = backend.toolbarOrders
        choose(initialView === "pcb" ? "pcb" : "schematic")
        open()
    }
    function choose(next) {
        view = next
        sourceKey = ""
        selectedIndex = -1
        message = ""
        query.clear()
    }
    function write(order, index) {
        draft = view === "pcb" ? {schematic: draft.schematic, pcb: order} : {schematic: order, pcb: draft.pcb}
        selectedIndex = index
        message = ""
        if (index >= 0) Qt.callLater(() => assignedList.positionViewAtIndex(index, ListView.Contain))
    }
    function add(key) {
        if (!key || assigned.length >= 72) return
        if (key !== "divider" && assigned.includes(key)) return
        const order = assigned.slice()
        const index = selectedIndex < 0 ? order.length : selectedIndex + 1
        order.splice(index, 0, key)
        write(order, index)
        sourceKey = ""
    }
    function remove() {
        const order = assigned.slice()
        order.splice(selectedIndex, 1)
        write(order, Math.min(selectedIndex, order.length - 1))
    }
    function move(delta) {
        const index = selectedIndex + delta
        if (selectedIndex < 0 || index < 0 || index >= assigned.length) return
        const order = assigned.slice()
        const moved = order.splice(selectedIndex, 1)[0]
        order.splice(index, 0, moved)
        write(order, index)
    }
    function showMessage(text, error) {
        message = text
        messageError = error
    }
    function apply(closeAfter) {
        if (backend.saveToolbarOrders(draft)) {
            if (closeAfter) close()
            else showMessage("已应用到两个编辑器", false)
        } else showMessage(backend.statusText, true)
    }

    SystemDialogs.FileDialog {
        id: importDialog
        objectName: "toolbarImportDialog"
        title: "导入工具栏配置"
        nameFilters: ["GenCircuit 工具栏配置 (*.json)"]
        onAccepted: {
            const result = preferences.backend.importToolbarOrders(selectedFile)
            if (result.error) preferences.showMessage(result.error, true)
            else {
                preferences.draft = result.orders
                preferences.choose(preferences.view)
                assignedList.positionViewAtBeginning()
                preferences.showMessage("已载入配置，点应用或确定生效", false)
            }
        }
    }
    SystemDialogs.FileDialog {
        id: exportDialog
        objectName: "toolbarExportDialog"
        title: "保存工具栏配置"
        fileMode: SystemDialogs.FileDialog.SaveFile
        defaultSuffix: "json"
        nameFilters: ["GenCircuit 工具栏配置 (*.json)"]
        onAccepted: {
            const error = preferences.backend.exportToolbarOrders(selectedFile, preferences.draft)
            preferences.showMessage(error || "已保存两套工具栏配置", !!error)
        }
    }

    background: Rectangle { radius: 12; color: tones.panel; border.color: tones.stroke }
    header: Item {
        implicitHeight: 70
        Rectangle {
            x: 20; y: 17; width: 40; height: 40; radius: 11
            color: tones.selected
            Mark { anchors.centerIn: parent; glyph: "settings"; ink: tones.accent; width: 21; height: 21 }
        }
        Column {
            x: 72; y: 14; spacing: 4
            Label { text: preferences.title; color: tones.text; font.pixelSize: 20; font.weight: Font.DemiBold }
            Label { text: "按钮从左到右显示。选中一个位置，再添加或调整顺序。"; color: tones.muted; font.pixelSize: 12 }
        }
        ActionButton {
            anchors.right: parent.right; anchors.rightMargin: 15; y: 17
            glyph: "close"; tip: "关闭"; onClicked: preferences.reject()
        }
    }

    component ListTitle: Label { color: tones.text; font.pixelSize: 13; font.weight: Font.DemiBold }
    component ToolRow: ItemDelegate {
        id: row
        required property var entry
        property bool chosen: false
        implicitHeight: 34
        padding: 0
        hoverEnabled: true
        text: entry ? entry.label : ""
        background: Rectangle {
            color: row.chosen ? tones.selected : row.hovered ? tones.hover : "transparent"
            radius: 6
        }
        contentItem: RowLayout {
            spacing: 9
            Item { Layout.preferredWidth: 2 }
            Mark { glyph: row.entry ? row.entry.glyph || "image" : ""; ink: row.chosen ? tones.accent : tones.muted; Layout.preferredWidth: 16; Layout.preferredHeight: 16 }
            Label { text: row.text; color: row.chosen ? tones.accent : tones.text; elide: Text.ElideRight; Layout.fillWidth: true; font.pixelSize: 12 }
            Label { text: row.entry ? row.entry.shortcut : ""; color: tones.soft; font.pixelSize: 10; Layout.rightMargin: 10 }
        }
    }

    contentItem: ColumnLayout {
        spacing: 13
        RowLayout {
            spacing: 8
            ActionButton { objectName: "toolbarPrefsSchematic"; text: "原理图"; glyph: "schematic"; outlined: true; active: preferences.view === "schematic"; onClicked: preferences.choose("schematic") }
            ActionButton { objectName: "toolbarPrefsBoard"; text: "PCB"; glyph: "pcb"; outlined: true; active: preferences.view === "pcb"; onClicked: preferences.choose("pcb") }
            Item { Layout.fillWidth: true }
            Label { text: "设置保存在本机"; color: tones.soft; font.pixelSize: 11 }
        }
        RowLayout {
            Layout.fillWidth: true; Layout.fillHeight: true
            spacing: 12
            Rectangle {
                Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredWidth: 1
                color: tones.panelTop; border.color: tones.stroke; radius: 9
                ColumnLayout {
                    anchors.fill: parent; anchors.margins: 12; spacing: 8
                    ListTitle { text: "可添加的工具" }
                    TextField {
                        id: query
                        objectName: "toolbarSearch"
                        Layout.fillWidth: true; Layout.preferredHeight: 31
                        placeholderText: "搜索工具或快捷键"
                        leftPadding: 10; selectByMouse: true
                        background: Rectangle { radius: 6; color: tones.field; border.color: query.activeFocus ? tones.accentBorder : tones.stroke }
                    }
                    ListView {
                        id: availableList
                        Layout.fillWidth: true; Layout.fillHeight: true
                        clip: true; model: preferences.available
                        boundsBehavior: Flickable.StopAtBounds
                        ScrollBar.vertical: ScrollBar { width: 8 }
                        delegate: ToolRow {
                            required property var modelData
                            width: availableList.width - 8
                            entry: modelData; chosen: preferences.sourceKey === entry.key
                            objectName: "toolbarAvailable-" + entry.key
                            onClicked: preferences.sourceKey = entry.key
                            onDoubleClicked: preferences.add(entry.key)
                        }
                    }
                }
            }
            ColumnLayout {
                spacing: 8
                ActionButton { objectName: "toolbarAdd"; glyph: "arrow"; tip: "添加到右侧"; primary: true; enabled: !!preferences.sourceKey && preferences.assigned.length < 72; onClicked: preferences.add(preferences.sourceKey) }
                ActionButton { objectName: "toolbarRemove"; glyph: "minus"; tip: "移除选中按钮"; outlined: true; enabled: preferences.selectedIndex >= 0; onClicked: preferences.remove() }
            }
            Rectangle {
                Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredWidth: 1
                color: tones.panelTop; border.color: tones.stroke; radius: 9
                ColumnLayout {
                    anchors.fill: parent; anchors.margins: 12; spacing: 8
                    RowLayout {
                        Layout.fillWidth: true
                        ListTitle { text: "工具栏顺序"; Layout.fillWidth: true }
                        Label { text: preferences.assigned.length + " 项"; color: tones.muted; font.pixelSize: 11 }
                        ActionButton { objectName: "toolbarMoveUp"; glyph: "up"; tip: "向左移一位"; implicitHeight: 28; enabled: preferences.selectedIndex > 0; onClicked: preferences.move(-1) }
                        ActionButton { objectName: "toolbarMoveDown"; glyph: "down"; tip: "向右移一位"; implicitHeight: 28; enabled: preferences.selectedIndex >= 0 && preferences.selectedIndex + 1 < preferences.assigned.length; onClicked: preferences.move(1) }
                    }
                    ListView {
                        id: assignedList
                        Layout.fillWidth: true; Layout.fillHeight: true
                        clip: true; model: preferences.assigned
                        boundsBehavior: Flickable.StopAtBounds
                        ScrollBar.vertical: ScrollBar { width: 8 }
                        delegate: ToolRow {
                            required property int index
                            required property string modelData
                            width: assignedList.width - 8
                            entry: preferences.choicesByKey[modelData]
                            chosen: preferences.selectedIndex === index
                            objectName: "toolbarAssigned-" + modelData
                            onClicked: preferences.selectedIndex = index
                        }
                    }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            ActionButton { objectName: "toolbarImport"; text: "导入配置"; glyph: "open"; outlined: true; onClicked: importDialog.open() }
            ActionButton { objectName: "toolbarExport"; text: "导出配置"; glyph: "export"; outlined: true; onClicked: exportDialog.open() }
            Label {
                objectName: "toolbarPrefsMessage"
                text: preferences.message; color: preferences.messageError ? tones.error : tones.blue
                wrapMode: Text.WrapAnywhere; Layout.fillWidth: true; font.pixelSize: 11
            }
            ActionButton {
                objectName: "toolbarRestore"; text: "恢复默认"; glyph: "undo"
                onClicked: preferences.write(preferences.backend.defaultToolbarOrder(preferences.view), -1)
            }
            ActionButton { objectName: "toolbarApplyStay"; text: "应用"; outlined: true; onClicked: preferences.apply(false) }
            ActionButton { objectName: "toolbarApply"; text: "确定"; glyph: "check"; solid: true; onClicked: preferences.apply(true) }
            ActionButton { objectName: "toolbarCancel"; text: "取消"; outlined: true; onClicked: preferences.reject() }
        }
    }
}
