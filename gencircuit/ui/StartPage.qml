import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

ScrollView {
    id: home
    required property Workbench backend
    required property Theme theme
    signal createRequested()
    signal openRequested()
    signal sampleRequested()
    signal resumeRequested()
    signal libraryRequested(string kind)
    signal shortcutsRequested()
    signal recentRequested(string path)
    signal clearRequested()
    readonly property real sideWidth: width > 900 ? 198 : 142
    clip: true
    contentWidth: availableWidth
    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
    background: Rectangle { color: home.theme.app }

    component Card: Rectangle {
        color: home.theme.panel; radius: 4; border.color: home.theme.stroke
    }
    component Heading: Label {
        color: home.theme.text; font.pixelSize: 13; font.weight: Font.DemiBold
    }
    component Tile: Button {
        id: tile
        property string glyph
        property color ink: home.theme.accent
        implicitWidth: 79; implicitHeight: 64
        padding: 0
        hoverEnabled: true
        background: Rectangle {
            radius: 3; color: tile.hovered ? home.theme.selected : home.theme.panelTop
            border.color: tile.hovered ? home.theme.accentBorder : home.theme.faint
        }
        contentItem: Column {
            spacing: 3
            Mark { glyph: tile.glyph; width: 27; height: 27; ink: tile.ink; anchors.horizontalCenter: parent.horizontalCenter }
            Label { text: tile.text; color: home.theme.text; anchors.horizontalCenter: parent.horizontalCenter; font.pixelSize: 11 }
        }
        topPadding: 8
    }

    ColumnLayout {
        width: home.availableWidth
        spacing: 8
        RowLayout {
            Layout.fillWidth: true; Layout.topMargin: 10; Layout.leftMargin: 10; Layout.rightMargin: 10
            Layout.preferredHeight: home.width > 900 ? 224 : 166
            spacing: 8
            Rectangle {
                objectName: "homeBanner"
                Layout.fillWidth: true; Layout.fillHeight: true; Layout.minimumWidth: 200; radius: 5; clip: true
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: "#183d89" }
                    GradientStop { position: 1; color: "#287ae2" }
                }
                Mark {
                    glyph: "pcb"; width: Math.min(parent.width * 0.45, parent.height * 1.25); height: width
                    anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter
                    ink: "#a4d7ff"; opacity: 0.35; rotation: -12
                }
                Column {
                    anchors.left: parent.left; anchors.leftMargin: 21; anchors.verticalCenter: parent.verticalCenter
                    width: parent.width - 32; spacing: 8
                    Label { text: "GenCircuit  ·  本地设计工作区"; color: "#cce3ff"; font.pixelSize: 12 }
                    Label { text: "从原理图到 PCB"; color: "white"; font.pixelSize: home.width > 900 ? 34 : 28; font.weight: Font.DemiBold }
                    Label { text: "画原理图、布线、预览和导出制板文件"; color: "#deecff"; font.pixelSize: 13; width: parent.width; elide: Text.ElideRight }
                }
            }
            ColumnLayout {
                Layout.preferredWidth: home.sideWidth; Layout.maximumWidth: home.sideWidth; Layout.fillHeight: true
                spacing: 8
                Tile { objectName: "homeOpenSample"; text: "打开 LED 示例"; glyph: "pcb"; Layout.fillWidth: true; Layout.fillHeight: true; onClicked: home.sampleRequested() }
                Tile { objectName: "homeShortcutCard"; text: "键盘快捷键"; glyph: "terminal"; Layout.fillWidth: true; Layout.fillHeight: true; onClicked: home.shortcutsRequested() }
            }
        }
        RowLayout {
            Layout.fillWidth: true; Layout.leftMargin: 10; Layout.rightMargin: 10; Layout.bottomMargin: 10
            spacing: 8
            ColumnLayout {
                Layout.fillWidth: true; spacing: 8
                RowLayout {
                    Layout.fillWidth: true; spacing: 8
                    Card {
                        objectName: "homeQuick"
                        Layout.fillWidth: true; Layout.fillHeight: true
                        implicitHeight: quickColumn.implicitHeight + 20
                        ColumnLayout {
                            id: quickColumn
                            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 9
                            spacing: 6
                            Heading { text: "快速开始" }
                            GridLayout {
                                Layout.alignment: Qt.AlignLeft; columns: home.width > 900 ? 5 : 3; columnSpacing: 4; rowSpacing: 4
                                Tile { objectName: "homeNewProject"; text: "新建工程"; glyph: "new"; onClicked: home.createRequested() }
                                Tile { objectName: "homeOpenProject"; text: "打开工程"; glyph: "open"; onClicked: home.openRequested() }
                                Tile { objectName: "homeCreateDevice"; text: "新建器件"; glyph: "part"; onClicked: home.libraryRequested("device") }
                                Tile { objectName: "homeCreateSymbol"; text: "新建符号"; glyph: "schematic"; onClicked: home.libraryRequested("symbol") }
                                Tile { objectName: "homeCreateFootprint"; text: "新建封装"; glyph: "pcb"; onClicked: home.libraryRequested("footprint") }
                            }
                        }
                    }
                    Card {
                        Layout.preferredWidth: home.width > 900 ? 226 : 133; Layout.fillHeight: true
                        ColumnLayout {
                            anchors.fill: parent; anchors.margins: 9; spacing: 4
                            Heading { text: "更多" }
                            ActionButton { objectName: "homeResume"; text: "返回编辑"; glyph: "schematic"; outlined: true; Layout.fillWidth: true; enabled: home.backend.hasProject; onClicked: home.resumeRequested() }
                            ActionButton { text: "清除最近记录"; glyph: "close"; outlined: true; Layout.fillWidth: true; enabled: home.backend.recentProjects.length > 0; onClicked: home.clearRequested() }
                            Item { Layout.fillHeight: true }
                        }
                    }
                }
                Card {
                    objectName: "homeRecentDesigns"
                    Layout.fillWidth: true
                    implicitHeight: 65 + Math.max(home.width > 900 ? 162 : 77, Math.min(262, home.backend.recentProjects.length * 25))
                    ColumnLayout {
                        anchors.fill: parent; anchors.margins: 8; spacing: 4
                        RowLayout {
                            Layout.fillWidth: true
                            Heading { text: "最近设计" }
                            Label { text: "工程"; color: home.theme.accent; font.pixelSize: 12; Layout.leftMargin: 7 }
                            Item { Layout.fillWidth: true }
                        }
                        Rectangle {
                            Layout.fillWidth: true; implicitHeight: 23; color: home.theme.title
                            RowLayout {
                                anchors.fill: parent; anchors.leftMargin: 5; anchors.rightMargin: 5
                                Label { text: "序号"; Layout.preferredWidth: 29; font.pixelSize: 11 }
                                Label { text: "名称"; Layout.preferredWidth: 140; Layout.fillWidth: true; font.pixelSize: 11 }
                                Label { text: "路径"; Layout.preferredWidth: 210; Layout.fillWidth: true; font.pixelSize: 11 }
                                Label { text: "打开时间"; Layout.preferredWidth: 98; font.pixelSize: 11 }
                            }
                        }
                        ListView {
                            id: recent
                            objectName: "homeRecentList"
                            Layout.fillWidth: true; Layout.fillHeight: true; clip: true
                            ScrollBar.vertical: ScrollBar {}
                            model: home.backend.recentProjects
                            keyNavigationEnabled: true
                            Keys.onReturnPressed: if (currentIndex >= 0) home.recentRequested(model[currentIndex].path)
                            delegate: ItemDelegate {
                                id: item
                                required property int index
                                required property var modelData
                                objectName: "recentDesign-" + index
                                width: ListView.view.width; height: 25; padding: 0
                                onClicked: { recent.currentIndex = index; recent.forceActiveFocus() }
                                onDoubleClicked: home.recentRequested(modelData.path)
                                ToolTip.visible: hovered
                                ToolTip.delay: 500
                                ToolTip.text: modelData.path
                                contentItem: RowLayout {
                                    anchors.leftMargin: 5; anchors.rightMargin: 5
                                    Label { text: item.index + 1; Layout.preferredWidth: 29; font.pixelSize: 11 }
                                    Label { text: item.modelData.name; Layout.preferredWidth: 140; Layout.fillWidth: true; color: home.theme.accent; elide: Text.ElideRight; textFormat: Text.PlainText; font.pixelSize: 11 }
                                    Label { text: item.modelData.path; Layout.preferredWidth: 210; Layout.fillWidth: true; color: home.theme.muted; elide: Text.ElideMiddle; textFormat: Text.PlainText; font.pixelSize: 11 }
                                    Label { text: item.modelData.opened; Layout.preferredWidth: 98; color: home.theme.muted; font.pixelSize: 11; textFormat: Text.PlainText }
                                }
                                background: Rectangle { color: recent.currentIndex === item.index ? home.theme.selected : item.hovered ? home.theme.hover : item.index % 2 ? home.theme.panelTop : home.theme.panel }
                                TapHandler {
                                    acceptedButtons: Qt.RightButton
                                    onTapped: {
                                        recentActions.path = item.modelData.path
                                        recentActions.popup(item, point.position.x, point.position.y)
                                    }
                                }
                            }
                            Label { anchors.centerIn: parent; visible: !recent.count; text: "打开或保存工程后，会在这里显示。"; color: home.theme.soft; font.pixelSize: 12 }
                        }
                    }
                }
            }
            Card {
                Layout.preferredWidth: home.sideWidth; Layout.fillHeight: true
                ColumnLayout {
                    anchors.fill: parent; anchors.margins: 10; spacing: 9
                    Heading { text: "消息" }
                    Label { Layout.fillWidth: true; text: home.backend.statusText; textFormat: Text.PlainText; wrapMode: Text.Wrap; color: home.backend.statusError ? home.theme.error : home.theme.accent; font.pixelSize: 12 }
                    Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: home.theme.faint }
                    Label { Layout.fillWidth: true; text: "双击最近工程即可打开。工作时可用上方页签在开始页和编辑器之间切换。"; color: home.theme.muted; wrapMode: Text.Wrap; font.pixelSize: 12 }
                    Item { Layout.fillHeight: true }
                }
            }
        }
    }
    Menu {
        id: recentActions
        property string path: ""
        MenuItem { text: "打开工程"; onTriggered: home.recentRequested(recentActions.path) }
        MenuItem { text: "从最近记录移除"; onTriggered: { const target = recentActions.path; Qt.callLater(() => home.backend.removeRecentProject(target)) } }
    }
}
