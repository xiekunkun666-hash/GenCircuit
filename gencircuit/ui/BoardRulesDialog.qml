import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Dialog {
    id: dialog
    objectName: "netClassDialog"
    required property var backend
    required property var theme
    width: 640
    modal: true
    title: "网络类管理器 / PCB 设计规则"
    property string groupId: "@default"
    property bool defaultRules: groupId === "@default"
    property var members: []
    property var networks: []
    property string issue: ""

    component Caption: Text {
        color: dialog.theme.muted
        font.pixelSize: 12
        textFormat: Text.PlainText
        elide: Text.ElideRight
    }
    component RuleInput: ColumnLayout {
        required property string caption
        required property string fieldName
        property alias text: control.text
        Layout.fillWidth: true
        spacing: 4
        Caption { text: parent.caption }
        TextField {
            id: control
            objectName: parent.fieldName
            Layout.fillWidth: true
            Layout.preferredHeight: 32
            selectByMouse: true
            background: Rectangle { radius: 4; color: dialog.theme.field; border.color: control.activeFocus ? dialog.theme.accent : dialog.theme.stroke }
        }
    }

    function loadGroup(identity) {
        groupId = identity
        const data = backend.netClassDraft(identity)
        nameEntry.text = data.name
        gapEntry.text = data.clearance
        widthEntry.text = data.track_width
        preferredWidth.text = data.route_width
        maximumWidth.text = data.max_track_width
        edgeEntry.text = data.edge_clearance
        ringEntry.text = data.via_ring
        diameterEntry.text = data.via_diameter
        drillEntry.text = data.via_drill
        networks = data.choices
        members = data.nets.slice()
        netFilter.text = ""
        issue = ""
    }
    function saveGroup() {
        const identity = backend.saveNetClass(groupId, {
            name: nameEntry.text, clearance: gapEntry.text, track_width: widthEntry.text,
            edge_clearance: edgeEntry.text, via_ring: ringEntry.text, route_width: preferredWidth.text, max_track_width: maximumWidth.text,
            via_diameter: diameterEntry.text, via_drill: drillEntry.text, nets: members
        })
        if (identity) loadGroup(identity)
        else issue = backend.statusText
    }
    function setMember(net, belongs) {
        const updated = members.filter(name => name !== net)
        if (belongs) updated.push(net)
        members = updated
    }
    onOpened: loadGroup("@default")

    contentItem: RowLayout {
        spacing: 14
        ColumnLayout {
            Layout.preferredWidth: 180
            Layout.fillHeight: true
            spacing: 6
            Caption { text: "网络类" }
            ListView {
                id: groups
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.preferredHeight: 238
                clip: true
                model: dialog.backend.netClassRows
                ScrollBar.vertical: ScrollBar {}
                delegate: ItemDelegate {
                    id: groupRow
                    required property var modelData
                    objectName: "netclass-row-" + modelData.id
                    width: groups.width - 8
                    height: 43
                    highlighted: dialog.groupId === modelData.id
                    onClicked: dialog.loadGroup(modelData.id)
                    background: Rectangle { radius: 4; color: groupRow.highlighted ? dialog.theme.selected : groupRow.hovered ? dialog.theme.hover : dialog.theme.field }
                    contentItem: Column {
                        spacing: 2
                        Caption { text: groupRow.modelData.name; width: parent.width; color: dialog.theme.text }
                        Caption { text: groupRow.modelData.members; width: parent.width; visible: text.length > 0 }
                    }
                }
            }
            ActionButton {
                objectName: "netclassNew"
                Layout.fillWidth: true
                text: "新建网络类"
                glyph: "plus"
                active: !dialog.groupId
                outlined: true
                onClicked: { dialog.loadGroup(""); nameEntry.text = "" }
            }
        }
        Rectangle { Layout.fillHeight: true; implicitWidth: 1; color: dialog.theme.stroke }
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 8
            RuleInput { id: nameEntry; fieldName: "netclassName"; caption: "名称"; visible: !dialog.defaultRules }
            GridLayout {
                columns: 2
                Layout.fillWidth: true
                columnSpacing: 9
                RuleInput { id: gapEntry; fieldName: "netclassClearance"; caption: "最小铜间距 (mm)" }
                RuleInput { id: widthEntry; fieldName: "netclassWidth"; caption: "最小线宽 (mm)" }
                RuleInput { id: preferredWidth; fieldName: "boardRouteDefaultWidth"; caption: "默认线宽 (mm) · 可留空"; visible: dialog.defaultRules }
                RuleInput { id: maximumWidth; fieldName: "boardRouteMaxWidth"; caption: "最大线宽 (mm) · 可留空"; visible: dialog.defaultRules }
                RuleInput { id: edgeEntry; fieldName: "rulesEdge"; caption: "铜到板边 (mm)"; visible: dialog.defaultRules }
                RuleInput { id: ringEntry; fieldName: "rulesViaRing"; caption: "最小过孔环宽 (mm)"; visible: dialog.defaultRules }
                RuleInput { id: diameterEntry; fieldName: "netclassViaDiameter"; caption: "默认过孔外径 (mm)"; visible: !dialog.defaultRules }
                RuleInput { id: drillEntry; fieldName: "netclassViaDrill"; caption: "默认过孔孔径 (mm)"; visible: !dialog.defaultRules }
            }
            Caption {
                Layout.fillWidth: true
                text: dialog.defaultRules ? "网络类不能低于这里的最小值。两个网络之间按较大间距检查。" : "成员网络 · 已选 " + dialog.members.length + " 个"
                wrapMode: Text.Wrap
                elide: Text.ElideNone
            }
            TextField {
                id: netFilter
                Layout.fillWidth: true
                Layout.preferredHeight: 30
                placeholderText: "筛选网络"
                placeholderTextColor: dialog.theme.soft
                visible: !dialog.defaultRules
                background: Rectangle { radius: 4; color: dialog.theme.field; border.color: netFilter.activeFocus ? dialog.theme.accent : dialog.theme.stroke }
            }
            ListView {
                id: networkList
                Layout.fillWidth: true
                Layout.preferredHeight: 112
                Layout.fillHeight: true
                clip: true
                visible: !dialog.defaultRules
                model: dialog.networks.filter(row => row.name.toLowerCase().includes(netFilter.text.trim().toLowerCase()))
                ScrollBar.vertical: ScrollBar {}
                delegate: CheckBox {
                    required property var modelData
                    objectName: "netclass-net-" + modelData.name
                    width: networkList.width - 12
                    height: 28
                    text: modelData.name + (modelData.owner ? "  ·  " + modelData.owner : "")
                    enabled: !modelData.owner
                    checked: dialog.members.indexOf(modelData.name) >= 0
                    onClicked: dialog.setMember(modelData.name, checked)
                }
            }
            Caption { Layout.fillWidth: true; text: "先从原理图更新 PCB，才会有网络可选。"; visible: !dialog.defaultRules && dialog.networks.length === 0 }
            Item { Layout.fillHeight: true; visible: dialog.defaultRules }
            Caption { Layout.fillWidth: true; text: dialog.issue; visible: text.length > 0; color: dialog.theme.error; wrapMode: Text.Wrap; elide: Text.ElideNone }
        }
    }
    footer: RowLayout {
        spacing: 8
        Item { Layout.preferredWidth: 6 }
        ActionButton {
            text: "删除此类"
            outlined: true
            visible: !dialog.defaultRules && dialog.groupId !== ""
            onClicked: if (dialog.backend.removeNetClass(dialog.groupId)) dialog.loadGroup("@default")
        }
        Item { Layout.fillWidth: true }
        ActionButton { objectName: "netclassClose"; text: "关闭"; outlined: true; onClicked: dialog.close() }
        ActionButton { objectName: "netclassApply"; text: "应用"; primary: true; onClicked: dialog.saveGroup() }
        Item { Layout.preferredWidth: 6 }
    }
}
