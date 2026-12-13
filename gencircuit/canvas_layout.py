import math

from PySide6.QtCore import Property, QRectF, Signal, Slot

from . import arrange, arraying, fragments, paint, project, region_layout


class CanvasLayout:
    arrayPickChanged = Signal()
    arrayPointPicked = Signal(str, float, float)
    arraySourceInvalidated = Signal()
    regionChanged = Signal()
    transferChanged = Signal()

    def _init_layout(self):
        self._array_base = None
        self._array_preview = None
        self._array_geometry = None
        self._array_pick = ''
        self._region_base = self._region_bounds = self._region_preview = None
        self._region_spacing = ''
        self._region_info = {}
        self._transfer_info = {}

    def _clear_array(self):
        self._array_base = self._array_preview = self._array_geometry = None
        if self._array_pick:
            self._array_pick = ''
            self.arrayPickChanged.emit()

    def _check_array_source(self):
        if self._array_base is not None:
            document, keys, _ = self._array_base
            if document is not self._editor.doc or keys != self._editor.selection:
                self._clear_array()
                self.arraySourceInvalidated.emit()

    @Property(str, notify=arrayPickChanged)
    def arrayPick(self):
        return self._array_pick

    @Slot(str)
    def pickArrayPoint(self, purpose):
        if self._editor.tool == 'array' and purpose in ('', 'pitch', 'center') and self._array_base is not None:
            self._array_pick = purpose
            self.arrayPickChanged.emit()
            self.redraw()

    @Slot(result='QVariantMap')
    def arrayDefaults(self):
        editor = self._editor
        if editor.tool != 'array' or not editor.canArray:
            return {'error': '请先选择可以复制的对象'}
        sheet = editor.sheet_id if editor.view == 'schematic' else None
        try:
            selected, _, pivot = fragments.array_source(editor.doc, editor.view, editor.selection, sheet, editor.catalog)
        except project.ProjectError as error:
            return {'error': str(error)}
        self._array_base = editor.doc, editor.selection, tuple(pivot)
        grid = editor.grids[editor.view]
        bounds = QRectF()
        for key, area in self._areas():
            if key in selected:
                bounds = bounds.united(area.boundingRect())
                if key[0] == 'part':
                    part = selected[key]
                    for label in paint.symbol_label_bounds(part, editor.catalog.symbols[part['symbol']]):
                        bounds = bounds.united(label)
        pitch = [round(max(3, math.ceil(span / grid) + 2) * grid, 6) for span in (bounds.width(), bounds.height())]
        return {'anchor': list(pivot), 'pitch': pitch, 'linked': any(kind == 'placement' for kind, _ in selected),
                'turn': all(kind != 'block' for kind, _ in selected), 'count': len(selected)}

    @Slot('QVariantMap', result='QVariantMap')
    def previewArray(self, options):
        editor = self._editor
        self._array_preview = self._array_geometry = None
        self._check_array_source()
        if editor.tool != 'array' or self._array_base is None:
            self.redraw()
            return {'error': '选择或工程已变化，请重新打开阵列'}
        pattern_data = dict(options)
        for key in ('rows', 'columns', 'count', 'rotation'):
            value = pattern_data.get(key)
            if type(value) is float and value.is_integer():
                pattern_data[key] = int(value)
        operation = editor.selection_operation('array', objects=editor.selection, pattern=pattern_data)
        try:
            pattern = arraying.plan(pattern_data, self._array_base[2])
            updated = project.apply(editor.doc, [operation])
        except project.ProjectError as error:
            self.redraw()
            return {'error': str(error)}
        sheet = editor.sheet_id if editor.view == 'schematic' else None
        self._array_preview = operation, fragments.added_preview(editor.doc, updated, editor.view, sheet, editor.catalog)
        self._array_geometry = pattern
        self.redraw()
        return {'groups': len(pattern.copies), 'objects': len(self._array_preview[1][4]), 'radius': round(pattern.radius, 6)}

    @Slot(result=bool)
    def applyArray(self):
        self._check_array_source()
        if self._editor.tool == 'array' and self._array_preview is not None:
            operation, preview = self._array_preview
            return self._editor.select_added(operation, f'已阵列生成 {len(preview[4])} 个对象')
        return False

    @Slot()
    def fitArray(self):
        if self._array_preview is None or self._array_base is None:
            return
        fragment, _, catalog, pages, _ = self._array_preview[1]
        if fragment['view'] == 'schematic':
            bounds = paint.schematic_bounds(fragment['root'], catalog, pages)
            extent = QRectF(bounds[0], bounds[1], bounds[2] - bounds[0], bounds[3] - bounds[1])
        else:
            extent = QRectF()
            for kind, objects in fragment['objects'].items():
                for item in objects:
                    left, top, right, bottom = arrange.bounds('pcb', kind, item, catalog, pages, self._editor.copper)
                    extent = extent.united(QRectF(left, top, right - left, bottom - top))
        for key, area in self._areas():
            if key in self._array_base[1]:
                extent = extent.united(area.boundingRect())
        if not extent.isEmpty():
            self._fit_bounds(extent.getCoords(), 90, 70 if self._editor.view == 'pcb' else 4)
            self.redraw()

    def _array_overlay(self, cursor):
        if self._array_base is None:
            return None
        pivot = self._array_base[2]
        guide = self._snapped(cursor) if self._array_pick and self._cursor is not None else None
        pattern = self._array_geometry
        return pivot, guide, pattern.center if pattern else None, pattern.radius if pattern else 0

    def _region_refs(self):
        return tuple(identity for kind, identity in self._editor.selection if kind == 'placement')

    def _set_region_info(self, **fields):
        if fields != self._region_info:
            self._region_info = fields
            self.regionChanged.emit()

    def _clear_region(self):
        self._region_base = self._region_bounds = self._region_preview = None
        self._set_region_info()

    def _check_region_source(self):
        if self._region_base is not None:
            document, refs = self._region_base
            if document is not self._editor.doc or refs != self._region_refs():
                if self._press and self._press[0] == 'region':
                    self._reset_press()
                self._clear_region()
                self._set_region_info(error='选择或工程已变化，请重新打开区域分布')

    @Property('QVariantMap', notify=regionChanged)
    def regionInfo(self):
        return self._region_info

    @Slot(result=str)
    def beginRegion(self):
        self._clear_region()
        refs = self._region_refs()
        if self._editor.tool != 'region' or not 2 <= len(refs) <= region_layout.MAX_PARTS:
            self._set_region_info(error=f'请选择 2–{region_layout.MAX_PARTS} 个 PCB 元件')
            self.redraw()
            return ''
        self._region_base = self._editor.doc, refs
        self._region_spacing = f"{region_layout.default_spacing(self._editor.doc['pcb']):g}"
        self._set_region_info(count=len(refs))
        self.redraw()
        return self._region_spacing

    @Slot(str)
    def previewRegion(self, spacing):
        self._check_region_source()
        if self._editor.tool != 'region' or self._region_base is None:
            return
        self._region_spacing = spacing
        self._region_preview = None
        _, refs = self._region_base
        info = {'count': len(refs)}
        if self._region_bounds is not None:
            editor = self._editor
            left, top, right, bottom = self._region_bounds
            info['size'] = [round(right - left, 6), round(bottom - top, 6)]
            try:
                gap = float(spacing)
            except ValueError:
                info['error'] = '请输入有效的元件间距 (mm)'
            else:
                operation = {'op': 'pcb.place_region', 'refs': list(refs), 'bounds': self._region_bounds,
                             'spacing': gap, 'grid': editor.grids['pcb']}
                try:
                    moves = region_layout.plan(editor.doc['pcb'], operation, editor.catalog)
                except project.ProjectError as error:
                    info['error'] = str(error)
                else:
                    self._region_preview = operation, moves
                    info['ready'] = True
        self._set_region_info(**info)
        self.redraw()

    @Slot(result=bool)
    def applyRegion(self):
        self._check_region_source()
        if (self._editor.tool != 'region' or self._region_preview is None
                or (self._press and self._press[0] == 'region')):
            return False
        operation, moves = self._region_preview
        if self._editor.commit([operation], f'已在区域内摆放 {len(moves)} 个元件'):
            self._editor.setTool('select')
            return True
        return False

    @Slot()
    def paste(self):
        if self._table.cellMode:
            self._table.paste(False)
            return
        if (data := self._editor.read_clipboard()) is not None:
            self._clear()
            self._editor.start_paste(self._paste_preview(data))
            self.redraw()

    @staticmethod
    def _paste_preview(data):
        fragment, catalog, pages = data
        keys = frozenset(key for key, _ in fragments.entries(fragment['root'], 'schematic')) if fragment['view'] == 'schematic' else ()
        return fragment, catalog, pages, keys

    def _paste_offset(self, at):
        origin = self._editor.paste_data[0]['origin']
        position = self._snapped(at)
        return tuple(at - reference for at, reference in zip(position, origin))

    @Property('QVariantMap', notify=transferChanged)
    def transferInfo(self):
        return self._transfer_info

    def _layout_overlay(self, editor, tool, cursor, snapped):
        paste_preview, region_overlay = None, None
        floating, transfer_info = frozenset(), {}
        if tool == 'paste' and editor.paste_data and self._cursor is not None:
            fragment, catalog, pages, keys = editor.paste_data
            paste_preview = fragment, self._paste_offset(cursor), catalog, pages, keys
        elif tool == 'transfer' and editor.transfer_data:
            placements, error = editor.preview_transfer(snapped)
            transfer_info = {'count': len(editor.transfer_data[1]), 'error': error}
            if placements:
                floating = frozenset(item['ref'] for item in placements)
                paste_preview = {'view': 'pcb', 'objects': {'placement': placements}}, (0, 0), editor.catalog, {}, ()
        elif tool == 'module-layout' and editor.module_layout_draft:
            original, _, objects = editor.module_layout_draft
            count, tracks = len(objects['placement']), len(objects['track'])
            stale = original is not editor.doc
            error = '工程已变化，请重新选择模板' if stale else ''
            if editor.module_layout_feedback and tuple(snapped) == editor.module_layout_feedback[0]:
                error = error or editor.module_layout_feedback[1]
            transfer_info = {'count': count, 'error': error, 'title': f'复用布局布线 · {count} 个元件 · {tracks} 条走线'}
            if self._cursor is not None and not stale:
                floating = frozenset(item['ref'] for item in objects['placement'])
                paste_preview = {'view': 'pcb', 'objects': objects}, snapped, editor.catalog, {}, ()
        elif tool == 'array' and self._array_preview is not None:
            paste_preview = self._array_preview[1]
        elif tool == 'region':
            if self._region_bounds is not None:
                region_overlay = self._region_bounds, bool(self._region_info.get('error'))
            if self._region_preview is not None:
                _, moves = self._region_preview
                moved = [{**editor.item('placement', ref), 'at': at} for ref, at in moves.items()]
                paste_preview = {'view': 'pcb', 'objects': {'placement': moved}}, (0, 0), editor.catalog, {}, ()
        return paste_preview, region_overlay, floating, transfer_info
