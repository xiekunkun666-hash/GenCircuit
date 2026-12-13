import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: form
    property var style: ({})
    property var applyStyle: null
    property string prefix: ""
    property bool wide: false
    readonly property var horizontal: ["left", "center", "right"]
    readonly property var vertical: ["top", "middle", "bottom"]
    spacing: 5
    Theme { id: tones }

    function collect() {
        return {border: borderField.editorText, fill: fillField.editorText || null, line_width: Number(strokeField.editorText),
            text_color: textColorField.editorText, font: fontField.editorText, size: Number(sizeField.editorText),
            line_spacing: Number(spacingField.editorText), bold: boldButton.active, italic: italicButton.active,
            underline: underlineButton.active, horizontal: horizontal[horizontalAlign.currentIndex], vertical: vertical[verticalAlign.currentIndex],
            borders: style.borders}
    }
    function reset() {
        for (const input of [borderField, fillField, strokeField, textColorField, fontField, sizeField, spacingField]) input.reset()
        horizontalAlign.rebind(); verticalAlign.rebind()
        for (const button of [boldButton, italicButton, underlineButton]) button.rebind()
    }

    component Heading: Rectangle {
        property string title: ""
        Layout.fillWidth: true; Layout.preferredHeight: 24; Layout.topMargin: 2
        radius: 4; color: tones.title
        Label { anchors.left: parent.left; anchors.leftMargin: 7; anchors.verticalCenter: parent.verticalCenter
            text: parent.title; font.pixelSize: 12; font.weight: Font.DemiBold; color: tones.text }
    }
    component StyleField: TableValueField {
        id: setting
        required property string styleKey
        Layout.fillWidth: true
        fieldName: form.prefix + styleKey
        value: form.style[styleKey]
        applyValue: form.applyStyle ? (value => form.applyStyle(setting.styleKey, value)) : null
    }
    component Choice: RowLayout {
        id: align
        required property string key
        required property string caption
        required property var keys
        required property var labels
        property alias currentIndex: picker.currentIndex
        Layout.fillWidth: true; spacing: 7
        function rebind() { picker.currentIndex = Qt.binding(() => Math.max(0, align.keys.indexOf(form.style[align.key]))) }
        Label {
            text: align.caption; elide: Text.ElideRight; color: tones.muted; font.pixelSize: 12
            Layout.minimumWidth: 36; Layout.preferredWidth: 72
        }
        ComboBox {
            id: picker
            objectName: form.prefix + align.key
            Accessible.name: align.caption
            Layout.fillWidth: true; Layout.preferredHeight: 27; Layout.minimumWidth: 30
            font.pixelSize: 12; model: align.labels
            currentIndex: Math.max(0, align.keys.indexOf(form.style[align.key]))
            background: Rectangle { radius: 4; color: tones.field; border.color: picker.activeFocus ? tones.accent : tones.stroke }
            onActivated: index => {
                if (form.applyStyle) {
                    form.applyStyle(align.key, align.keys[index])
                    align.rebind()
                }
            }
        }
    }
    component StyleToggle: ActionButton {
        id: toggle
        required property string key
        objectName: form.prefix + key
        outlined: true; inset: 3; Layout.fillWidth: true; Layout.preferredHeight: 25
        active: form.style[key] === true
        function rebind() { active = Qt.binding(() => form.style[key] === true) }
        onClicked: {
            if (form.applyStyle) form.applyStyle(key, !active)
            else active = !active
        }
    }

    Heading { title: "单元格样式" }
    GridLayout {
        columns: form.wide ? 2 : 1; columnSpacing: 15; rowSpacing: 5; Layout.fillWidth: true
        StyleField { id: borderField; caption: "边框色"; styleKey: "border"; swatch: true }
        StyleField { id: fillField; caption: "填充色"; styleKey: "fill"; swatch: true; placeholder: "透明" }
        StyleField { id: strokeField; caption: "边框线宽"; styleKey: "line_width" }
    }
    Heading { title: "文字样式" }
    GridLayout {
        columns: form.wide ? 2 : 1; columnSpacing: 15; rowSpacing: 5; Layout.fillWidth: true
        StyleField { id: textColorField; caption: "文字颜色"; styleKey: "text_color"; swatch: true }
        StyleField { id: fontField; caption: "字体"; styleKey: "font"; placeholder: "系统默认" }
        StyleField { id: sizeField; caption: "字高"; styleKey: "size" }
        StyleField { id: spacingField; caption: "行距倍率"; styleKey: "line_spacing" }
        Choice { id: horizontalAlign; key: "horizontal"; caption: "水平对齐"; keys: form.horizontal; labels: ["左对齐", "居中", "右对齐"] }
        Choice { id: verticalAlign; key: "vertical"; caption: "垂直对齐"; keys: form.vertical; labels: ["顶端", "居中", "底端"] }
    }
    RowLayout {
        Layout.fillWidth: true; spacing: 4
        StyleToggle { id: boldButton; key: "bold"; text: "粗体" }
        StyleToggle { id: italicButton; key: "italic"; text: "斜体" }
        StyleToggle { id: underlineButton; key: "underline"; text: "下划线" }
    }
}
