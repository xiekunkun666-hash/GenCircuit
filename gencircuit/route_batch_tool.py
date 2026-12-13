import json

from PySide6.QtCore import QObject, Property, Signal, Slot

from . import board, fanout, project, route_cleanup
from .geometry import distance
from .validation import ProjectError


class RouteBatchTool(QObject):
    changed = Signal()
    spansChanged = Signal()

    def __init__(self, canvas):
        super().__init__(canvas)
        self.canvas = canvas
        self.active = False
        self.pick_pads = False
        self.picked = set()
        self.targets = {}
        self.selection = ()
        self.preview = None
        self.data = {}
        self.stack = ()

    @property
    def editor(self):
        return self.canvas.workbench

    @Property('QVariantList', constant=True)
    def fanoutTypes(self):
        return [{'value': value, 'label': label} for value, label in fanout.TYPES.items()]

    @Property('QVariantList', notify=spansChanged)
    def blindSpans(self):
        stack = self.stack
        return [{'label': f'{first} → {last}', 'span': [first, last]}
                for index, first in enumerate(stack) for last in stack[index + 1:]
                if (first, last) != board.OUTER_LAYERS and not (first != stack[0] and last != stack[-1])]

    @Property('QVariantMap', notify=changed)
    def report(self):
        return self.data

    @Property(bool, notify=changed)
    def picking(self):
        return self.active and self.pick_pads

    @Property(int, notify=changed)
    def selectedPads(self):
        return len(self.selection)

    def update_selection(self):
        if not self.active:
            return
        refs = {identity for kind, identity in self.editor.selection if kind == 'placement'}
        singles = {(identity,) for kind, identity in self.editor.selection if kind == 'pad'}
        updated = tuple(key for key in self.targets if (key in self.picked if self.pick_pads else key in singles or (len(key) == 2 and key[0] in refs)))
        if updated != self.selection:
            self.selection = updated
            self.invalidate()

    def document_changed(self):
        self.update_stack()
        if self.active:
            self.targets = board.pad_targets(self.editor.doc['pcb'], self.editor.catalog)
            self.picked.intersection_update(self.targets)
            self.update_selection()
        if self.active or self.preview:
            self.invalidate()

    def update_stack(self):
        if self.editor.copper != self.stack:
            self.stack = self.editor.copper
            self.spansChanged.emit()

    @Slot()
    def begin(self):
        self.active, self.pick_pads = True, False
        self.update_stack()
        self.picked.clear()
        self.targets = board.pad_targets(self.editor.doc['pcb'], self.editor.catalog)
        self.update_selection()
        self.invalidate()

    @Slot()
    def end(self):
        self.active = self.pick_pads = False
        self.targets, self.selection = {}, ()
        self.picked.clear()
        self.invalidate()

    @Slot(bool)
    def setPicking(self, enabled):
        if enabled != self.pick_pads:
            self.pick_pads = enabled
            self.update_selection()
            self.invalidate()

    @Slot()
    def clearPicks(self):
        self.picked.clear()
        self.update_selection()

    def pick(self, cursor):
        tolerance = min(4 / self.canvas.viewport()[0], 0.35)
        candidates = []
        if self.editor.shown_layers['Pads']:
            for key, (at, pad, _) in self.targets.items():
                shown = board.visible_pad(pad, self.editor.copper, self.editor.shown_layers, self.editor.active_layer)
                if shown is not None and board.hit_pad(cursor, at, shown, tolerance):
                    candidates.append((self.editor.active_layer not in board.pad_layers(pad, self.editor.copper), distance(at, cursor), key))
        if candidates:
            key = min(candidates)[2]
            if key in self.picked:
                self.picked.remove(key)
            else:
                self.picked.add(key)
            self.update_selection()

    @Slot()
    def invalidate(self):
        self.preview, self.data = None, {}
        self.publish()

    def publish(self):
        self.changed.emit()
        self.canvas.redraw()

    def overlay(self):
        plan = self.preview[2] if self.preview and self.preview[0] is self.editor.doc else None
        marks = [self.targets[key][0] for key in self.selection] if self.picking else []
        if not (plan or marks):
            return None
        return {'plan': plan, 'blocked': False, 'anchors': marks, 'reachable': (), 'stop': None, 'tuning': False}

    def set_preview(self, operation):
        if self.preview and self.preview[0] is self.editor.doc and self.preview[1] == operation:
            return self.preview[2]
        plan, _ = project.plan_routing(self.editor.doc['pcb'], operation, self.editor.catalog)
        self.preview = self.editor.doc, operation, plan
        return plan

    def show_fanout(self, plan, applied):
        rows = [{'label': '.'.join(row['pad']), 'net': row['net'] or '无网络',
                 'status': row['status'], 'text': row.get('reason', '移除扇出' if row['status'] == 'removed' else '生成扇出')}
                for row in plan.details['pads']]
        self.data = {'selected': plan.details['selected'], 'accepted': sum(row['status'] != 'skipped' for row in rows),
                     'rows': rows, 'tracks': len(plan.tracks), 'vias': len(plan.vias), 'applied': applied,
                     'canApply': plan.has_edits(), 'removing': plan.details['action'] == 'remove'}
        self.publish()

    @Slot(str, bool)
    def fanout(self, raw, apply):
        if not self.active or self.editor.view != 'pcb':
            return
        try:
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ProjectError('扇出选项必须是对象')
            operation = {**data, 'op': 'route.fanout', 'pads': self.selection}
            plan = self.set_preview(operation)
        except (ProjectError, ValueError) as error:
            self.preview, self.data = None, {'error': str(error)}
            self.publish()
            return
        if apply and plan.has_edits():
            accepted = sum(row['status'] != 'skipped' for row in plan.details['pads'])
            label = '新增扇出' if plan.details['action'] == 'add' else '移除扇出'
            if not self.editor.commit([operation], f'{label} · {accepted} 个焊盘 · 整批可撤销'):
                self.preview, self.data = None, {'error': self.editor.notice}
                self.publish()
                return
            self.preview = None
            self.show_fanout(plan, True)
        else:
            self.show_fanout(plan, False)

    @Slot(str, result=bool)
    def prepareClear(self, scope):
        if self.editor.view != 'pcb':
            return False
        self.invalidate()
        operation = {'op': 'route.clear', 'scope': scope}
        if scope != 'all':
            selection = [key for key in self.editor.selection if key[0] in ('track', 'via')]
            operation['objects'] = selection
            anchor = self.canvas._track_hit
            if scope == 'connection' and anchor and selection == [('track', anchor[0])]:
                operation['at'] = anchor[1]
        try:
            plan = self.set_preview(operation)
        except ProjectError as error:
            self.editor._announce(str(error), True)
            return False
        if not plan.has_edits():
            self.preview = None
            self.editor._announce('这个范围内没有可清除的走线')
            return False
        if scope != 'all':
            self.applyClear()
            return False
        self.data = {'scope': scope, 'tracks': len(plan.cuts), 'vias': len(plan.removed_vias)}
        self.publish()
        return True

    @Slot()
    def applyClear(self):
        if not self.preview or self.preview[0] is not self.editor.doc or self.preview[1]['op'] != 'route.clear':
            self.editor._announce('布线已变化，请重新选择清除范围', True)
            return
        _, operation, plan = self.preview
        label = route_cleanup.CLEAR_SCOPES[operation['scope']]
        self.invalidate()
        self.editor.commit([operation], f'清除布线 · {label} · {len(plan.cuts)} 条走线、{len(plan.removed_vias)} 个过孔')
