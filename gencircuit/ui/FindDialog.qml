import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

Dialog {
    id: dialog
    objectName: "findDialog"
    required property Workbench backend
    property bool replacing: false
    property bool queryEdited: true
    property string message: ""
    property bool failed: false
    readonly property var result: backend.findResult
    readonly property bool ready: !queryEdited && result.view === "schematic" && result.type === "text" && !result.stale
    readonly property int currentIndex: backend.findIndex
    readonly property bool currentReplaceable: ready && currentIndex >= 0 && currentIndex < result.rows.length && result.rows[currentIndex].replaceable
    readonly property var groups: [
        {key: ["part", "block"], name: "元件 / 模块"}, {key: ["wire", "label", "port", "connector", "noconnect", "bus", "busentry"], name: "网络 / 总线"},
        {key: ["pin"], name: "引脚"}, {key: ["text"], name: "文本"}, {key: ["graphic"], name: "图形 / 图片"}
    ]
    signal resultsRequested()
    title: "查找和替换"
    width: Math.min(694, (parent ? parent.width : 720) - 28)
    padding: 15
    modal: true
    Theme { id: tones }

    function begin(replace) {
        replacing = replace
        message = ""
        failed = false
        open()
        Qt.callLater(() => { if (dialog.opened) { keyword.forceActiveFocus(); keyword.selectAll() } })
    }
    function reset() {
        keyword.clear()
        replacement.clear()
        refine.checked = false
        edited()
    }
    function edited() {
        queryEdited = true
        message = ""
        failed = false
    }
    function runFind(reveal) {
        const kinds = []
        for (let index = 0; index < objectGroups.count; ++index) {
            const choice = objectGroups.itemAt(index)
            if (choice.checked) kinds.push(...choice.modelData.key)
        }
        message = backend.findObjects({type: "text", text: keyword.text, field: fieldChoice.currentValue || "", kinds: kinds,
                                       scope: scopeChoice.currentValue, match: expression.checked ? "regex" : wildcard.checked ? "wildcard" : matchChoice.currentValue,
                                       case_sensitive: caseBox.checked, refine: refine.enabled && refine.checked})
        failed = message !== ""
        queryEdited = failed
        if (failed) return false
        resultsRequested()
        if (reveal) {
            backend.selectFindResults()
            if (!replacing) close()
        }
        return true
    }
    function step(direction) {
        if (!ready && !runFind(false)) return
        if (!backend.stepFindResult(direction)) { message = "没有匹配的对象"; failed = false }
    }
    function replace(index) {
        message = backend.replaceFind(replacement.text, index)
        failed = message !== ""
        if (!failed) message = index < 0 ? "已替换全部 · 可撤销" : "已替换当前 · 可撤销"
    }

    component Caption: Label { color: tones.muted; font.pixelSize: 12; textFormat: Text.PlainText; elide: Text.ElideRight }
    component Field: TextField {
        id: input
        Layout.fillWidth: true; Layout.preferredHeight: 31
        font.pixelSize: 12; color: tones.text; selectByMouse: true; maximumLength: 500
        leftPadding: 9; topPadding: 3; bottomPadding: 3
        background: Rectangle { radius: 5; color: tones.field; border.color: input.activeFocus ? tones.accentBorder : tones.stroke }
    }
    component Choice: ComboBox {
        id: input
        textRole: "name"; valueRole: "key"; font.pixelSize: 12
        Layout.preferredHeight: 31
        background: Rectangle { radius: 5; color: input.enabled ? tones.field : tones.title; border.color: input.activeFocus ? tones.accentBorder : tones.stroke }
        onActivated: dialog.edited()
    }

    background: Rectangle { radius: 11; color: tones.panel; border.color: tones.stroke }
    header: Item {
        implicitHeight: 67
        Rectangle {
            x: 16; y: 15; width: 37; height: 37; radius: 8; color: tones.selected
            Mark { anchors.centerIn: parent; glyph: "find"; width: 20; height: 20; ink: tones.accent }
        }
        Column {
            x: 64; y: 12; spacing: 4
            Caption { text: dialog.title; color: tones.text; font.pixelSize: 19; font.weight: Font.DemiBold }
            Caption { text: "原理图 · 查找结果在底部，点一行可定位到对应图页"; font.pixelSize: 11 }
        }
        ActionButton { anchors.right: parent.right; anchors.rightMargin: 11; y: 16; glyph: "close"; tip: "关闭"; onClicked: dialog.close() }
    }
    contentItem: ColumnLayout {
        spacing: 10
        RowLayout {
            spacing: 5
            ActionButton { objectName: "findTab"; text: "查找"; active: !dialog.replacing; outlined: true; Layout.preferredWidth: 80; onClicked: dialog.replacing = false }
            ActionButton { objectName: "replaceTab"; text: "替换"; active: dialog.replacing; outlined: true; Layout.preferredWidth: 80; onClicked: dialog.replacing = true }
            Item { Layout.fillWidth: true }
        }
        Rectangle {
            Layout.fillWidth: true; Layout.preferredHeight: fields.implicitHeight + 24
            radius: 8; color: tones.panelTop; border.color: tones.faint
            GridLayout {
                id: fields
                anchors.fill: parent; anchors.margins: 12
                rowSpacing: 8; columnSpacing: 8; columns: 4
                Caption { text: "查找内容"; Layout.preferredWidth: 61 }
                Choice { id: fieldChoice; objectName: "findField"; Layout.preferredWidth: 118; model: dialog.backend.mode === "schematic" ? dialog.backend.findFields : [] }
                Choice {
                    id: matchChoice; objectName: "findMatch"; Layout.preferredWidth: 92; enabled: !wildcard.checked && !expression.checked
                    model: [{key: "contains", name: "包含"}, {key: "exact", name: "完全相等"}]
                }
                Field { id: keyword; objectName: "findText"; placeholderText: "输入位号、网络名或文字…"; onTextEdited: dialog.edited(); onAccepted: dialog.runFind(true) }
                Caption { visible: dialog.replacing; text: "替换为" }
                Field { id: replacement; objectName: "findReplacement"; visible: dialog.replacing; Layout.columnSpan: 3; placeholderText: "输入新内容 · 留空可删除匹配文字" }
            }
        }
        Rectangle {
            Layout.fillWidth: true; Layout.preferredHeight: filters.implicitHeight + 24
            radius: 8; color: tones.panelTop; border.color: tones.faint
            GridLayout {
                id: filters
                anchors.fill: parent; anchors.margins: 12
                rowSpacing: 4; columnSpacing: 8; columns: 2
                Caption { text: "查找范围"; Layout.preferredWidth: 61 }
                Choice { id: scopeChoice; objectName: "findScope"; Layout.preferredWidth: 166; model: dialog.backend.mode === "schematic" ? dialog.backend.findScopes : [] }
                Caption { text: "查找对象" }
                RowLayout {
                    Layout.fillWidth: true; spacing: 7
                    Repeater {
                        id: objectGroups
                        model: dialog.groups
                        delegate: CheckBox {
                            required property int index
                            required property var modelData
                            objectName: "findGroup-" + index
                            checked: true; text: modelData.name; padding: 0; spacing: 5; font.pixelSize: 12
                            onToggled: dialog.edited()
                        }
                    }
                }
                Caption { text: "输入格式" }
                RowLayout {
                    Layout.fillWidth: true; spacing: 9
                    CheckBox {
                        id: wildcard; objectName: "findWildcard"; text: "使用通配符"; font.pixelSize: 12; padding: 0
                        onToggled: { if (checked) expression.checked = false; dialog.edited() }
                        ToolTip.visible: hovered; ToolTip.text: "支持 *、? 和 [字符]，匹配整个属性。"; ToolTip.delay: 600
                    }
                    CheckBox { id: caseBox; objectName: "findCase"; text: "区分大小写"; font.pixelSize: 12; padding: 0; onToggled: dialog.edited() }
                    CheckBox {
                        id: expression; objectName: "findRegex"; text: "使用表达式"; font.pixelSize: 12; padding: 0
                        onToggled: { if (checked) wildcard.checked = false; dialog.edited() }
                        ToolTip.visible: hovered; ToolTip.text: "例如 ^R[0-9]+$ 匹配以 R 开头的数字位号。"; ToolTip.delay: 600
                    }
                    Item { Layout.fillWidth: true }
                }
                Caption { text: "筛选对象" }
                CheckBox {
                    id: refine; objectName: "findRefine"; text: "在已查找结果中查找"; font.pixelSize: 12; padding: 0
                    enabled: dialog.result.view === "schematic" && !dialog.result.stale && !dialog.result.limited && dialog.result.count > 0
                    onToggled: dialog.edited()
                }
            }
        }
        Caption {
            objectName: "findDialogMessage"
            Layout.fillWidth: true; Layout.preferredHeight: 17
            text: dialog.message || (dialog.ready ? (dialog.result.count + " 条匹配" + (dialog.replacing ? " · " + dialog.result.replaceable + " 条可替换" : "")) :
                   dialog.replacing ? "先查找，再替换；改网络名后可用「从原理图更新 PCB」同步。" : "")
            color: dialog.failed ? tones.error : tones.muted
        }
        RowLayout {
            Layout.fillWidth: true; spacing: 6
            Item { Layout.fillWidth: true }
            ActionButton { objectName: "replaceAll"; visible: dialog.replacing; text: "替换全部"; outlined: true; enabled: dialog.ready && dialog.result.replaceable > 0; onClicked: dialog.replace(-1) }
            ActionButton { objectName: "replaceCurrent"; visible: dialog.replacing; text: "替换当前"; outlined: true; enabled: dialog.currentReplaceable; onClicked: dialog.replace(dialog.currentIndex) }
            ActionButton { objectName: "findAll"; text: "查找全部"; glyph: "search"; solid: true; enabled: !!keyword.text.trim(); onClicked: dialog.runFind(true) }
            ActionButton { objectName: "findPrevious"; text: "上一个"; outlined: true; enabled: !!keyword.text.trim(); onClicked: dialog.step(-1) }
            ActionButton { objectName: "findNext"; text: "下一个"; outlined: true; enabled: !!keyword.text.trim(); onClicked: dialog.step(1) }
            ActionButton { objectName: "findDismiss"; text: "关闭"; outlined: true; onClicked: dialog.close() }
        }
    }
}
