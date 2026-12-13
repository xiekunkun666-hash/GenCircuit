import json

from PySide6.QtCore import QObject, Property, Signal, Slot

from . import board, project
from .validation import ProjectError


class AutoRouteTool(QObject):
    changed = Signal()

    def __init__(self, canvas):
        super().__init__(canvas)
        self.canvas = canvas
        self.active = False
        self.preview = None
        self.data = {}

    @property
    def editor(self):
        return self.canvas.workbench

    @Property('QVariantMap', notify=changed)
    def report(self):
        return self.data

    @Property('QVariantList', notify=changed)
    def layers(self):
        return [{'value': 'auto', 'label': '自动选择共同铜层'},
                *({'value': layer, 'label': layer} for layer in self.editor.copper)] if self.editor else []

    def publish(self):
        self.changed.emit()
        self.canvas.redraw()

    def selection_nets(self, scope):
        editor = self.editor
        layout = editor.doc['pcb']
        names = set()
        if scope == 'all':
            return sorted(board.net_names(layout))
        if scope not in ('selected', 'devices'):
            raise ProjectError('未知的自动布线范围')
        highlighted = editor.highlighted_net
        if scope == 'selected' and highlighted in board.net_names(layout):
            names.add(highlighted)
        pins = board.pin_nets(layout)
        targets = board.pad_targets(layout, editor.catalog)
        for kind, identity in editor.selection:
            if kind == 'placement':
                names.update(net for (ref, _), net in pins.items() if ref == identity)
            elif scope == 'selected' and kind in ('pad', 'testpoint'):
                names.update(net for endpoint, (_, _, net) in targets.items()
                             if net and (endpoint == (identity,) or endpoint[0] == identity))
            elif scope == 'selected' and kind in ('track', 'via', 'pour'):
                item = next((item for item in {'track': layout['tracks'], 'via': layout['vias'],
                                               'pour': layout['pours']}[kind] if item['id'] == identity), None)
                if item and item.get('net'):
                    names.add(item['net'])
        return sorted(names)

    @Slot(str)
    def begin(self, scope):
        if self.editor.view != 'pcb':
            return
        self.active = True
        self.invalidate()
        self.data = {'scope': scope}
        self.publish()

    @Slot()
    def end(self):
        self.active = False
        self.invalidate()

    @Slot()
    def invalidate(self):
        self.preview = None
        self.data = {}
        self.publish()

    def document_changed(self):
        if self.preview and self.preview[0] is not self.editor.doc:
            self.invalidate()
        elif self.active:
            self.publish()

    def overlay(self):
        if not self.preview or self.preview[0] is not self.editor.doc:
            return None
        plan = self.preview[2]
        if not plan.tracks:
            return None
        return {'plan': plan, 'blocked': False, 'anchors': (), 'reachable': (), 'stop': None, 'tuning': False}

    @Slot(str, str)
    def run(self, scope, raw):
        if not self.active or self.editor.view != 'pcb':
            return
        try:
            options = json.loads(raw)
            if not isinstance(options, dict):
                raise ProjectError('自动布线选项必须是对象')
            nets = self.selection_nets(scope)
            if scope != 'all' and not nets:
                raise ProjectError('先高亮网络，或选中要布线的元件、焊盘或走线')
            operation = {'op': 'route.auto', **options}
            if scope != 'all':
                operation['nets'] = nets
            plan, _ = project.plan_routing(self.editor.doc['pcb'], operation, self.editor.catalog)
        except (ProjectError, ValueError) as error:
            self.preview = None
            self.data = {'scope': scope, 'error': str(error), 'rows': [], 'canApply': False}
            self.publish()
            return
        self.preview = self.editor.doc, operation, plan
        details = plan.details.get('auto_route', {})
        self.data = {'scope': scope, **details, 'rows': details.get('rows', []),
                     'tracks': len(plan.tracks), 'vias': len(plan.vias), 'canApply': plan.has_edits(),
                     'applied': False}
        self.publish()

    @Slot(result=bool)
    def applyPreview(self):
        if not self.preview or self.preview[0] is not self.editor.doc or not self.data.get('canApply'):
            self.data = {**self.data, 'error': '工程已变化，请重新预览', 'canApply': False}
            self.preview = None
            self.publish()
            return False
        _, operation, _ = self.preview
        if not self.editor.commit([operation], f'自动布线 · {self.data.get("routed", 0)} 条连接 · 整批可撤销'):
            self.data = {**self.data, 'error': self.editor.notice, 'canApply': False}
            self.preview = None
            self.publish()
            return False
        self.preview = None
        self.data = {**self.data, 'applied': True, 'canApply': False}
        self.publish()
        return True
