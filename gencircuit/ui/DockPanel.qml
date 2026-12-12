import QtQuick

Item {
    required property Item workspace
    required property string panelKey
    readonly property bool floating: workspace.inTransit(panelKey) || !!workspace.groupFor(panelKey).rect?.length
    objectName: "panel-" + panelKey
    parent: workspace.hostFor(panelKey)
    anchors.fill: parent
    visible: workspace.shown(panelKey) || workspace.inTransit(panelKey)
    clip: true
}
