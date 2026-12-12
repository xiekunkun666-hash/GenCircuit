import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

ScrollView {
    id: inspector
    required property BoardPreview preview
    required property Workbench backend
    required property Theme theme
    contentWidth: availableWidth
    clip: true
    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
    readonly property var boardColors: [{text: "蓝色", value: "#16579d"}, {text: "黑色", value: "#222736"},
        {text: "红色", value: "#8f2936"}, {text: "白色", value: "#d1ced0"},
        {text: "黄色", value: "#9a751b"}, {text: "紫色", value: "#602e81"}]

    component Caption: Label { font.pixelSize: 12; color: inspector.theme.text }
    component Heading: Rectangle {
        property string text
        color: inspector.theme.title
        Layout.fillWidth: true; implicitHeight: 27
        Caption { x: 9; anchors.verticalCenter: parent.verticalCenter; text: parent.text; font.weight: Font.DemiBold }
    }
    ColumnLayout {
        width: inspector.availableWidth
        spacing: 4
        Heading { text: "属性" }
        GridLayout {
            Layout.leftMargin: 9; Layout.rightMargin: 9; Layout.fillWidth: true
            columns: 2; rowSpacing: 7; columnSpacing: 7
            Caption { text: "板面"; visible: !inspector.preview.in3D }
            ComboBox {
                objectName: "previewSideChoice"
                visible: !inspector.preview.in3D
                Layout.fillWidth: true
                model: ["顶面", "底面"]
                currentIndex: inspector.preview.side === "top" ? 0 : 1
                Accessible.name: "板面"
                onActivated: index => { inspector.preview.side = index ? "bottom" : "top"; inspector.preview.focusView() }
            }
            Caption { text: "背景颜色" }
            RowLayout {
                Layout.fillWidth: true
                Rectangle { width: 13; height: 13; color: inspector.preview.backgroundColor; border.color: inspector.theme.stroke }
                TextField {
                    objectName: "previewBackground"
                    text: inspector.preview.backgroundColor
                    Layout.fillWidth: true; Layout.minimumWidth: 35
                    selectByMouse: true; maximumLength: 7
                    Accessible.name: "背景颜色 (十六进制)"
                    validator: RegularExpressionValidator { regularExpression: /^#[0-9a-fA-F]{6}$/ }
                    onEditingFinished: {
                        if (acceptableInput) inspector.preview.backgroundColor = text.toLowerCase()
                        else text = inspector.preview.backgroundColor
                    }
                }
            }
            Caption { text: "板子颜色" }
            ComboBox {
                objectName: "previewBoardColor"
                Layout.fillWidth: true
                model: inspector.boardColors
                textRole: "text"
                currentIndex: Math.max(0, inspector.boardColors.findIndex(entry => entry.value === inspector.preview.boardColor))
                Accessible.name: "板子颜色"
                onActivated: index => { inspector.preview.boardColor = inspector.boardColors[index].value; inspector.preview.focusView() }
            }
            Caption { text: "焊盘喷镀" }
            ComboBox {
                objectName: "previewFinish"
                Layout.fillWidth: true
                model: ["金色", "银色"]
                currentIndex: inspector.preview.finish === "gold" ? 0 : 1
                Accessible.name: "焊盘喷镀"
                onActivated: index => { inspector.preview.finish = index ? "silver" : "gold"; inspector.preview.focusView() }
            }
            Caption { text: "丝印" }
            ComboBox {
                objectName: "previewSilk"
                Layout.fillWidth: true
                model: ["可见", "隐藏"]
                currentIndex: inspector.preview.silkVisible ? 0 : 1
                Accessible.name: "丝印"
                onActivated: index => { inspector.preview.silkVisible = index === 0; inspector.preview.focusView() }
            }
        }
        Heading { visible: inspector.preview.in3D; text: "层堆叠" }
        GridLayout {
            visible: inspector.preview.in3D
            Layout.leftMargin: 9; Layout.rightMargin: 9; Layout.fillWidth: true
            columns: 3; rowSpacing: 7; columnSpacing: 7
            Caption { text: "层发散" }
            TextField {
                objectName: "previewLayerGap"
                Layout.fillWidth: true; Layout.minimumWidth: 35
                text: inspector.preview.layerGap.toString()
                selectByMouse: true
                Accessible.name: "层发散 (毫米)"
                validator: DoubleValidator { bottom: 0; top: 20; decimals: 2; notation: DoubleValidator.StandardNotation; locale: "C" }
                onEditingFinished: {
                    if (acceptableInput && text.length) inspector.preview.layerGap = Number(text)
                    else text = inspector.preview.layerGap.toString()
                }
            }
            Caption { text: "mm" }
            Caption { text: "板厚" }
            Caption { text: inspector.backend.stackInfo.thickness; color: inspector.theme.muted }
            Caption { text: "mm" }
        }
        ColumnLayout {
            visible: inspector.preview.in3D
            Layout.fillWidth: true
            spacing: 0
            Repeater {
                model: inspector.preview.in3D ? inspector.backend.stackInfo.rows : []
                delegate: Rectangle {
                    required property int index
                    required property var modelData
                    implicitHeight: 23
                    Layout.fillWidth: true
                    color: index % 2 ? inspector.theme.panelTop : inspector.theme.panel
                    RowLayout {
                        anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8
                        Rectangle { width: 7; height: 7; color: modelData.color }
                        Caption { text: modelData.name; Layout.fillWidth: true; elide: Text.ElideRight }
                        Caption { text: modelData.value; color: inspector.theme.muted }
                    }
                }
            }
        }
        Label {
            visible: inspector.preview.in3D
            Layout.fillWidth: true; Layout.margins: 9
            text: "预览板材、铜层和丝印，暂不显示元件外壳。"
            wrapMode: Text.Wrap; font.pixelSize: 11; color: inspector.theme.muted
        }
    }
}
