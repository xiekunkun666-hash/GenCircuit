from collections import defaultdict

from PySide6.QtCore import QObject, Property, Signal, Slot

from . import board, fragments, library, pad_outline, schematic_graphics
from .geometry import distance
from .pad_outline_tool import DRAW_OUTLINE, EDIT_OUTLINE
from .validation import ProjectError, number
from .workspace import library_tab


TERMINALS = library.TERMINALS
OBJECT_LABELS = {'graphics': '图形', 'pads': '焊盘', 'pins': '引脚'}
TOOLS = {'select': '选择', 'pan': '平移', 'pin': '引脚', 'pad': '焊盘', DRAW_OUTLINE: '异形焊盘', EDIT_OUTLINE: '编辑焊盘形状', **library.DRAW_GRAPHICS}
ROTATIONS = {'0': '0° 向右', '90': '90° 向下', '180': '180° 向左', '270': '270° 向上'}
GRIDS = {'symbol': (5, 10, 20, 50), 'footprint': (0.05, 0.1, 0.25, 0.5, 1)}


def field(key, name, value, options=None, readonly=False, placeholder=''):
    return {'key': key, 'name': name, 'value': str(value), 'options': [{'id': identity, 'label': label}
            for identity, label in (options or {}).items()], 'readonly': readonly, 'placeholder': placeholder}


def pair_fields(key, name, point):
    return [field(key + '-x', f'{name} X', point[0]), field(key + '-y', f'{name} Y', point[1])]


class LibraryEditor(QObject):
    changed = Signal()
    focusDrawing = Signal(float, float)
    fitDrawing = Signal()

    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor
        self.active = None
        self.selection = ()
        self.paste_data = None
        self.tool = 'select'
        self.grid_indices = {'symbol': 1, 'footprint': 2}
        self.pad_preview_layers = {}
        self.grid_visible = True
        self.next_override = ''
        self.defaults = {'symbol': {'name': '', 'rotation': 0, 'length': 20, 'electrical': 'passive'},
                         'footprint': {'shape': 'circle', 'size': [1.8, 1.8], 'drill': 0, 'side': 'F.Cu'}}
        self.stroke = {'symbol': 1.25, 'footprint': 0.15}
        editor.documentChanged.connect(self.refresh)

    def entry(self, tab=None):
        kind, identity = tab or self.active or ('', '')
        return next((row for row in self.editor.doc['library'].get(kind, ()) if row['id'] == identity), None)

    @property
    def open_tabs(self):
        return {tab for key in self.editor.document_layout.keys if (tab := library_tab(key)) is not None}

    def refresh(self):
        entry = self.entry()
        keys = {key for key, _ in fragments.library_entries(entry, self.kind)} if entry else set()
        self.selection = tuple(key for key in self.selection if key in keys)
        self.changed.emit()

    @Property(bool, notify=changed)
    def visible(self):
        return self.active is not None

    @Property(str, notify=changed)
    def kind(self):
        return self.active[0] if self.active else ''

    @Property(str, notify=changed)
    def identity(self):
        return self.active[1] if self.active else ''

    @Property(str, notify=changed)
    def title(self):
        entry = self.entry()
        return f'{library.KINDS[self.kind]} · {entry["name"]}' if entry else ''

    def activate(self, tab):
        if tab != self.active:
            self.active, self.selection, self.tool, self.next_override = tab, (), 'select', ''
            self.paste_data = None
            self.changed.emit()

    @Property(str, notify=changed)
    def activeTool(self):
        return self.tool

    @Slot(str)
    def setTool(self, tool):
        terminal_tools = ('pad', DRAW_OUTLINE, EDIT_OUTLINE) if self.kind == 'footprint' else ('pin',)
        if not self.active or tool not in ('select', 'pan', *terminal_tools, *library.DRAW_GRAPHICS):
            return
        if tool == EDIT_OUTLINE and self.outline_record() is None:
            return
        if tool != EDIT_OUTLINE and (self.tool != EDIT_OUTLINE or tool != 'select'):
            self.selection = ()
        self.tool, self.paste_data = tool, None
        self.changed.emit()

    @Property('QStringList', notify=changed)
    def gridLabels(self):
        return [f'{step:g}' for step in GRIDS.get(self.kind, ())]

    @Property(int, notify=changed)
    def gridChoice(self):
        return self.grid_indices.get(self.kind, 0)

    @property
    def grid(self):
        return self.grid_for(self.kind)

    def grid_for(self, kind):
        return GRIDS[kind][self.grid_indices[kind]]

    @Slot(int)
    def setGrid(self, index):
        if self.active and 0 <= index < len(GRIDS[self.kind]):
            self.grid_indices[self.kind] = index
            self.changed.emit()

    @Property(bool, notify=changed)
    def showGrid(self):
        return self.grid_visible

    @Slot()
    def toggleGrid(self):
        self.grid_visible = not self.grid_visible
        self.changed.emit()

    @Property('QVariantList', notify=changed)
    def objects(self):
        entry = self.entry()
        if entry is None:
            return []
        group = TERMINALS[self.kind]
        terminals = [{'group': group, 'id': item['number'], 'name': item['name'] if group == 'pins' else library.PAD_SHAPES[item['shape']],
                      'label': OBJECT_LABELS[group], 'at': item['at']} for item in entry[group]]
        return terminals + [{'group': 'graphics', 'id': item['id'], 'name': library.GRAPHICS[item['type']],
                             'label': '图形', 'at': library.graphic_points(item)[0]} for item in entry['graphics']]

    @property
    def selected(self):
        return self.selection[0] if len(self.selection) == 1 else None

    @Property(str, notify=changed)
    def objectKey(self):
        return ':'.join(self.selected) if self.selected else ''

    @Property('QStringList', notify=changed)
    def objectKeys(self):
        return [':'.join(key) for key in self.selection]

    @Property(bool, notify=changed)
    def canCopy(self):
        return bool(self.selection)

    @Property(bool, notify=changed)
    def canPaste(self):
        return self.active is not None and self.editor.clipboard_state[0]

    @Property(str, notify=changed)
    def propertiesTitle(self):
        if self.selected:
            group, identity = self.selected
            if group == 'pads' and (item := self.selected_entry()) and item['shape'] == pad_outline.SHAPE:
                return f'异形焊盘 · {identity}'
            return f'{OBJECT_LABELS[group]} · {identity}'
        if self.selection:
            return f'已选 {len(self.selection)} 个对象'
        if self.tool == 'paste':
            return '粘贴预览'
        if self.tool not in ('select', 'pan'):
            return f'放置{TOOLS[self.tool]}'
        return (library.KINDS[self.kind] + '属性') if self.kind else ''

    def outline_notice(self, message, error):
        self.editor._announce(message, error)

    def outline_seed(self, geometry):
        return {**geometry, 'number': self.next_number(), 'side': self.defaults['footprint']['side'], 'drill': 0}

    def outline_place(self, identity, geometry, options):
        if not self.apply_item('pads', geometry):
            raise ProjectError(self.editor.statusText)
        self.setTool('select')
        self.select(('pads', geometry['number']))
        return True

    def outline_record(self):
        if self.kind == 'footprint' and self.selected and self.selected[0] == 'pads':
            item = self.selected_entry()
            if item and item['shape'] == pad_outline.SHAPE and not item.get('locked'):
                return item
        return None

    def outline_update(self, previous, changed):
        if not self.apply_item('pads', changed, previous['number']):
            raise ProjectError(self.editor.statusText)
        return True

    @Property(bool, notify=changed)
    def canEditPadOutline(self):
        return self.tool in ('select', EDIT_OUTLINE) and self.outline_record() is not None

    @Slot()
    def togglePadOutline(self):
        if self.tool == EDIT_OUTLINE or self.canEditPadOutline:
            self.setTool('select' if self.tool == EDIT_OUTLINE else EDIT_OUTLINE)

    def selected_entry(self):
        entry = self.entry()
        if entry is None or self.selected is None:
            return None
        group, identity = self.selected
        key = 'id' if group == 'graphics' else 'number'
        return next((item for item in entry[group] if item[key] == identity), None)

    def select(self, target):
        self.select_many((target,) if target else ())

    def select_many(self, targets):
        selection = tuple(dict.fromkeys(targets))
        if selection != self.selection:
            self.selection = selection
            self.changed.emit()

    def toggle(self, target):
        self.select_many((key for key in self.selection if key != target) if target in self.selection else (*self.selection, target))

    @Slot()
    def selectAll(self):
        if entry := self.entry():
            self.setTool('select')
            self.select_many(key for key, _ in fragments.library_entries(entry, self.kind))

    @Slot(result=bool)
    def copySelection(self):
        if not self.selection:
            return False
        try:
            fragment = fragments.capture(self.editor.doc, self.kind, self.selection, entry_id=self.identity)
            return self.editor.copy_fragment(fragment)
        except ProjectError as error:
            self.editor._announce(str(error), True)
            return False

    @Slot()
    def cutSelection(self):
        if self.copySelection():
            self.remove()

    def begin_paste(self):
        if self.canPaste and (prepared := self.editor.read_clipboard(self.kind)) is not None:
            self.paste_data, self.tool, self.selection = prepared[0], 'paste', ()
            self.changed.emit()

    def paste_offset(self, at):
        return [round(value - baseline, 6) for value, baseline in zip(at, self.paste_data['origin'])]

    def finish_paste(self, at):
        if self.paste_data is None:
            return False
        before = {key for key, _ in fragments.library_entries(self.entry(), self.kind)}
        operation = {'op': 'selection.paste', 'fragment': self.paste_data, 'entry': self.identity, 'offset': self.paste_offset(at)}
        if not self.editor.commit([operation], f'已粘贴到{library.KINDS[self.kind]}'):
            return False
        self.setTool('select')
        self.select_many(key for key, _ in fragments.library_entries(self.entry(), self.kind) if key not in before)
        return True

    @Slot(str, str)
    def focusObject(self, group, identity):
        row = next((row for row in self.objects if row['group'] == group and row['id'] == identity), None)
        if row:
            self.setTool('select')
            self.select((group, identity))
            self.focusDrawing.emit(*row['at'])

    def next_number(self, reserved=()):
        group = TERMINALS[self.kind]
        taken = {item['number'] for item in self.entry()[group]}.union(reserved)
        index = 1
        while str(index) in taken:
            index += 1
        return str(index)

    def terminal_draft(self, at):
        defaults = self.defaults[self.kind]
        identity = self.next_override or self.next_number()
        result = {**defaults, 'number': identity, 'at': list(at)}
        if self.kind == 'symbol':
            result['name'] = result['name'] or identity
        return result

    @Property('QVariantList', notify=changed)
    def fields(self):
        entry = self.entry()
        if entry is None or len(self.selection) > 1 or self.tool == 'paste':
            return []
        selected = self.selected_entry()
        group = self.selected[0] if selected else ''
        if self.tool == DRAW_OUTLINE:
            return [field('shape', '焊盘形状', library.PAD_SHAPES[pad_outline.SHAPE], readonly=True),
                    field('side', '默认铜层', library.PAD_SIDES[self.defaults['footprint']['side']], readonly=True)]
        if group in ('pins', 'pads') or self.tool in ('pin', 'pad'):
            pin_mode = self.kind == 'symbol'
            item = selected or self.defaults[self.kind]
            fields = [field('number', '编号', selected['number'] if selected else self.next_override or self.next_number())]
            locked = item.get('locked', False)
            if selected:
                fields.extend({**row, 'readonly': locked} for row in pair_fields('at', '坐标', item['at']))
            if pin_mode:
                return fields + [field('name', '引脚名称', item['name']), field('rotation', '方向', item['rotation'], ROTATIONS),
                                 field('length', '引脚长度', item['length']), field('electrical', '电气类型', item['electrical'], library.PIN_TYPES)]
            shaped = item['shape'] == pad_outline.SHAPE
            fields.append(field('side', '铜层', 'all' if item['drill'] else item['side'], library.PAD_LAYERS, readonly=locked))
            if not selected or not library.has_pad_layer_table(item):
                fields.extend((field('shape', '焊盘形状', library.PAD_SHAPES[item['shape']] if shaped else item['shape'],
                                     None if shaped else library.BASIC_PAD_SHAPES, readonly=locked or shaped),
                               field('size-x', '宽 (mm)', item['size'][0], readonly=locked or shaped)))
                if item['shape'] != 'circle':
                    fields.append(field('size-y', '高 (mm)', item['size'][1], readonly=locked or shaped))
                if shaped:
                    fields.append(field('vertices', '顶点数', len(item['outline']), readonly=True))
                if item['shape'] == 'rect':
                    fields.append(field('corner', '圆角 (%)', item.get('corner', 0), readonly=locked))
            fields.append(field('drill', '孔宽 (mm)', item['drill'], readonly=locked))
            if item['drill']:
                fields.append(field('slot', '槽长 (mm)', item.get('slot', 0), readonly=locked, placeholder='0：圆孔'))
            if selected:
                fields.append(field('locked', '锁定', 'yes' if locked else 'no', {'no': '否', 'yes': '是'}))
            return fields + [field('rotation', '角度 (°)', item.get('rotation', 0), readonly=locked),
                             field('mask', '阻焊扩展 (mm)', item.get('mask', ''), placeholder='默认 +0.05'),
                             field('paste', '助焊扩展 (mm)', item.get('paste', ''), placeholder='多层默认无锡膏' if item['drill'] else '默认 0')]
        if group == 'graphics':
            kind = selected['type']
            if kind == 'circle':
                coords = pair_fields('center', '圆心', selected['center']) + [field('radius', '半径', selected['radius'])]
            elif 'points' in selected:
                coords = [field('count', '控制点数', len(selected['points']), readonly=True)]
            else:
                coords = pair_fields('start', '起点', selected['start']) + pair_fields('end', '终点', selected['end'])
            style = []
            if self.kind == 'symbol':
                style = [field('color', '描边颜色', selected.get('color', library.SYMBOL_INK)),
                         field('style', '线型', selected.get('style', 'solid'), schematic_graphics.STYLES)]
                if kind in schematic_graphics.CLOSED:
                    style.append(field('fill', '填充颜色', selected.get('fill') or ''))
            return [field('width', '线宽', selected['width']), *coords, *style]
        if self.tool in library.DRAW_GRAPHICS:
            return [field('width', '线宽', self.stroke[self.kind])]
        result = [field('id', '工程 ID', entry['id'], readonly=True), field('name', '标题', entry['name'])]
        if self.kind == 'symbol':
            result.append(field('prefix', '位号前缀', entry['prefix']))
        return result

    def pad_layer_for(self, tab):
        layer = self.pad_preview_layers.get(tab)
        return layer if layer in self.editor.copper else 'F.Cu'

    def layer_pad(self):
        return self.selected_entry() if self.selected and self.selected[0] == 'pads' else None

    @Property('QVariantMap', notify=changed)
    def padLayerTable(self):
        pad = self.layer_pad()
        model = library.pad_layer_table(pad, self.editor.copper, self.pad_layer_for(self.active))
        return {**model, 'target': self.identity + ':' + pad['number']} if model else {}

    @Slot(str, str)
    def previewPadLayer(self, target, layer):
        pad = self.layer_pad()
        if (pad and self.identity + ':' + pad['number'] == target and 'layer_shapes' in pad
                and layer in self.editor.copper and layer != self.pad_layer_for(self.active)):
            self.pad_preview_layers[self.active] = layer
            self.changed.emit()

    @Slot(str, str, str, str, result=bool)
    def editPadLayer(self, target, layer, key, text):
        pad = self.layer_pad()
        if not pad or self.identity + ':' + pad['number'] != target:
            return False
        try:
            changes = library.edit_pad_layer(pad, self.editor.copper, layer, key, text)
        except (ProjectError, ValueError) as error:
            self.editor._announce(str(error) if isinstance(error, ProjectError) else '请输入有效的尺寸或圆角', True)
            return False
        if changes and not self.apply_item('pads', {**pad, **changes}, pad['number']):
            return False
        self.previewPadLayer(target, layer)
        return True

    def apply_item(self, group, item, old=None):
        key = 'id' if group == 'graphics' else 'number'
        entries = self.entry()[group]
        if old is None:
            updated = [*entries, item]
        else:
            updated = [item if row[key] == old else row for row in entries]
        if not self.editor.saveLibrary(self.kind, self.identity, {group: updated}, True):
            return False
        if old is not None:
            self.select((group, item[key]))
        return True

    def set_item_field(self, item, key, value):
        if 'shape' in item and key not in ('at-x', 'at-y'):
            return library.edit_pad_geometry(item, key, value)
        result = dict(item)
        if key.endswith(('-x', '-y')):
            coordinate, axis = key.split('-')
            result[coordinate] = list(result[coordinate])
            result[coordinate][axis == 'y'] = float(value)
            if coordinate == 'size' and result['shape'] == 'circle':
                result['size'] = [float(value)] * 2
        elif key in ('length', 'width', 'radius', 'drill'):
            result[key] = float(value)
        elif key == 'rotation':
            result[key] = int(value)
        elif key == 'fill':
            result[key] = value.strip() or None
        else:
            result[key] = value.strip()
            if key == 'shape' and value == 'circle':
                result['size'] = [result['size'][0]] * 2
        return result

    @Slot(str, str, result=bool)
    def editField(self, key, value):
        if not any(row['key'] == key and not row['readonly'] for row in self.fields):
            return False
        try:
            if (item := self.selected_entry()) is not None:
                return self.apply_item(self.selected[0], self.set_item_field(item, key, value), self.selected[1])
            if self.tool in ('pin', 'pad'):
                candidate = self.set_item_field(self.terminal_draft((0, 0)), key, value)
                if key == 'name' and not candidate[key]:
                    candidate[key] = candidate['number']
                validator = library.validate_pin if self.tool == 'pin' else library.validate_pad
                normalized = validator(candidate)
                if key == 'number':
                    self.next_override = normalized['number']
                elif self.tool == 'pad':
                    self.defaults['footprint'] = {key: value for key, value in normalized.items() if key not in ('number', 'at')}
                else:
                    for entry in self.defaults[self.kind]:
                        if entry == 'name':
                            if key == 'name':
                                self.defaults[self.kind][entry] = value.strip()
                        else:
                            self.defaults[self.kind][entry] = normalized[entry]
            elif self.tool in library.DRAW_GRAPHICS:
                self.stroke[self.kind] = number(float(value), '图形线宽', *library.STROKE_RANGE[self.kind])
            else:
                return self.editor.saveLibrary(self.kind, self.identity, {key: value}, True)
        except (ProjectError, ValueError) as error:
            self.editor._announce(str(error) if isinstance(error, ProjectError) else '请输入有效的数字', True)
            return False
        self.changed.emit()
        return True

    def add_terminal(self, at):
        if self.apply_item(TERMINALS[self.kind], self.terminal_draft(at)):
            self.next_override = ''
            self.changed.emit()

    def new_graphic(self, start, at):
        return {'type': self.tool, 'width': self.stroke[self.kind],
                **({'center': list(start), 'radius': distance(at, start)} if self.tool == 'circle' else {'start': list(start), 'end': list(at)})}

    def add_graphic(self, start, at):
        items = self.entry()['graphics']
        used = {item['id'] for item in items}
        index = 1
        while f'G{index}' in used:
            index += 1
        return self.apply_item('graphics', {'id': f'G{index}', **self.new_graphic(start, at)})

    def change_selection(self, change):
        keys = set(self.selection)
        if not keys:
            return False
        entry = self.entry()
        if any(('pads', item['number']) in keys and item.get('locked') for item in entry.get('pads', ())):
            self.editor._announce('选中的焊盘已锁定，请先解锁', True)
            return False
        fields = {}
        for group, identity in fragments.LIBRARY_OBJECTS[self.kind].items():
            if any(key[0] == group for key in keys):
                updated = (change(item) if (group, item[identity]) in keys else item for item in entry[group])
                fields[group] = [item for item in updated if item is not None]
        return self.editor.saveLibrary(self.kind, self.identity, fields, True)

    def move_selection(self, delta):
        try:
            self.change_selection(lambda item: fragments.shift_library(item, delta))
        except ProjectError as error:
            self.editor._announce(str(error), True)

    @Slot()
    def rotate(self):
        if self.tool == 'pin':
            self.editField('rotation', str((self.defaults['symbol']['rotation'] + 90) % 360))
        elif self.selected and self.selected[0] == 'pins':
            self.editField('rotation', str((self.selected_entry()['rotation'] + 90) % 360))
        elif self.tool == 'pad' or (self.selected and self.selected[0] == 'pads'):
            pad = self.selected_entry() or self.defaults['footprint']
            self.editField('rotation', str((pad.get('rotation', 0) + 90) % 360))

    @Slot()
    def remove(self):
        self.change_selection(lambda item: None)

    @Slot(int, float, float, bool, result=bool)
    def generatePads(self, count, pitch, gap, dual):
        if self.kind != 'footprint':
            return False
        try:
            number(count, '焊盘数量', 2 if dual else 1, 128)
            if dual and count % 2:
                raise ProjectError('双列封装需要偶数个焊盘')
            number(pitch, '焊盘间距', 0.1, 100)
            number(gap, '列距', 0.1, 100)
            row_count = count // 2 if dual else count
            positions = [(index * pitch - (row_count - 1) * pitch / 2, 0) for index in range(row_count)]
            if dual:
                offsets = [at[0] for at in positions]
                positions = [(-gap / 2, offset) for offset in offsets] + [(gap / 2, offset) for offset in reversed(offsets)]
            pads = list(self.entry()['pads'])
            occupied = {tuple(pad['at']) for pad in pads}
            used = []
            for at in positions:
                at = tuple(round(value, 6) for value in at)
                if at in occupied:
                    raise ProjectError('向导位置已有焊盘，请先移动旧焊盘')
                identity = self.next_number(used)
                used.append(identity)
                pads.append({'number': identity, 'at': list(at), **self.defaults['footprint']})
            if self.editor.saveLibrary('footprint', self.identity, {'pads': pads}, True):
                self.fitDrawing.emit()
                return True
        except ProjectError as error:
            self.editor._announce(str(error), True)
        return False

    @Slot()
    def check(self):
        entry = self.entry()
        if not entry:
            return
        group = TERMINALS[self.kind]
        if not entry[group]:
            self.editor._announce('至少绘制一个' + ('引脚' if group == 'pins' else '焊盘') + '才能关联器件', True)
            return
        if group == 'pads':
            by_layer = defaultdict(list)
            for record in entry['pads']:
                pad = library.make_pad(record)
                for conductor in board.pad_shapes(pad.at, pad, layers=self.editor.copper):
                    for layer in conductor.layers:
                        for other_number, other in by_layer[layer]:
                            if conductor.distance_to(other) <= 1e-8:
                                self.editor._announce(f'焊盘 {other_number}、{pad.number} 在{library.pad_layer_name(layer)}的铜箔相接', True)
                                return
                        by_layer[layer].append((pad.number, conductor))
        self.editor._announce(f'{library.KINDS[self.kind]}检查通过：{len(entry[group])} 个' + ('引脚' if group == 'pins' else '焊盘'))
