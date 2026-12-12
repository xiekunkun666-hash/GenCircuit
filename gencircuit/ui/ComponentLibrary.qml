import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

ColumnLayout {
    id: library
    required property Workbench backend
    signal placeRequested(string symbol)
    signal closeRequested()
    property string category: "全部"
    property string selectedId: "resistor"
    readonly property var categories: ["全部", ...new Set(backend.symbols.map(row => row.category))]
    readonly property var matches: backend.symbols.filter(row => (category === "全部" || row.category === category)
        && (row.name + " " + row.id + " " + row.value + " " + row.footprints.join(" ") + " " + row.category)
            .toLowerCase().includes(search.text.trim().toLowerCase()))
    readonly property var selected: matches.find(row => row.id === selectedId) || matches[0] || null
    spacing: 0
    Theme { id: tones }

    component Cell: Text {
        font.pixelSize: 12
        color: tones.text
        elide: Text.ElideRight
        textFormat: Text.PlainText
        verticalAlignment: Text.AlignVCenter
    }

    component TableCells: RowLayout {
        id: cells
        required property string number
        required property string name
        required property string footprint
        required property string value
        required property string categoryName
        spacing: 8
        Cell { text: cells.number; Layout.preferredWidth: 35; leftPadding: 5; color: tones.soft }
        Cell { text: cells.name; Layout.fillWidth: true; Layout.preferredWidth: 140 }
        Cell { text: cells.footprint; Layout.fillWidth: true; Layout.preferredWidth: 135 }
        Cell { text: cells.value; Layout.preferredWidth: 56 }
        Cell { text: cells.categoryName; Layout.preferredWidth: 71 }
    }

    RowLayout {
        Layout.fillWidth: true
        Layout.leftMargin: 8; Layout.rightMargin: 5
        Layout.preferredHeight: 33
        spacing: 6
        Cell { text: "器件  /  本地库"; color: tones.accent; font.weight: Font.DemiBold }
        TextField {
            id: search
            objectName: "librarySearch"
            Layout.fillWidth: true; Layout.preferredHeight: 25
            leftPadding: 24; topPadding: 2; bottomPadding: 2
            font.pixelSize: 12
            placeholderText: "搜索器件、型号或封装"
            selectByMouse: true
            background: Rectangle {
                color: tones.field; radius: 2; border.color: search.activeFocus ? tones.accent : tones.stroke
                Mark { x: 5; anchors.verticalCenter: parent.verticalCenter; width: 14; height: 14; glyph: "search"; ink: tones.soft }
            }
            onAccepted: if (library.selected) library.placeRequested(library.selected.id)
        }
        Cell { text: library.matches.length + " 项"; color: tones.soft; Layout.preferredWidth: 48; horizontalAlignment: Text.AlignHCenter }
        ActionButton {
            objectName: "libraryPlace"
            Layout.preferredWidth: 170; Layout.preferredHeight: 25
            text: "放置"; glyph: "part"; primary: true; enabled: library.selected !== null
            onClicked: library.placeRequested(library.selected.id)
        }
        ActionButton { glyph: "close"; tip: "收起元件库"; implicitWidth: 26; onClicked: library.closeRequested() }
    }
    Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: tones.stroke }
    RowLayout {
        Layout.fillWidth: true
        Layout.fillHeight: true
        spacing: 0
        Rectangle {
            Layout.preferredWidth: 127
            Layout.fillHeight: true
            color: tones.panelTop
            ColumnLayout {
                anchors.fill: parent
                spacing: 0
                Cell { text: "器件分类"; color: tones.muted; Layout.fillWidth: true; Layout.preferredHeight: 24; leftPadding: 8 }
                ListView {
                    Layout.fillWidth: true; Layout.fillHeight: true
                    clip: true
                    model: library.categories
                    ScrollBar.vertical: ScrollBar {}
                    delegate: ItemDelegate {
                        id: categoryRow
                        required property string modelData
                        width: ListView.view.width; height: 24
                        leftPadding: 8
                        focusPolicy: Qt.NoFocus
                        contentItem: Cell { text: categoryRow.modelData; color: library.category === text ? tones.accent : tones.text }
                        background: Rectangle { color: library.category === categoryRow.modelData ? tones.selected : categoryRow.hovered ? tones.hover : "transparent" }
                        onClicked: library.category = modelData
                    }
                }
            }
        }
        Rectangle { Layout.fillHeight: true; Layout.preferredWidth: 1; color: tones.stroke }
        ColumnLayout {
            Layout.fillWidth: true; Layout.fillHeight: true
            Layout.minimumWidth: 360
            Layout.preferredWidth: 600
            spacing: 0
            Rectangle {
                Layout.fillWidth: true; Layout.preferredHeight: 25; color: tones.title
                TableCells { anchors.fill: parent; anchors.rightMargin: 10; number: "序号"; name: "器件"; footprint: "封装"; value: "值"; categoryName: "分类" }
            }
            ListView {
                id: table
                objectName: "libraryTable"
                Layout.fillWidth: true; Layout.fillHeight: true
                clip: true
                model: library.matches
                ScrollBar.vertical: ScrollBar {}
                Cell { anchors.centerIn: parent; text: "没有匹配的器件"; color: tones.soft; visible: !table.count }
                delegate: ItemDelegate {
                    id: partRow
                    required property int index
                    required property var modelData
                    objectName: "symbol-" + modelData.id
                    width: ListView.view.width; height: 23
                    padding: 0; rightPadding: 10
                    focusPolicy: Qt.NoFocus
                    Accessible.name: modelData.name
                    background: Rectangle { color: library.selected && library.selected.id === partRow.modelData.id ? tones.selected : partRow.hovered ? tones.hover : partRow.index % 2 ? tones.panelTop : tones.panel }
                    contentItem: TableCells {
                        number: String(partRow.index + 1)
                        name: partRow.modelData.name
                        footprint: partRow.modelData.footprint
                        value: partRow.modelData.value
                        categoryName: partRow.modelData.category
                    }
                    onClicked: library.selectedId = modelData.id
                    onDoubleClicked: library.placeRequested(modelData.id)
                }
            }
        }
        Rectangle { Layout.fillHeight: true; Layout.preferredWidth: 1; color: tones.stroke }
        RowLayout {
            Layout.fillWidth: false
            Layout.preferredWidth: 218
            Layout.fillHeight: true
            Layout.margins: 5
            spacing: 5
            ColumnLayout {
                Layout.fillWidth: true; Layout.fillHeight: true; spacing: 1
                Cell { text: "符号"; color: tones.muted; Layout.fillWidth: true; Layout.preferredHeight: 20; horizontalAlignment: Text.AlignHCenter }
                LibraryPreview { objectName: "symbolPreview"; Layout.fillWidth: true; Layout.fillHeight: true; workbench: library.backend; symbol: library.selected ? library.selected.id : "" }
            }
            ColumnLayout {
                Layout.fillWidth: true; Layout.fillHeight: true; spacing: 1
                Cell { text: "封装"; color: tones.muted; Layout.fillWidth: true; Layout.preferredHeight: 20; horizontalAlignment: Text.AlignHCenter }
                LibraryPreview { objectName: "footprintPreview"; Layout.fillWidth: true; Layout.fillHeight: true; workbench: library.backend; footprint: library.selected ? library.selected.footprint : "" }
            }
        }
    }
}
