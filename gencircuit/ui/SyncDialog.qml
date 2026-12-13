import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

Dialog {
    id: dialog
    objectName: "syncDialog"
    required property Workbench backend
    property string destination: "pcb"
    readonly property bool forward: destination === "pcb"
    property var report: ({ rows: [], count: 0, warnings: 0 })
    property var selected: ({})
    property var folded: ({})
    property string grouping: "action"
    property string sortBy: "subject"
    property bool ascending: true
    property bool stale: false
    property bool applying: false
    property string failure: ""
    readonly property var ruleKinds: ["netclass", "diffpair", "lengthgroup", "width"]
    readonly property var selectedKeys: Object.keys(selected)
    readonly property var visibleRows: report.rows.filter(row => {
        const query = filter.text.trim().toLocaleLowerCase()
        return !query || [row.action, row.subject, row.detail, row.before, row.after, row.reason].some(value => value.toLocaleLowerCase().includes(query))
    })
    readonly property var visibleKeys: visibleRows.filter(row => row.allowed).map(row => row.id)
    readonly property var listing: buildListing()
    signal warningsReported()
    signal locateRequested(var target)
    signal exportRequested()
    title: "确认导入信息"
    modal: true
    width: Math.min(900, parent.width - 32)
    height: Math.min(590, parent.height - 32)
    padding: 14
    Theme { id: tones }

    function begin(target) {
        destination = target
        grouping = forward ? "action" : "subject"
        sortBy = "subject"
        ascending = true
        updateTracks.checked = true
        includeRules.checked = false
        filter.clear()
        refresh()
        open()
    }
    function refresh(preserve) {
        const previous = new Set(report.rows.map(row => row.id))
        report = backend.previewSync(destination, forward && includeRules.checked)
        const enabled = {}
        for (const row of report.rows)
            if (row.allowed && (!preserve || !previous.has(row.id) || selected[row.id])) enabled[row.id] = true
        selected = enabled
        folded = ({})
        stale = false
        failure = report.error || ""
        if (report.warnings) warningsReported()
    }
    function stateFor(keys) {
        const count = keys.filter(key => selected[key]).length
        return !count ? Qt.Unchecked : count === keys.length ? Qt.Checked : Qt.PartiallyChecked
    }
    function choose(keys, enable) {
        const next = Object.assign({}, selected)
        const set = new Set(keys)
        if (enable) {
            for (const row of report.rows) {
                if (!row.allowed || !set.has(row.id)) continue
                next[row.id] = true
                if (row.requires) next[row.requires] = true
            }
        } else {
            for (const key of set) delete next[key]
            for (const row of report.rows) {
                if (row.requires && set.has(row.requires)) delete next[row.id]
            }
        }
        selected = next
        failure = ""
    }
    function sort(column) {
        ascending = sortBy === column ? !ascending : true
        sortBy = column
    }
    function buildListing() {
        const groups = new Map()
        for (const row of visibleRows) {
            const key = grouping === "subject" && ruleKinds.includes(row.kind) ? row.action : row[grouping]
            if (!groups.has(key)) groups.set(key, [])
            groups.get(key).push(row)
        }
        const order = ["添加元件", "修改属性", "翻面", "修改网络", "设计规则", "网络类", "差分对", "等长网络组", "移除元件", "电气错误"]
        const headers = Array.from(groups.keys()).sort((left, right) => grouping === "action" ? order.indexOf(left) - order.indexOf(right) : left.localeCompare(right))
        const result = []
        for (const key of headers) {
            const members = groups.get(key)
            members.sort((left, right) => (ascending ? 1 : -1) * left[sortBy].localeCompare(right[sortBy]) || left.detail.localeCompare(right.detail))
            const identity = grouping + ":" + key
            const expanded = !!filter.text.trim() || !folded[identity]
            result.push({header: true, subject: key, group: identity, expanded: expanded, total: members.length,
                         keys: members.filter(row => row.allowed).map(row => row.id)})
            if (expanded) for (const row of members) result.push(row)
        }
        return result
    }
    function locate(target) {
        if (target.view) {
            reject()
            locateRequested(target)
        }
    }
    function applySelection() {
        applying = true
        failure = backend.applySync(selectedKeys, updateTracks.checked)
        applying = false
        if (!failure) accept()
    }
    onClosed: backend.clearSyncPreview()
    Connections {
        target: dialog.backend
        function onDocumentChanged() { if (dialog.visible && !dialog.applying) dialog.stale = true }
    }

    component Cell: Text {
        color: tones.text
        font.pixelSize: 12
        textFormat: Text.PlainText
        elide: Text.ElideRight
        verticalAlignment: Text.AlignVCenter
        Layout.fillHeight: true
    }
    component SelectRows: FindCheck {
        required property var keys
        enabled: keys.length > 0 && !dialog.stale
        Layout.preferredWidth: 20
        tristate: true
        checkState: dialog.stateFor(keys)
        nextCheckState: function() { return checkState === Qt.Checked ? Qt.Unchecked : Qt.Checked }
        onClicked: dialog.choose(keys, checkState === Qt.Checked)
    }
    component ColumnTitle: Item {
        id: heading
        required property string key
        required property string caption
        Layout.fillHeight: true
        implicitWidth: 105
        objectName: "syncSort-" + key
        Text {
            anchors.fill: parent
            verticalAlignment: Text.AlignVCenter
            font.pixelSize: 12; font.weight: Font.DemiBold
            color: dialog.sortBy === heading.key ? tones.accent : tones.muted
            text: heading.caption + (dialog.sortBy === heading.key ? (dialog.ascending ? "  ▴" : "  ▾") : "")
        }
        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: dialog.sort(heading.key) }
    }

    background: Rectangle { radius: 11; color: tones.panel; border.color: tones.stroke }
    header: Item {
        implicitHeight: 66
        Rectangle {
            x: 15; y: 14; width: 38; height: 38; radius: 8; color: tones.selected
            Mark { anchors.centerIn: parent; glyph: "sync"; width: 22; height: 22; ink: tones.accent }
        }
        Column {
            x: 65; y: 12; spacing: 4
            Text { text: dialog.title; color: tones.text; font.pixelSize: 18; font.weight: Font.DemiBold }
            Text { text: dialog.forward ? "原理图  →  PCB · 勾选要导入的修改" : "PCB  →  原理图 · 可回传位号与器件属性"; color: tones.muted; font.pixelSize: 12 }
        }
        ActionButton { anchors.right: parent.right; anchors.rightMargin: 10; y: 16; glyph: "close"; tip: "关闭"; onClicked: dialog.reject() }
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: tones.faint }
    }

    contentItem: ColumnLayout {
        spacing: 9
        RowLayout {
            Layout.fillWidth: true
            spacing: 6
            Text { text: "分组依据"; color: tones.muted; font.pixelSize: 12; Layout.rightMargin: 4 }
            ActionButton {
                objectName: "syncGroupAction"; text: "动作"; active: dialog.grouping === "action"; outlined: true
                onClicked: dialog.grouping = "action"
            }
            ActionButton {
                objectName: "syncGroupSubject"; text: "对象"; active: dialog.grouping === "subject"; outlined: true
                onClicked: dialog.grouping = "subject"
            }
            Item { Layout.fillWidth: true }
            FindCheck {
                id: includeRules
                objectName: "syncIncludeRules"
                visible: dialog.forward; enabled: !dialog.report.blocked && !dialog.stale
                text: "包含设计规则"
                onClicked: dialog.refresh(true)
            }
            TextField {
                id: filter
                objectName: "syncFilter"
                Layout.preferredWidth: Math.min(294, dialog.width * 0.38); Layout.preferredHeight: 30
                placeholderText: "过滤位号、网络或属性"; selectByMouse: true
                font.pixelSize: 12; leftPadding: 29; color: tones.text
                background: Rectangle {
                    radius: 5; color: tones.field; border.color: filter.activeFocus ? tones.accent : tones.stroke
                    Mark { x: 7; width: 15; height: 15; anchors.verticalCenter: parent.verticalCenter; glyph: "search"; ink: tones.muted }
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true; Layout.fillHeight: true
            radius: 7; border.color: tones.stroke; color: tones.panel
            clip: true
            ColumnLayout {
                anchors.fill: parent; anchors.margins: 1; spacing: 0
                Rectangle {
                    Layout.fillWidth: true; Layout.preferredHeight: 31; color: tones.panelTop
                    RowLayout {
                        anchors.fill: parent; anchors.leftMargin: 11; anchors.rightMargin: 12; spacing: 8
                        SelectRows { objectName: "syncSelectAll"; keys: dialog.visibleKeys; Accessible.name: "勾选可见变更" }
                        ColumnTitle { caption: "动作"; key: "action"; Layout.preferredWidth: 105 }
                        ColumnTitle { caption: "对象"; key: "subject"; Layout.preferredWidth: 166 }
                        ColumnTitle { caption: "导入前"; key: "before"; Layout.fillWidth: true }
                        ColumnTitle { caption: "导入后"; key: "after"; Layout.fillWidth: true }
                        Item { Layout.preferredWidth: 42 }
                    }
                    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: tones.faint }
                }
                ListView {
                    id: changes
                    objectName: "syncRows"
                    Layout.fillHeight: true; Layout.fillWidth: true
                    clip: true; model: dialog.listing
                    ScrollBar.vertical: ScrollBar {}
                    boundsBehavior: Flickable.StopAtBounds
                    delegate: Rectangle {
                        id: entry
                        required property var modelData
                        required property int index
                        readonly property bool headerRow: modelData.header === true
                        objectName: headerRow ? "syncGroup-" + modelData.subject : "syncRow-" + modelData.id
                        width: ListView.view.width
                        height: headerRow ? 30 : 31
                        color: headerRow ? tones.hover : !modelData.allowed ? tones.panelTop : index % 2 ? tones.panel : "#fbfdff"
                        RowLayout {
                            anchors.fill: parent; anchors.leftMargin: 11; anchors.rightMargin: 12; spacing: 8
                            SelectRows {
                                objectName: entry.headerRow ? "syncGroupCheck-" + entry.modelData.subject : "syncCheck-" + entry.modelData.id
                                keys: entry.headerRow ? entry.modelData.keys : entry.modelData.allowed ? [entry.modelData.id] : []
                                Accessible.name: entry.modelData.subject
                            }
                            ActionButton {
                                visible: entry.headerRow
                                implicitHeight: 25; inset: 4; glyph: entry.modelData.expanded ? "down" : "arrow"; iconSize: 13
                                text: entry.headerRow ? entry.modelData.subject + "  ·  " + entry.modelData.total : ""
                                ink: tones.blue
                                onClicked: {
                                    const next = Object.assign({}, dialog.folded)
                                    next[entry.modelData.group] = entry.modelData.expanded
                                    dialog.folded = next
                                }
                            }
                            Item { visible: entry.headerRow; Layout.fillWidth: true }
                            Cell {
                                visible: !entry.headerRow; Layout.preferredWidth: 105
                                text: ["netclass", "lengthgroup"].includes(entry.modelData.kind) ? entry.modelData.detail : entry.modelData.action || ""
                                color: entry.modelData.allowed ? tones.muted : tones.warning
                            }
                            Cell {
                                visible: !entry.headerRow; Layout.preferredWidth: 166
                                text: entry.headerRow ? "" : entry.modelData.subject + (entry.modelData.detail && !["netclass", "lengthgroup"].includes(entry.modelData.kind) ? " · " + entry.modelData.detail : "")
                                font.weight: Font.Medium
                            }
                            Cell {
                                visible: !entry.headerRow; Layout.fillWidth: true; Layout.preferredWidth: 105
                                text: entry.modelData.before || "—"; color: tones.muted
                                ToolTip.visible: truncated && prior.containsMouse; ToolTip.text: text
                                MouseArea { id: prior; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.NoButton }
                            }
                            Cell {
                                visible: !entry.headerRow; Layout.fillWidth: true; Layout.preferredWidth: 105
                                text: entry.modelData.reason || entry.modelData.after || "—"
                                color: entry.modelData.allowed ? tones.blue : entry.modelData.kind === "erc" ? tones.error : tones.warning
                                ToolTip.visible: truncated && after.containsMouse; ToolTip.text: text
                                MouseArea { id: after; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.NoButton }
                            }
                            ActionButton {
                                objectName: entry.headerRow ? "" : "syncLocate-" + entry.modelData.id
                                visible: !entry.headerRow; enabled: !dialog.stale && !!entry.modelData.focus && !!entry.modelData.focus.view
                                text: "定位"; tip: "关闭窗口并定位到画布"; ink: tones.accent
                                Layout.preferredWidth: 42; implicitHeight: 25; inset: 0
                                onClicked: dialog.locate(entry.modelData.focus)
                            }
                        }
                        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: tones.faint }
                    }
                    Text {
                        anchors.centerIn: parent; visible: !changes.count
                        text: dialog.report.rows.length ? "没有符合筛选条件的变更" : dialog.report.error ? "暂时无法生成变更预览" : "两边一致，没有需要导入的修改"
                        color: tones.soft; font.pixelSize: 13
                    }
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true; spacing: 8
            FindCheck {
                id: updateTracks
                objectName: "syncUpdateTracks"
                visible: dialog.forward; enabled: !dialog.report.blocked && !dialog.stale
                text: "同时更新导线的网络"; checked: true
            }
            Text {
                Layout.fillWidth: true
                text: dialog.forward ? "已确认的网名变化可保留走线路径" : "不能回传的元件和网络差异可在操作日志中定位"
                color: tones.soft; font.pixelSize: 11; elide: Text.ElideRight
            }
            Text {
                objectName: "syncCount"
                text: dialog.selectedKeys.length + " / " + dialog.report.count + " 已勾选" + (dialog.report.warnings ? "   ·   " + dialog.report.warnings + " 项提示" : "")
                color: tones.blue; font.pixelSize: 11; font.weight: Font.DemiBold
            }
        }
        RowLayout {
            Layout.fillWidth: true; visible: dialog.stale || !!dialog.failure
            Text {
                objectName: "syncFailure"
                Layout.fillWidth: true; wrapMode: Text.Wrap
                text: dialog.stale ? "工程已改变，请重新预览后再应用。" : dialog.failure
                color: tones.error; font.pixelSize: 12; textFormat: Text.PlainText
            }
            ActionButton { objectName: "syncRefresh"; visible: dialog.stale; text: "重新预览"; primary: true; onClicked: dialog.refresh() }
        }
    }

    footer: Item {
        implicitHeight: 57
        Rectangle { width: parent.width; height: 1; color: tones.faint }
        RowLayout {
            anchors.fill: parent; anchors.leftMargin: 14; anchors.rightMargin: 14
            spacing: 8
            ActionButton {
                objectName: "syncExport"; text: "导出报告"; primary: true
                enabled: dialog.report.rows.length > 0 && !dialog.stale; onClicked: dialog.exportRequested()
            }
            Item { Layout.fillWidth: true }
            ActionButton {
                objectName: "syncApply"; text: dialog.report.count ? "应用修改" : "完成"
                solid: true; primary: true; implicitWidth: 95
                enabled: !dialog.stale && !dialog.report.blocked && (!dialog.report.count || dialog.selectedKeys.length > 0)
                onClicked: dialog.applySelection()
            }
            ActionButton { objectName: "syncCancel"; text: "取消"; outlined: true; implicitWidth: 75; onClicked: dialog.reject() }
        }
    }
}
