import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

Dialog {
    id: editor
    objectName: "libraryEntryDialog"
    required property Workbench backend
    signal saved(string kind, string identity)

    property string entryKind: "symbol"
    property string editingId: ""
    property string problem: ""
    readonly property var labels: ({ symbol: "符号", footprint: "封装", device: "器件" })
    readonly property bool editing: editingId !== ""
    readonly property bool isDevice: entryKind === "device"
    readonly property var existing: editing ? (backend.projectLibrary[entryKind] || []).find(row => row.id === editingId) || null : null
    readonly property string missingEntry: editing && !existing ? "找不到要编辑的" + labels[entryKind] + "：" + editingId : ""
    readonly property var alternateIds: isDevice ? alternatesInput.text.split(/[,，]/).map(part => part.trim()).filter(part => part.length > 0) : []
    readonly property string matchIssue: visible && isDevice ? checkMatching(symbolChoice.chosen, footprintChoice.chosen, alternateIds, footprintChoice.options) : ""
    readonly property bool matchReady: !isDevice || (symbolChoice.chosen !== null && footprintChoice.chosen !== null && !matchIssue)

    anchors.centerIn: Overlay.overlay
    width: isDevice ? 535 : 405
    title: (editing ? "编辑" : "新建") + labels[entryKind]
    modal: true
    focus: true
    closePolicy: Popup.CloseOnEscape
    Theme { id: tones }

    function begin(kind, identity) {
        if (!["symbol", "footprint", "device"].includes(kind)) return
        entryKind = kind
        editingId = identity
        const entry = existing
        identityInput.text = identity
        nameInput.text = entry ? entry.name : ""
        prefixInput.text = entry && kind === "symbol" ? entry.prefix : "U"
        categoryInput.text = entry && isDevice ? entry.category : ""
        valueInput.text = entry && isDevice ? entry.value : ""
        symbolChoice.pickedId = entry && isDevice ? entry.symbol : ""
        footprintChoice.pickedId = entry && isDevice ? entry.footprint : ""
        alternatesInput.text = entry && isDevice ? entry.alternates.join(", ") : ""
        problem = ""
        open()
    }

    function checkMatching(symbol, footprint, alternateIds, footprints) {
        if (!symbol) return ""
        if (symbol.count === 0) return "该符号还没有引脚，请先在符号编辑页添加引脚。"
        if (!footprint) return ""
        const defaultIssue = backend.matchLibrary(symbol.id, footprint.id)
        if (defaultIssue) return "默认封装 " + footprint.id + "：" + defaultIssue
        if (alternateIds.length > 30) return "兼容封装最多 30 项。"
        const used = new Set([footprint.id])
        for (const identity of alternateIds) {
            if (used.has(identity)) return "封装 ID 重复：" + identity
            used.add(identity)
            if (!footprints.some(row => row.id === identity)) return "找不到兼容封装：" + identity + "。请核对封装 ID。"
            const alternateIssue = backend.matchLibrary(symbol.id, identity)
            if (alternateIssue) return "兼容封装 " + identity + "：" + alternateIssue
        }
        return ""
    }

    function applyEntry() {
        if (!visible || missingEntry || !matchReady) return
        const kind = entryKind
        const identity = editing ? editingId : identityInput.text.trim()
        const name = nameInput.text.trim()
        const prefix = prefixInput.text.trim()
        problem = ""
        if (!/^[A-Za-z][A-Za-z0-9_-]{0,31}$/.test(identity)) {
            problem = "工程 ID 须以英文字母开头，只能用字母、数字、横线或下划线（最长 32 位）。"
            identityInput.forceActiveFocus()
            return
        }
        if (!name) {
            problem = isDevice ? "请输入器件名称。" : "请输入" + labels[kind] + "标题。"
            nameInput.forceActiveFocus()
            return
        }
        if (kind === "symbol" && !/^[A-Za-z][A-Za-z0-9_-]{0,15}$/.test(prefix)) {
            problem = "位号前缀须以英文字母开头，只能用字母、数字、横线或下划线（最长 16 位）。"
            prefixInput.forceActiveFocus()
            return
        }

        const fields = { name: name }
        if (kind === "symbol") fields.prefix = prefix
        if (isDevice) {
            fields.category = categoryInput.text.trim() || "工程器件"
            fields.value = valueInput.text.trim() || name
            fields.symbol = symbolChoice.chosen.id
            fields.footprint = footprintChoice.chosen.id
            fields.alternates = alternateIds
        }
        if (!backend.saveLibrary(kind, identity, fields, editing)) {
            problem = backend.statusText || "保存失败，请检查填写的内容。"
            return
        }
        close()
        saved(kind, identity)
    }

    onOpened: {
        const input = editing ? nameInput : identityInput
        input.forceActiveFocus()
        input.selectAll()
    }

    component FieldLabel: Text {
        Layout.preferredWidth: 72
        font.pixelSize: 12
        color: tones.muted
        textFormat: Text.PlainText
        verticalAlignment: Text.AlignVCenter
    }

    component FormInput: TextField {
        id: field
        Layout.fillWidth: true; Layout.preferredHeight: 29
        font.pixelSize: 12
        color: readOnly ? tones.muted : tones.text
        placeholderTextColor: tones.soft
        selectByMouse: true
        background: Rectangle { radius: 3; color: field.readOnly ? tones.panelTop : tones.field; border.color: field.activeFocus ? tones.accent : tones.stroke }
        onTextEdited: editor.problem = ""
    }

    component FormNote: Text {
        Layout.fillWidth: true
        color: tones.soft
        font.pixelSize: 12
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
    }

    component CatalogChoice: ComboBox {
        id: chooser
        required property var options
        required property string prompt
        property string pickedId: ""
        readonly property var chosen: options.find(row => row.id === pickedId) || null
        Layout.fillWidth: true; Layout.preferredHeight: 29
        font.pixelSize: 12
        model: options.map(row => ({ id: row.id, label: chooser.optionLabel(row) }))
        textRole: "label"
        valueRole: "id"
        currentValue: pickedId
        displayText: chosen ? optionLabel(chosen) : prompt
        onActivated: index => { pickedId = valueAt(index); editor.problem = "" }
        function optionLabel(row) { return row.id + " · " + row.name }
    }

    contentItem: ColumnLayout {
        spacing: 8
        GridLayout {
            Layout.fillWidth: true
            columns: 2; columnSpacing: 10; rowSpacing: 7
            FieldLabel { text: "工程 ID" }
            FormInput {
                id: identityInput
                objectName: "libraryEntryId"
                Accessible.name: "工程 ID"
                readOnly: editor.editing; maximumLength: 32
                placeholderText: "以英文字母开头，如 MyPart"
                onAccepted: nameInput.forceActiveFocus()
            }
            FieldLabel { text: editor.isDevice ? "名称" : "标题" }
            FormInput {
                id: nameInput
                objectName: "libraryEntryName"
                Accessible.name: editor.isDevice ? "器件名称" : editor.labels[editor.entryKind] + "标题"
                maximumLength: 120
                placeholderText: editor.isDevice ? "请输入器件名称" : "请输入中文标题"
                onAccepted: editor.applyEntry()
            }
            FieldLabel { text: "位号前缀"; visible: editor.entryKind === "symbol" }
            FormInput {
                id: prefixInput
                objectName: "libraryEntryPrefix"
                Accessible.name: "位号前缀"
                visible: editor.entryKind === "symbol"; maximumLength: 16
                placeholderText: "例如 U、R、J"
                onAccepted: editor.applyEntry()
            }
            FieldLabel { text: "分类"; visible: editor.isDevice }
            FormInput {
                id: categoryInput
                objectName: "libraryEntryCategory"
                Accessible.name: "器件分类"
                visible: editor.isDevice; maximumLength: 48
                placeholderText: "留空使用「工程器件」"
            }
            FieldLabel { text: "默认值"; visible: editor.isDevice }
            FormInput {
                id: valueInput
                objectName: "libraryEntryValue"
                Accessible.name: "器件默认值"
                visible: editor.isDevice; maximumLength: 120
                placeholderText: "留空使用器件名称"
            }
            FieldLabel { text: "符号"; visible: editor.isDevice }
            RowLayout {
                Layout.fillWidth: true; visible: editor.isDevice
                CatalogChoice {
                    id: symbolChoice
                    objectName: "libraryEntrySymbol"
                    Accessible.name: "符号"
                    options: editor.visible && editor.isDevice ? editor.backend.libraryTemplates : []
                    prompt: "选择内置或工程符号"
                }
                FieldLabel { objectName: "libraryEntryPinCount"; text: symbolChoice.chosen ? symbolChoice.chosen.count + " 个引脚" : ""; horizontalAlignment: Text.AlignRight }
            }
            FieldLabel { text: "默认封装"; visible: editor.isDevice }
            RowLayout {
                Layout.fillWidth: true; visible: editor.isDevice
                CatalogChoice {
                    id: footprintChoice
                    objectName: "libraryEntryFootprint"
                    Accessible.name: "默认封装"
                    options: editor.visible && editor.isDevice ? editor.backend.libraryFootprints : []
                    prompt: "选择内置或工程封装"
                }
                FieldLabel { objectName: "libraryEntryPadCount"; text: footprintChoice.chosen ? footprintChoice.chosen.count + " 个焊盘" : ""; horizontalAlignment: Text.AlignRight }
            }
            FieldLabel { text: "兼容封装"; visible: editor.isDevice }
            FormInput {
                id: alternatesInput
                objectName: "libraryEntryAlternates"
                Accessible.name: "兼容封装 ID"
                visible: editor.isDevice
                maximumLength: 1100
                placeholderText: "选填，用逗号分隔不同的封装 ID"
                onAccepted: editor.applyEntry()
            }
        }
        FormNote {
            visible: editor.isDevice
            text: "可在封装下拉框查看 ID；兼容封装不可重复，也不能填默认封装。"
        }
        FormNote {
            objectName: "libraryEntryMatchStatus"
            visible: editor.isDevice
            color: editor.matchIssue ? tones.error : editor.matchReady ? tones.accent : tones.soft
            text: editor.matchIssue || (editor.matchReady
                  ? (editor.alternateIds.length ? "默认封装和 " + editor.alternateIds.length + " 项兼容封装均覆盖所有引脚编号。" : "默认封装覆盖所有引脚编号。")
                  : "请选择符号和默认封装，检查引脚与焊盘编号。")
        }
        FormNote {
            objectName: "libraryEntryError"
            text: editor.missingEntry || editor.problem
            visible: text.length > 0; color: tones.error
        }
    }
    footer: RowLayout {
        spacing: 6
        Item { Layout.fillWidth: true }
        ActionButton { objectName: "libraryEntryCancel"; text: "取消"; outlined: true; focusPolicy: Qt.TabFocus; onClicked: editor.close() }
        ActionButton {
            objectName: "libraryEntryApply"
            text: editor.editing ? "保存" : "确定"
            primary: true; focusPolicy: Qt.TabFocus
            enabled: editor.matchReady && !editor.missingEntry
            onClicked: editor.applyEntry()
        }
        Item { Layout.preferredWidth: 6 }
    }
}
