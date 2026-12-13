from shapely.geometry import LineString, box

from PySide6.QtCore import QObject, Property, Signal, Slot

from . import board, project
from .validation import ProjectError


MAX_CONNECTIONS = 64


class SketchRouteTool(QObject):
    changed = Signal()

    def __init__(self, canvas):
        super().__init__(canvas)
        self.canvas = canvas
        self.active = False
        self.phase = 'select'
        self.connections = []
        self.guides = []
        self.preview = None
        self.options = {'angle': 45, 'layer': 'auto', 'allow_vias': False}
        self.data = {}

    @property
    def editor(self):
        return self.canvas.workbench

    @Property('QVariantMap', notify=changed)
    def report(self):
        return self.data

    @Property('QVariantList', notify=changed)
    def layers(self):
        editor = self.editor
        return ([{'value': 'auto', 'label': '自动选择共同铜层'},
                 *({'value': layer, 'label': layer} for layer in editor.copper)] if editor else [])

    def publish(self):
        self.changed.emit()
        self.canvas.redraw()

    @Slot()
    def begin(self):
        if self.editor.view != 'pcb':
            return
        self.active = True
        self.phase = 'select'
        self.connections = []
        self.guides = []
        self.preview = None
        self.data = {'phase': self.phase, 'selected': 0, 'guidePoints': 0,
                     'status': '左键框选飞线；可一次选中多条'}
        self.publish()

    @Slot()
    def end(self):
        self.active = False
        self.phase = 'select'
        self.connections = []
        self.guides = []
        self.preview = None
        self.data = {}
        self.publish()

    @Slot(float, float, float, float)
    def selectBox(self, left, top, right, bottom):
        if not self.active or self.phase != 'select':
            return
        editor = self.editor
        targets = board.pad_targets(editor.doc['pcb'], editor.catalog)
        selection = box(min(left, right), min(top, bottom), max(left, right), max(top, bottom))
        connections = []
        for first, second in editor.airwires:
            if first not in targets or second not in targets:
                continue
            if LineString((targets[first][0], targets[second][0])).intersects(selection):
                connections.append((tuple(first), tuple(second)))
        if len(connections) > MAX_CONNECTIONS:
            self.connections = []
            self.preview = None
            self.data = {'phase': self.phase, 'selected': 0, 'guidePoints': 0,
                         'error': f'框选到 {len(connections)} 条飞线；请缩小范围（每次最多 {MAX_CONNECTIONS} 条）'}
        elif not connections:
            self.data = {'phase': self.phase, 'selected': 0, 'guidePoints': 0,
                         'error': '框内没有未布线飞线，请重新框选'}
        else:
            self.connections = connections
            self.guides = []
            self.preview = None
            self.phase = 'guide'
            self.data = {'phase': self.phase, 'selected': len(connections), 'guidePoints': 0,
                         'status': '已选中飞线，请在画布上单击添加草图拐点，再右键布线',
                         'rows': [{'label': f'{net} · {".".join(first)} → {".".join(second)}',
                                   'status': 'selected', 'text': '等待草图路径'}
                                  for first, second, net in self._selected_rows(targets)]}
        self.publish()

    def _selected_rows(self, targets):
        for first, second in self.connections:
            yield first, second, targets.get(first, (None, None, ''))[2]

    @Slot(float, float)
    def addGuidePoint(self, x, y):
        if not self.active or self.phase != 'guide':
            return
        at = (x, y)
        if self.guides and self.guides[-1] == at:
            return
        if len(self.guides) >= 128:
            self.data = {**self.data, 'error': '一条草图路径最多添加 128 个拐点'}
            self.publish()
            return
        self.guides.append(at)
        self.preview = None
        self.data = {**self.data, 'phase': self.phase, 'guidePoints': len(self.guides),
                     'status': '草图点已添加' if len(self.guides) < 2 else '正在检查整组草图走线'}
        if len(self.guides) >= 2:
            self._run_preview()
        self.publish()

    def _operation(self):
        return {'op': 'route.sketch',
                'connections': [[list(endpoint) for endpoint in pair] for pair in self.connections],
                'guide': [list(at) for at in self.guides], **self.options}

    def _run_preview(self):
        if len(self.guides) < 2 or not self.connections:
            self.preview = None
            return False
        operation = self._operation()
        try:
            plan, _ = project.plan_routing(self.editor.doc['pcb'], operation, self.editor.catalog)
        except (ProjectError, ValueError) as error:
            self.preview = None
            self.data = {**self.data, 'error': str(error), 'canApply': False, 'rows': []}
            return False
        self.preview = (self.editor.doc, operation, plan)
        details = plan.details.get('sketch_route', {})
        self.data = {**self.data, 'phase': self.phase, **details,
                     'selected': len(self.connections), 'guidePoints': len(self.guides),
                     'rows': details.get('rows', []), 'canApply': plan.has_edits(), 'error': ''}
        return True

    @Slot(str, str, bool)
    def setOptions(self, layer, angle, allow_vias):
        if layer not in {'auto', *self.editor.copper} or angle not in ('45', '90'):
            return
        self.options = {'layer': layer, 'angle': int(angle), 'allow_vias': allow_vias}
        if len(self.guides) >= 2:
            self._run_preview()
        self.publish()

    def overlay(self, cursor=None):
        if not self.active:
            return None
        plan = None
        if self.preview and self.preview[0] is self.editor.doc:
            plan = self.preview[2]
        guide = list(self.guides)
        if cursor is not None and self.phase == 'guide' and guide and tuple(cursor) != guide[-1]:
            guide.append(tuple(cursor))
        targets = board.pad_targets(self.editor.doc['pcb'], self.editor.catalog)
        anchors = [tuple(targets[endpoint][0]) for pair in self.connections for endpoint in pair
                   if endpoint in targets]
        return {'plan': plan, 'blocked': False, 'anchors': anchors, 'reachable': (),
                'stop': None, 'tuning': False, 'guide': guide}

    @Slot(result=bool)
    def finish(self):
        if not self.active:
            return False
        if self.phase == 'select':
            self.end()
            return True
        if not self.preview or self.preview[0] is not self.editor.doc:
            if not self._run_preview():
                self.publish()
                return False
        if not self.data.get('canApply'):
            self.publish()
            return False
        _, operation, plan = self.preview
        count, vias = len(plan.tracks), len(plan.vias)
        if not self.editor.commit([operation], f'草图自动布线 · {count} 条连接 · 整批可撤销'):
            self.preview = None
            self.data = {**self.data, 'canApply': False, 'error': self.editor.notice}
            self.publish()
            return False
        self.preview = None
        self.phase = 'select'
        self.connections = []
        self.guides = []
        self.data = {'phase': self.phase, 'selected': 0, 'guidePoints': 0,
                     'routed': count, 'vias': vias, 'applied': True,
                     'status': f'已布通 {count} 条连接，可 Ctrl+Z 撤销；继续框选下一组或右键退出'}
        self.publish()
        return True

    @Slot()
    def backPoint(self):
        if self.guides:
            self.guides.pop()
            self.preview = None
            self.data = {**self.data, 'phase': self.phase, 'guidePoints': len(self.guides),
                         'canApply': False, 'error': '',
                         'status': '已撤回最后一个草图拐点' if self.guides else '草图路径已清空'}
            if len(self.guides) >= 2:
                self._run_preview()
        elif self.phase == 'guide':
            self.connections = []
            self.phase = 'select'
            self.data = {'phase': self.phase, 'selected': 0, 'guidePoints': 0,
                         'status': '已取消当前飞线选择，请重新框选'}
        self.publish()

    def document_changed(self):
        if self.preview and self.preview[0] is not self.editor.doc:
            self.preview = None
            self.connections = []
            self.guides = []
            self.phase = 'select'
            if self.active:
                self.data = {'phase': self.phase, 'selected': 0, 'guidePoints': 0,
                             'error': '工程已变化，请重新框选飞线'}
                self.publish()
