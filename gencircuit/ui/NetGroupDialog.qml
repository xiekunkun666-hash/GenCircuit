pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

Dialog {
    id: dialog
    objectName: kind + "Dialog"
    required property Workbench backend
    property string view: "schematic"
    property string kind: "netclass"
    property var draft: ({ label: "网络类", prefix: "Class", defaults: {} })
    property var networks: []
    property var rows: []
    property var initialRows: []
    property string selectedId: ""
    property var availableSelection: []
    property var memberSelection: []
    property string failure: ""
    property string notice: ""
    readonly property bool lengthMode: kind === "lengthgroup"
    readonly property string groupGlyph: lengthMode ? "lengthgroup" : "netclass"
    readonly property var group: rows.find(row => row.id === selectedId) || null
    readonly property bool editable: !!group && !group.source
    readonly property var availableRows: netRows(false)
    readonly property var memberRows: netRows(true)
    readonly property bool dirty: JSON.stringify(rows) !== JSON.stringify(initialRows)
    readonly property var measured: memberRows.filter(row => !row.missing && row.length > 0).map(row => row.length)
    readonly property real delta: measured.length > 1 && measured.length === memberRows.length ? Math.max(...measured) - Math.min(...measured) : -1
    readonly property var groupRows: rows.filter(row => matches(row.name, groupFilter.text))
    title: draft.label + "管理器"
    anchors.centerIn: parent
    width: Math.min(960, parent.width - 32)
    height: Math.min(566, parent.height - 32)
    padding: 14
    modal: true
    focus: true
    closePolicy: Popup.CloseOnEscape
    Theme { id: tones }

    function begin(target, type, identity) {
        view = target
        kind = type
        groupFilter.clear()
        available.clearFilter()
        members.clearFilter()
        notice = ""
        failure = ""
        reload(identity || "")
        open()
        if (identity === "@new") createGroup()
    }

    function reload(identity) {
        draft = backend.netGroupDraft(view, kind)
        networks = draft.networks
        initialRows = draft.rows
        rows = initialRows
        selectGroup(rows.some(row => row.id === identity) ? identity : (rows.length ? rows[0].id : ""))
    }

    function matches(name, query) {
        return name.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase())
    }

    function selectGroup(identity) {
        selectedId = identity
        availableSelection = []
        memberSelection = []
    }

    function netRows(selected) {
        if (!group) return []
        const belonging = new Set(group.nets)
        const owners = new Map()
        if (!selected) for (const row of rows) {
            if (row.id !== selectedId) for (const name of row.nets) owners.set(name, row.name)
        }
        const result = networks.filter(row => belonging.has(row.name) === selected)
            .map(row => ({ name: row.name, length: row.length, owner: owners.get(row.name) || "", missing: false }))
        if (selected) {
            const known = new Set(result.map(row => row.name))
            for (const name of group.nets) if (!known.has(name)) result.push({ name: name, missing: true })
        }
        return result
    }

    function createGroup() {
        groupFilter.clear()
        const ids = new Set(rows.map(row => row.id))
        const names = new Set(rows.map(row => row.name.trim().toLocaleLowerCase()))
        let serial = 1
        while (ids.has(draft.prefix + serial) || names.has((draft.label + " " + serial).toLocaleLowerCase())) ++serial
        const identity = draft.prefix + serial
        rows = rows.concat(Object.assign({ id: identity, name: draft.label + " " + serial, nets: [] }, draft.defaults))
        selectGroup(identity)
        failure = ""
        notice = ""
        Qt.callLater(() => { nameEntry.forceActiveFocus(); nameEntry.selectAll() })
    }

    function removeGroup() {
        if (!editable) return
        const index = rows.findIndex(row => row.id === selectedId)
        rows = rows.filter(row => row.id !== selectedId)
        selectGroup(rows.length ? rows[Math.min(index, rows.length - 1)].id : "")
        failure = ""
        notice = ""
    }

    function setField(key, value) {
        if (!editable) return
        const changes = {}
        changes[key] = value
        rows = rows.map(row => row.id === selectedId ? Object.assign({}, row, changes) : row)
        failure = ""
        notice = ""
    }

    function chooseNet(inGroup, name) {
        const chosen = inGroup ? memberSelection : availableSelection
        const result = chosen.includes(name) ? chosen.filter(item => item !== name) : chosen.concat(name)
        if (inGroup) memberSelection = result
        else availableSelection = result
    }

    function moveNets(intoGroup, names) {
        if (!editable || !names.length) return
        const choices = new Set(names)
        const updated = intoGroup ? group.nets.concat(availableRows.filter(row => choices.has(row.name) && !row.owner).map(row => row.name))
            : group.nets.filter(name => !choices.has(name))
        setField("nets", updated)
        availableSelection = []
        memberSelection = []
    }

    function save(closeAfter) {
        if (dirty) {
            const manual = rows.filter(row => !row.source)
            failure = backend.saveNetGroups(view, kind, draft.stamp, manual)
            if (failure) return
            reload(selectedId)
            notice = "已应用" + draft.label
        }
        if (closeAfter) accept()
    }

    component Caption: Text {
        font.pixelSize: 12
        textFormat: Text.PlainText
        color: tones.muted
        elide: Text.ElideRight
    }

    component Entry: TextField {
        id: input
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        Layout.preferredHeight: 30
        selectByMouse: true
        color: tones.text
        placeholderTextColor: tones.soft
        font.pixelSize: 12
        background: Rectangle {
            radius: 5
            color: input.readOnly ? tones.panelTop : tones.field
            border.color: input.activeFocus ? tones.accent : tones.stroke
        }
    }

    component Filter: Entry {
        leftPadding: 28
        placeholderText: "过滤"
        Mark { x: 7; anchors.verticalCenter: parent.verticalCenter; width: 15; height: 15; glyph: "search"; ink: tones.soft }
    }

    component RuleField: ColumnLayout {
        id: rule
        required property string caption
        required property string key
        required property string suffix
        Layout.fillWidth: true
        spacing: 4
        Caption { text: rule.caption; Layout.fillWidth: true }
        Entry {
            objectName: dialog.kind + rule.suffix
            Accessible.name: rule.caption
            readOnly: !dialog.editable
            inputMethodHints: Qt.ImhFormattedNumbersOnly
            text: dialog.group ? String(dialog.group[rule.key]) : ""
            onTextEdited: dialog.setField(rule.key, text)
        }
    }

    component NetList: Rectangle {
        id: networkList
        required property bool inGroup
        readonly property var inputRows: inGroup ? dialog.memberRows : dialog.availableRows
        readonly property var selection: inGroup ? dialog.memberSelection : dialog.availableSelection
        readonly property var visibleRows: inputRows.filter(row => dialog.matches(row.name, filter.text))
        readonly property var visibleSelection: selection.filter(name => visibleRows.some(row => row.name === name))
        function clearFilter() { filter.clear() }
        Layout.fillWidth: true; Layout.fillHeight: true
        Layout.preferredWidth: 282; Layout.minimumWidth: 140
        radius: 7; color: tones.panel; border.color: tones.stroke
        ColumnLayout {
            anchors.fill: parent; anchors.margins: 8; spacing: 6
            RowLayout {
                Layout.fillWidth: true; Layout.preferredHeight: 24
                Caption { text: networkList.inGroup ? "已选择" : "未选择"; color: tones.text; font.weight: Font.DemiBold; Layout.fillWidth: true }
                Caption { text: networkList.inputRows.length + " 个"; color: tones.soft }
            }
            Filter {
                id: filter
                objectName: dialog.kind + (networkList.inGroup ? "MemberFilter" : "AvailableFilter")
                Accessible.name: networkList.inGroup ? "过滤已选网络" : "过滤未选网络"
            }
            ListView {
                id: nets
                objectName: dialog.kind + (networkList.inGroup ? "MemberList" : "AvailableList")
                Layout.fillWidth: true; Layout.fillHeight: true
                model: networkList.visibleRows; clip: true; boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar {}
                delegate: ItemDelegate {
                    id: netRow
                    required property var modelData
                    objectName: dialog.kind + (networkList.inGroup ? "-member-" : "-net-") + modelData.name
                    width: nets.width; height: 28; padding: 0
                    enabled: dialog.editable && !modelData.owner
                    highlighted: networkList.selection.includes(modelData.name)
                    Accessible.name: modelData.name
                    background: Rectangle {
                        radius: 4
                        color: netRow.highlighted ? tones.selected : netRow.hovered ? tones.hover : "transparent"
                        border.color: netRow.visualFocus ? tones.accentBorder : "transparent"
                    }
                    contentItem: RowLayout {
                        spacing: 6
                        Mark { Layout.leftMargin: 6; Layout.preferredWidth: 14; Layout.preferredHeight: 14; glyph: "wire"; ink: netRow.highlighted ? tones.accent : tones.soft }
                        Caption { text: netRow.modelData.name; color: netRow.enabled ? tones.text : tones.muted; Layout.fillWidth: true }
                        Caption {
                            Layout.rightMargin: 8; Layout.maximumWidth: 102
                            text: netRow.modelData.missing ? "找不到网络" : netRow.modelData.owner ? netRow.modelData.owner
                                : typeof netRow.modelData.length === "number" ? netRow.modelData.length.toFixed(3) + " mm" : ""
                            color: netRow.modelData.missing ? tones.warning : tones.soft
                            font.pixelSize: 11
                        }
                    }
                    onClicked: dialog.chooseNet(networkList.inGroup, modelData.name)
                    onDoubleClicked: dialog.moveNets(!networkList.inGroup, [modelData.name])
                }
                Text {
                    anchors.centerIn: parent; width: Math.max(0, nets.width - 16)
                    horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap
                    color: tones.soft; font.pixelSize: 12; visible: !nets.count
                    text: !dialog.group ? "请先选择或新建分组" : filter.text ? "没有匹配的网络"
                        : networkList.inGroup ? "从左边加入网络" : "没有可列出的网络"
                }
            }
        }
    }

    background: Rectangle { color: tones.panel; radius: 10; border.color: tones.stroke }
    header: Item {
        implicitHeight: 63
        Rectangle {
            x: 14; y: 12; width: 38; height: 38; radius: 8; color: tones.selected
            Mark { anchors.centerIn: parent; width: 22; height: 22; glyph: dialog.groupGlyph; ink: tones.accent }
        }
        Column {
            x: 63; y: 11; spacing: 3
            Caption { text: dialog.title; color: tones.text; font.pixelSize: 18; font.weight: Font.DemiBold }
            Caption { text: (dialog.view === "pcb" ? "PCB" : "原理图") + (dialog.lengthMode ? " · 比较网络的走线长度" : " · 给一组网络设置同一套布线规则") }
        }
        ActionButton { anchors.right: parent.right; anchors.rightMargin: 10; y: 15; glyph: "close"; tip: "关闭"; onClicked: dialog.reject() }
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: tones.faint }
    }

    contentItem: ColumnLayout {
        spacing: 9
        RowLayout {
            Layout.fillWidth: true; Layout.fillHeight: true; spacing: 8
            Rectangle {
                Layout.preferredWidth: 217; Layout.minimumWidth: 160; Layout.fillWidth: true; Layout.fillHeight: true
                radius: 7; color: tones.panel; border.color: tones.stroke
                ColumnLayout {
                    anchors.fill: parent; anchors.margins: 8; spacing: 6
                    RowLayout {
                        Layout.fillWidth: true; Layout.preferredHeight: 24; spacing: 4
                        ActionButton {
                            objectName: dialog.kind + "New"; glyph: "plus"; tip: "新建" + dialog.draft.label
                            primary: true; implicitWidth: 25; implicitHeight: 24; iconSize: 14
                            onClicked: dialog.createGroup()
                        }
                        ActionButton {
                            objectName: dialog.kind + "Remove"; glyph: "close"; tip: "删除选中的分组"
                            outlined: true; ink: dialog.editable ? tones.error : tones.soft
                            enabled: dialog.editable; implicitWidth: 25; implicitHeight: 24; iconSize: 13
                            onClicked: dialog.removeGroup()
                        }
                        Item { Layout.fillWidth: true }
                        Caption { text: dialog.rows.length + " 组"; color: tones.soft }
                    }
                    Filter { id: groupFilter; objectName: dialog.kind + "GroupFilter"; Accessible.name: "过滤分组" }
                    ListView {
                        id: groups
                        objectName: dialog.kind + "GroupList"
                        Layout.fillWidth: true; Layout.fillHeight: true
                        model: dialog.groupRows; clip: true; boundsBehavior: Flickable.StopAtBounds
                        ScrollBar.vertical: ScrollBar {}
                        delegate: ItemDelegate {
                            id: groupRow
                            required property var modelData
                            objectName: dialog.kind + "-row-" + modelData.id
                            width: groups.width; height: 30; padding: 0
                            highlighted: dialog.selectedId === modelData.id
                            Accessible.name: modelData.name
                            background: Rectangle {
                                radius: 4; color: groupRow.highlighted ? tones.selected : groupRow.hovered ? tones.hover : "transparent"
                                border.color: groupRow.visualFocus ? tones.accentBorder : "transparent"
                                Rectangle { x: 2; anchors.verticalCenter: parent.verticalCenter; width: 2; height: 15; radius: 1; color: tones.accent; visible: groupRow.highlighted }
                            }
                            contentItem: RowLayout {
                                spacing: 6
                                Mark { Layout.leftMargin: 7; Layout.preferredWidth: 15; Layout.preferredHeight: 15; glyph: dialog.groupGlyph; ink: groupRow.highlighted ? tones.accent : tones.soft }
                                Caption { text: groupRow.modelData.name || "未命名"; Layout.fillWidth: true; color: groupRow.highlighted ? tones.blue : tones.text }
                                Caption { text: groupRow.modelData.nets.length; Layout.rightMargin: 8; color: tones.soft; font.pixelSize: 11 }
                            }
                            onClicked: dialog.selectGroup(modelData.id)
                        }
                        Caption {
                            anchors.centerIn: parent; visible: !groups.count; color: tones.soft
                            text: groupFilter.text ? "没有匹配的分组" : "点击 ＋ 新建分组"
                        }
                    }
                }
            }
            NetList { id: available; inGroup: false }
            ColumnLayout {
                Layout.alignment: Qt.AlignVCenter; spacing: 10
                ActionButton {
                    objectName: dialog.kind + "AddMembers"; glyph: "moveRight"; iconSize: 16
                    tip: "加入选中的网络"; primary: true; outlined: true
                    enabled: dialog.editable && available.visibleSelection.length > 0
                    onClicked: dialog.moveNets(true, available.visibleSelection)
                }
                ActionButton {
                    objectName: dialog.kind + "RemoveMembers"; glyph: "moveLeft"; iconSize: 16
                    tip: "移出选中的网络"; outlined: true
                    enabled: dialog.editable && members.visibleSelection.length > 0
                    onClicked: dialog.moveNets(false, members.visibleSelection)
                }
            }
            NetList { id: members; inGroup: true }
        }
        Rectangle {
            Layout.fillWidth: true; Layout.preferredHeight: 68; visible: !!dialog.group
            radius: 6; color: tones.panelTop; border.color: tones.faint
            RowLayout {
                anchors.fill: parent; anchors.margins: 9; spacing: 9
                ColumnLayout {
                    Layout.preferredWidth: 180; Layout.fillWidth: true; spacing: 4
                    Caption { text: dialog.group && dialog.group.source ? "名称 · 来自原理图，只读" : "名称"; Layout.fillWidth: true }
                    Entry {
                        id: nameEntry
                        objectName: dialog.kind + "Name"; Accessible.name: "分组名称"
                        text: dialog.group ? dialog.group.name : ""; readOnly: !dialog.editable
                        onTextEdited: dialog.setField("name", text)
                    }
                }
                RuleField { caption: "最小线宽 (mm)"; key: "track_width"; suffix: "Width"; visible: !dialog.lengthMode }
                RuleField { caption: "最小铜间距 (mm)"; key: "clearance"; suffix: "Clearance"; visible: !dialog.lengthMode }
                RuleField { caption: "默认过孔外径 (mm)"; key: "via_diameter"; suffix: "ViaDiameter"; visible: !dialog.lengthMode }
                RuleField { caption: "默认过孔孔径 (mm)"; key: "via_drill"; suffix: "ViaDrill"; visible: !dialog.lengthMode }
                RuleField { caption: "最大长度差 (mm)"; key: "max_delta"; suffix: "DeltaLimit"; visible: dialog.lengthMode; Layout.fillWidth: false; Layout.preferredWidth: 148 }
                Rectangle {
                    Layout.preferredWidth: 151; Layout.preferredHeight: 47; visible: dialog.lengthMode && dialog.view === "pcb"
                    radius: 5; color: tones.selected; border.color: tones.accentBorder
                    Column {
                        anchors.centerIn: parent; spacing: 2
                        Caption { text: "当前累计长度差"; color: tones.blue; anchors.horizontalCenter: parent.horizontalCenter; font.pixelSize: 11 }
                        Caption {
                            objectName: "lengthgroupMeasuredDelta"
                            text: dialog.delta < 0 ? "—" : dialog.delta.toFixed(3) + " mm"
                            color: dialog.group && dialog.delta > Number(dialog.group.max_delta) + 0.00000001 ? tones.error : tones.blue
                            anchors.horizontalCenter: parent.horizontalCenter; font.pixelSize: 14; font.weight: Font.DemiBold
                        }
                    }
                }
            }
        }
        Caption {
            objectName: dialog.kind + "Status"
            Layout.fillWidth: true; wrapMode: Text.Wrap; elide: Text.ElideNone
            color: dialog.failure ? tones.error : tones.muted
            text: dialog.failure || dialog.notice || (dialog.group && dialog.group.source ? "在原理图修改此分组，再勾选「包含设计规则」导入 PCB。"
                : dialog.dirty ? "有未应用的修改。" : dialog.lengthMode && dialog.view === "pcb"
                ? "长度按铜走线中心线累计；网络布完后检查长度差。"
                : dialog.view === "schematic" ? "导入 PCB 时勾选「包含设计规则」，可逐组选择。"
                : "异网按较大的间距检查，过孔尺寸用于新放置的过孔。")
        }
    }

    footer: Item {
        implicitHeight: 53
        Rectangle { width: parent.width; height: 1; color: tones.faint }
        RowLayout {
            anchors.fill: parent; anchors.margins: 12; spacing: 8
            Item { Layout.fillWidth: true }
            ActionButton { objectName: dialog.kind + "Apply"; text: "应用"; Layout.preferredWidth: 86; primary: true; enabled: dialog.dirty; onClicked: dialog.save(false) }
            ActionButton { objectName: dialog.kind + "Confirm"; text: "确认"; Layout.preferredWidth: 86; solid: true; onClicked: dialog.save(true) }
            ActionButton { objectName: dialog.kind + "Close"; text: "取消"; Layout.preferredWidth: 86; outlined: true; onClicked: dialog.reject() }
        }
    }
}
