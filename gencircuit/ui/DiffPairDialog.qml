pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Shapes
import GenCircuit 1.0

Dialog {
    id: dialog
    objectName: "diffPairDialog"
    required property Workbench backend
    property string view: "schematic"
    property string stamp: ""
    property string selectedId: ""
    property string failure: ""
    property string notice: ""
    property bool saving: false
    property int idSequence: 0
    property var networks: []
    property var initialRows: []
    property var rows: []
    property var visibleIds: []
    readonly property var networkChoices: [""].concat(networks)
    readonly property var currentPair: pairById(selectedId)
    readonly property var originalPair: initialRows.find(row => row.id === selectedId) || null
    readonly property var statsRow: currentPair && originalPair && currentPair.positive === originalPair.positive
                                    && currentPair.negative === originalPair.negative ? originalPair : null
    readonly property bool pcb: view === "pcb"
    readonly property bool editable: currentPair !== null && currentPair.source === "manual"
    readonly property bool dirty: JSON.stringify(manualRows(rows)) !== JSON.stringify(manualRows(initialRows))

    title: "差分对管理器"
    anchors.centerIn: parent
    width: Math.min(870, parent ? parent.width - 32 : 870)
    height: Math.min(pcb ? 500 : 444, parent ? parent.height - 32 : 500)
    padding: 14
    modal: true
    focus: true
    closePolicy: Popup.CloseOnEscape
    palette.highlight: tones.accent
    palette.highlightedText: "white"
    Theme { id: tones }

    function begin(targetView, identity) {
        view = targetView
        search.clear()
        clearFeedback()
        refresh(identity || "")
        open()
        if (identity === "@new") addPair()
    }

    function refresh(preferredId) {
        const draft = backend.diffPairDraft(view)
        stamp = draft.stamp
        networks = draft.networks
        initialRows = draft.rows
        rows = initialRows
        selectPair(pairById(preferredId) ? preferredId : firstPairId())
    }

    function pairById(identity) {
        return rows.find(row => row.id === identity) || null
    }

    function firstPairId() {
        return visibleIds[0] || (rows.length ? rows[0].id : "")
    }

    function manualRows(sourceRows) {
        return sourceRows.filter(row => row.source === "manual").map(row => ({
            id: row.id, name: row.name, positive: row.positive, negative: row.negative
        }))
    }

    function updateFilter(text) {
        const query = text.trim().toLowerCase()
        const matching = rows.filter(row => !query || [row.name, row.positive, row.negative].some(
            value => value.toLowerCase().includes(query))).map(row => row.id)
        if (matching.length !== visibleIds.length || matching.some((identity, index) => identity !== visibleIds[index]))
            visibleIds = matching
    }

    function selectPair(identity) {
        selectedId = identity
        Qt.callLater(revealSelection)
    }

    function revealSelection() {
        const index = visibleIds.indexOf(selectedId)
        if (visible && index >= 0) pairList.positionViewAtIndex(index, ListView.Contain)
    }

    function stepSelection(step) {
        if (!visibleIds.length) return
        const index = visibleIds.indexOf(selectedId)
        const next = index < 0 ? (step > 0 ? 0 : visibleIds.length - 1) : Math.max(0, Math.min(index + step, visibleIds.length - 1))
        selectPair(visibleIds[next])
    }

    function clearFeedback() {
        failure = ""
        notice = ""
    }

    function nextId(used) {
        let identity
        do { identity = "dp" + Date.now().toString(36) + "_" + (++idSequence).toString(36) }
        while (used.has(identity))
        return identity
    }

    function manualPair(identity, name, positive, negative) {
        return {id: identity, name: name, positive: positive, negative: negative, source: "manual"}
    }

    function addPair() {
        const identity = nextId(new Set(rows.map(row => row.id)))
        rows = rows.concat(manualPair(identity, "新差分对", "", ""))
        search.clear()
        selectPair(identity)
        clearFeedback()
        nameEntry.forceActiveFocus()
        nameEntry.selectAll()
    }

    function removePair() {
        if (!editable) return
        const index = visibleIds.indexOf(selectedId)
        rows = rows.filter(row => row.id !== selectedId)
        selectPair(index >= 0 && visibleIds.length ? visibleIds[Math.min(index, visibleIds.length - 1)] : firstPairId())
        clearFeedback()
    }

    function changePair(field, value) {
        if (!editable || currentPair[field] === value) return
        const updated = Object.assign({}, currentPair)
        updated[field] = value
        rows = rows.map(row => row.id === selectedId ? updated : row)
        clearFeedback()
    }

    function addSuggestions() {
        const used = new Set(rows.map(row => row.id))
        const combinations = new Set(rows.map(row => JSON.stringify([row.positive, row.negative])))
        const additions = []
        for (const suggestion of backend.suggestDiffPairs(view)) {
            const key = JSON.stringify([suggestion.positive, suggestion.negative])
            if (combinations.has(key)) continue
            let identity = suggestion.id
            if (!/^[A-Za-z][A-Za-z0-9_-]{0,31}$/.test(identity) || used.has(identity)) identity = nextId(used)
            additions.push(manualPair(identity, suggestion.name, suggestion.positive, suggestion.negative))
            combinations.add(key)
            used.add(identity)
        }
        if (additions.length) {
            rows = rows.concat(additions)
            search.clear()
            selectPair(additions[0].id)
            failure = ""
        }
        notice = additions.length ? "已加入 " + additions.length + " 项草稿，应用或确认后保存。" : "没有可新增的差分对建议。"
    }

    function applyChanges(closeAfter) {
        if (saving) return
        if (dirty) {
            saving = true
            failure = backend.saveDiffPairs(view, stamp, manualRows(rows))
            saving = false
            if (failure) return
            refresh(selectedId)
            notice = "差分对已保存。"
        }
        if (closeAfter) accept()
    }

    onRowsChanged: updateFilter(search ? search.text : "")
    onOpened: { revealSelection(); search.forceActiveFocus() }
    onClosed: { rows = initialRows; clearFeedback() }

    component Caption: Label {
        color: tones.muted
        font.pixelSize: 12
        textFormat: Text.PlainText
        elide: Text.ElideRight
    }

    component EntryField: TextField {
        id: field
        implicitHeight: 34
        font.pixelSize: 13
        color: tones.text
        placeholderTextColor: tones.soft
        selectByMouse: true
        background: Rectangle {
            radius: 5
            color: field.readOnly ? tones.panelTop : tones.field
            border.color: field.activeFocus ? tones.accent : tones.stroke
        }
    }

    component NetworkPicker: ComboBox {
        id: picker
        required property string network
        implicitHeight: 34
        Layout.fillWidth: true
        model: network && !dialog.networks.includes(network) ? dialog.networkChoices.concat(network) : dialog.networkChoices
        currentIndex: model.indexOf(network)
        displayText: network || (enabled ? "请选择网络" : "—")
        leftPadding: 10
        rightPadding: enabled ? 28 : 10
        font.pixelSize: 13
        indicator: Text {
            x: picker.width - 24; anchors.verticalCenter: parent.verticalCenter
            text: "▾"; color: tones.accent; visible: picker.enabled
        }
        contentItem: Caption {
            text: picker.displayText
            font.pixelSize: 13
            color: picker.network ? tones.text : tones.soft
            verticalAlignment: Text.AlignVCenter
        }
        background: Rectangle {
            radius: 5
            color: picker.enabled ? tones.field : tones.panelTop
            border.color: picker.activeFocus || picker.down ? tones.accent : tones.stroke
        }
    }

    component DiffGlyph: Shape {
        readonly property string glyph: "diffmarker"
        implicitWidth: 22
        implicitHeight: 22
        ShapePath {
            fillColor: "transparent"; strokeColor: tones.accent; strokeWidth: 1.5; capStyle: ShapePath.RoundCap
            PathSvg { path: "M 2 8 H 5 C 7.5 8 7.5 4.5 11 4.5 C 14.5 4.5 14.5 8 17 8 H 20 M 2 14 H 5 C 7.5 14 7.5 17.5 11 17.5 C 14.5 17.5 14.5 14 17 14 H 20" }
        }
    }

    component Metric: ColumnLayout {
        required property string label
        required property string value
        required property string fieldName
        spacing: 2
        Layout.fillWidth: true
        Layout.preferredWidth: 1
        Caption { text: parent.label; Layout.fillWidth: true }
        Caption {
            objectName: parent.fieldName; text: parent.value || "—"; Layout.fillWidth: true
            color: tones.blue; font.pixelSize: 14; font.weight: Font.DemiBold
        }
    }

    background: Rectangle { color: tones.panel; border.color: tones.stroke; radius: 10 }

    header: Item {
        implicitHeight: 66
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: tones.faint }
        Rectangle {
            id: pairBadge
            x: 14; anchors.verticalCenter: parent.verticalCenter
            width: 38; height: 38; color: tones.selected; radius: 7
            DiffGlyph { anchors.centerIn: parent }
        }
        ColumnLayout {
            anchors.left: pairBadge.right; anchors.leftMargin: 10
            anchors.right: closeButton.left; anchors.rightMargin: 8
            anchors.verticalCenter: parent.verticalCenter; spacing: 3
            Caption { Layout.fillWidth: true; text: dialog.title; color: tones.text; font.pixelSize: 18; font.weight: Font.DemiBold }
            Caption { Layout.fillWidth: true; text: dialog.pcb ? "PCB · 定义网络对，查看走线长度" : "原理图 · 管理手工定义和差分对标识" }
        }
        ActionButton {
            id: closeButton
            objectName: "diffPairClose"; glyph: "close"; tip: "关闭"
            anchors.right: parent.right; anchors.rightMargin: 12
            anchors.verticalCenter: parent.verticalCenter; width: 32; height: 30
            focusPolicy: Qt.StrongFocus; onClicked: dialog.reject()
        }
    }

    contentItem: ColumnLayout {
        spacing: 8
        RowLayout {
            Layout.fillWidth: true; Layout.fillHeight: true; spacing: 12
            Rectangle {
                Layout.preferredWidth: 222; Layout.fillHeight: true
                radius: 7; color: tones.panelTop; border.color: tones.stroke
                ColumnLayout {
                    anchors.fill: parent; anchors.margins: 10; spacing: 8
                    RowLayout {
                        Layout.fillWidth: true; spacing: 5
                        Caption { text: "差分对"; color: tones.text; font.weight: Font.DemiBold }
                        Caption {
                            Layout.fillWidth: true
                            text: search.text.trim() ? dialog.visibleIds.length + " / " + dialog.rows.length : dialog.rows.length + " 项"
                            color: tones.soft
                        }
                        ActionButton {
                            objectName: "diffPairAdd"; glyph: "plus"; tip: "新增差分对"; primary: true
                            focusPolicy: Qt.StrongFocus; onClicked: dialog.addPair()
                        }
                        ActionButton {
                            objectName: "diffPairRemove"; glyph: "minus"; tip: "删除所选差分对"; outlined: true
                            focusPolicy: Qt.StrongFocus; enabled: dialog.editable; onClicked: dialog.removePair()
                        }
                    }
                    EntryField {
                        id: search
                        objectName: "diffPairSearch"; Accessible.name: "筛选差分对"
                        Layout.fillWidth: true; leftPadding: 29; placeholderText: "筛选名称或网络"
                        onTextChanged: dialog.updateFilter(text)
                        Keys.onDownPressed: { pairList.forceActiveFocus(); dialog.stepSelection(1) }
                        Mark { x: 8; anchors.verticalCenter: parent.verticalCenter; glyph: "search"; width: 15; height: 15; ink: tones.soft }
                    }
                    ListView {
                        id: pairList
                        objectName: "diffPairList"
                        Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: 2
                        model: dialog.visibleIds
                        currentIndex: dialog.visibleIds.indexOf(dialog.selectedId)
                        activeFocusOnTab: true
                        keyNavigationEnabled: false
                        Keys.onUpPressed: dialog.stepSelection(-1)
                        Keys.onDownPressed: dialog.stepSelection(1)
                        ScrollBar.vertical: ScrollBar {}
                        delegate: ItemDelegate {
                            id: entry
                            required property string modelData
                            readonly property var pair: dialog.pairById(modelData)
                            readonly property bool marked: pair !== null && (pair.source === "marker" || pair.origin === "marker")
                            objectName: "diffPairRow-" + modelData
                            width: pairList.width - 9; height: 44; padding: 8
                            hoverEnabled: true; focusPolicy: Qt.NoFocus
                            highlighted: modelData === dialog.selectedId
                            Accessible.name: pair ? pair.name + "，" + pair.positive + " / " + pair.negative : ""
                            onClicked: { dialog.selectPair(modelData); pairList.forceActiveFocus() }
                            background: Rectangle {
                                radius: 5; color: entry.highlighted ? tones.selected : entry.hovered ? tones.hover : "transparent"
                                border.color: entry.highlighted ? tones.accentBorder : "transparent"
                            }
                            contentItem: RowLayout {
                                spacing: 4
                                ColumnLayout {
                                    Layout.fillWidth: true; Layout.minimumWidth: 0; spacing: 2
                                    Caption {
                                        Layout.fillWidth: true; color: tones.text; font.weight: Font.DemiBold
                                        text: entry.pair ? entry.pair.name || "未命名差分对" : ""
                                    }
                                    Caption {
                                        Layout.fillWidth: true; color: tones.soft; font.pixelSize: 11
                                        text: entry.pair ? (entry.pair.positive || "—") + " / " + (entry.pair.negative || "—") : ""
                                    }
                                }
                                DiffGlyph { objectName: entry.marked ? "diffPairMarker-" + entry.modelData : ""; visible: entry.marked }
                            }
                        }
                        Caption {
                            anchors.centerIn: parent; visible: pairList.count === 0; color: tones.soft
                            text: dialog.rows.length ? "没有匹配的差分对" : "还没有差分对"
                        }
                    }
                }
            }

            Rectangle {
                Layout.fillWidth: true; Layout.fillHeight: true
                radius: 7; color: tones.panel; border.color: tones.stroke
                Caption {
                    anchors.centerIn: parent; visible: dialog.currentPair === null
                    text: "点左侧 + 新增，或从网络名称自动生成。"; color: tones.soft; font.pixelSize: 13
                }
                ColumnLayout {
                    anchors.fill: parent; anchors.margins: 16; spacing: 10
                    visible: dialog.currentPair !== null
                    RowLayout {
                        Layout.fillWidth: true; spacing: 10
                        Caption { text: "差分对属性"; color: tones.text; font.pixelSize: 14; font.weight: Font.DemiBold }
                        Item { Layout.fillWidth: true }
                        Rectangle {
                            implicitWidth: sourceLabel.implicitWidth + 16; implicitHeight: 24
                            radius: 5; color: dialog.editable ? tones.panelTop : tones.selected
                            Caption {
                                id: sourceLabel
                                objectName: "diffPairSource"; anchors.centerIn: parent
                                color: dialog.editable ? tones.muted : tones.blue
                                text: dialog.editable ? "手工定义" : dialog.currentPair && dialog.currentPair.source === "marker" ? "标识生成 · 只读" : "来自原理图 · 只读"
                            }
                        }
                    }
                    GridLayout {
                        Layout.fillWidth: true; columns: 2; columnSpacing: 14; rowSpacing: 8
                        Caption { text: "名称"; Layout.preferredWidth: 70 }
                        EntryField {
                            id: nameEntry
                            objectName: "diffPairName"; Accessible.name: "差分对名称"; Layout.fillWidth: true
                            placeholderText: "输入差分对名称"; readOnly: !dialog.editable
                            text: dialog.currentPair ? dialog.currentPair.name : ""
                            onTextEdited: dialog.changePair("name", text)
                        }
                        Caption { text: "正网络" }
                        NetworkPicker {
                            objectName: "diffPairPositive"; Accessible.name: "正网络"; enabled: dialog.editable
                            network: dialog.currentPair ? dialog.currentPair.positive : ""
                            onActivated: index => dialog.changePair("positive", textAt(index))
                        }
                        Caption { text: "负网络" }
                        NetworkPicker {
                            objectName: "diffPairNegative"; Accessible.name: "负网络"; enabled: dialog.editable
                            network: dialog.currentPair ? dialog.currentPair.negative : ""
                            onActivated: index => dialog.changePair("negative", textAt(index))
                        }
                    }
                    Caption {
                        objectName: "diffPairUnavailable"; Layout.fillWidth: true
                        visible: dialog.statsRow !== null && !dialog.statsRow.available
                        color: tones.warning
                        text: dialog.editable ? "有网络在当前视图中不可用，请重新选择。" : "有网络在当前视图中不可用。"
                    }
                    Item { Layout.fillHeight: true }
                    Rectangle {
                        Layout.fillWidth: true; implicitHeight: 82; visible: dialog.pcb
                        radius: 6; color: tones.panelTop; border.color: tones.faint
                        ColumnLayout {
                            anchors.fill: parent; anchors.margins: 10; spacing: 7
                            RowLayout {
                                Layout.fillWidth: true
                                Caption { text: "PCB 铜走线累计长度"; font.weight: Font.DemiBold }
                                Item { Layout.fillWidth: true }
                                Caption { text: "应用后更新统计"; visible: dialog.statsRow === null; color: tones.soft }
                            }
                            RowLayout {
                                Layout.fillWidth: true; spacing: 10
                                Metric { label: "正网络"; fieldName: "diffPairPositiveLength"; value: dialog.statsRow ? dialog.statsRow.positiveLength : "" }
                                Metric { label: "负网络"; fieldName: "diffPairNegativeLength"; value: dialog.statsRow ? dialog.statsRow.negativeLength : "" }
                                Metric { label: "长度差"; fieldName: "diffPairDelta"; value: dialog.statsRow ? dialog.statsRow.delta : "" }
                            }
                        }
                    }
                }
            }
        }
        Caption {
            objectName: "diffPairError"; Layout.fillWidth: true; visible: !!dialog.failure
            text: dialog.failure; color: tones.error; wrapMode: Text.Wrap; maximumLineCount: 2
        }
        Caption {
            objectName: "diffPairStatus"; Layout.fillWidth: true; visible: !dialog.failure
            text: dialog.notice || (dialog.dirty ? "有未保存的修改。" : "手工差分对可编辑；标识生成和来自原理图的差分对只读。")
            color: dialog.dirty || dialog.notice ? tones.blue : tones.soft
        }
    }

    footer: Item {
        implicitHeight: 58
        Rectangle { width: parent.width; height: 1; color: tones.faint }
        RowLayout {
            anchors.fill: parent; anchors.leftMargin: 14; anchors.rightMargin: 14; spacing: 8
            ActionButton {
                objectName: "diffPairAuto"; text: "自动生成…"; primary: true
                tip: "按网络名称的正负后缀查找差分对，先加入草稿"
                implicitWidth: 122; implicitHeight: 34; focusPolicy: Qt.StrongFocus
                onClicked: dialog.addSuggestions()
            }
            Item { Layout.fillWidth: true }
            ActionButton {
                objectName: "diffPairApply"; text: "应用"; primary: true; enabled: dialog.dirty && !dialog.saving
                implicitWidth: 86; implicitHeight: 34; focusPolicy: Qt.StrongFocus
                onClicked: dialog.applyChanges(false)
            }
            ActionButton {
                objectName: "diffPairConfirm"; text: "确认"; solid: true; enabled: !dialog.saving
                implicitWidth: 86; implicitHeight: 34; focusPolicy: Qt.StrongFocus
                onClicked: dialog.applyChanges(true)
            }
            ActionButton {
                objectName: "diffPairCancel"; text: "取消"; outlined: true
                implicitWidth: 86; implicitHeight: 34; focusPolicy: Qt.StrongFocus
                onClicked: dialog.reject()
            }
        }
    }
}
