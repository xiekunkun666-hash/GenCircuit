import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

ColumnLayout {
    id: library
    required property Workbench backend
    signal placeRequested(string symbol)
    signal closeRequested()
    property bool showClose: true
    property string category: "全部"
    property string selectedId: "resistor"
    readonly property bool sideCategories: width >= 710
    readonly property bool sidePreviews: width >= 800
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
        Cell { visible: library.width >= 350; text: cells.number; Layout.preferredWidth: 35; leftPadding: 5; color: tones.soft }
        Cell { text: cells.name; Layout.fillWidth: true; Layout.preferredWidth: 140 }
        Cell { visible: library.width >= 260; text: cells.footprint; Layout.fillWidth: true; Layout.preferredWidth: 100 }
        Cell { text: cells.value; Layout.preferredWidth: 50 }
        Cell { visible: library.sideCategories; text: cells.categoryName; Layout.preferredWidth: 71 }
    }

    RowLayout {
        Layout.fillWidth: true
        Layout.leftMargin: 8; Layout.rightMargin: 5
        Layout.preferredHeight: 33
        spacing: 6
        Cell { visible: library.sideCategories; text: "器件  /  本地库"; color: tones.accent; font.weight: Font.DemiBold }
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
        Cell { visible: library.sideCategories; text: library.matches.length + " 项"; color: tones.soft; Layout.preferredWidth: 48; horizontalAlignment: Text.AlignHCenter }
        ActionButton {
            objectName: "libraryPlace"
            Layout.preferredWidth: library.sidePreviews ? 170 : 49; Layout.preferredHeight: 25
            text: "放置"; glyph: library.sideCategories ? "part" : ""; primary: true; enabled: library.selected !== null
            onClicked: library.placeRequested(library.selected.id)
        }
        ActionButton { visible: library.showClose; glyph: "close"; tip: "收起元件库"; implicitWidth: 26; onClicked: library.closeRequested() }
    }
    RowLayout {
        visible: !library.sideCategories
        Layout.fillWidth: true; Layout.preferredHeight: 31; Layout.leftMargin: 8; Layout.rightMargin: 8
        ComboBox {
            id: compactCategory
            objectName: "libraryCompactCategory"
            Layout.fillWidth: true; Layout.preferredHeight: 25
            model: library.categories
            currentIndex: library.categories.indexOf(library.category)
            leftPadding: 7; rightPadding: 22; topPadding: 0; bottomPadding: 0
            contentItem: Cell { text: compactCategory.displayText }
            indicator: Mark {
                x: compactCategory.width - width - 6; y: (compactCategory.height - height) / 2
                width: 14; height: 14; glyph: "down"; ink: tones.accent
            }
            background: Rectangle {
                color: compactCategory.hovered ? tones.hover : tones.field; radius: 4
                border.color: compactCategory.activeFocus ? tones.accent : tones.stroke
            }
            Accessible.name: "器件分类"
            onActivated: library.category = currentText
        }
        Cell { text: library.matches.length + " 项"; color: tones.soft }
    }
    Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: tones.stroke }
    GridLayout {
        Layout.fillWidth: true
        Layout.fillHeight: true
        columns: 5
        rowSpacing: 0; columnSpacing: 0
        Rectangle {
            visible: library.sideCategories
            Layout.row: 0; Layout.column: 0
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
        Rectangle { visible: library.sideCategories; Layout.row: 0; Layout.column: 1; Layout.fillHeight: true; Layout.preferredWidth: 1; color: tones.stroke }
        ColumnLayout {
            Layout.row: 0; Layout.column: library.sideCategories ? 2 : 0
            Layout.fillWidth: true; Layout.fillHeight: true
            Layout.minimumWidth: 0
            Layout.preferredWidth: 600
            spacing: 0
            Rectangle {
                Layout.fillWidth: true; Layout.preferredHeight: 25; color: tones.title
                TableCells { anchors.fill: parent; anchors.leftMargin: library.width < 350 ? 6 : 0; anchors.rightMargin: 10; number: "序号"; name: "器件"; footprint: "封装"; value: "值"; categoryName: "分类" }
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
                    padding: 0; leftPadding: library.width < 350 ? 6 : 0; rightPadding: 10
                    focusPolicy: Qt.NoFocus
                    Accessible.name: modelData.name
                    ToolTip.visible: hovered && !library.sidePreviews
                    ToolTip.delay: 700
                    ToolTip.text: [modelData.name, modelData.footprint, modelData.value].filter(value => value).join(" · ")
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
        Rectangle {
            Layout.row: library.sidePreviews ? 0 : 1; Layout.column: library.sidePreviews ? 3 : 0
            Layout.columnSpan: library.sidePreviews ? 1 : 3
            Layout.fillHeight: library.sidePreviews; Layout.fillWidth: !library.sidePreviews
            Layout.preferredWidth: 1; Layout.preferredHeight: 1; color: tones.stroke
        }
        RowLayout {
            Layout.row: library.sidePreviews ? 0 : 2; Layout.column: library.sidePreviews ? 4 : 0
            Layout.columnSpan: library.sidePreviews ? 1 : 3
            Layout.fillWidth: !library.sidePreviews
            Layout.preferredWidth: 218
            Layout.fillHeight: library.sidePreviews
            Layout.preferredHeight: Math.min(102, Math.max(51, library.height * 0.32))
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
