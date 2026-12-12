import QtQuick
import QtQuick.Controls

Flickable {
    id: strip
    required property Item workspace
    required property string groupKey
    property bool vertical: false
    property bool fillTabs: false
    readonly property string order: workspace.tabs(groupKey).join("|")
    readonly property var keys: order ? order.split("|") : []
    readonly property string selected: workspace.shownIn(groupKey)
    clip: true
    contentWidth: vertical ? width : tabGrid.implicitWidth
    contentHeight: vertical ? tabGrid.implicitHeight : height
    flickableDirection: vertical ? Flickable.VerticalFlick : Flickable.HorizontalFlick
    boundsBehavior: Flickable.StopAtBounds
    interactive: false

    function hit(position) {
        if (!visible || !width || !height) return null
        const at = mapFromItem(workspace, position.x, position.y)
        if (at.x < 0 || at.y < 0 || at.x >= width || at.y >= height) return null
        const distance = vertical ? at.y : at.x
        const tabsExtent = vertical ? tabGrid.implicitHeight - contentY : tabGrid.implicitWidth - contentX
        if (!keys.length || distance > tabsExtent + 10) return null
        let edge = 0
        let before = ""
        for (let index = 0; index < tabsView.count; ++index) {
            const tab = tabsView.itemAt(index)
            if (!tab) continue
            const start = vertical ? tab.y - contentY : tab.x - contentX
            const length = vertical ? tab.height : tab.width
            if (distance < start + length / 2) {
                before = tab.modelData
                edge = start
                break
            }
            edge = start + length
        }
        const coordinate = Math.max(1, Math.min((vertical ? height : width) - 3, edge))
        const point = mapToItem(workspace, vertical ? 2 : coordinate, vertical ? coordinate : 3)
        return {group: groupKey, before: before, strip: true, marker: Qt.rect(point.x, point.y, vertical ? width - 4 : 3, vertical ? 3 : height - 6)}
    }

    function revealTab() {
        const index = keys.indexOf(selected)
        const tab = index < 0 ? null : tabsView.itemAt(index)
        if (!tab) return
        if (vertical) contentY = Math.max(0, Math.max(tab.y + tab.height - height, Math.min(tab.y, contentY)))
        else contentX = Math.max(0, Math.max(tab.x + tab.width - width, Math.min(tab.x, contentX)))
    }

    onSelectedChanged: Qt.callLater(revealTab)
    onOrderChanged: Qt.callLater(revealTab)
    onWidthChanged: Qt.callLater(revealTab)
    onHeightChanged: Qt.callLater(revealTab)

    ScrollBar.horizontal: ScrollBar { policy: strip.vertical ? ScrollBar.AlwaysOff : ScrollBar.AsNeeded; height: 4 }
    ScrollBar.vertical: ScrollBar { policy: strip.vertical ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff; width: 4 }
    WheelHandler {
        target: null
        onWheel: event => {
            const delta = event.pixelDelta.y || event.pixelDelta.x || (event.angleDelta.y || event.angleDelta.x) / 2
            if (strip.vertical) strip.contentY = Math.max(0, Math.min(strip.contentHeight - strip.height, strip.contentY - delta))
            else strip.contentX = Math.max(0, Math.min(strip.contentWidth - strip.width, strip.contentX - delta))
        }
    }
    Grid {
        id: tabGrid
        rows: strip.vertical ? Math.max(1, tabsView.count) : 1
        columns: strip.vertical ? 1 : Math.max(1, tabsView.count)
        Repeater {
            id: tabsView
            model: strip.keys
            WorkspaceTab {
                id: tab
                required property string modelData
                objectName: strip.workspace.tabName(strip.groupKey, modelData)
                text: strip.workspace.titleFor(modelData)
                vertical: strip.vertical
                width: vertical ? strip.width : strip.fillTabs ? Math.max(43, 14 + text.length * 12, Math.floor(strip.width / Math.max(1, strip.keys.length))) : implicitWidth
                height: vertical ? implicitHeight : strip.height
                maxTextWidth: vertical ? 14 : Math.max(0, width - 12)
                active: strip.selected === modelData
                contextEnabled: true
                ToolTip.visible: hovered && !strip.workspace.dragState
                ToolTip.delay: 750
                ToolTip.text: text + " · 拖动可移动面板"
                onClicked: strip.workspace.selectTab(strip.groupKey, modelData)
                onContextRequested: (x, y) => strip.workspace.showPanelMenu(modelData, tab, x, y)
                DockDrag { workspace: strip.workspace; groupKey: strip.groupKey; panelKey: tab.modelData }
            }
        }
    }
}
