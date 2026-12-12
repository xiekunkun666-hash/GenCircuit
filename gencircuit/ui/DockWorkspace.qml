import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

Item {
    id: workspace
    default property alias contents: viewport.data
    readonly property Item self: workspace
    required property PanelLayout layout
    required property string context
    required property var available
    clip: true
    property string leftCaption: "工程设计"
    readonly property bool designContext: context === "pcb" || context === "schematic"
    readonly property var state: layout ? layout.state : ({groups: [], hidden: []})
    readonly property var floats: state.groups.filter(group => group.rect.length > 0)
    readonly property string frontKey: floats.reduce((top, entry) => shownIn(entry.key) && (!top || entry.rank > top.rank) ? entry : top, null)?.key || ""
    readonly property var titles: ({sheets: "图页", nets: "网络", parts: "元件", objects: "对象", homeProjects: "工程列表",
        libraryNavigator: leftCaption, layers: "图层", filters: "过滤", properties: "属性", libraryProperties: "属性", previewProperties: "预览属性",
        library: "元件库", projectLibrary: "工程库", log: "日志", checks: "检查", search: "查找结果"})
    readonly property var glyphs: ({sheets: "tree", nets: "wire", parts: "part", objects: "select", homeProjects: "open", libraryNavigator: "tree",
        layers: "layers", filters: "filter", properties: "settings", libraryProperties: "settings", previewProperties: "layers",
        library: "part", projectLibrary: "open", log: "text", checks: "check", search: "find"})
    property int hostsRevision: 0
    property var dragState: null
    property point dragPoint
    readonly property var destination: dragState ? hit(dragPoint) : null
    readonly property rect dragRect: dragState ? fit([dragPoint.x - dragState.dx, dragPoint.y - dragState.dy, dragState.width, dragState.height]) : Qt.rect(0, 0, 0, 0)
    readonly property bool detaching: !!dragState && !dragState.movingGroup &&
        !contains(zoneFor(dragState.group) || frameFor(dragState.group), dragPoint)

    property Theme tones: Theme {}

    function titleFor(panel) { return titles[panel] || "" }
    function glyphFor(panel) { return glyphs[panel] || "tree" }
    function zoneLabel(key) { return key === "left" ? "左侧面板" : key === "right" ? "右侧面板" : "底部面板" }
    function tabName(zone, panel) {
        const navigation = ["sheets", "nets", "parts", "objects"].indexOf(panel)
        if (zone === "left" && navigation >= 0) return "nav-tab-" + navigation
        if (zone === "right" && ["libraryProperties", "previewProperties"].includes(panel)) return "right-properties"
        return zone + "-" + panel
    }
    function group(key) { return state.groups.find(entry => entry.key === key) || ({}) }
    function groupFor(panel) { return state.groups.find(entry => entry.tabs.includes(panel)) || ({}) }
    function hasPanels(key) { return (group(key).tabs || []).some(panel => available.includes(panel)) }
    function tabs(key) { return (group(key).tabs || []).filter(panel => available.includes(panel) && !state.hidden.includes(panel)) }
    function panelSelected(key) {
        const entry = group(key)
        const choices = tabs(key)
        const last = (entry.active || {})[context]
        if (choices.includes(last)) return last
        const usual = key === "right" ? (context === "pcb" ? "layers" : "properties") : ""
        return choices.includes(usual) ? usual : choices[0] || ""
    }
    function expanded(key) {
        const settings = group(key).expanded || {}
        return key.startsWith("float-") || (settings[context] ?? (key !== "bottom"))
    }
    function shownIn(key) { return expanded(key) ? panelSelected(key) : "" }
    function shown(panel) {
        const key = groupFor(panel).key
        return !!key && shownIn(key) === panel
    }
    function reveal(panel) {
        if (available.includes(panel)) layout.reveal(panel, context)
    }
    function dismiss(panel) {
        const key = groupFor(panel).key
        if (!key || !shown(panel)) return
        if (key === "bottom") layout.setExpanded(key, context, false)
        else layout.hidePanel(panel)
    }
    function selectTab(key, panel) {
        if (key === "bottom" && shownIn(key) === panel) layout.setExpanded(key, context, false)
        else reveal(panel)
    }
    function toggleZone(key) {
        if (shownIn(key)) layout.setExpanded(key, context, false)
        else if (tabs(key).length) layout.setExpanded(key, context, true)
        else {
            const panel = (group(key).tabs || []).find(entry => available.includes(entry))
            if (panel) reveal(panel)
        }
    }
    function zoneFor(key) { return key === "left" ? leftZone : key === "right" ? rightZone : key === "bottom" ? bottomZone : null }
    function frameFor(key) {
        const revision = hostsRevision
        const index = floats.findIndex(entry => entry.key === key)
        return index >= 0 ? floatingViews.itemAt(index) : null
    }
    function hostFor(panel) {
        if (inTransit(panel)) return dragBody
        const key = groupFor(panel).key || ""
        const host = zoneFor(key) || frameFor(key)
        return host ? host.body : stash
    }
    function inTransit(panel) { return detaching && dragState.panel === panel }
    function rectValues(bounds) { return [bounds.x, bounds.y, bounds.width, bounds.height] }
    function fit(bounds) {
        const wide = Math.max(0, Math.min(width, Math.max(230, bounds[2])))
        const high = Math.max(0, Math.min(height, Math.max(300, bounds[3])))
        return Qt.rect(Math.max(0, Math.min(width - wide, bounds[0])), Math.max(0, Math.min(height - high, bounds[1])), wide, high)
    }
    function suggested(panel, position) {
        const wide = ["library", "projectLibrary", "search"].includes(panel) ? 440 : ["log", "checks"].includes(panel) ? 368 : 278
        return fit([position.x - Math.min(90, wide / 2), position.y - 15, wide, 336])
    }
    function contains(item, position) {
        if (!item || !item.visible) return false
        const point = item.mapFromItem(workspace, position.x, position.y)
        return point.x >= 0 && point.y >= 0 && point.x < item.width && point.y < item.height
    }
    function topFrames() { return floats.slice().sort((first, second) => second.rank - first.rank) }
    function raiseAt(position) {
        for (const entry of topFrames()) {
            if (contains(frameFor(entry.key), position)) {
                layout.raiseGroup(entry.key)
                return
            }
        }
    }
    function hit(position) {
        if (!contains(workspace, position)) return null
        for (const entry of topFrames()) {
            if (entry.key === dragState.group && dragState.movingGroup) continue
            const frame = frameFor(entry.key)
            if (!frame) continue
            const result = frame.hit(position)
            if (result) return entry.key !== dragState.group || result.strip ? result : null
        }
        for (const zone of [leftZone, rightZone, bottomZone]) {
            const insert = zone.hit(position)
            if (insert) return insert
        }
        const edges = [
            {group: "left", distance: position.x, marker: Qt.rect(0, 0, Math.min(90, width), height)},
            {group: "right", distance: width - position.x, marker: Qt.rect(Math.max(0, width - 90), 0, Math.min(90, width), height)},
            {group: "bottom", distance: height - position.y, marker: Qt.rect(0, Math.max(0, height - 90), width, Math.min(90, height))}
        ]
        const edge = edges.reduce((best, item) => item.distance < best.distance ? item : best)
        return edge.distance <= 90 && edge.group !== dragState.group ? edge : null
    }
    function startDrag(groupKey, panel, scenePress, scenePosition) {
        const origin = group(groupKey)
        if (!origin.tabs || (!panel && !origin.rect.length)) return
        const press = mapFromItem(null, scenePress.x, scenePress.y)
        const title = panel || shownIn(groupKey)
        const movingGroup = !panel || (origin.rect.length && origin.tabs.length === 1)
        const bounds = movingGroup ? fit(origin.rect) : suggested(title, press)
        dragPoint = mapFromItem(null, scenePosition.x, scenePosition.y)
        dragState = {group: groupKey, panel: panel, movingGroup: !!movingGroup, title: title,
            dx: movingGroup ? Math.max(10, Math.min(bounds.width - 10, press.x - bounds.x)) : Math.min(90, bounds.width / 2),
            dy: movingGroup ? Math.max(5, Math.min(28, press.y - bounds.y)) : 15,
            width: bounds.width, height: bounds.height}
        if (origin.rect.length) layout.raiseGroup(groupKey)
    }
    function updateDrag(scene) { if (dragState) dragPoint = mapFromItem(null, scene.x, scene.y) }
    function moving(key) { return dragState && dragState.group === key && dragState.movingGroup }
    function endDrag(groupKey, panel) {
        if (!dragState || dragState.group !== groupKey || dragState.panel !== panel) return
        const drop = destination
        const bounds = rectValues(dragRect)
        const allowed = contains(workspace, dragPoint)
        const withinSource = contains(zoneFor(groupKey) || frameFor(groupKey), dragPoint)
        const live = dragState.movingGroup
        const leavingBottom = groupKey === "bottom" && panel === shownIn(groupKey) && drop?.group !== groupKey
        dragState = null
        let moved = false
        if (drop) moved = layout.drop(groupKey, panel, drop.group, drop.before || "", context, bounds)
        else if (live || (allowed && !withinSource)) moved = layout.drop(groupKey, panel, "", "", context, bounds)
        if (moved && leavingBottom) layout.setExpanded("bottom", context, false)
    }
    function cancelDrag() { dragState = null }
    onContextChanged: cancelDrag()
    function showPanelMenu(panel, anchor, x, y) {
        panelMenu.panel = panel
        panelMenu.popup(anchor, x, y)
    }
    function movePanel(panel, target) {
        const origin = groupFor(panel).key
        if (!origin || origin === target) return
        const bounds = suggested(panel, Qt.point(width * 0.50, height * 0.22))
        layout.drop(origin, panel, target, "", context, rectValues(bounds))
    }

    property Item stashItem: Item { id: stash; parent: workspace; visible: false }
    property Item dockLayer: Item {
        parent: workspace
        anchors.fill: parent
        RowLayout {
            anchors.top: parent.top; anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: bottomZone.top
            spacing: 0
            DockZone {
                id: leftZone
                workspace: self; groupKey: "left"
                sizeLimit: workspace.width * (workspace.width < 1120 && workspace.context !== "home" ? 0.21 : 0.30)
                Layout.fillHeight: true; Layout.preferredWidth: extent
            }
            Item { id: viewport; Layout.fillWidth: true; Layout.fillHeight: true }
            DockZone {
                id: rightZone
                workspace: self; groupKey: "right"
                sizeLimit: workspace.width * (workspace.width < 1120 ? 0.225 : 0.30)
                Layout.fillHeight: true; Layout.preferredWidth: extent
            }
        }
        DockZone {
            id: bottomZone
            objectName: "bottomDock"
            anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
            workspace: self; groupKey: "bottom"
            height: extent
            sizeLimit: workspace.height * 0.45
        }
    }
    property Item floatingLayer: Item {
        parent: workspace
        anchors.fill: parent
        z: 1
        Repeater {
            id: floatingViews
            model: workspace.floats.length
            DockFloating {
                required property int index
                workspace: self
                group: workspace.floats[index] || ({})
            }
            onItemAdded: workspace.hostsRevision++
            onItemRemoved: workspace.hostsRevision++
        }
    }
    property Item previewLayer: Item {
        parent: workspace
        anchors.fill: parent
        z: 2
        visible: !!workspace.dragState
        Rectangle {
            objectName: "dockSnapPreview"
            readonly property rect bounds: workspace.destination ? workspace.destination.marker : Qt.rect(0, 0, 0, 0)
            visible: workspace.destination !== null
            x: bounds.x; y: bounds.y; width: bounds.width; height: bounds.height
            color: workspace.destination?.strip ? workspace.tones.accent : "#59235fcf"
            border.color: workspace.tones.accentBorder
            radius: 3
        }
        Rectangle {
            readonly property rect bounds: workspace.dragRect
            visible: workspace.detaching && !workspace.destination
            x: bounds.x; y: bounds.y; width: bounds.width; height: bounds.height
            opacity: 0.94; color: workspace.tones.panel
            border.color: workspace.tones.accentBorder; radius: 5
            Rectangle {
                x: 1; y: 1; width: parent.width - 2; height: 30
                color: workspace.tones.selected; radius: 4
                Text {
                    x: 10; anchors.verticalCenter: parent.verticalCenter
                    text: workspace.titleFor(workspace.dragState?.title || "")
                    color: workspace.tones.blue; font.pixelSize: 12; font.weight: Font.DemiBold
                }
            }
            Item {
                id: dragBody
                anchors.fill: parent
                anchors.margins: 1; anchors.topMargin: 31
            }
        }
        Rectangle {
            visible: !!workspace.dragState && (!!workspace.destination || (!workspace.detaching && !workspace.dragState.movingGroup))
            width: dragLabel.implicitWidth + 22; height: 24; radius: 6
            x: Math.max(0, Math.min(parent.width - width, workspace.dragPoint.x + 12))
            y: Math.max(0, Math.min(parent.height - height, workspace.dragPoint.y + 10))
            color: workspace.tones.selected; border.color: workspace.tones.accentBorder
            Text {
                id: dragLabel
                anchors.centerIn: parent
                text: workspace.titleFor(workspace.dragState?.title || "")
                font.pixelSize: 12; font.weight: Font.DemiBold; color: workspace.tones.blue
            }
        }
    }

    property MouseArea focusProbe: MouseArea {
        parent: workspace
        anchors.fill: parent
        z: 3
        enabled: workspace.frontKey !== "" && !workspace.dragState
        acceptedButtons: Qt.AllButtons
        onPressed: mouse => {
            workspace.raiseAt(Qt.point(mouse.x, mouse.y))
            mouse.accepted = false
        }
    }

    property Menu contextMenu: Menu {
        id: panelMenu
        property string panel: ""
        readonly property var source: workspace.groupFor(panel)
        MenuItem { text: "浮动"; enabled: !panelMenu.source.rect?.length || panelMenu.source.tabs.length > 1; onTriggered: workspace.movePanel(panelMenu.panel, "") }
        MenuItem { text: "停靠到左侧"; enabled: panelMenu.source.key !== "left"; onTriggered: workspace.movePanel(panelMenu.panel, "left") }
        MenuItem { text: "停靠到右侧"; enabled: panelMenu.source.key !== "right"; onTriggered: workspace.movePanel(panelMenu.panel, "right") }
        MenuItem { text: "停靠到底部"; enabled: panelMenu.source.key !== "bottom"; onTriggered: workspace.movePanel(panelMenu.panel, "bottom") }
        MenuSeparator {}
        MenuItem { text: "关闭此面板"; onTriggered: workspace.layout.hidePanel(panelMenu.panel) }
    }
}
