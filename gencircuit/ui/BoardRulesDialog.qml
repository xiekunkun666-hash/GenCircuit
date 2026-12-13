import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Dialog {
    id: dialog
    objectName: "boardRulesDialog"
    required property var backend
    required property var theme
    width: Math.min(564, parent.width - 32)
    modal: true
    title: "PCB 设计规则"
    property string stamp: ""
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

    onOpened: {
        const data = backend.boardRuleDraft()
        stamp = data.stamp
        gapEntry.text = data.clearance
        widthEntry.text = data.track_width
        preferredWidth.text = data.route_width
        maximumWidth.text = data.max_track_width
        edgeEntry.text = data.edge_clearance
        ringEntry.text = data.via_ring
        differentialWidth.text = data.diff_width
        differentialGap.text = data.diff_gap
        issue = ""
    }
    function save() {
        issue = backend.saveBoardRules(stamp, {
            clearance: gapEntry.text, track_width: widthEntry.text, edge_clearance: edgeEntry.text,
            via_ring: ringEntry.text, route_width: preferredWidth.text, max_track_width: maximumWidth.text,
            diff_width: differentialWidth.text, diff_gap: differentialGap.text
        })
        if (!issue) accept()
    }

    background: Rectangle { radius: 8; color: dialog.theme.panel; border.color: dialog.theme.stroke }
    contentItem: ColumnLayout {
        spacing: 11
        GridLayout {
            columns: 2
            Layout.fillWidth: true
            columnSpacing: 10
            rowSpacing: 9
            RuleInput { id: widthEntry; fieldName: "boardTrackWidth"; caption: "最小线宽 (mm)" }
            RuleInput { id: preferredWidth; fieldName: "boardRouteDefaultWidth"; caption: "默认线宽 (mm) · 可留空" }
            RuleInput { id: maximumWidth; fieldName: "boardRouteMaxWidth"; caption: "最大线宽 (mm) · 可留空" }
            RuleInput { id: gapEntry; fieldName: "boardClearance"; caption: "最小铜间距 (mm)" }
            RuleInput { id: edgeEntry; fieldName: "rulesEdge"; caption: "铜到板边 (mm)" }
            RuleInput { id: ringEntry; fieldName: "rulesViaRing"; caption: "最小过孔环宽 (mm)" }
        }
        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: dialog.theme.faint }
        Caption { text: "差分对布线"; color: dialog.theme.text; font.weight: Font.DemiBold }
        GridLayout {
            columns: 2
            Layout.fillWidth: true
            columnSpacing: 10
            RuleInput { id: differentialWidth; fieldName: "boardDiffWidth"; caption: "默认差分线宽 (mm) · 可留空" }
            RuleInput { id: differentialGap; fieldName: "boardDiffGap"; caption: "差分铜间距 (mm) · 可留空" }
        }
        Caption {
            Layout.fillWidth: true
            text: "差分线宽不低于两根线的最小值；铜间距按板级、网络类和差分规则中的较大值检查。"
            wrapMode: Text.Wrap
            elide: Text.ElideNone
        }
        Caption { objectName: "boardRulesError"; Layout.fillWidth: true; text: dialog.issue; visible: text.length > 0; color: dialog.theme.error; wrapMode: Text.Wrap; elide: Text.ElideNone }
    }
    footer: RowLayout {
        spacing: 8
        Item { Layout.fillWidth: true }
        ActionButton { objectName: "boardRulesApply"; text: "应用"; solid: true; onClicked: dialog.save() }
        ActionButton { objectName: "boardRulesCancel"; text: "取消"; outlined: true; onClicked: dialog.reject() }
        Item { Layout.preferredWidth: 10 }
    }
}
