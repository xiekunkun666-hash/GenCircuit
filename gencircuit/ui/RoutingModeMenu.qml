import QtQuick.Controls

Menu {
    id: picker
    title: "布线模式"
    required property string selectedMode
    signal requested(string mode)

    ButtonGroup { id: modes }
    MenuItem { objectName: picker.objectName + "-push"; text: "推挤"; checkable: true; ButtonGroup.group: modes; checked: picker.selectedMode === "push"; onTriggered: picker.requested("push") }
    MenuItem { objectName: picker.objectName + "-block"; text: "阻挡"; checkable: true; ButtonGroup.group: modes; checked: picker.selectedMode === "block"; onTriggered: picker.requested("block") }
    MenuItem { objectName: picker.objectName + "-walk"; text: "环绕"; checkable: true; ButtonGroup.group: modes; checked: picker.selectedMode === "walk"; onTriggered: picker.requested("walk") }
    MenuItem { objectName: picker.objectName + "-ignore"; text: "忽略"; checkable: true; ButtonGroup.group: modes; checked: picker.selectedMode === "ignore"; onTriggered: picker.requested("ignore") }
}
