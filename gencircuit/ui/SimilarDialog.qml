import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

Dialog {
    id: dialog
    objectName: "similarDialog"
    required property Workbench backend
    property var attributes: []
    property string errorText: ""
    property string viewKey: ""
    property bool sampleMode: true
    property bool queryEdited: true
    readonly property bool boardMode: backend.mode === "pcb"
    readonly property var report: backend.findResult
    readonly property var comparisons: [{key: "", name: "不限"}, {key: "eq", name: "等于"}, {key: "ne", name: "不等于"},
                                        {key: "contains", name: "包含"}, {key: "wildcard", name: "通配符"}, {key: "regex", name: "表达式"}]
    signal resultsRequested()
    title: sampleMode ? "查找相似对象" : "查找"
    width: Math.min(606, (parent ? parent.width : 640) - 28)
    height: Math.min(parent ? parent.height - 44 : 551, 551)
    padding: 16
    modal: true
    Theme { id: tones }

    function begin(sample, reuse) {
        if (!reuse || viewKey !== backend.mode || sampleMode !== sample) {
            viewKey = backend.mode
            sampleMode = sample
            const kind = sample ? backend.findSampleKind : "placement"
            kindInput.currentIndex = Math.max(0, backend.findKinds.findIndex(entry => entry.key === kind))
            scopeInput.currentIndex = 0
            selectBox.checked = true
            caseBox.checked = false
            allMatch.currentIndex = 0
            allValue.clear()
            loadFields()
        }
        errorText = ""
        open()
    }
    function edited() { queryEdited = true; errorText = "" }
    function loadFields() {
        const options = backend.similarFields(kindInput.currentValue || "")
        attributes = sampleMode ? options : options.map(field => ({key: field.key, name: field.name, value: "", preset: false}))
        edited()
    }
    function find(reveal) {
        const chosen = []
        if (allMatch.currentValue) chosen.push({field: "*", match: allMatch.currentValue, value: allValue.text})
        for (let index = 0; index < fields.count; ++index) {
            const field = fields.itemAt(index)
            if (field.comparator) chosen.push({field: field.modelData.key, match: field.comparator, value: field.expected})
        }
        errorText = backend.findObjects({type: "similar", scope: scopeInput.currentValue, kind: kindInput.currentValue,
                                        criteria: chosen, case_sensitive: caseBox.checked})
        queryEdited = !!errorText
        if (queryEdited) return false
        resultsRequested()
        if (reveal) {
            if (selectBox.checked) backend.selectFindResults()
            close()
        }
        return true
    }
    function step(direction) {
        if ((queryEdited || report.type !== "similar" || report.view !== backend.mode || report.stale) && !find(false)) return
        errorText = backend.stepFindResult(direction) ? "" : "没有匹配的对象"
    }

    component Caption: Label { font.pixelSize: 12; color: tones.text; textFormat: Text.PlainText; elide: Text.ElideRight }
    component Choice: ComboBox {
        id: input
        textRole: "name"; valueRole: "key"; font.pixelSize: 12
        Layout.preferredHeight: 30
        background: Rectangle { radius: 5; color: tones.field; border.color: input.activeFocus ? tones.accentBorder : tones.stroke }
    }
    component ValueInput: TextField {
        id: input
        Layout.fillWidth: true; Layout.preferredHeight: 30
        font.pixelSize: 12; leftPadding: 8; topPadding: 3; bottomPadding: 3
        maximumLength: 500; selectByMouse: true
        background: Rectangle { radius: 5; color: input.enabled ? tones.field : tones.title; border.color: input.activeFocus ? tones.accentBorder : tones.stroke }
        onTextEdited: dialog.edited()
        onAccepted: dialog.find(true)
    }

    background: Rectangle { radius: 11; color: tones.panel; border.color: tones.stroke }
    header: Item {
        implicitHeight: 68
        Rectangle {
            x: 16; y: 15; width: 37; height: 37; radius: 8; color: tones.selected
            Mark { anchors.centerIn: parent; glyph: dialog.sampleMode ? "similar" : "find"; width: 20; height: 20; ink: tones.accent }
        }
        Column {
            x: 64; y: 12; spacing: 4
            Caption { text: dialog.title; font.pixelSize: 19; font.weight: Font.DemiBold }
            Caption { text: (dialog.boardMode ? "PCB" : "原理图") + " · 按类型和属性查找，点结果可定位"; font.pixelSize: 11; color: tones.muted }
        }
        ActionButton { anchors.right: parent.right; anchors.rightMargin: 10; y: 16; glyph: "close"; tip: "关闭"; onClicked: dialog.close() }
    }
    contentItem: ColumnLayout {
        spacing: 9
        Rectangle {
            Layout.fillWidth: true; Layout.preferredHeight: 91
            radius: 8; color: tones.panelTop; border.color: tones.faint
            GridLayout {
                anchors.fill: parent; anchors.margins: 11; columns: 2; columnSpacing: 10; rowSpacing: 6
                Caption { text: "对象类型"; Layout.preferredWidth: 73 }
                Choice { id: kindInput; objectName: "similarKind"; Layout.fillWidth: true; model: dialog.backend.findKinds; onActivated: dialog.loadFields() }
                Caption { text: "查找范围" }
                RowLayout {
                    Layout.fillWidth: true; spacing: 10
                    Choice { id: scopeInput; objectName: "similarScope"; Layout.preferredWidth: 189; model: dialog.backend.findScopes; onActivated: dialog.edited() }
                    FindCheck { id: caseBox; objectName: "similarCase"; text: "区分大小写"; font.pixelSize: 11; onToggled: dialog.edited() }
                    Item { Layout.fillWidth: true }
                }
            }
        }
        Rectangle {
            Layout.fillWidth: true; Layout.fillHeight: true; color: tones.panelTop; border.color: tones.faint; radius: 8
            ColumnLayout {
                anchors.fill: parent; anchors.margins: 9; spacing: 6
                RowLayout {
                    Layout.fillWidth: true; spacing: 8
                    Caption { text: "全部属性"; Layout.preferredWidth: 108; color: tones.blue; font.weight: Font.DemiBold }
                    Choice { id: allMatch; objectName: "similarMatch-all"; model: dialog.comparisons; Layout.preferredWidth: 104; onActivated: dialog.edited() }
                    ValueInput { id: allValue; objectName: "similarValue-all"; enabled: !!allMatch.currentValue; placeholderText: "与下方属性条件同时匹配" }
                }
                Rectangle {
                    Layout.fillWidth: true; Layout.preferredHeight: 25; color: tones.title; radius: 4
                    RowLayout {
                        anchors.fill: parent; anchors.leftMargin: 5; spacing: 8
                        Caption { text: "属性"; Layout.preferredWidth: 103; font.weight: Font.DemiBold }
                        Caption { text: "条件"; Layout.preferredWidth: 104; font.weight: Font.DemiBold }
                        Caption { text: "匹配值"; Layout.fillWidth: true; font.weight: Font.DemiBold }
                    }
                }
                ScrollView {
                    id: scroller
                    Layout.fillWidth: true; Layout.fillHeight: true
                    contentWidth: availableWidth; clip: true
                    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                    ColumnLayout {
                        width: Math.max(0, scroller.availableWidth - 3); spacing: 6
                        Repeater {
                            id: fields
                            model: dialog.attributes
                            delegate: RowLayout {
                                id: row
                                required property var modelData
                                readonly property string comparator: compareInput.currentValue || ""
                                readonly property string expected: fieldInput.text
                                Layout.fillWidth: true; spacing: 8
                                Caption { text: row.modelData.name; Layout.preferredWidth: 108 }
                                Choice {
                                    id: compareInput
                                    objectName: "similarMatch-" + row.modelData.key
                                    Layout.preferredWidth: 104
                                    model: dialog.comparisons
                                    currentIndex: row.modelData.preset ? 1 : 0
                                    onActivated: dialog.edited()
                                }
                                ValueInput {
                                    id: fieldInput
                                    objectName: "similarValue-" + row.modelData.key
                                    enabled: row.comparator !== ""
                                    text: row.modelData.value
                                }
                            }
                        }
                    }
                }
            }
        }
        Caption { objectName: "similarError"; visible: !!dialog.errorText; text: dialog.errorText; color: tones.error; Layout.fillWidth: true; font.pixelSize: 11 }
        RowLayout {
            Layout.fillWidth: true; spacing: 6
            FindCheck { id: selectBox; objectName: "similarSelect"; text: "选中本页匹配项"; checked: true; font.pixelSize: 11 }
            Item { Layout.fillWidth: true }
            ActionButton { objectName: "similarFindAll"; text: "查找全部"; glyph: "search"; solid: true; onClicked: dialog.find(true) }
            ActionButton { objectName: "similarPrevious"; text: "上一个"; inset: 6; outlined: true; onClicked: dialog.step(-1) }
            ActionButton { objectName: "similarNext"; text: "下一个"; inset: 6; outlined: true; onClicked: dialog.step(1) }
            ActionButton { objectName: "similarCancel"; text: "关闭"; outlined: true; onClicked: dialog.close() }
        }
    }
}
