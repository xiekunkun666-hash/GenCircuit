import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

ColumnLayout {
    id: library
    required property Workbench backend
    signal importRequested()
    signal placeRequested(string path)
    property string selectedPath: ""
    readonly property bool wide: width >= 665
    readonly property var matches: backend.reuseModules.filter(row => (row.name + " " + row.path + " " + row.ports.map(port => port.name).join(" "))
        .toLowerCase().includes(search.text.trim().toLowerCase()))
    readonly property var selected: matches.find(row => row.path === selectedPath) || matches[0] || null
    spacing: 0
    Theme { id: tones }

    component Caption: Text {
        color: tones.text; font.pixelSize: 12
        elide: Text.ElideRight; textFormat: Text.PlainText; verticalAlignment: Text.AlignVCenter
    }
    component FeatureRow: Item {
        id: cells
        required property string name
        required property string components
        required property string layoutText
        readonly property int countWidth: width >= 350 ? 112 : 0
        readonly property int templateWidth: width >= 250 ? 97 : 74
        Caption { anchors.left: parent.left; anchors.verticalCenter: parent.verticalCenter; width: Math.max(0, parent.width - cells.countWidth - cells.templateWidth - 4); text: cells.name; leftPadding: 8 }
        Caption { anchors.right: badge.left; anchors.verticalCenter: parent.verticalCenter; visible: cells.countWidth > 0; width: cells.countWidth; text: cells.components; color: tones.muted }
        Caption { id: badge; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; width: cells.templateWidth; text: cells.layoutText; color: tones.accent }
    }

    RowLayout {
        Layout.fillWidth: true; Layout.preferredHeight: 37
        Layout.leftMargin: 8; Layout.rightMargin: 8; spacing: 6
        TextField {
            id: search
            objectName: "moduleLibrarySearch"
            Layout.fillWidth: true; Layout.preferredHeight: 27
            leftPadding: 27; topPadding: 2; bottomPadding: 2
            font.pixelSize: 12; placeholderText: "搜索模块或端口"; selectByMouse: true
            background: Rectangle {
                radius: 4; color: tones.field; border.color: search.activeFocus ? tones.accent : tones.stroke
                Mark { x: 7; anchors.verticalCenter: parent.verticalCenter; width: 14; height: 14; glyph: "search"; ink: tones.soft }
            }
            onAccepted: if (library.selected) library.placeRequested(library.selected.path)
        }
        Caption { visible: library.wide; text: library.matches.length + " 项"; color: tones.soft; rightPadding: 4 }
        ActionButton { objectName: "importReuseModule"; text: "导入…"; glyph: "open"; outlined: true; onClicked: library.importRequested() }
        ActionButton {
            objectName: "removeReuseModule"; text: "移出"; tip: "从列表移出，保留文件"; outlined: true
            enabled: library.selected !== null; onClicked: library.backend.removeModule(library.selected.path)
        }
        ActionButton {
            objectName: "placeReuseModule"; text: "放置"; glyph: "block"; primary: true
            enabled: library.backend.hasProject && library.selected !== null
            onClicked: library.placeRequested(library.selected.path)
        }
    }
    Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: tones.stroke }
    Item {
        id: body
        Layout.fillWidth: true; Layout.fillHeight: true
        readonly property int detailsWidth: library.wide ? 247 : 0
        ColumnLayout {
            id: records
            width: Math.max(0, body.width - body.detailsWidth); height: body.height; spacing: 0
            Rectangle {
                Layout.fillWidth: true; Layout.preferredHeight: 26; color: tones.title
                FeatureRow { anchors.fill: parent; name: "复用模块"; components: "图页 / 元件"; layoutText: "PCB 模板" }
            }
            ListView {
                id: entries
                objectName: "moduleLibraryRows"
                Layout.fillWidth: true; Layout.fillHeight: true; clip: true
                model: library.matches
                ScrollBar.vertical: ScrollBar {}
                Caption {
                    anchors.centerIn: parent; width: Math.max(0, parent.width - 18); horizontalAlignment: Text.AlignHCenter
                    visible: entries.count === 0; color: tones.muted
                    text: search.text ? "没有匹配的模块" : "导入 .gcm，或从「文件 → 另存为」建立本地模块"
                }
                delegate: ItemDelegate {
                    id: row
                    required property int index
                    required property var modelData
                    objectName: "reuseModule-" + index
                    width: ListView.view.width; height: 30; padding: 0
                    focusPolicy: Qt.NoFocus
                    Accessible.name: modelData.name
                    ToolTip.visible: row.hovered; ToolTip.delay: 650; ToolTip.text: modelData.path
                    background: Rectangle {
                        color: library.selected?.path === row.modelData.path ? tones.selected : row.hovered ? tones.hover : row.index % 2 ? tones.panelTop : tones.panel
                        Rectangle { width: 2; height: parent.height; color: tones.accent; visible: library.selected?.path === row.modelData.path }
                    }
                    contentItem: FeatureRow {
                        name: row.modelData.name
                        components: row.modelData.sheets + " 页 · " + row.modelData.parts + " 件"
                        layoutText: row.modelData.with_pcb ? row.modelData.tracks + " 条走线" : "—"
                    }
                    onClicked: library.selectedPath = row.modelData.path
                    onDoubleClicked: if (library.backend.hasProject) library.placeRequested(row.modelData.path)
                }
            }
        }
        Rectangle { visible: library.wide; x: records.width; height: body.height; width: 1; color: tones.stroke }
        ColumnLayout {
            objectName: "moduleLibraryDetails"
            visible: library.wide
            x: records.width + 11; width: Math.max(0, body.detailsWidth - 21); height: body.height
            spacing: 5
            Caption { text: "模块接口"; color: tones.muted; Layout.preferredHeight: 25 }
            Rectangle {
                Layout.fillWidth: true; Layout.fillHeight: true; Layout.bottomMargin: 8
                radius: 7; color: tones.panelTop; border.color: tones.stroke; clip: true
                ColumnLayout {
                    anchors.fill: parent; anchors.margins: 8; spacing: 6
                    RowLayout {
                        Layout.fillWidth: true; spacing: 6
                        Mark { glyph: "block"; ink: tones.accent; Layout.preferredWidth: 18; Layout.preferredHeight: 18 }
                        Caption { Layout.fillWidth: true; text: library.selected?.name || "未选择模块"; font.weight: Font.DemiBold }
                    }
                    Flow {
                        Layout.fillWidth: true; spacing: 4
                        Repeater {
                            model: library.selected?.ports.slice(0, 9) || []
                            delegate: Rectangle {
                                required property var modelData
                                width: Math.min(182, portLabel.implicitWidth + 10); height: 20
                                radius: 4; color: tones.selected
                                Caption {
                                    id: portLabel; anchors.fill: parent; leftPadding: 5; rightPadding: 5
                                    color: tones.accent; font.pixelSize: 10
                                    text: (modelData.direction === "input" ? "入 · " : modelData.direction === "output" ? "出 · " : "双向 · ") + modelData.name
                                }
                            }
                        }
                    }
                    Caption { visible: !!library.selected; text: library.selected ? "共 " + library.selected.ports.length + " 个端口" : ""; color: tones.muted; font.pixelSize: 11 }
                    Item { Layout.fillHeight: true }
                }
            }
        }
    }
}
