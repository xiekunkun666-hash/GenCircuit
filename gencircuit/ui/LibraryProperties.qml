import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import GenCircuit 1.0

ColumnLayout {
    id: inspector
    required property LibraryEditor editor
    signal focusRequested()
    spacing: 0
    Theme { id: tones }

    component Caption: Text {
        font.pixelSize: 12; color: tones.muted; textFormat: Text.PlainText
        elide: Text.ElideRight; verticalAlignment: Text.AlignVCenter
    }

    Caption {
        Layout.fillWidth: true; Layout.preferredHeight: 30
        leftPadding: 9; text: inspector.editor.propertiesTitle; color: tones.text; font.weight: Font.DemiBold
    }
    Rectangle {
        Layout.fillWidth: true; Layout.preferredHeight: 23
        color: tones.title
        Caption { x: 9; height: parent.height; text: inspector.editor.objectKeys.length ? "选中对象的属性" : "当前设置" }
    }
    ScrollView {
        id: viewport
        Layout.fillWidth: true; Layout.fillHeight: true
        contentWidth: availableWidth
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
        clip: true
        ColumnLayout {
            width: viewport.availableWidth - 20
            x: 8; y: 6
            spacing: 4
            ActionButton {
                objectName: "editLibraryPadOutline"
                Layout.fillWidth: true; Layout.preferredHeight: 29; Layout.bottomMargin: 4
                visible: inspector.editor.canEditPadOutline || inspector.editor.activeTool === "padoutline"
                active: inspector.editor.activeTool === "padoutline"
                text: active ? "完成形状编辑" : "编辑焊盘形状"; glyph: "shapedpad"; outlined: true
                onClicked: { inspector.editor.togglePadOutline(); inspector.focusRequested() }
            }
            PadLayerTable {
                Layout.fillWidth: true
                layerModel: inspector.editor.padLayerTable
                edit: (target, layer, key, text) => inspector.editor.editPadLayer(target, layer, key, text)
                preview: (target, layer) => inspector.editor.previewPadLayer(target, layer)
            }
            Repeater {
                model: inspector.editor.fields
                delegate: RowLayout {
                    id: row
                    required property var modelData
                    Layout.fillWidth: true; Layout.preferredHeight: 27
                    spacing: 5
                    Caption { Layout.preferredWidth: Math.min(row.width * 0.40, 88); text: row.modelData.name }
                    TextField {
                        id: input
                        objectName: "libraryProperty-" + row.modelData.key
                        Layout.fillWidth: true; Layout.preferredHeight: 26
                        visible: !row.modelData.options.length
                        readOnly: row.modelData.readonly
                        text: row.modelData.value
                        placeholderText: row.modelData.placeholder
                        font.pixelSize: 12; selectByMouse: true
                        topPadding: 2; bottomPadding: 2
                        Accessible.name: row.modelData.name
                        background: Rectangle { radius: 2; color: input.readOnly ? tones.panelTop : tones.field; border.color: input.activeFocus ? tones.accent : tones.stroke }
                        onEditingFinished: {
                            if (!readOnly && text !== row.modelData.value && !inspector.editor.editField(row.modelData.key, text))
                                text = Qt.binding(function() { return row.modelData.value })
                        }
                    }
                    ComboBox {
                        id: choice
                        objectName: "libraryChoice-" + row.modelData.key
                        Layout.fillWidth: true; Layout.preferredHeight: 26
                        visible: row.modelData.options.length > 0
                        enabled: !row.modelData.readonly
                        Accessible.name: row.modelData.name
                        model: row.modelData.options
                        textRole: "label"; valueRole: "id"
                        currentValue: row.modelData.value
                        font.pixelSize: 12
                        onActivated: index => {
                            if (!inspector.editor.editField(row.modelData.key, valueAt(index)))
                                currentValue = Qt.binding(function() { return row.modelData.value })
                            Qt.callLater(inspector.focusRequested)
                        }
                    }
                }
            }
            Caption {
                Layout.fillWidth: true; Layout.topMargin: 6
                text: inspector.editor.activeTool === "paste" ? "蓝色轮廓跟随鼠标。点击放置，按 Esc 取消。" :
                      inspector.editor.activeTool === "shapedpad" ? "闭合轮廓后，在弹窗里设置编号、铜层和阻焊。" :
                      inspector.editor.activeTool === "padoutline" ? "选中顶点后按 Delete 只删除该顶点。" :
                      inspector.editor.objectKeys.length > 1 ? "拖动任一选中对象可整组移动，也可以整组复制或删除。" :
                      inspector.editor.kind === "footprint" ? "孔径填 0 为贴片；有孔的焊盘贯穿所有铜层。封装图形在顶层丝印。" :
                      "引脚坐标是接线端。方向从接线端指向元件，按 R 旋转。"
                wrapMode: Text.Wrap; elide: Text.ElideNone
            }
        }
    }
}
