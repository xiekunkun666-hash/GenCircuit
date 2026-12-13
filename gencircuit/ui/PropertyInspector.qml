import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

ColumnLayout {
    id: inspector
    required property Workbench backend
    required property var tableTool
    readonly property var signalInfo: backend.graphicSignal
    signal scopeRequested()
    signal focusRequested()
    signal padNetRequested()
    signal tableSetupRequested()
    signal shieldRequested()
    signal signalLinkRequested()
    signal signalTextRequested()
    spacing: 0
    Theme { id: tones }

    function focusLater() {
        Qt.callLater(function() { inspector.focusRequested() })
    }
    function applyChoice(key, value) {
        backend.editField(key, value)
        focusLater()
    }
    function acceptInput(key, value, original) {
        const accepted = value === original || backend.editField(key, value)
        focusLater()
        return accepted
    }

    component Caption: Text {
        color: tones.muted
        font.pixelSize: 12
        textFormat: Text.PlainText
        elide: Text.ElideRight
        verticalAlignment: Text.AlignVCenter
    }

    RowLayout {
        Layout.fillWidth: true
        Layout.leftMargin: 9; Layout.rightMargin: 8
        Layout.preferredHeight: 30
        spacing: 5
        Caption {
            Layout.fillWidth: true
            text: inspector.backend.selectionTitle || (inspector.backend.activeTool === "select" ? "工程属性" : inspector.backend.toolName)
            color: tones.text
            font.weight: Font.DemiBold
        }
        Caption { text: inspector.backend.selectionCount ? inspector.backend.selectionCount + " 项" : ""; font.pixelSize: 11 }
    }
    Rectangle {
        Layout.fillWidth: true; Layout.preferredHeight: 23
        color: tones.title
        Caption { x: 9; height: parent.height; text: inspector.backend.selectionTitle ? "基础属性" : "当前设置" }
    }
    ScrollView {
        id: propertyScroll
        objectName: "propertyScroll"
        Layout.fillWidth: true
        Layout.fillHeight: true
        contentWidth: availableWidth
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
        clip: true
        ColumnLayout {
            width: propertyScroll.availableWidth - 19
            x: 8
            y: 5
            spacing: 3
            CheckBox {
                objectName: "removeLoopInspector"
                Layout.fillWidth: true
                Layout.preferredHeight: 28
                visible: inspector.backend.mode === "pcb" && ["route", "route-diff"].includes(inspector.backend.activeTool)
                text: "移除回路"
                font.pixelSize: 12
                palette.highlight: tones.accent
                checked: inspector.backend.removeRouteLoop
                onClicked: { inspector.backend.setRemoveRouteLoop(checked); inspector.focusLater() }
            }
            ActionButton {
                objectName: "editPcbPadOutline"
                Layout.fillWidth: true; Layout.preferredHeight: 29; Layout.bottomMargin: 4
                visible: inspector.backend.canEditPadOutline || inspector.backend.activeTool === "padoutline"
                active: inspector.backend.activeTool === "padoutline"
                text: active ? "完成形状编辑" : "编辑焊盘形状"; glyph: "shapedpad"; outlined: true
                onClicked: { inspector.backend.togglePadOutline(); inspector.focusRequested() }
            }
            RowLayout {
                Layout.fillWidth: true; Layout.bottomMargin: 4
                visible: inspector.backend.canPickPadNet || ["pad", "testpoint"].includes(inspector.backend.activeTool)
                spacing: 4
                ActionButton {
                    objectName: "pickPadNet"
                    Layout.fillWidth: true; Layout.preferredHeight: 26
                    visible: inspector.backend.canPickPadNet
                    text: "拾取网络"; glyph: "select"; outlined: true; inset: 3
                    onClicked: { inspector.backend.beginPadNetPick(); inspector.focusRequested() }
                }
                ActionButton {
                    objectName: "addPadNet"
                    Layout.fillWidth: true; Layout.preferredHeight: 26
                    text: "新建网络"; glyph: "plus"; outlined: true; inset: 3
                    onClicked: inspector.padNetRequested()
                }
            }
            PadLayerTable {
                Layout.fillWidth: true
                layerModel: inspector.backend.padLayerTable
                edit: (target, layer, key, text) => inspector.backend.editPadLayer(target, layer, key, text)
                preview: (target, layer) => inspector.backend.previewPadLayer(target, layer)
            }
            ActionButton {
                objectName: "editTablePlacement"
                visible: inspector.backend.activeTool === "table"
                Layout.fillWidth: true
                text: "表格设置 (Tab)"; glyph: "table"; outlined: true
                onClicked: inspector.tableSetupRequested()
            }
            ActionButton {
                objectName: "editPartShield"
                visible: inspector.backend.activeTool === "part-shield"
                Layout.fillWidth: true
                text: "设置元件屏蔽 (Tab)"; glyph: "shield"; outlined: true
                onClicked: inspector.shieldRequested()
            }
            ActionButton {
                objectName: "toggleSchematicMask"
                visible: !!inspector.backend.maskInfo.id
                Layout.fillWidth: true
                text: inspector.backend.maskInfo.enabled ? "收起屏蔽区域" : "展开屏蔽区域"
                glyph: "mask"; outlined: true
                onClicked: { inspector.backend.toggleMask(); inspector.focusRequested() }
            }
            TableProperties {
                visible: !!inspector.tableTool.info.id
                Layout.fillWidth: true
                tool: inspector.tableTool
            }
            RowLayout {
                Layout.fillWidth: true; Layout.bottomMargin: 4
                visible: !!inspector.signalInfo.id
                spacing: 3
                Caption { text: "关联"; Layout.preferredWidth: 34 }
                ItemDelegate {
                    id: related
                    objectName: "signalChooseLink"
                    Layout.fillWidth: true; Layout.minimumWidth: 44; Layout.preferredHeight: 27
                    padding: 5; focusPolicy: Qt.NoFocus
                    Accessible.name: inspector.signalInfo.path || "选择关联文档"
                    contentItem: Caption { text: inspector.signalInfo.path || "选择文档…"; color: tones.accent; elide: Text.ElideLeft }
                    background: Rectangle { radius: 4; color: related.hovered ? tones.hover : tones.panelTop; border.color: tones.stroke }
                    ToolTip.visible: hovered && !!inspector.signalInfo.path
                    ToolTip.text: inspector.signalInfo.path || ""
                    onClicked: inspector.signalLinkRequested()
                }
                ActionButton {
                    objectName: "signalClearLink"
                    visible: !!inspector.signalInfo.link
                    glyph: "close"; tip: "清除关联"; iconSize: 14; inset: 3
                    Layout.preferredWidth: 22; Layout.preferredHeight: 24
                    onClicked: { inspector.backend.linkGraphic(""); inspector.focusRequested() }
                }
                ActionButton {
                    objectName: "signalJumpLink"
                    visible: !!inspector.signalInfo.link
                    glyph: "next"; tip: "跳转至关联文档"; iconSize: 14; inset: 3
                    Layout.preferredWidth: 22; Layout.preferredHeight: 24; active: true
                    onClicked: { inspector.backend.jumpGraphicLink(); inspector.focusRequested() }
                }
            }
            Repeater {
                model: inspector.backend.fields
                delegate: RowLayout {
                    id: row
                    required property var modelData
                    Layout.fillWidth: true
                    Layout.preferredHeight: 27
                    spacing: 5
                    Caption {
                        Layout.preferredWidth: Math.min(Math.max(0, propertyScroll.availableWidth - 19) * 0.45, 99)
                        text: row.modelData.name
                        visible: row.modelData.kind !== "toggle"
                        ToolTip.visible: pointer.containsMouse && truncated
                        ToolTip.text: text
                        MouseArea { id: pointer; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.NoButton }
                    }
                    CheckBox {
                        id: toggle
                        objectName: "toggle-" + row.modelData.key
                        visible: row.modelData.kind === "toggle"
                        text: row.modelData.name
                        font.pixelSize: 12
                        leftPadding: 0
                        Layout.fillWidth: true
                        checked: row.modelData.value === "True"
                        onClicked: if (!inspector.backend.editField(row.modelData.key, checked ? "true" : "false"))
                            checked = Qt.binding(function() { return row.modelData.value === "True" })
                    }
                    ActionButton {
                        objectName: "keepoutLayerScope"
                        visible: row.modelData.kind === "layers"
                        Layout.fillWidth: true; Layout.preferredHeight: 26
                        text: row.modelData.value.length > 10 ? row.modelData.value.split("、").length + " 个铜层" : row.modelData.value
                        tip: row.modelData.value
                        glyph: "layers"; iconSize: 13; inset: 3
                        outlined: true
                        onClicked: inspector.scopeRequested()
                    }
                    TextField {
                        id: input
                        objectName: "property-" + row.modelData.key
                        Layout.fillWidth: true; Layout.preferredHeight: 26
                        visible: row.modelData.kind === "input" && row.modelData.choices.length === 0
                        text: row.modelData.value
                        placeholderText: row.modelData.placeholder
                        readOnly: row.modelData.readonly
                        color: readOnly ? tones.muted : tones.text
                        selectByMouse: true
                        font.pixelSize: 12
                        topPadding: 2; bottomPadding: 2
                        background: Rectangle { radius: 2; color: input.readOnly ? tones.panelTop : tones.field; border.color: input.activeFocus ? tones.accent : tones.stroke }
                        Keys.onReturnPressed: event => {
                            event.accepted = true
                            if (!readOnly && !inspector.acceptInput(row.modelData.key, text, row.modelData.value))
                                text = Qt.binding(function() { return row.modelData.value })
                        }
                        onEditingFinished: {
                            if (!readOnly && text !== row.modelData.value && !inspector.backend.editField(row.modelData.key, text))
                                text = Qt.binding(function() { return row.modelData.value })
                        }
                    }
                    ComboBox {
                        id: choices
                        objectName: "choice-" + row.modelData.key
                        Layout.fillWidth: true; Layout.preferredHeight: 26
                        visible: row.modelData.choices.length > 0
                        enabled: !row.modelData.readonly
                        model: row.modelData.choices
                        currentIndex: row.modelData.choices.indexOf(row.modelData.value)
                        font.pixelSize: 12
                        background: Rectangle { radius: 2; color: tones.field; border.color: choices.activeFocus ? tones.accent : tones.stroke }
                        indicator: Mark { x: choices.width - 19; y: (choices.height - height) / 2; width: 13; height: 13; glyph: "down"; ink: tones.muted }
                        contentItem: Caption { text: choices.displayText; color: tones.text; leftPadding: 5; rightPadding: 18 }
                        popup.y: choices.height + 1
                        popup.width: Math.max(choices.width, 152)
                        onActivated: index => {
                            const value = textAt(index)
                            currentIndex = Qt.binding(function() { return row.modelData.choices.indexOf(row.modelData.value) })
                            Qt.callLater(inspector.applyChoice, row.modelData.key, value)
                        }
                    }
                }
            }
            SignalTextProperties {
                visible: !!inspector.signalInfo.id
                Layout.fillWidth: true
                backend: inspector.backend
                caption: inspector.signalInfo.caption || ({})
                onEditRequested: inspector.signalTextRequested()
            }
            ActionButton {
                objectName: "crossProbe"
                Layout.fillWidth: true; Layout.topMargin: 5
                text: inspector.backend.probeLabel
                visible: text.length > 0
                glyph: "sync"; outlined: true
                onClicked: { inspector.backend.crossProbe(); inspector.focusRequested() }
            }
            ActionButton {
                objectName: "goParentSheet"
                Layout.fillWidth: true; Layout.topMargin: 4
                visible: inspector.backend.parentSheet !== ""
                text: "返回父图页"
                glyph: "undo"; outlined: true
                onClicked: { inspector.backend.goParent(); inspector.focusRequested() }
            }
            Caption {
                Layout.fillWidth: true; Layout.preferredHeight: 23; Layout.topMargin: 6
                text: "关联标识 · " + inspector.backend.connectorLinks.length
                font.weight: Font.DemiBold
                visible: inspector.backend.selectionTitle.startsWith("跨页连接标识 · ")
            }
            Repeater {
                model: inspector.backend.connectorLinks
                delegate: ItemDelegate {
                    id: linkRow
                    required property var modelData
                    objectName: "connector-link-" + modelData.sheet + "-" + modelData.id
                    Layout.fillWidth: true; Layout.preferredHeight: 27
                    focusPolicy: Qt.NoFocus
                    padding: 4
                    Accessible.name: modelData.title
                    contentItem: Caption { text: linkRow.modelData.title; color: tones.accent }
                    background: Rectangle { color: linkRow.hovered ? tones.hover : tones.panelTop; border.color: tones.faint }
                    onClicked: {
                        inspector.backend.focusObject("connector", modelData.id, modelData.sheet)
                        inspector.focusRequested()
                    }
                }
            }
            Rectangle {
                Layout.fillWidth: true; Layout.preferredHeight: 1; Layout.topMargin: 5
                visible: !inspector.backend.selectionTitle && inspector.backend.activeTool === "select"
                color: tones.faint
            }
            Caption {
                Layout.fillWidth: true; Layout.preferredHeight: 24
                visible: !inspector.backend.selectionTitle && inspector.backend.activeTool === "select"
                text: inspector.backend.mode === "pcb" ? inspector.backend.counts.placements + " 元件  /  " + inspector.backend.counts.tracks + " 走线  /  " + inspector.backend.counts.airwires + " 飞线" :
                    inspector.backend.counts.parts + " 元件  /  " + inspector.backend.counts.nets + " 网络  /  " + inspector.backend.counts.wires + " 导线"
            }
            Item { Layout.preferredHeight: 6 }
        }
    }
}
