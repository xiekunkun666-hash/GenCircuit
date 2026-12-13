pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Dialog {
    id: dialog
    objectName: "wireMergeDialog"
    signal decided(string choice, string name)

    property var options: []
    property string selectedName: ""
    property var pendingDecision: null
    readonly property bool canMerge: options.some(option => option.allowed && option.name === selectedName)
    readonly property bool restricted: options.some(option => !option.allowed)
    readonly property var markNames: ({label: "网络标签", connector: "跨页连接标识", power: "网络标识",
                                       port: "网络端口", bus: "总线", busentry: "总线成员"})

    title: "网络合并"
    modal: true
    focus: true
    closePolicy: Popup.CloseOnEscape
    anchors.centerIn: parent
    width: parent ? Math.max(0, Math.min(602, parent.width - 32)) : 602
    padding: 16
    Theme { id: tones }

    function begin(conflict) {
        if (pendingDecision) return
        const kinds = new Map()
        for (const mark of conflict.marks) {
            const label = markNames[mark.kind]
            if (!label) continue
            if (!kinds.has(mark.name)) kinds.set(mark.name, [])
            const labels = kinds.get(mark.name)
            if (!labels.includes(label)) labels.push(label)
        }
        options = conflict.names.map(name => ({
            name: name, allowed: conflict.allowed.includes(name), kinds: (kinds.get(name) || []).join("、")
        }))
        const initial = options.find(option => option.allowed && option.name === conflict.preferred)
                        || options.find(option => option.allowed)
        selectedName = initial ? initial.name : ""
        pendingDecision = {choice: "", name: ""}
        open()
    }

    function finish(choice) {
        if (!pendingDecision || pendingDecision.choice || (choice === "merge" && !canMerge)) return
        pendingDecision = {choice: choice, name: choice === "merge" ? selectedName : ""}
        close()
    }

    onOpened: {
        optionFlow.forceLayout()
        choices.contentY = 0
        const index = options.findIndex(option => option.allowed && option.name === selectedName)
        if (index >= 0) optionRepeater.itemAt(index)?.forceActiveFocus()
    }
    onAboutToHide: {
        if (pendingDecision && !pendingDecision.choice) pendingDecision = {choice: "cancel", name: ""}
    }
    onClosed: {
        if (!pendingDecision) return
        const result = pendingDecision
        pendingDecision = null
        decided(result.choice, result.name)
    }

    component Caption: Label {
        color: tones.text
        font.pixelSize: 12
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
        Layout.fillWidth: true
    }

    background: Rectangle { radius: 8; color: tones.panel; border.color: tones.stroke }
    header: Rectangle {
        implicitHeight: 37; radius: 7; color: tones.title
        RowLayout {
            anchors.fill: parent; anchors.leftMargin: 16; anchors.rightMargin: 8; spacing: 8
            Label { Layout.fillWidth: true; text: dialog.title; color: tones.text; font.pixelSize: 14; font.weight: Font.DemiBold }
            ActionButton { objectName: "wireMergeClose"; glyph: "close"; tip: "关闭"; onClicked: dialog.finish("cancel") }
        }
    }

    contentItem: ColumnLayout {
        spacing: 8
        Caption { text: "不同名网络短接需要使用特殊符号中的短接符" }
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: optionPanel.implicitHeight + 24
            radius: 5; color: tones.panel; border.color: tones.stroke
            ColumnLayout {
                id: optionPanel
                anchors.fill: parent; anchors.margins: 12; spacing: 4
                Caption { text: "以下网络将合并，请选择一个网络名：" }
                Flickable {
                    id: choices
                    objectName: "wireMergeOptions"
                    Layout.fillWidth: true
                    Layout.preferredHeight: Math.max(26, Math.min(162, contentHeight))
                    contentWidth: width
                    contentHeight: optionFlow.implicitHeight
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    flickableDirection: Flickable.VerticalFlick
                    ScrollBar.vertical: ScrollBar {
                        id: scroll
                        objectName: "wireMergeScrollBar"
                        policy: choices.contentHeight > choices.height ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff
                    }
                    Flow {
                        id: optionFlow
                        width: Math.max(0, choices.width - scroll.implicitWidth - 2)
                        spacing: 8
                        Repeater {
                            id: optionRepeater
                            model: dialog.options
                            RadioButton {
                                id: option
                                required property var modelData
                                objectName: "wireMergeOption-" + modelData.name
                                enabled: modelData.allowed
                                text: modelData.name + (modelData.kinds ? "（" + modelData.kinds + "）" : "")
                                checked: dialog.selectedName === modelData.name
                                onClicked: dialog.selectedName = modelData.name
                                width: Math.min(optionFlow.width, implicitWidth)
                                height: 26
                                padding: 0; leftPadding: 4; rightPadding: 4; spacing: 6
                                font.pixelSize: 12
                                hoverEnabled: true
                                ToolTip.visible: hovered && optionLabel.truncated
                                ToolTip.delay: 450
                                ToolTip.text: text
                                onActiveFocusChanged: {
                                    if (!activeFocus) return
                                    if (y < choices.contentY) choices.contentY = y
                                    else if (y + height > choices.contentY + choices.height) choices.contentY = y + height - choices.height
                                }
                                indicator: Rectangle {
                                    x: option.leftPadding; y: (option.height - height) / 2
                                    implicitWidth: 14; implicitHeight: 14; radius: 7
                                    color: tones.panel
                                    border.color: !option.enabled ? tones.stroke : option.checked ? tones.accent : tones.accentBorder
                                    Rectangle {
                                        anchors.centerIn: parent
                                        width: 6; height: 6; radius: 3; color: tones.accent
                                        visible: option.checked
                                    }
                                }
                                background: Rectangle {
                                    radius: 4; color: option.hovered && option.enabled ? tones.hover : "transparent"
                                    border.width: option.visualFocus ? 1 : 0; border.color: tones.accentBorder
                                }
                                contentItem: Text {
                                    id: optionLabel
                                    leftPadding: option.indicator.width + option.spacing
                                    text: option.text; font: option.font
                                    color: option.enabled ? tones.text : tones.soft
                                    opacity: option.enabled ? 1 : 0.7
                                    textFormat: Text.PlainText; elide: Text.ElideMiddle; verticalAlignment: Text.AlignVCenter
                                }
                            }
                        }
                    }
                }
            }
        }
        Caption {
            objectName: "wireMergeRestriction"
            visible: dialog.restricted
            color: tones.warning
            text: dialog.canMerge ? "总线成员名不可更改，灰色选项不可选。" : "总线成员名不可更改，无法合并；可以放置短接符。"
        }
    }

    component FooterAction: ActionButton { Layout.preferredWidth: 96; focusPolicy: Qt.TabFocus }
    footer: Item {
        implicitHeight: 44
        RowLayout {
            anchors.fill: parent; anchors.leftMargin: 16; anchors.rightMargin: 16; anchors.bottomMargin: 8; spacing: 8
            Item { Layout.fillWidth: true }
            FooterAction { objectName: "wireMergeShort"; text: "放置短接符"; solid: true; onClicked: dialog.finish("short") }
            FooterAction { objectName: "wireMergeConfirm"; text: "确认"; solid: true; enabled: dialog.canMerge; onClicked: dialog.finish("merge") }
            FooterAction { objectName: "wireMergeCancel"; text: "取消"; outlined: true; ink: tones.accent; onClicked: dialog.finish("cancel") }
        }
    }
}
