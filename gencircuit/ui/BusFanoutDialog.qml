import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Dialog {
    id: dialog
    objectName: "busFanoutDialog"
    required property var design
    required property var theme
    property var options: ({members: [], sides: [], orders: [], error: ""})
    property var selected: []
    property var previewResult: ({error: "", branches: [], count: 0})
    property bool previewed: false
    width: 446
    modal: true
    title: "扇出总线分支"

    function refreshMembers() {
        options = design.fanoutOptions(busName.text)
        const current = selected.filter(index => options.members.some(member => member.id === index))
        selected = current.length ? current : options.members.map(member => member.id)
        clearPreview()
    }
    function clearPreview() {
        previewed = false
        previewResult = {error: "", branches: [], count: 0}
        design.clearFanoutPreview()
    }
    function request() {
        return {name: busName.text, members: selected, spacing: Number(spacingInput.text),
                length: Number(lengthInput.text), side: direction.currentIndex === 1 ? -1 : 1,
                reverse: order.currentIndex === 1, skip_existing: skipExisting.checked}
    }
    function preview() {
        previewResult = design.previewFanout(request())
        previewed = true
        diagram.requestPaint()
    }
    onOpened: {
        busName.text = design.fanoutName()
        selected = []
        refreshMembers()
        direction.currentIndex = 0
        order.currentIndex = 0
        spacingInput.text = "30"
        lengthInput.text = "40"
        skipExisting.checked = true
    }

    component Caption: Label {
        color: dialog.theme.muted
        font.pixelSize: 12
        textFormat: Text.PlainText
    }

    contentItem: ColumnLayout {
        spacing: 7
        RowLayout {
            Layout.fillWidth: true
            Caption { text: "总线名称"; Layout.preferredWidth: 76 }
            TextField {
                id: busName
                objectName: "fanoutName"
                Layout.fillWidth: true
                selectByMouse: true
                onTextEdited: dialog.refreshMembers()
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Caption { text: "扇出分支"; Layout.preferredWidth: 76 }
            ActionButton { text: "全选"; outlined: true; onClicked: { dialog.selected = dialog.options.members.map(member => member.id); dialog.clearPreview() } }
            ActionButton { text: "清空"; outlined: true; onClicked: { dialog.selected = []; dialog.clearPreview() } }
            Item { Layout.fillWidth: true }
            Caption { text: "已选 " + dialog.selected.length + " / " + dialog.options.members.length }
        }
        GridView {
            id: members
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(105, Math.max(35, Math.ceil(count / 3) * cellHeight))
            cellWidth: Math.floor((width - 12) / 3)
            cellHeight: 34
            model: dialog.options.members
            clip: true
            ScrollBar.vertical: ScrollBar {}
            delegate: CheckBox {
                required property var modelData
                objectName: "fanoutMember-" + modelData.id
                width: members.cellWidth
                height: members.cellHeight
                text: modelData.name + (modelData.used ? " · 已有" : "")
                font.pixelSize: 12
                checked: dialog.selected.includes(modelData.id)
                onClicked: {
                    dialog.selected = checked ? [...dialog.selected, modelData.id] : dialog.selected.filter(index => index !== modelData.id)
                    dialog.clearPreview()
                }
            }
        }
        GridLayout {
            Layout.fillWidth: true
            columns: 4
            Caption { text: "间距"; Layout.preferredWidth: 76 }
            TextField {
                id: spacingInput
                objectName: "fanoutSpacing"
                Layout.fillWidth: true
                implicitWidth: 85
                selectByMouse: true
                onTextEdited: dialog.clearPreview()
            }
            Caption { text: "分支长度" }
            TextField {
                id: lengthInput
                objectName: "fanoutLength"
                Layout.fillWidth: true
                implicitWidth: 85
                selectByMouse: true
                onTextEdited: dialog.clearPreview()
            }
            Caption { text: "分支方向" }
            ComboBox {
                id: direction
                objectName: "fanoutDirection"
                Layout.fillWidth: true
                model: dialog.options.sides
                onActivated: dialog.clearPreview()
            }
            Caption { text: "分支位置" }
            ComboBox {
                id: order
                objectName: "fanoutOrder"
                Layout.fillWidth: true
                model: dialog.options.orders
                onActivated: dialog.clearPreview()
            }
        }
        CheckBox {
            id: skipExisting
            objectName: "fanoutSkipExisting"
            text: "已有分支不新增"
            onClicked: dialog.clearPreview()
        }
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 106
            visible: dialog.previewed && dialog.previewResult.count > 0
            color: dialog.theme.panelTop
            border.color: dialog.theme.stroke
            Canvas {
                id: diagram
                objectName: "fanoutPreviewDiagram"
                anchors.fill: parent
                anchors.margins: 8
                onWidthChanged: requestPaint()
                onHeightChanged: requestPaint()
                onPaint: {
                    const context = getContext("2d")
                    context.reset()
                    context.clearRect(0, 0, width, height)
                    const branches = dialog.previewResult.branches
                    if (!branches.length) return
                    const positions = []
                    for (const branch of branches) positions.push(branch.at, ...branch.points)
                    const xValues = positions.map(point => point[0])
                    const yValues = positions.map(point => point[1])
                    const left = Math.min(...xValues), right = Math.max(...xValues)
                    const top = Math.min(...yValues), bottom = Math.max(...yValues)
                    const scale = Math.min(3, (width - 65) / Math.max(1, right - left), (height - 25) / Math.max(1, bottom - top))
                    function x(point) { return (width - (right - left) * scale) / 2 - 14 + (point[0] - left) * scale }
                    function y(point) { return (height - (bottom - top) * scale) / 2 + (point[1] - top) * scale }
                    function path(points, stroke) {
                        context.lineWidth = stroke
                        context.beginPath()
                        context.moveTo(x(points[0]), y(points[0]))
                        for (const point of points.slice(1)) context.lineTo(x(point), y(point))
                        context.stroke()
                    }
                    context.strokeStyle = dialog.theme.accent
                    context.fillStyle = dialog.theme.text
                    context.font = "10px sans-serif"
                    if (branches.length > 1) path([branches[0].at, branches[branches.length - 1].at], 3)
                    for (const branch of branches) {
                        path([branch.at, ...branch.points], 1.3)
                        const end = branch.points[branch.points.length - 1]
                        context.fillText(branch.name, x(end) + 3, y(end) + 3)
                    }
                }
            }
        }
        Caption {
            objectName: "fanoutMessage"
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            text: dialog.options.error || dialog.previewResult.error || (dialog.previewed ? "将新增 " + dialog.previewResult.count + " 条分支" : "预览会显示新增的分支；确定后可一次撤销。")
            color: dialog.options.error || dialog.previewResult.error ? dialog.theme.error : dialog.theme.muted
        }
    }
    footer: RowLayout {
        spacing: 7
        Item { Layout.fillWidth: true }
        ActionButton { text: "取消"; outlined: true; onClicked: dialog.close() }
        ActionButton { objectName: "fanoutPreview"; text: "预览"; outlined: true; enabled: dialog.selected.length > 0 && !dialog.options.error; onClicked: dialog.preview() }
        ActionButton {
            objectName: "fanoutApply"
            text: "确定"
            primary: true
            enabled: dialog.selected.length > 0 && !dialog.options.error
            onClicked: {
                dialog.preview()
                if (!dialog.previewResult.error && dialog.design.applyFanout(dialog.request())) dialog.close()
            }
        }
        Item { Layout.preferredWidth: 6 }
    }
}
