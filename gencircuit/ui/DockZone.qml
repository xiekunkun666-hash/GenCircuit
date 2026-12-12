import QtQuick

Item {
    id: zone
    required property Item workspace
    required property string groupKey
    required property real sizeLimit
    readonly property bool leftSide: groupKey === "left"
    readonly property bool lower: groupKey === "bottom"
    readonly property bool rightSide: groupKey === "right"
    readonly property bool hasTabs: workspace.tabs(groupKey).length > 0
    readonly property bool expanded: workspace.shownIn(groupKey) !== ""
    readonly property real desired: workspace.group(groupKey).size || 0
    readonly property real contentSize: Math.min(sizeLimit, grip.preview >= 0 ? grip.preview : desired)
    readonly property real railSize: 26
    readonly property real gripSize: expanded ? (lower ? 4 : 3) : (lower && visible ? 1 : 0)
    readonly property real extent: visible ? railSize + gripSize + (expanded ? contentSize : 0) : 0
    property alias body: panelBody
    readonly property Item tabsBar: leftSide ? leftTabs : edgeTabs
    visible: workspace.hasPanels(groupKey)
    Theme { id: tones }

    function hit(position) { return tabsBar.hit(position) }

    PaneGrip {
        id: grip
        objectName: zone.groupKey + "Grip"
        x: zone.leftSide ? zone.width - width : 0
        y: 0
        width: zone.lower ? zone.width : zone.gripSize
        height: zone.lower ? zone.gripSize : zone.height
        visible: zone.gripSize > 0
        enabled: zone.expanded
        vertical: !zone.lower
        property real startSize: 0
        property real preview: -1
        readonly property real minimum: zone.leftSide ? 176 : zone.rightSide ? 197 : 139
        onStarted: { startSize = zone.contentSize; preview = startSize }
        onMoved: delta => preview = Math.min(zone.sizeLimit, Math.max(minimum, startSize + (zone.leftSide ? delta : -delta)))
        onFinished: canceled => {
            if (!canceled && Math.abs(preview - startSize) >= 1) zone.workspace.layout.resizeZone(zone.groupKey, preview)
            preview = -1
        }
    }

    Rectangle {
        id: panel
        x: zone.leftSide ? zone.railSize : zone.rightSide ? zone.gripSize : 0
        y: zone.lower ? zone.gripSize : 0
        width: zone.lower ? zone.width : zone.contentSize
        height: zone.lower ? zone.contentSize : zone.height
        visible: zone.expanded
        color: tones.panel
        clip: true

        DockTabs {
            id: leftTabs
            visible: zone.leftSide && zone.workspace.context !== "home"
            width: parent.width
            height: visible ? 31 : 0
            workspace: zone.workspace
            groupKey: zone.groupKey
            fillTabs: true
            Rectangle { anchors.fill: parent; z: -1; color: tones.title }
        }
        Item {
            id: panelBody
            objectName: zone.lower ? "bottomPanel" : zone.rightSide ? "inspectorDock" : "leftPanel"
            anchors.fill: parent
            anchors.topMargin: leftTabs.height
        }
    }

    Rectangle {
        id: rail
        x: zone.rightSide ? zone.width - width : 0
        y: zone.lower ? zone.height - height : 0
        width: zone.lower ? zone.width : zone.railSize
        height: zone.lower ? zone.railSize : zone.height
        color: tones.title
        ActionButton {
            id: toggle
            objectName: "foldDock-" + zone.groupKey
            x: zone.lower ? parent.width - width - 3 : 0
            width: zone.lower ? 26 : parent.width
            height: zone.lower ? parent.height : 29
            glyph: zone.lower ? (zone.expanded ? "down" : "up") : "pin"
            iconSize: 14
            active: zone.expanded
            tip: (zone.expanded ? "收起" : "展开") + zone.workspace.zoneLabel(zone.groupKey) + (zone.lower ? " (S)" : "")
            onClicked: zone.workspace.toggleZone(zone.groupKey)
        }
        WorkspaceTab {
            id: projectRail
            objectName: "rail-project"
            visible: zone.leftSide
            y: toggle.height
            text: zone.workspace.leftCaption
            vertical: true
            active: zone.expanded
            onClicked: zone.workspace.toggleZone("left")
            DockDrag {
                enabled: zone.workspace.context === "home"
                workspace: zone.workspace; groupKey: "left"; panelKey: "homeProjects"
            }
        }
        WorkspaceTab {
            objectName: "rail-library"
            visible: zone.leftSide && zone.workspace.designContext
            y: projectRail.y + projectRail.height
            text: "常用库"
            vertical: true
            active: zone.workspace.shown("library")
            onClicked: {
                if (zone.workspace.shown("library")) zone.workspace.dismiss("library")
                else zone.workspace.reveal("library")
            }
            DockDrag {
                workspace: zone.workspace
                groupKey: zone.workspace.groupFor("library").key || ""
                panelKey: "library"
            }
        }
        DockTabs {
            id: edgeTabs
            visible: !zone.leftSide && zone.hasTabs
            workspace: zone.workspace
            groupKey: zone.groupKey
            vertical: zone.rightSide
            x: zone.lower ? 26 : 0
            y: zone.rightSide ? toggle.height : 0
            width: zone.lower ? Math.max(0, toggle.x - x - 4) : parent.width
            height: Math.max(0, parent.height - y)
        }
    }
}
