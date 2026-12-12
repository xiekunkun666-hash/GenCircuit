import QtQuick

DragHandler {
    required property Item workspace
    required property string groupKey
    property string panelKey: ""
    target: null
    acceptedButtons: Qt.LeftButton
    grabPermissions: PointerHandler.CanTakeOverFromAnything | PointerHandler.ApprovesCancellation
    onActiveChanged: {
        if (active) workspace.startDrag(groupKey, panelKey, centroid.scenePressPosition, centroid.scenePosition)
        else Qt.callLater(workspace.endDrag, groupKey, panelKey)
    }
    onActiveTranslationChanged: if (active) workspace.updateDrag(centroid.scenePosition)
    onCanceled: workspace.cancelDrag()
}
