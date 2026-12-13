import json
from math import dist

from PySide6.QtCore import QMimeData, QObject, Property, Qt, Signal, Slot
from PySide6.QtQml import QJSValue

from . import fragments, project, schematic_table as tables
from .validation import ProjectError, mapping, number


SHIFT = Qt.KeyboardModifier.ShiftModifier.value
CONTROL = Qt.KeyboardModifier.ControlModifier.value
SIZE_FIELDS = {'width': 'column_widths', 'height': 'row_heights'}
INSERT = {'above': ('row', 0, 0), 'below': ('row', 2, 1), 'left': ('column', 1, 0), 'right': ('column', 3, 1)}


class TableTool(QObject):
    changed = Signal()
    optionsChanged = Signal()
    cursorChanged = Signal()

    def __init__(self, canvas):
        super().__init__(canvas)
        self.canvas = canvas
        self.draft = tables.create('Draft', {'at': [0, 0]})
        self.mouse_size = True
        self.stage = None
        self.gesture = self.dragged = None
        self.selected = self.anchor = self.focus = None
        self.cells = ()
        self.editing = None
        self._serial = 0
        self._cursor_kind = ''

    @property
    def editor(self):
        return self.canvas.workbench

    @Property('QVariantMap', notify=optionsChanged)
    def draftOptions(self):
        return {'rows': len(self.draft['row_heights']), 'columns': len(self.draft['column_widths']),
                'rowHeight': self.draft['row_heights'][0], 'columnWidth': self.draft['column_widths'][0],
                'style': self.draft['style'], 'mouseSize': self.mouse_size}

    @Property('QVariantMap', constant=True)
    def defaults(self):
        return {'rows': tables.ROWS, 'columns': tables.COLUMNS, 'rowHeight': tables.ROW_HEIGHT,
                'columnWidth': tables.COLUMN_WIDTH, 'style': tables.STYLE, 'mouseSize': True,
                'maximum': tables.MAX_AXIS, 'minimumSize': tables.MIN_SIZE}

    @Slot(str, result=str)
    def begin(self, payload):
        editor = self.editor
        if editor.view != 'schematic':
            return '请先打开原理图'
        try:
            options = mapping(json.loads(payload), '表格属性', ('rows', 'columns', 'rowHeight', 'columnWidth', 'mouseSize', 'style'))
            rows = tables.integer(options['rows'], '行数', 1, tables.MAX_AXIS)
            columns = tables.integer(options['columns'], '列数', 1, tables.MAX_AXIS)
            if type(options['mouseSize']) is not bool:
                raise ProjectError('请选择表格绘制方式')
            self.draft = tables.create('Draft', {'at': [0, 0], 'style': options['style'], 'row_heights': [options['rowHeight']] * rows,
                                                 'column_widths': [options['columnWidth']] * columns})
        except ValueError as error:
            return str(error)
        self.mouse_size = options['mouseSize']
        if not self.mouse_size or editor.tool != 'table':
            self.stage = None
        editor.setTool('table')
        self.optionsChanged.emit()
        self.changed.emit()
        return ''

    def ghost(self, at):
        if self.mouse_size and self.stage is None:
            return None
        if not self.mouse_size:
            item = {**self.draft, 'at': at}
        else:
            width, height = (abs(value - first) for value, first in zip(at, self.stage))
            grid = tables.Grid(self.draft)
            col = max(tables.MIN_SIZE, width / grid.columns)
            row = max(tables.MIN_SIZE, height / grid.rows)
            origin = [first - size if value < first else first for first, value, size in zip(self.stage, at, (col * grid.columns, row * grid.rows))]
            item = {**self.draft, 'at': origin, 'row_heights': [row] * grid.rows, 'column_widths': [col] * grid.columns}
        try:
            return tables.normalized(item)
        except ProjectError:
            return None

    def place(self, at):
        if self.mouse_size and self.stage is None:
            self.stage = at
            self.editor._announce('已确定第一个顶点，点击对角点完成表格')
        elif (draft := self.ghost(at)) is not None:
            draft = {key: value for key, value in draft.items() if key != 'id'}
            if self.editor.commit([{'op': 'table.add', **draft}], '已放置表格，点击可继续放置'):
                self.stage = None
        else:
            self.editor._announce('表格大小或坐标超出范围', True)
        self.changed.emit()

    def reset(self):
        self.stage = None
        self.stop_gesture()
        self._set_cursor('')
        self.exit_cells()

    def stop_gesture(self):
        self.gesture = self.dragged = None

    def item(self):
        editor = self.editor
        if editor is not None and editor.view == 'schematic' and (key := editor.selected) and key[0] == 'table':
            return editor.item(*key)
        return None

    @Property(bool, notify=changed)
    def cellMode(self):
        return self.selected is not None and bool(self.cells)

    @Property(str, notify=cursorChanged)
    def cursorKind(self):
        return self._cursor_kind

    def _set_cursor(self, kind):
        if kind != self._cursor_kind:
            self._cursor_kind = kind
            self.cursorChanged.emit()

    def exit_cells(self):
        if not self.cellMode:
            return False
        self.selected = self.anchor = self.focus = self.editing = None
        self.cells = ()
        self.changed.emit()
        return True

    @Slot()
    def exitCells(self):
        self.stop_gesture()
        self.exit_cells()

    def sync(self):
        item = self.item()
        if self.cellMode:
            if item is None or self.selected != (self.editor.sheet_id, item['id']):
                self.exit_cells()
                return
            grid = tables.Grid(item)
            self.cells = tuple(grid.owners(coord for coord in self.cells if coord[0] < grid.rows and coord[1] < grid.columns))
            self.focus = grid.owner((min(grid.rows - 1, self.focus[0]), min(grid.columns - 1, self.focus[1])))
            self.anchor = (min(grid.rows - 1, self.anchor[0]), min(grid.columns - 1, self.anchor[1]))
            if self.focus not in self.cells:
                self.cells = (self.focus,)
            if self.editing and self.editing[0] not in self.cells:
                self.editing = None
        self.changed.emit()

    @Property(bool, notify=changed)
    def canPaste(self):
        if not self.cellMode or self.editor.clipboard is None:
            return False
        content = self.editor.clipboard.mimeData()
        return bool(content is not None and (content.hasFormat(tables.MIME) or content.hasText()))

    @Property('QVariantMap', notify=changed)
    def info(self):
        item = self.item()
        if item is None:
            return {}
        grid = tables.Grid(item)
        style = grid.style(self.focus) if self.cellMode else item['style']
        expanded = grid.expanded(self.cells)
        rows = {coord[0] for coord in expanded}
        columns = {coord[1] for coord in expanded}
        merge = tables.merge_range(item, self.cells) if self.cellMode else None
        label = ''
        values = {}
        if self.cellMode:
            top, left, bottom, right = grid.span(self.focus)
            label = f'{chr(65 + left % 26) if left < 26 else "A" + chr(65 + (left - 26))}{top + 1}'
            values = {'cellWidth': round(sum(item['column_widths'][left:right + 1]), 6),
                      'cellHeight': round(sum(item['row_heights'][top:bottom + 1]), 6),
                      'text': grid.records.get(self.focus, {}).get('text', '')}
        return {'id': item['id'], 'atX': item['at'][0], 'atY': item['at'][1], 'width': grid.x[-1], 'height': grid.y[-1],
                'rows': grid.rows, 'columns': grid.columns, 'count': len(self.cells), 'label': label, 'style': style,
                'merge': merge is not None, 'mergeWarn': merge is not None and any(grid.style(coord) != grid.style(merge[:2]) for coord in self.cells),
                'split': any(coord in grid.merges for coord in self.cells), 'addRows': grid.rows < tables.MAX_AXIS,
                'addColumns': grid.columns < tables.MAX_AXIS, 'deleteRows': 0 < len(rows) < grid.rows,
                'deleteColumns': 0 < len(columns) < grid.columns, **values}

    def _choose(self, item, cells, focus, anchor=None):
        self.editor.select(('table', item['id']))
        grid = tables.Grid(item)
        self.selected = self.editor.sheet_id, item['id']
        self.cells = tuple(grid.owners(cells))
        self.focus = grid.owner(focus)
        self.anchor = focus if anchor is None else anchor
        self.editing = None
        self.changed.emit()

    def _area_select(self, item, first, last, extra=()):
        rect = (min(first[0], last[0]), min(first[1], last[1]), max(first[0], last[0]), max(first[1], last[1]))
        grid = tables.Grid(item)
        coords = grid.owners((*tables.coordinates(rect), *extra))
        focus = grid.owner(last)
        if tuple(coords) != self.cells or self.focus != focus or first != self.anchor:
            self._choose(item, coords, focus, first)

    def context(self, at, target):
        item = self.item() if self.cellMode else None
        if item is None and target and target[0] == 'table':
            item = self.editor.item(*target)
        if item is not None:
            grid = tables.Grid(item)
            if grid.edge_at(at, 4 / self.canvas.viewport()[0]):
                self.exit_cells()
                self.editor.select(('table', item['id']))
                return 'table-object'
            if (coord := grid.cell_at(at)) is not None:
                owner = grid.owner(coord)
                if not self.cellMode or owner not in self.cells:
                    self._choose(item, (owner,), coord)
                elif owner != self.focus:
                    self.focus = owner
                    self.changed.emit()
                return 'table-cell'
        self.exit_cells()
        return ''

    def _handle(self, item, at):
        if self.cellMode:
            return None
        left, top, right, bottom = tables.bounds(item)
        for west, horizontal in ((True, left), (False, right)):
            for north, vertical in ((True, top), (False, bottom)):
                if dist(at, (horizontal, vertical)) * self.canvas.viewport()[0] <= 8:
                    return west, north
        return None

    def _selection_band(self, grid, at):
        origin_x, origin_y = grid.item['at']
        padding = 6 / self.canvas.viewport()[0]
        row, column = grid.cell_at(at, clamp=True)
        if -padding <= at[0] - origin_x < 0 and 0 <= at[1] - origin_y < grid.y[-1]:
            return 'row', row
        if -padding <= at[1] - origin_y < 0 and 0 <= at[0] - origin_x < grid.x[-1]:
            return 'column', column
        return None

    def press(self, at, target, modifiers):
        editor = self.editor
        if editor.view != 'schematic' or not editor.can_pick('table'):
            return False
        item = self.item()
        active = self.cellMode
        if item is not None and (corner := self._handle(item, at)) and not modifiers & CONTROL:
            self.gesture = 'corner', at, item, corner
            return True
        if active and item is not None:
            grid = tables.Grid(item)
            if (band := self._selection_band(grid, at)) is not None:
                self._pick_axis(item, *band)
                return True
            if grid.cell_at(at) is None and grid.edge_at(at, 4 / self.canvas.viewport()[0]) is None:
                self.exit_cells()
                active = False
            else:
                target = 'table', item['id']
        if not target or target[0] != 'table' or (not active and (modifiers & (SHIFT | CONTROL) or len(editor.selection) > 1)):
            return False
        item = editor.item(*target)
        grid = tables.Grid(item)
        if (hit := grid.edge_at(at, 4 / self.canvas.viewport()[0])) is not None:
            axis, index, outer = hit
            self.exit_cells()
            editor.select(target)
            self.gesture = ('move' if outer and not active else 'edge'), at, item, (axis, index)
            return True
        if (coord := grid.cell_at(at)) is None:
            return False
        if modifiers & SHIFT and active:
            self._area_select(item, self.anchor, coord)
        elif modifiers & CONTROL and active:
            chosen = set(self.cells)
            owner = grid.owner(coord)
            if owner in chosen:
                chosen.remove(owner)
                if not chosen:
                    self.exit_cells()
                    return True
            else:
                chosen.add(owner)
            self._choose(item, chosen, owner if owner in chosen else max(chosen))
        else:
            self._choose(item, (coord,), coord)
        self.gesture = 'range', at, item, (self.anchor, self.cells if modifiers & CONTROL else ())
        return True

    def double(self, at):
        item = self.item()
        if not item or self.editor.tool != 'select' or self.editor.selection_mode != 'rect':
            return False
        grid = tables.Grid(item)
        coord = grid.cell_at(at)
        if coord is None or grid.edge_at(at, 4 / self.canvas.viewport()[0]):
            return False
        self.stop_gesture()
        self._choose(item, (coord,), coord)
        self.startEdit()
        return True

    def move(self, at, modifiers):
        scale = self.canvas.viewport()[0]
        if self.gesture is not None:
            action, first, item, data = self.gesture
            if dist(at, first) * scale > 3:
                if action == 'range':
                    start, extra = data
                    self._area_select(item, start, tables.Grid(item).cell_at(at, clamp=True), extra)
                else:
                    snapped = self.canvas._snapped(at)
                    if action == 'corner':
                        preview = tables.resize_corner(item, data, snapped, bool(modifiers & SHIFT))
                    elif action == 'edge':
                        preview = tables.resize_edge(item, *data, snapped)
                    else:
                        preview = {**item, 'at': self.canvas._snapped([origin + new - old for origin, new, old in zip(item['at'], at, first)])}
                    try:
                        self.dragged = tables.normalized(preview)
                    except ProjectError:
                        self.dragged = None
            elif action != 'range':
                self.dragged = None
            return True
        cursor = ''
        if self.editor.tool == 'select' and self.editor.selection_mode == 'rect' and self.editor.view == 'schematic' and self.editor.can_pick('table'):
            selected = self.item()
            if selected and (corner := self._handle(selected, at)):
                cursor = 'diagonal-back' if corner[0] == corner[1] else 'diagonal-forward'
            else:
                item = selected if self.cellMode else self.pick(at, 4 / scale)
                if item:
                    grid = tables.Grid(item)
                    if self.cellMode and (band := self._selection_band(grid, at)):
                        cursor = 'pick-' + band[0]
                    elif hit := grid.edge_at(at, 4 / scale):
                        cursor = hit[0] if self.cellMode or not hit[2] else 'move'
        self._set_cursor(cursor)
        return False

    def release(self):
        if self.gesture is None:
            return False
        action, _, item, _ = self.gesture
        dragged = self.dragged
        self.stop_gesture()
        if dragged is not None and dragged != item and self.item() is item:
            self._commit('update', '已移动表格' if action == 'move' else '已调整表格尺寸',
                         **{field: dragged[field] for field in ('at', *tables.AXES.values())})
        return True

    def pick(self, at, tolerance):
        for item in reversed(self.editor.get_sheet()['tables']):
            left, top, right, bottom = tables.bounds(item)
            if left - tolerance <= at[0] <= right + tolerance and top - tolerance <= at[1] <= bottom + tolerance:
                return item
        return None

    @Property('QVariantMap', notify=changed)
    def cellEditor(self):
        item = self.item()
        if not self.editing or item is None:
            return {}
        key, token = self.editing
        grid = tables.Grid(item)
        return {'token': token, 'area': list(grid.area(grid.span(key))), 'value': grid.records.get(key, {}).get('text', ''),
                'style': grid.style(key)}

    @Slot()
    def startEdit(self):
        if self.cellMode:
            self._serial += 1
            self.editing = self.focus, self._serial
            self.changed.emit()

    @Slot()
    def cancelEdit(self):
        if self.editing is not None:
            self.editing = None
            self.changed.emit()

    @Slot(str, str, result=bool)
    def finishEdit(self, text, advance):
        if not self.editing:
            return True
        editing = self.editing
        self.editing = None
        if not self._commit('cell', '已更新单元格文字', cells=[editing[0]], text=text):
            self.editing = editing
            return False
        if advance:
            self.step(advance)
        self.changed.emit()
        return True

    @Slot(str)
    def step(self, direction):
        if not self.cellMode or (item := self.item()) is None:
            return
        grid = tables.Grid(item)
        top, left, bottom, right = grid.span(self.focus)
        if direction in ('next', 'previous'):
            keys = grid.owners(tables.coordinates((0, 0, grid.rows - 1, grid.columns - 1)))
            index = keys.index(self.focus) + (1 if direction == 'next' else -1)
            dest = keys[index % len(keys)]
        else:
            dest = {'down': (min(bottom + 1, grid.rows - 1), left), 'up': (max(top - 1, 0), left),
                    'left': (top, max(left - 1, 0)), 'right': (top, min(right + 1, grid.columns - 1))}.get(direction, self.focus)
        self._choose(item, (dest,), dest)

    def _commit(self, action, message, **data):
        item = self.item()
        return item is not None and self.editor.commit([{'op': 'table.' + action, 'id': item['id'], **data}], message)

    def _pick_axis(self, item, axis, index):
        grid = tables.Grid(item)
        if axis == 'row':
            self._choose(item, ((index, column) for column in range(grid.columns)), (index, self.focus[1]))
        else:
            self._choose(item, ((row, index) for row in range(grid.rows)), (self.focus[0], index))

    @Slot(str, result=bool)
    def command(self, action):
        item = self.item()
        if not self.cellMode or item is None:
            return False
        grid = tables.Grid(item)
        area = grid.expanded(self.cells)
        if action in INSERT:
            axis, edge, step = INSERT[action]
            index = tables.enclosing(area)[edge] + step
            if self._commit('insert', '已插入行列', axis=axis, index=index):
                self._pick_axis(self.item(), axis, index)
                return True
        elif action in ('deleteRows', 'deleteColumns'):
            dimension = 0 if action == 'deleteRows' else 1
            axis = 'row' if dimension == 0 else 'column'
            indices = sorted({coord[dimension] for coord in area})
            if self._commit('delete', '已删除行列', axis=axis, indices=indices):
                current = tables.Grid(self.item())
                self._pick_axis(self.item(), axis, min(indices[0], (current.rows, current.columns)[dimension] - 1))
                return True
        elif action == 'merge':
            rect = tables.merge_range(item, self.cells)
            if rect and self._commit('merge', '已合并单元格，保留左上格的文字和样式', range=rect):
                self._choose(self.item(), (rect[:2],), rect[:2])
                return True
        elif action == 'split':
            if self._commit('split', '已拆分单元格', cells=self.cells):
                self._choose(self.item(), area, self.focus)
                return True
        elif action in ('selectRow', 'selectColumn'):
            self._pick_axis(item, 'row' if action == 'selectRow' else 'column', self.focus[0 if action == 'selectRow' else 1])
            return True
        elif action in ('clearText', 'clearStyle', 'clearAll'):
            fields = {'text': ''} if action != 'clearStyle' else {}
            if action != 'clearText':
                fields.update(style={}, replace_style=True)
            return self._commit('cell', '已清除所选单元格的内容或格式', cells=self.cells, **fields)
        return False

    def fit_area(self):
        if self.cellMode and (item := self.item()) is not None:
            grid = tables.Grid(item)
            return grid.area(tables.enclosing(grid.expanded(self.cells)))
        return None

    def overlay(self):
        return (self.selected[1], self.cells, self.editing[0] if self.editing else None) if self.cellMode else (None, (), None)

    @Slot(str, 'QVariant', result=bool)
    def editStyle(self, key, value):
        if isinstance(value, QJSValue):
            value = value.toVariant()
        if key == 'fill' and value == '':
            value = None
        if key in ('line_width', 'size', 'line_spacing'):
            try:
                value = float(value)
            except (ValueError, TypeError):
                self.editor._announce('请输入有效的样式数值', True)
                return False
        if self.cellMode:
            return self._commit('cell', '已更新单元格样式', cells=self.cells, style={key: value})
        return self._commit('update', '已更新表格样式', style={key: value})

    @Slot(str, str, result=bool)
    def editProperty(self, key, value):
        item = self.item()
        if item is None:
            return False
        if key == 'text' and self.cellMode:
            return self._commit('cell', '已更新单元格文字', cells=self.cells, text=value)
        try:
            length = float(value)
            if key in ('atX', 'atY'):
                origin = list(item['at'])
                origin[key == 'atY'] = length
                return self._commit('update', '已移动表格', at=origin)
            kind = key.removeprefix('cell').lower()
            if kind not in SIZE_FIELDS:
                return False
            number(length, '尺寸', tables.MIN_SIZE, 100000)
            field = SIZE_FIELDS[kind]
            sizes = list(item[field])
            if key.startswith('cell') and self.cellMode:
                grid = tables.Grid(item)
                dimension = int(kind == 'width')
                focus = grid.span(self.focus)
                ratio = length / sum(sizes[focus[dimension]:focus[dimension + 2] + 1])
                indices = {coord[dimension] for coord in grid.expanded(self.cells)}
            else:
                ratio = length / sum(sizes)
                indices = range(len(sizes))
            updated = [size * ratio if index in indices else size for index, size in enumerate(sizes)]
            return self._commit('update', '已更新表格尺寸', **{field: updated})
        except ValueError as error:
            self.editor._announce(str(error) if isinstance(error, ProjectError) else '请输入有效尺寸', True)
            return False

    @Slot(bool, result=bool)
    def copy(self, cut=False):
        item = self.item()
        clipboard = self.editor.clipboard
        if item is None or not self.cellMode or clipboard is None:
            return False
        data = tables.cell_fragment(item, self.cells)
        payload = json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        if len(payload) > fragments.CLIPBOARD_LIMIT:
            self.editor._announce('单元格剪贴板不能超过 32 MiB', True)
            return False
        content = QMimeData()
        content.setText(tables.fragment_text(data))
        content.setData(tables.MIME, payload)
        clipboard.setMimeData(content)
        if cut:
            return self.command('clearAll')
        self.editor._announce('已复制选中单元格')
        return True

    @Slot(bool, result=bool)
    def paste(self, text_only=False):
        if not self.canPaste:
            return False
        content = self.editor.clipboard.mimeData()
        try:
            if content.hasFormat(tables.MIME):
                payload = content.data(tables.MIME)
                if payload.size() > fragments.CLIPBOARD_LIMIT:
                    raise ProjectError('单元格剪贴板不能超过 32 MiB')
                data = json.loads(bytes(payload))
            else:
                text_only = True
                text = content.text()
                if len(text) > fragments.CLIPBOARD_LIMIT:
                    raise ProjectError('剪贴板文字太长')
                data = tables.plain_fragment(text)
            records, source = tables.read_fragment(data)
            if source.rows == source.columns == 1:
                fields = {} if text_only else {'style': records[0, 0]['style'], 'replace_style': True}
                return self._commit('cell', '已粘贴单元格', cells=self.cells, text=records[0, 0]['text'], **fields)
            target = tables.Grid(self.item())
            clipped = self.focus[0] + source.rows > target.rows or self.focus[1] + source.columns > target.columns
            return self._commit('paste', '已粘贴，超出表格的内容已裁剪' if clipped else '已粘贴单元格',
                                cell=self.focus, fragment=data, text_only=text_only)
        except (ValueError, TypeError, RecursionError) as error:
            self.editor._announce(str(error) if isinstance(error, ProjectError) else '读不出单元格剪贴板', True)
            return False
