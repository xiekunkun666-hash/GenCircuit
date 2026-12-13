import QtQuick.Controls

Menu {
    id: choices
    title: "清除布线"
    required property bool hasSelection
    signal requested(string scope)

    MenuItem { objectName: choices.objectName + "-connection"; text: "连接"; enabled: choices.hasSelection; onTriggered: choices.requested("connection") }
    MenuItem { objectName: choices.objectName + "-network"; text: "网络"; enabled: choices.hasSelection; onTriggered: choices.requested("network") }
    MenuItem { objectName: choices.objectName + "-all"; text: "全部"; onTriggered: choices.requested("all") }
}
