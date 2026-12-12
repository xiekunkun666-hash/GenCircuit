import QtQml.Models
import QtQuick
import QtQuick.Controls
import GenCircuit 1.0

Menu {
    id: jumpMenu
    required property Workbench backend
    readonly property bool schematic: backend.mode === "schematic"
    signal requested(string kind, string sheet)
    title: "跳转（J）"

    MenuItem { objectName: jumpMenu.objectName + "Origin"; text: "画布原点"; onTriggered: jumpMenu.requested("origin", "") }
    MenuItem { objectName: jumpMenu.objectName + "Point"; text: "坐标点…"; onTriggered: jumpMenu.requested("point", "") }
    MenuItem { objectName: jumpMenu.objectName + "Part"; text: "元件…"; onTriggered: jumpMenu.requested("part", "") }
    MenuItem {
        objectName: jumpMenu.objectName + "Net"; text: "网络…"
        visible: jumpMenu.schematic; enabled: visible; height: visible ? implicitHeight : 0
        onTriggered: jumpMenu.requested("net", "")
    }
    Instantiator {
        model: jumpMenu.schematic ? 1 : 0
        delegate: Menu {
            id: pagesMenu
            title: "图页"
            Instantiator {
                model: jumpMenu.backend.sheetRows
                delegate: MenuItem {
                    required property var modelData
                    objectName: jumpMenu.objectName + "Sheet-" + modelData.id
                    text: (modelData.index + 1) + ". " + modelData.name.replace(/&/g, "&&")
                    checkable: true; checked: modelData.id === jumpMenu.backend.currentSheet
                    onTriggered: jumpMenu.requested("sheet", modelData.id)
                }
                onObjectAdded: (index, item) => pagesMenu.insertItem(index, item)
                onObjectRemoved: (index, item) => pagesMenu.removeItem(item)
            }
        }
        onObjectAdded: (index, item) => jumpMenu.addMenu(item)
        onObjectRemoved: (index, item) => jumpMenu.removeMenu(item)
    }
}
