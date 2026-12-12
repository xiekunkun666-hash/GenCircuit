import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

Dialog {
    id: dialog
    objectName: "designatorDialog"
    required property Workbench backend
    readonly property bool pcb: backend.mode === "pcb"
    readonly property var choices: backend.designatorChoices
    property string scope: "sheet"
    property string operation: "keep"
    property string order: "rows-down"
    property var grouping: []
    property var report: ({rows: [], count: 0, changed: 0})
    property string applyMessage: ""
    property bool applying: false
    readonly property bool assigning: operation !== "clear"
    readonly property bool ready: !previewDelay.running && !report.error && (!assigning || startNumber.acceptableInput)
    signal bomGroupingRequested()
    title: "分配位号"
    width: Math.min(786, parent.width - 28)
    padding: 14
    modal: true
    Theme { id: tones }

    function begin(fields) {
        scope = pcb ? "board" : "sheet"
        operation = "keep"
        order = "rows-down"
        grouping = fields
        keep.checked = true
        includeHierarchy.checked = true
        grouped.checked = false
        restoreTemplate.checked = false
        prefixPage.checked = false
        startNumber.text = "1"
        applyMessage = ""
        open()
        refresh()
    }
    function schedule() {
        if (visible && !applying) {
            applyMessage = ""
            previewDelay.restart()
        }
    }
    function refresh() {
        if (assigning && !startNumber.acceptableInput) {
            backend.clearDesignatorPreview()
            report = {error: "请输入 1–" + choices.maxStart + " 的起始编号", rows: [], count: 0, changed: 0}
            return
        }
        const options = {scope: scope, action: operation, order: order, start: assigning ? Number(startNumber.text) : 1}
        if (!pcb) {
            options.include_hierarchy = includeHierarchy.checked
            options.page_prefix = assigning && prefixPage.checked
            options.template_prefix = !assigning && restoreTemplate.checked
            if (assigning && grouped.checked) options.group_by = grouping
        }
        report = backend.previewDesignators(options)
    }
    function apply(closeWhenDone) {
        if (!ready) return
        applying = true
        const failure = backend.applyDesignators()
        applying = false
        if (failure) { refresh(); applyMessage = failure; return }
        const count = report.changed
        if (closeWhenDone) accept()
        else { refresh(); applyMessage = "已更新 " + count + " 个位号 · 可撤销" }
    }
    function setGrouping(fields) { grouping = fields; if (assigning) grouped.checked = true; schedule() }
    onScopeChanged: schedule()
    onOperationChanged: schedule()
    onOrderChanged: schedule()
    onClosed: { previewDelay.stop(); backend.clearDesignatorPreview() }
    Timer { id: previewDelay; interval: 75; onTriggered: dialog.refresh() }
    Connections {
        target: dialog.backend
        function onDocumentChanged() { dialog.schedule() }
        function onSelectionChanged() { if (dialog.scope === "selection") dialog.schedule() }
    }

    component Caption: Label {
        color: tones.muted
        font.pixelSize: 12
        textFormat: Text.PlainText
        elide: Text.ElideRight
    }
    component Option: RadioButton {
        id: option
        height: 26; implicitHeight: 26
        padding: 0; spacing: 6
        font.pixelSize: 12
        indicator: Rectangle {
            x: option.leftPadding; y: (option.height - height) / 2
            width: 15; height: 15; radius: width / 2
            color: tones.field; border.color: option.checked ? tones.accent : option.activeFocus || option.hovered ? tones.accentBorder : tones.stroke
            opacity: option.enabled ? 1 : 0.5
            Rectangle { anchors.centerIn: parent; width: 7; height: 7; radius: 4; color: tones.accent; visible: option.checked }
        }
        contentItem: Caption {
            leftPadding: option.indicator.width + option.spacing
            text: option.text; color: option.enabled ? tones.text : tones.soft
            opacity: option.enabled ? 1 : 0.55
            verticalAlignment: Text.AlignVCenter
        }
    }
    component OptionList: GridLayout {
        id: options
        required property string prefix
        required property var entries
        required property string selected
        signal chosen(string key)
        columns: 2; columnSpacing: 10; rowSpacing: 2
        ButtonGroup { id: optionsGroup }
        Repeater {
            model: options.entries
            delegate: Option {
                required property var modelData
                objectName: options.prefix + modelData.key
                text: modelData.name
                enabled: modelData.key !== "selection" || dialog.backend.designatorSelectionCount > 0
                ButtonGroup.group: optionsGroup
                checked: options.selected === modelData.key
                onClicked: options.chosen(modelData.key)
            }
        }
    }
    component FieldName: Caption {
        Layout.alignment: Qt.AlignTop
        Layout.topMargin: 6
        Layout.preferredWidth: 58
        color: tones.text
        font.weight: Font.DemiBold
    }

    background: Rectangle { radius: 11; color: tones.panel; border.color: tones.stroke }
    header: Item {
        implicitHeight: 63
        Rectangle {
            x: 15; y: 13; width: 36; height: 36; radius: 8; color: tones.selected
            Mark { anchors.centerIn: parent; glyph: "designators"; width: 21; height: 21; ink: tones.accent }
        }
        Column {
            x: 61; y: 11; spacing: 3
            Caption { text: dialog.title; color: tones.text; font.pixelSize: 18; font.weight: Font.DemiBold }
            Caption { text: dialog.pcb ? "按 PCB 摆放位置编号 · 可限定顶层或底层" : "按图页和器件位置编号 · 可包含层次图实例"; font.pixelSize: 11 }
        }
        ActionButton { anchors.right: parent.right; anchors.rightMargin: 11; y: 15; glyph: "close"; tip: "关闭"; onClicked: dialog.reject() }
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: tones.faint }
    }
    contentItem: RowLayout {
        spacing: 12
        Rectangle {
            Layout.preferredWidth: 459; Layout.minimumWidth: 434
            Layout.fillHeight: true
            implicitHeight: controls.implicitHeight + 22
            radius: 8; color: tones.panelTop; border.color: tones.faint
            GridLayout {
                id: controls
                anchors.top: parent.top; anchors.left: parent.left; anchors.right: parent.right; anchors.margins: 11
                columns: 2; columnSpacing: 6; rowSpacing: 7

                FieldName { text: "范围"; visible: dialog.pcb }
                OptionList {
                    visible: dialog.pcb
                    prefix: "designatorScope-"; entries: dialog.choices.scopes.pcb; selected: dialog.scope
                    onChosen: key => dialog.scope = key
                }
                FieldName { text: "操作" }
                OptionList {
                    visible: dialog.pcb
                    prefix: "designatorAction-"; entries: dialog.choices.actions; selected: dialog.operation; columns: 1
                    onChosen: key => dialog.operation = key
                }
                GridLayout {
                    visible: !dialog.pcb
                    columns: 2; rowSpacing: 2; columnSpacing: 12
                    ButtonGroup { id: schematicOperation }
                    Option {
                        objectName: "designatorAssignMode"; text: "分配位号"
                        ButtonGroup.group: schematicOperation; checked: dialog.assigning
                        onClicked: dialog.operation = keep.checked ? "keep" : "renumber"
                    }
                    FindCheck {
                        id: keep
                        objectName: "designatorKeepExisting"; text: "保留已有位号"; enabled: dialog.assigning
                        onToggled: dialog.operation = checked ? "keep" : "renumber"
                    }
                    Option {
                        objectName: "designatorClearMode"; text: "清除位号"
                        ButtonGroup.group: schematicOperation; checked: !dialog.assigning
                        onClicked: dialog.operation = "clear"
                    }
                    FindCheck {
                        id: restoreTemplate
                        objectName: "designatorTemplatePrefix"; text: "使用器件模板前缀"; enabled: !dialog.assigning
                        onToggled: dialog.schedule()
                    }
                }
                FieldName { text: "范围"; visible: !dialog.pcb }
                OptionList {
                    visible: !dialog.pcb; columns: 2
                    prefix: "designatorScope-"; entries: dialog.choices.scopes.schematic; selected: dialog.scope
                    onChosen: key => dialog.scope = key
                }
                FieldName { text: "层次图"; visible: !dialog.pcb }
                FindCheck {
                    id: includeHierarchy
                    objectName: "designatorHierarchy"; visible: !dialog.pcb
                    text: "分配层次图实例位号"; enabled: dialog.scope !== "selection"
                    onToggled: dialog.schedule()
                }
                FieldName { text: "BOM"; visible: !dialog.pcb }
                RowLayout {
                    visible: !dialog.pcb; spacing: 9; enabled: dialog.assigning
                    FindCheck {
                        id: grouped
                        objectName: "designatorBomConsecutive"; text: "同组元件连续分配"
                        onToggled: dialog.schedule()
                    }
                    ActionButton {
                        objectName: "configureDesignatorBom"; text: "设置 BOM 分组"; primary: true
                        implicitHeight: 26; onClicked: dialog.bomGroupingRequested()
                    }
                }
                FieldName { text: "顺序" }
                OptionList {
                    prefix: "designatorOrder-"; entries: dialog.choices.orders; selected: dialog.order; enabled: dialog.assigning
                    onChosen: key => dialog.order = key
                }
                FieldName { text: "位号规则" }
                ColumnLayout {
                    spacing: 3; enabled: dialog.assigning
                    FindCheck {
                        id: prefixPage
                        objectName: "designatorPagePrefix"; visible: !dialog.pcb; text: "添加图页编号前缀（如 P1_R1）"
                        onToggled: dialog.schedule()
                    }
                    RowLayout {
                        spacing: 8
                        Caption { text: "自定义起始编号"; color: tones.text }
                        TextField {
                            id: startNumber
                            objectName: "designatorStart"; Accessible.name: "自定义起始编号"
                            Layout.preferredWidth: 100; Layout.preferredHeight: 29
                            font.pixelSize: 13; selectByMouse: true; maximumLength: 6
                            validator: IntValidator { bottom: 1; top: dialog.choices.maxStart }
                            background: Rectangle { radius: 5; color: tones.field; border.color: startNumber.activeFocus ? tones.accentBorder : tones.stroke }
                            onTextChanged: dialog.schedule()
                        }
                    }
                }
            }
        }
        Rectangle {
            Layout.fillWidth: true; Layout.fillHeight: true
            implicitHeight: 328
            radius: 8; color: tones.panel; border.color: tones.stroke
            ColumnLayout {
                anchors.fill: parent; anchors.margins: 9; spacing: 6
                RowLayout {
                    Caption { text: "位号预览"; color: tones.text; font.pixelSize: 13; font.weight: Font.DemiBold; Layout.fillWidth: true }
                    Rectangle {
                        radius: 5; color: tones.selected
                        implicitWidth: countLabel.implicitWidth + 12; implicitHeight: 22
                        Caption {
                            id: countLabel; objectName: "designatorPreviewCount"; anchors.centerIn: parent
                            text: dialog.report.changed + " / " + dialog.report.count + " 项变更"
                            color: tones.blue; font.pixelSize: 11
                        }
                    }
                }
                Rectangle {
                    Layout.fillWidth: true; Layout.preferredHeight: 67
                    color: tones.panelTop; border.color: tones.faint; radius: 6
                    Canvas {
                        id: orderPreview
                        anchors.fill: parent; anchors.margins: 4
                        opacity: dialog.assigning ? 1 : 0.45
                        onPaint: {
                            const ctx = getContext("2d")
                            ctx.clearRect(0, 0, width, height)
                            const byRows = dialog.order.startsWith("rows"), upwards = dialog.order.endsWith("up")
                            const nodes = []
                            for (let major = 0; major < (byRows ? 2 : 3); ++major) {
                                for (let minor = 0; minor < (byRows ? 3 : 2); ++minor) {
                                    const col = byRows ? minor : major
                                    const row = byRows ? major : minor
                                    nodes.push([width * (0.19 + col * 0.31), (upwards ? 1 - row : row) * (height - 20) + 10])
                                }
                            }
                            for (let index = 1; index < nodes.length; ++index) {
                                ctx.strokeStyle = (byRows ? index === 3 : index % 2 === 0) ? tones.accentBorder : tones.accent
                                ctx.lineWidth = 1.3
                                ctx.beginPath(); ctx.moveTo(...nodes[index - 1]); ctx.lineTo(...nodes[index]); ctx.stroke()
                            }
                            nodes.forEach((at, index) => {
                                ctx.beginPath(); ctx.arc(at[0], at[1], 9, 0, 2 * Math.PI); ctx.fillStyle = index ? tones.selected : tones.accent; ctx.fill()
                                ctx.fillStyle = index ? tones.blue : "#ffffff"; ctx.font = "bold 10px sans-serif"
                                ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.fillText(String(index + 1), at[0], at[1])
                            })
                        }
                        Connections { target: dialog; function onOrderChanged() { orderPreview.requestPaint() } }
                    }
                }
                Rectangle {
                    Layout.fillWidth: true; Layout.preferredHeight: 25; radius: 4; color: tones.title
                    RowLayout {
                        anchors.fill: parent; anchors.leftMargin: 7; anchors.rightMargin: 7; spacing: 5
                        Caption { text: "原位号"; Layout.preferredWidth: 63; font.pixelSize: 11 }
                        Caption { text: "新位号"; Layout.preferredWidth: 69; font.pixelSize: 11 }
                        Caption { text: dialog.pcb ? "面别" : "图页"; Layout.fillWidth: true; font.pixelSize: 11 }
                    }
                }
                ListView {
                    id: previewList
                    objectName: "designatorRows"
                    Layout.fillWidth: true; Layout.fillHeight: true; Layout.minimumHeight: 97
                    model: dialog.report.rows
                    clip: true; boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar {}
                    delegate: Rectangle {
                        required property var modelData
                        required property int index
                        width: previewList.width; height: 25; radius: 4
                        color: index % 2 ? tones.panelTop : tones.panel
                        RowLayout {
                            anchors.fill: parent; anchors.leftMargin: 7; anchors.rightMargin: 10; spacing: 5
                            Caption { text: modelData.from; Layout.preferredWidth: 63; font.family: "Consolas" }
                            Caption { text: modelData.to; Layout.preferredWidth: 69; font.family: "Consolas"; color: modelData.changed ? tones.accent : tones.muted; font.weight: modelData.changed ? Font.DemiBold : Font.Normal }
                            Caption { text: modelData.location; Layout.fillWidth: true; font.pixelSize: 11 }
                        }
                    }
                    Caption { anchors.centerIn: parent; visible: previewList.count === 0; text: "这个范围没有元件"; font.pixelSize: 11 }
                }
            }
        }
    }
    footer: Item {
        implicitHeight: 52
        Rectangle { width: parent.width; height: 1; color: tones.faint }
        RowLayout {
            anchors.fill: parent; anchors.leftMargin: 15; anchors.rightMargin: 15; spacing: 7
            Caption {
                objectName: "designatorMessage"; Layout.fillWidth: true
                text: dialog.applyMessage || dialog.report.error || (dialog.assigning ? "原理图和 PCB 同步改号，已布走线保留。" : "清除后显示问号，连线和焊盘仍绑定原器件。")
                color: dialog.report.error ? tones.error : tones.muted
            }
            ActionButton { objectName: "designatorApply"; text: "应用"; outlined: true; Layout.preferredWidth: 66; enabled: dialog.ready && dialog.report.changed > 0; onClicked: dialog.apply(false) }
            ActionButton { objectName: "designatorConfirm"; text: "确认"; solid: true; Layout.preferredWidth: 66; enabled: dialog.ready; onClicked: dialog.apply(true) }
            ActionButton { objectName: "designatorCancel"; text: "取消"; outlined: true; Layout.preferredWidth: 66; onClicked: dialog.reject() }
        }
    }
}
