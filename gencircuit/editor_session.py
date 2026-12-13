from collections import defaultdict

from PySide6.QtCore import Property, Slot

from . import board, library, project, references, schematic
from .editor_data import AUTO_SELECTION, DISPLAY_LAYERS
from .editor_signals import documentChanged


class EditorSession:
    def _derive(self):
        library_changed = self.doc['library'] != self._library_data
        if library_changed:
            self._library_data = self.doc['library']
            self.catalog = library.Catalog(self._library_data)
        if self.symbol_key not in self.catalog.symbols:
            self.symbol_key = 'resistor'
        self.net_membership = {}
        self.short_aliases = {}
        self.wire_data = {}
        self.nets, self.erc, self.junctions = schematic.analyze(self.doc['schematic'], self.net_membership, self.catalog,
                                                               short_aliases=self.short_aliases, wire_data=self.wire_data)
        self.pages = {sheet['id']: sheet for sheet in self.sheets}
        self.sheet_owners = schematic.sheet_owners(self.sheets)
        self.part_sheets = {part['ref']: sheet['id'] for sheet in self.sheets for part in sheet['parts']}
        self.parts_by_ref = {part['ref']: part for part in schematic.all_parts(self.doc['schematic'])}
        self.parts_by_uid = {part[references.UID]: part for part in self.parts_by_ref.values()}
        self.places_by_uid = {place[references.UID]: place for place in self.doc['pcb']['placements']}
        self.net_pages = defaultdict(set)
        for net in self.nets:
            self.net_pages[net['name']].update(self.part_sheets[ref] for ref, _ in net['pins'])
        for sheet_id, memberships in self.net_membership.items():
            for entries in memberships.values():
                for name in set(entries.values()) - {None}:
                    self.net_pages[name].add(sheet_id)
        layout = self.doc['pcb']
        copper_input = {field: layout[field] for field in (*project.PCB_V2_FIELDS, *project.PCB_REGION_FIELDS, *project.PCB_PAD_FIELDS)}
        if library_changed or copper_input != self._fill_layout:
            self.fill = board.fill_pours(layout, catalog=self.catalog)
            self.keepouts = board.Keepouts(layout, self.catalog)
            self.route_rules = board.CopperRules(layout)
            self._fill_layout = copper_input
        self.drc, self.airwires = project.check_layout(self.doc, self.nets, self.fill, self.erc, self.catalog)

    def _replace(self, document, target=None, stamp=None, signature=None, keep_view=False, open_project=True):
        self._project_open = open_project
        self.doc = self.saved = document
        self.path, self.stamp, self.disk_signature = target, stamp, signature
        self.external = False
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.selection, self.selection_mode = (), 'rect'
        self.paste_data = self.image_draft = self.transfer_data = None
        self.tool = 'select'
        self.highlighted_net = ''
        self.pour_options['net'] = AUTO_SELECTION
        self.keepout_layers = 'all'
        if not keep_view:
            self.view, self.drawer = 'schematic', False
            self._board_flipped = False
            self.sheet_id = self.sheets[0]['id']
            self._find_query, self._find_document, self._find_result = None, None, {}
            self._set_find_index(-1)
        self._updated(settings=True, reset=not keep_view)

    def _updated(self, settings=False, reset=False):
        if self.transfer_data is not None:
            self.transfer_data, self.tool = None, 'select'
            settings = True
        if self.get_sheet() is None:
            self.sheet_id = self.sheets[0]['id']
            if self.view == 'schematic':
                self.tool, self.selection = 'select', ()
                self.paste_data = self.image_draft = None
            settings = True
        self.selection = tuple(key for key in self.selection if self.item(*key) is not None)
        self._derive()
        if self.highlighted_net and all(net['name'] != self.highlighted_net for net in self.view_nets()):
            self.highlighted_net = ''
            settings = True
        if self.pour_options['net'] not in (AUTO_SELECTION, None, *self.pcb_nets()):
            self.pour_options['net'] = AUTO_SELECTION
        if self.pad_net not in (AUTO_SELECTION, None, *self.pcb_nets()):
            self.pad_net = AUTO_SELECTION
        if self.testpoint_net not in (AUTO_SELECTION, None, *self.pcb_nets()):
            self.testpoint_net = AUTO_SELECTION
        copper = board.copper_layers(self.doc['pcb'])
        if copper != self.copper:
            self.copper = copper
            self.shown_layers = {key: self.shown_layers.get(key, True) for key in (*copper, *(row[0] for row in DISPLAY_LAYERS))}
            if self.active_layer not in copper:
                self.active_layer = 'F.Cu'
            if self.next_layer not in copper or self.next_layer == self.active_layer:
                self.next_layer = 'B.Cu' if self.active_layer != 'B.Cu' else 'F.Cu'
            if self.keepout_layers != 'all':
                self.keepout_layers = [layer for layer in self.keepout_layers if layer in copper] or 'all'
            settings = True
        self._sync_document_layout(reset)
        if reset:
            self.resetViewport.emit()
        if settings:
            self.settingsChanged.emit()
        self.documentChanged.emit()
        self.navigationChanged.emit()
        self.selectionChanged.emit()
        self.diagnosticsChanged.emit()

    def commit(self, ops, message='已更新工程'):
        try:
            ops = [{'sheet': self.sheet_id, **operation} if operation['op'] in project.SHEET_OPERATIONS else operation
                   for operation in ops]
            updated = project.apply(self.doc, ops)
            if any(item['op'] in ('track.add', 'track.update', 'via.add', 'via.update', 'pad.add', 'pad.update', 'pcb.place', 'pcb.flip',
                                  'testpoint.add', 'testpoint.update', 'selection.move', 'selection.paste', 'selection.duplicate') for item in ops):
                self.check_keepout_edits(updated['pcb'], self.catalog if updated['library'] == self._library_data else library.Catalog(updated['library']))
        except project.ProjectError as error:
            self._announce(str(error), True)
            return False
        if (self.view == 'schematic' and updated['schematic'] != self.doc['schematic'] and
                self._request_wire_merge(updated)):
            return False
        self._record_update(updated)
        self._announce(message)
        return True

    def _record_update(self, updated):
        if updated != self.doc:
            self.undo_stack.append(self.doc)
            self.undo_stack = self.undo_stack[-100:]
            self.redo_stack.clear()
            self.doc = updated
            self._updated()

    @Property(str, notify=documentChanged)
    def projectName(self):
        return self.doc['name']

    @Property(bool, notify=documentChanged)
    def hasProject(self):
        return self._project_open

    @Property(int, notify=documentChanged)
    def revision(self):
        return self.doc['revision']

    @Property(bool, notify=documentChanged)
    def dirty(self):
        return self.doc != self.saved

    @Property(bool, notify=documentChanged)
    def canUndo(self):
        return bool(self.undo_stack)

    @Property(bool, notify=documentChanged)
    def canRedo(self):
        return bool(self.redo_stack)

    @Slot()
    def undo(self):
        if self.undo_stack:
            self.redo_stack.append(self.doc)
            self.doc = {**self.undo_stack.pop(), 'revision': self.doc['revision']}
            self._updated()
            self._announce('已撤销')

    @Slot()
    def redo(self):
        if self.redo_stack:
            self.undo_stack.append(self.doc)
            self.doc = {**self.redo_stack.pop(), 'revision': self.doc['revision']}
            self._updated()
            self._announce('已重做')
