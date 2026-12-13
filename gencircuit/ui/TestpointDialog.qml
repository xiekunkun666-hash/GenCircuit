import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

Dialog {
    id: dialog
    objectName: "testpointAutoDialog"
    required property Workbench backend
    signal generated()
    property var netState: ({})
    property string failure: ""
    readonly property bool removing: removeMode.checked
    readonly property var visibleNets: backend.testpointNets.filter(name => name.toLowerCase().includes(filter.text.trim().toLowerCase()))
    readonly property var chosenNets: backend.testpointNets.filter(name => selected(name))
    readonly property int selectedVisible: visibleNets.filter(name => selected(name)).length
    readonly property bool round: shape.currentIndex === 0
    readonly property bool customOpenings: custom.checked && !removing
    width: Math.min(868, parent.width - 36)
    height: Math.min(606, parent.height - 38)
    padding: 16
    modal: true
    title: "自动生成测试点"
    Theme { id: tones }

    function begin() {
        netState = ({})
        filter.clear()
        failure = ""
        open()
    }
    function selected(name) { return netState["$" + name]?.checked ?? true }
    function quantity(name) { return netState["$" + name]?.quantity ?? "1" }
    function changeRows(names, checked, amount) {
        const next = Object.assign({}, netState)
        for (const name of names) {
            next["$" + name] = {checked: checked ?? selected(name), quantity: amount ?? quantity(name)}
        }
        netState = next
        failure = ""
    }
    function apply() {
        const nets = Object.create(null)
        for (const name of chosenNets) nets[name] = removing ? 1 : Number(quantity(name))
        const options = {action: removing ? "remove" : "add", nets: nets,
            layers: onlyTop.checked ? "top" : onlyBottom.checked ? "bottom" : "both"}
        if (!removing) {
            const width = parseFloat(sizeX.text)
            Object.assign(options, {allow_component: allowBody.checked, replace: replaceExisting.checked, ignore_drc: ignoreDrc.checked,
                prefix: prefix.text.trim(), shape: ["circle", "rect", "oval"][shape.currentIndex],
                size: [width, round ? width : parseFloat(sizeY.text)], rotation: parseFloat(rotation.text),
                drill: multilayer.checked ? parseFloat(drill.text) : 0})
            if (shape.currentIndex === 1) options.corner = parseFloat(corner.text)
            if (customOpenings) {
                options.mask = mask.text.trim() ? parseFloat(mask.text) : null
                options.paste = paste.text.trim() ? parseFloat(paste.text) : null
            }
        }
        failure = backend.generateTestpoints(JSON.stringify(options))
        if (!failure) {
            close()
            generated()
        }
    }

    component Caption: Text {
        color: tones.muted
        font.pixelSize: 12
        textFormat: Text.PlainText
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
    component Section: GroupBox {
        id: section
        padding: 12
        topPadding: 23
        background: Rectangle {
            y: 8; width: section.width; height: section.height - 8
            radius: 6; border.color: tones.stroke; color: tones.panel
        }
        label: Caption {
            x: 10; leftPadding: 5; rightPadding: 5
            text: section.title; color: tones.text; font.weight: Font.DemiBold
            Rectangle { anchors.fill: parent; z: -1; color: tones.panel }
        }
    }
    component Field: TextField {
        id: field
        Layout.fillWidth: true
        implicitWidth: 106
        implicitHeight: 29
        selectByMouse: true
        topPadding: 3; bottomPadding: 3
        font.pixelSize: 12
        color: enabled ? tones.text : tones.soft
        background: Rectangle { radius: 4; color: field.enabled ? tones.field : tones.panelTop; border.color: field.activeFocus ? tones.accent : tones.stroke }
    }
    component Option: RadioButton {
        id: radio
        font.pixelSize: 12; padding: 0; spacing: 6; implicitHeight: 27
        indicator: Rectangle {
            x: radio.leftPadding; y: (radio.height - height) / 2
            implicitWidth: 15; implicitHeight: 15; radius: 8
            color: radio.hovered ? tones.hover : tones.panel
            border.color: radio.checked ? tones.accent : tones.accentBorder
            Rectangle { anchors.centerIn: parent; width: 7; height: 7; radius: 4; color: tones.accent; visible: radio.checked }
            opacity: radio.enabled ? 1 : 0.5
        }
    }
    component Tick: CheckBox {
        id: check
        font.pixelSize: 12; padding: 0; spacing: 7; implicitHeight: 26
        indicator: Rectangle {
            x: check.leftPadding; y: (check.height - height) / 2
            implicitWidth: 15; implicitHeight: 15; radius: 3
            color: check.checkState !== Qt.Unchecked ? tones.accent : check.hovered ? tones.hover : tones.panel
            border.color: check.checkState !== Qt.Unchecked ? tones.accent : tones.accentBorder
            Text { anchors.centerIn: parent; text: "✓"; color: "white"; font.pixelSize: 12; visible: check.checkState === Qt.Checked }
            Rectangle { anchors.centerIn: parent; width: 7; height: 2; radius: 1; color: "white"; visible: check.checkState === Qt.PartiallyChecked }
            opacity: check.enabled ? 1 : 0.5
        }
    }
    component Decimal: Field {
        validator: DoubleValidator { locale: "C"; notation: DoubleValidator.StandardNotation; decimals: 6 }
    }

    background: Rectangle { radius: 8; color: tones.panelTop; border.color: tones.stroke }
    header: Item {
        implicitHeight: 41
        Rectangle { anchors.fill: parent; anchors.margins: 1; radius: 7; color: tones.title }
        RowLayout {
            anchors.fill: parent; anchors.leftMargin: 15; anchors.rightMargin: 9; spacing: 8
            Mark { glyph: "pad"; ink: tones.accent; Layout.preferredWidth: 17; Layout.preferredHeight: 17 }
            Caption { text: dialog.title; Layout.fillWidth: true; color: tones.text; font.weight: Font.DemiBold; font.pixelSize: 14 }
            ActionButton { glyph: "close"; tip: "关闭"; onClicked: dialog.close() }
        }
    }
    contentItem: RowLayout {
        spacing: 14
        ScrollView {
            id: left
            Layout.preferredWidth: 402
            Layout.fillWidth: true; Layout.fillHeight: true
            Layout.minimumWidth: 334
            contentWidth: availableWidth
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
            clip: true
            ColumnLayout {
                width: left.availableWidth
                spacing: 10
                Section {
                    title: "选项"
                    Layout.fillWidth: true
                    GridLayout {
                        anchors.fill: parent
                        columns: 2; rowSpacing: 2; columnSpacing: 13
                        ButtonGroup { id: operations }
                        ButtonGroup { id: sides }
                        Caption { text: "操作类型" }
                        RowLayout {
                            Layout.fillWidth: true; spacing: 14
                            Option { objectName: "testpointAddMode"; text: "新增"; checked: true; ButtonGroup.group: operations }
                            Option { id: removeMode; objectName: "testpointRemoveMode"; text: "移除"; ButtonGroup.group: operations }
                        }
                        Caption { text: "图层" }
                        RowLayout {
                            Layout.fillWidth: true; spacing: 11
                            Option { objectName: "testpointBoth"; text: "全部"; checked: true; ButtonGroup.group: sides }
                            Option { id: onlyTop; objectName: "testpointTop"; text: "仅顶层"; ButtonGroup.group: sides }
                            Option { id: onlyBottom; objectName: "testpointBottom"; text: "仅底层"; ButtonGroup.group: sides }
                        }
                        Tick { id: allowBody; objectName: "testpointAllowBody"; Layout.columnSpan: 2; text: "允许在元件内"; enabled: !dialog.removing }
                        Tick { id: replaceExisting; objectName: "testpointReplace"; Layout.columnSpan: 2; text: "移除已有测试点重新生成"; enabled: !dialog.removing }
                        Tick { id: ignoreDrc; objectName: "testpointIgnoreDrc"; Layout.columnSpan: 2; text: "忽略 DRC"; enabled: !dialog.removing }
                    }
                }
                Section {
                    title: "测试点属性"
                    Layout.fillWidth: true
                    enabled: !dialog.removing
                    GridLayout {
                        anchors.fill: parent
                        columns: 2; rowSpacing: 5; columnSpacing: 12
                        ButtonGroup { id: construction }
                        ButtonGroup { id: openings }
                        RowLayout {
                            Layout.columnSpan: 2; spacing: 14
                            Option { objectName: "testpointSingleLayer"; text: "单层"; checked: true; ButtonGroup.group: construction }
                            Option { id: multilayer; objectName: "testpointMultiLayer"; text: "多层"; ButtonGroup.group: construction }
                        }
                        Caption { text: "编号前缀" }
                        Field { id: prefix; objectName: "testpointPrefix"; text: "TP"; maximumLength: 20; Accessible.name: "测试点编号前缀" }
                        Caption { text: "形状" }
                        ComboBox { id: shape; objectName: "testpointShape"; Layout.fillWidth: true; font.pixelSize: 12; model: ["圆形", "矩形", "长圆形"] }
                        Caption { text: dialog.round ? "直径 (mm)" : "宽度 (mm)" }
                        Decimal { id: sizeX; objectName: "testpointSizeX"; text: "0.61"; Accessible.name: dialog.round ? "直径 (mm)" : "宽度 (mm)" }
                        Caption { text: "高度 (mm)"; visible: !dialog.round }
                        Decimal { id: sizeY; objectName: "testpointSizeY"; text: "0.61"; visible: !dialog.round; Accessible.name: "高度 (mm)" }
                        Caption { text: "圆角 (%)"; visible: shape.currentIndex === 1 }
                        Decimal { id: corner; objectName: "testpointCorner"; text: "0"; visible: shape.currentIndex === 1; Accessible.name: "圆角 (%)" }
                        Caption { text: "孔径 (mm)"; visible: multilayer.checked }
                        Decimal { id: drill; objectName: "testpointDrill"; text: "0.3"; visible: multilayer.checked; Accessible.name: "孔径 (mm)" }
                        Caption { text: "旋转角度 (°)" }
                        Decimal { id: rotation; objectName: "testpointRotation"; text: "0"; Accessible.name: "旋转角度 (°)" }
                        Caption { text: "阻焊 / 助焊扩展" }
                        RowLayout {
                            spacing: 12
                            Option { text: "跟随规则"; checked: true; ButtonGroup.group: openings }
                            Option { id: custom; objectName: "testpointCustomOpenings"; text: "自定义"; ButtonGroup.group: openings }
                        }
                        Caption { text: "阻焊 (mm)"; visible: dialog.customOpenings }
                        Decimal { id: mask; objectName: "testpointMask"; visible: dialog.customOpenings; placeholderText: "+0.05"; Accessible.name: "阻焊扩展 (mm)" }
                        Caption { text: "助焊 (mm)"; visible: dialog.customOpenings }
                        Decimal { id: paste; objectName: "testpointPaste"; visible: dialog.customOpenings; placeholderText: "默认无锡膏"; Accessible.name: "助焊扩展 (mm)" }
                    }
                }
            }
        }
        Section {
            title: "范围"
            Layout.alignment: Qt.AlignTop
            Layout.preferredWidth: 378
            Layout.fillWidth: true; Layout.fillHeight: true
            ColumnLayout {
                anchors.fill: parent
                spacing: 7
                RowLayout {
                    Layout.fillWidth: true
                    Field { id: filter; objectName: "testpointFilter"; placeholderText: "过滤网络"; Accessible.name: "过滤网络" }
                    SpinBox {
                        id: defaultCount
                        objectName: "testpointBatchCount"
                        Layout.preferredWidth: 82
                        Layout.preferredHeight: 29
                        font.pixelSize: 12
                        from: 1; to: dialog.backend.testpointLimits.perNet
                        editable: true; enabled: !dialog.removing
                        Accessible.name: "批量设置数量"
                    }
                    ActionButton {
                        objectName: "testpointSetCount"
                        text: "设置数量"; outlined: true
                        enabled: !dialog.removing && dialog.selectedVisible > 0
                        onClicked: {
                            const amount = defaultCount.valueFromText(defaultCount.contentItem.text, defaultCount.locale)
                            if (amount >= defaultCount.from && amount <= defaultCount.to) {
                                defaultCount.value = amount
                                dialog.changeRows(dialog.visibleNets.filter(name => dialog.selected(name)), undefined, String(amount))
                            }
                        }
                    }
                }
                Rectangle {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    radius: 5
                    color: tones.panel
                    border.color: tones.stroke
                    clip: true
                    ColumnLayout {
                        anchors.fill: parent; anchors.margins: 1; spacing: 0
                        Rectangle {
                            Layout.fillWidth: true; Layout.preferredHeight: 32
                            color: tones.title
                            RowLayout {
                                anchors.fill: parent; anchors.leftMargin: 9; anchors.rightMargin: 15; spacing: 7
                                Tick {
                                    objectName: "testpointSelectAll"
                                    tristate: true
                                    enabled: dialog.visibleNets.length > 0
                                    checkState: !dialog.selectedVisible ? Qt.Unchecked : dialog.selectedVisible === dialog.visibleNets.length ? Qt.Checked : Qt.PartiallyChecked
                                    nextCheckState: function() { return dialog.selectedVisible === dialog.visibleNets.length ? Qt.Unchecked : Qt.Checked }
                                    onClicked: dialog.changeRows(dialog.visibleNets, checkState === Qt.Checked, undefined)
                                    Accessible.name: "全选过滤后的网络"
                                }
                                Caption { text: "网络"; color: tones.text; font.weight: Font.DemiBold; Layout.fillWidth: true }
                                Caption { text: "要求数量"; color: tones.text; font.weight: Font.DemiBold; Layout.preferredWidth: 82 }
                            }
                        }
                        ListView {
                            id: netList
                            objectName: "testpointNetList"
                            Layout.fillWidth: true; Layout.fillHeight: true
                            model: dialog.visibleNets
                            clip: true
                            reuseItems: true
                            ScrollBar.vertical: ScrollBar {}
                            Caption {
                                anchors.centerIn: parent
                                visible: !netList.count
                                text: dialog.backend.testpointNets.length ? "没有匹配的网络" : "请先导入或创建 PCB 网络"
                            }
                            delegate: Rectangle {
                                id: row
                                required property int index
                                required property string modelData
                                width: netList.width; height: 33
                                color: index % 2 ? tones.panelTop : tones.panel
                                RowLayout {
                                    anchors.fill: parent; anchors.leftMargin: 9; anchors.rightMargin: 15; spacing: 7
                                    Tick {
                                        objectName: "testpointNet-" + row.modelData
                                        checked: dialog.selected(row.modelData)
                                        onClicked: dialog.changeRows([row.modelData], checked, undefined)
                                        Accessible.name: row.modelData
                                    }
                                    Caption { Layout.fillWidth: true; text: row.modelData; color: tones.text }
                                    Field {
                                        objectName: "testpointQuantity-" + row.modelData
                                        Layout.fillWidth: false; Layout.preferredWidth: 82
                                        implicitHeight: 25; horizontalAlignment: TextInput.AlignHCenter
                                        enabled: !dialog.removing && dialog.selected(row.modelData)
                                        text: dialog.removing ? "全部" : dialog.quantity(row.modelData)
                                        validator: IntValidator { bottom: 1; top: dialog.backend.testpointLimits.perNet }
                                        onTextEdited: dialog.changeRows([row.modelData], undefined, text)
                                        Accessible.name: row.modelData + " 要求数量"
                                    }
                                }
                                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: tones.faint }
                            }
                        }
                    }
                }
                Caption {
                    Layout.fillWidth: true
                    text: "已选 " + dialog.chosenNets.length + " / " + dialog.backend.testpointNets.length + " 个网络"
                    color: tones.accent
                }
            }
        }
    }
    footer: RowLayout {
        spacing: 7
        Caption {
            Layout.fillWidth: true; Layout.leftMargin: 16
            color: dialog.failure ? tones.error : ignoreDrc.checked && !dialog.removing ? tones.warning : tones.muted
            text: dialog.failure || (dialog.removing ? "移除所选网络在指定面的测试点。" : ignoreDrc.checked ?
                "已忽略间距和禁区规则，生成后请检查短路。" : "已有测试点计入数量；优先沿同网铜箔放置。")
            ToolTip.visible: truncated && tipArea.containsMouse
            ToolTip.text: text
            MouseArea { id: tipArea; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.NoButton }
        }
        ActionButton { objectName: "testpointGenerate"; text: "自动生成"; solid: true; inset: 16; enabled: dialog.chosenNets.length > 0; onClicked: dialog.apply() }
        ActionButton { text: "取消"; outlined: true; inset: 16; onClicked: dialog.close() }
        Item { Layout.preferredWidth: 12 }
    }
}
