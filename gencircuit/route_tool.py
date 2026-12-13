from dataclasses import dataclass, field

from . import board, route_edit, routing
from .geometry import distance, project_point
from .validation import ProjectError


@dataclass
class RouteDraft:
    start: list
    layer: str
    steps: list = field(default_factory=list)
    reverse: bool = False
    definition: dict | None = None
    net: str | None = None

    @property
    def current_layer(self):
        return next((step['layer'] for step in reversed(self.steps) if 'layer' in step), self.layer)


@dataclass
class TuneDraft:
    track: dict
    segment: int
    start: float
    mate: dict | None
    span: tuple


@dataclass
class StretchDraft:
    track: dict
    field: str
    index: int
    origin: tuple
    anchor: tuple
    mate: dict | None = None


class RouteTool:
    def __init__(self, canvas):
        self.canvas = canvas
        self._context = None
        self.settings = dict(routing.DEFAULT_TUNE)
        self.step = 0.1
        self.clear()

    @property
    def editor(self):
        return self.canvas._editor

    @property
    def context(self):
        doc = self.editor.doc['pcb']
        if self._context is None or self._context.layout is not doc or self._context.catalog is not self.editor.catalog:
            self._context = routing.CopperCheck(doc, self.editor.catalog)
            self.pads = board.pad_targets(doc, self.editor.catalog)
            self._evaluated = None
        return self._context

    @property
    def active(self):
        return any(item is not None for item in (self.single, self.pair, self.stretch, self.tune))

    @property
    def layer(self):
        if draft := self.single or self.pair:
            return draft.current_layer
        if selection := self.stretch or self.tune:
            return selection.track['layer']
        return None

    def clear(self):
        self.single = self.pair = self.stretch = self.tune = None
        self.cursor = None
        self._evaluated = None

    def refresh(self):
        if self._context is not None and self._context.layout is not self.editor.doc['pcb']:
            self.clear()
            self._context = None

    def terminal_candidates(self, net, layer):
        context = self.context
        if self.editor.shown_layers['Pads']:
            for at, pad, name in self.pads.values():
                if name == net and layer in board.pad_layers(pad, context.stack) and context.terminal(at, net, layer):
                    yield tuple(at)
            for via in context.layout['vias']:
                if via['net'] == net and layer in board.via_layers(via, context.stack):
                    yield tuple(via['at'])
        for track in context.tracks.values():
            if track['net'] == net and track['layer'] == layer:
                yield tuple(track['points'][0])
                yield tuple(track['points'][-1])

    def ends_at(self, cursor):
        at, net, terminal = self.canvas._copper_target(cursor, include_pours=False)
        if not terminal or not net:
            return None
        layer = self.editor.active_layer
        draft = self.pair
        definition = draft.definition if draft else routing.pair_for(self.context.layout, net)
        if definition is None:
            raise ProjectError(f'{net} 还没加入差分对。请先在差分对管理器中配对。')
        nets = (definition['positive'], definition['negative'])
        if net not in nets:
            raise ProjectError('请选择当前差分对的端点，或在空白处添加拐点')
        index = nets.index(net)
        mate = nets[1 - index]
        excluded = [None, None]
        if draft and layer == draft.layer:
            excluded = draft.start
            if distance(at, excluded[index]) < 0.00001:
                return None
        candidates = [item for item in self.terminal_candidates(mate, layer)
                      if excluded[1 - index] is None or distance(item, excluded[1 - index]) > 0.00001]
        if not candidates:
            raise ProjectError(f'{layer} 上找不到另一根线 {mate} 的端点')
        closer = min(candidates, key=lambda item: (distance(at, item), item))
        return definition, [at, closer] if index == 0 else [closer, at]

    def pair_operation(self, step=None, finish=None):
        draft = self.pair
        data = {'op': 'route.pair', 'pair': draft.definition['id'], 'start': draft.start, 'layer': draft.layer,
                'steps': [*draft.steps, *([step] if step is not None else [])],
                'angle': self.editor.route_angle, 'reverse': draft.reverse, 'mode': self.editor.route_mode,
                'remove_loop': self.editor.remove_route_loop}
        if self.editor.route_width is not None:
            data['width'] = self.editor.route_width
        if finish:
            data['end'] = finish
        return data

    def waypoint(self, cursor):
        return {'at': self.canvas._snapped(cursor), 'reverse': (self.single or self.pair).reverse}

    def single_target(self, cursor):
        target, net, terminal = self.canvas._copper_target(cursor)
        if self.single and net != self.single.net:
            return self.canvas._snapped(cursor), None, False
        return target, net, terminal and net is not None

    def single_operation(self, step=None):
        draft = self.single
        return {'op': 'route.single', 'net': draft.net, 'layer': draft.layer, 'start': draft.start,
                'steps': [*draft.steps, *([step] if step is not None else [])], 'angle': self.editor.route_angle,
                'width': self.editor.width_for(draft.net), 'mode': self.editor.route_mode, 'remove_loop': self.editor.remove_route_loop}

    def single_waypoint(self, at):
        return {'at': at, 'reverse': self.single.reverse, 'angle': self.editor.route_angle}

    def single_feedback(self, cursor):
        draft = self.single
        target, _, terminal = self.single_target(cursor) if cursor is not None else (None, None, False)
        if not draft:
            return None, [target] if terminal else []
        last = draft.steps[-1]['at'] if draft.steps else draft.start
        if target is not None and distance(last, target) >= routing.TOLERANCE:
            return self.single_operation(self.single_waypoint(target)), [draft.start, *([target] if terminal else [])]
        return (self.single_operation() if draft.steps else None), [draft.start]

    def pair_feedback(self, cursor):
        draft = self.pair
        if cursor is None:
            return self.pair_operation() if draft and draft.steps else None, draft.start if draft else []
        current = self.ends_at(cursor)
        if not draft:
            return None, current[1] if current else []
        if current:
            return self.pair_operation(finish=current[1]), [*draft.start, *current[1]]
        if not draft.steps and min(distance(cursor, at) for at in draft.start) <= min(1, 5 / self.canvas.viewport()[0]):
            return None, draft.start
        return self.pair_operation(step=self.waypoint(cursor)), draft.start

    def picked_segment(self, cursor, only=None):
        context = self.context
        layer = self.editor.active_layer
        if not self.editor.shown_layers[layer] or not self.editor.can_pick('track'):
            return None
        tolerance = min(1.2, 6 / self.canvas.viewport()[0])
        items = {}
        for shape in context.neighbors((*cursor, *cursor), tolerance):
            if shape.key[0] != 'track' or layer not in shape.layers or (only is not None and shape.key[1] != only):
                continue
            if distance(cursor, project_point(cursor, shape.start, shape.end)) <= max(shape.radius, tolerance):
                items[shape.key[1]] = context.tracks[shape.key[1]]
        ranked = []
        for track in items.values():
            for index, (start, end) in enumerate(zip(track['points'], track['points'][1:])):
                closest = project_point(cursor, start, end)
                ranked.append((distance(cursor, closest), track['id'], index, closest))
        if not ranked:
            return None
        _, identity, index, closest = min(ranked)
        track, start, end = routing.track_segment(context, identity, index)
        return track, index, distance(start, closest) / distance(start, end), closest

    def matched_segment(self, track, index, fraction, max_offset=None):
        context = self.context
        if not (definition := routing.pair_for(context.layout, track['net'])):
            raise ProjectError(f'{track["net"]} 还没加入差分对')
        primary = routing.track_segment(context, track['id'], index)
        other_net = definition['negative'] if track['net'] == definition['positive'] else definition['positive']
        matches = []
        for other in context.tracks.values():
            if other['net'] != other_net or track['layer'] != other['layer']:
                continue
            for part, (start, end) in enumerate(zip(other['points'], other['points'][1:])):
                try:
                    offset, low, high, _ = routing.mate_interval(primary, (other, start, end), 0, 1)
                except ProjectError:
                    continue
                if low <= fraction <= high and high - low > 0.00001 and (max_offset is None or abs(offset) <= max_offset):
                    matches.append((abs(offset), -(high - low), other['id'], part, low, high))
        if not matches:
            raise ProjectError('请点选两根差分线在当前铜层上平行重叠的一段')
        _, _, identity, part, low, high = min(matches)
        return {'track': identity, 'segment': part}, (low, high)

    def stretch_selection(self, cursor, only=None, *, vertex=True):
        if cursor is None or not (target := self.picked_segment(cursor, only)):
            return None
        track, index, fraction, at = target
        if vertex:
            point_index = index + int(fraction >= .5)
            anchor = tuple(track['points'][point_index])
            if distance(anchor, cursor) <= min(1.0, 7 / self.canvas.viewport()[0]):
                return StretchDraft(track, 'vertex', point_index, cursor, anchor)
        try:
            _, gap = routing.pair_options(self.context.rules, (track['net'], track['net']), {})
            mate, _ = self.matched_segment(track, index, fraction, gap + track['width'] + .8)
        except ProjectError:
            mate = None
        return StretchDraft(track, 'segment', index, cursor, at, mate)

    def stretch_feedback(self, draft, cursor):
        data = None
        if cursor is not None:
            offset = self.canvas._snapped(routing.vector(draft.origin, cursor))
            shift = distance((0, 0), offset)
            if draft.field == 'segment':
                segment = draft.track['points'][draft.index:draft.index + 2]
                shift = abs(routing.dot(offset, routing.normal(routing.unit(*segment))))
            if shift > routing.TOLERANCE:
                data = {'op': 'route.stretch', 'track': draft.track['id'], draft.field: draft.index, 'offset': offset,
                        'angle': self.editor.route_angle, 'mode': self.editor.route_mode}
                if draft.mate:
                    data['mate'] = draft.mate
        return data, [draft.anchor]

    def tune_selection(self, cursor):
        if cursor is None or not (target := self.picked_segment(cursor)):
            return None
        track, index, fraction, at = target
        mate, span = (self.matched_segment(track, index, fraction) if self.editor.tool == 'tune-diff' else (None, (0, 1)))
        return TuneDraft(track, index, fraction, mate, span), at

    def tune_operation(self, cursor):
        draft = self.tune
        track, index = draft.track, draft.segment
        _, start, end = routing.track_segment(self.context, track['id'], index)
        projected = project_point(cursor, start, end)
        axis, full_length = routing.unit(start, end), distance(start, end)
        low, high = draft.span
        finish = max(low, min(high, distance(start, projected) / full_length))
        side = -1 if routing.dot(routing.vector(projected, cursor), routing.normal(axis)) < 0 else 1
        data = {'op': 'route.tune', 'track': track['id'], 'segment': index, 'range': [draft.start, finish],
                'side': side, **self.settings}
        if draft.mate:
            data['mate'] = draft.mate
        anchors = [routing.advance(start, axis, fraction * full_length) for fraction in data['range']]
        return data, anchors

    def evaluate(self, operation):
        context = self.context
        if self._evaluated and self._evaluated[0] == operation:
            return self._evaluated[1:]
        plan, error = None, ''
        try:
            plan = route_edit.preview(operation, context)
            context.verify(plan)
        except ProjectError as failure:
            error = str(failure)
            if plan is None and operation.get('mode') in ('push', 'walk'):
                try:
                    plan = route_edit.preview({**operation, 'mode': 'block'}, context)
                except ProjectError:
                    pass
        self._evaluated = operation, plan, error
        return plan, error

    def preview(self, cursor, dragging=None):
        tool = routing.STRETCH_TOOL if dragging else self.editor.tool
        if tool not in routing.TOOLS:
            return {}, None
        if cursor is not None:
            self.cursor = cursor
        elif self.active:
            cursor = self.cursor
        info = {'title': {'route': '单路布线', 'stretch': '拉伸导线', 'route-diff': '差分对布线',
                          'tune': '等长调节', 'tune-diff': '差分对等长调节'}[tool],
                'tool': tool, 'active': self.active or dragging is not None, 'hint': '', 'error': '', 'metrics': [],
                'layer': {'F.Cu': '顶层铜', 'B.Cu': '底层铜'}.get(self.editor.active_layer, self.editor.active_layer), 'ready': False}
        plan, anchors = None, []
        try:
            if tool == 'route':
                info['hint'] = '点击有网络的焊盘、过孔或走线' if not self.single else '空格 换方向 · V 换层 · Enter 完成'
                operation, anchors = self.single_feedback(cursor)
                if self.single:
                    info['title'] = self.single.net + ' · 单路布线'
                    info['detail'] = f'线宽 {self.editor.width_for(self.single.net):g} mm'
            elif tool == routing.PAIR_TOOL:
                info['hint'] = '点击焊盘、过孔或走线开始' if not self.pair else '空格 换走向  ·  V 成对换层  ·  Enter 完成'
                operation, anchors = self.pair_feedback(cursor)
                if self.pair:
                    info['title'] = self.pair.definition['name'] + ' · 差分对布线'
                    nets = (self.pair.definition['positive'], self.pair.definition['negative'])
                    overrides = {'width': self.editor.route_width} if self.editor.route_width is not None else {}
                    width, gap = routing.pair_options(self.context.rules, nets, overrides)
                    info['detail'] = f'线宽 {width:g}  /  铜间距 {gap:g} mm'
            elif tool == routing.STRETCH_TOOL:
                draft = dragging or self.stretch
                if draft:
                    operation, anchors = self.stretch_feedback(draft, cursor)
                    info['hint'] = '松手应用' if dragging else '再次点击应用 · Esc 取消'
                    info['detail'] = '差分线成对拉伸' if draft.mate else '移动拐点' if draft.field == 'vertex' else '拉伸线段'
                else:
                    operation = None
                    picked = self.stretch_selection(cursor)
                    anchors = [picked.anchor] if picked else []
                    info['hint'] = '点选线段或拐点，移动鼠标预览'
            else:
                info['hint'] = '点击直线段起点 · Tab 设置' if not self.tune else '移动预览 · 点击应用 · Tab 设置'
                if self.tune and cursor is not None:
                    operation, anchors = self.tune_operation(cursor)
                    if distance(*anchors) <= 3 / self.canvas.viewport()[0]:
                        operation = None
                else:
                    operation = None
                    picked = self.tune_selection(cursor)
                    anchors = [picked[1]] if picked else []
            if operation is not None:
                plan, info['error'] = self.evaluate(operation)
                if plan:
                    totals = plan.preview_lengths(self.context.totals, self.context.tracks)
                    info['metrics'] = [{'net': net, 'length': f'{after:.3f}', 'added': f'{after - before:+.3f}' if before else ''}
                                       for net, (before, after) in totals.items()]
                    paired = [value for net, value in totals.items() if net in plan.pair_nets] if plan.pair_nets else list(totals.values())
                    if len(paired) == 2 and tool != 'route':
                        first, second = paired
                        info['delta'] = f'{abs(first[1] - second[1]):.3f}'
                info['ready'] = not info['error']
        except ProjectError as error:
            info['error'] = str(error)
        blocked = bool(info['error'])
        reachable, stop = (), None
        if tool in routing.ROUTE_TOOLS:
            info['mode'] = routing.MODES[self.editor.route_mode]
        if blocked and tool == 'route' and self.editor.route_mode == 'block' and plan:
            reachable, stop = route_edit.blocked_prefix(self.context, plan.tracks)
        return info, {'plan': plan, 'anchors': anchors, 'blocked': blocked, 'tuning': tool in routing.TUNE_TOOLS,
                      'reachable': reachable, 'stop': stop}

    def save_tuning(self, values):
        try:
            data = {'corner': values['corner'], 'both_sides': values['both_sides'],
                    'spacing': float(values['spacing']), 'amplitude': float(values['amplitude'])}
            if values['add'].strip():
                data['add'] = routing.expression(values['add'])
            step = routing.number(float(values['step']), '间距步进 (mm)', 0.01, 100)
            settings = routing.tune_settings(data)
        except ProjectError as error:
            return str(error)
        except (KeyError, TypeError, ValueError):
            return '请输入有效的间距、振幅和步进 (mm)'
        self.settings, self.step = settings, step
        return ''

    def spacing(self, direction):
        self.settings['spacing'] = round(max(0.01, min(100, self.settings['spacing'] + direction * self.step)), 6)

    def accept(self, operation, message):
        if self.editor.commit([operation], message):
            self.clear()
            return True
        return False

    def check(self, operation):
        _, error = self.evaluate(operation)
        if error:
            raise ProjectError(error)

    def click(self, cursor, complete=False):
        if self.editor.tool == 'route':
            target, net, terminal = self.single_target(cursor)
            if not self.single:
                if net not in self.editor.pcb_nets():
                    raise ProjectError('请从带网络的焊盘、过孔或走线开始；刚改完原理图要先更新 PCB')
                self.single = RouteDraft(list(target), self.editor.active_layer, net=net)
                self.editor._announce(f'正在布线：{net} · {self.editor.active_layer} · {self.editor.width_for(net):g} mm')
            elif distance(target, self.single.steps[-1]['at'] if self.single.steps else self.single.start) >= routing.TOLERANCE:
                step = self.single_waypoint(target)
                operation = self.single_operation(step)
                if terminal or complete:
                    self.accept(operation, '已完成走线')
                else:
                    self.check(operation)
                    self.single.steps.append(step)
        elif self.editor.tool == routing.PAIR_TOOL:
            if not self.pair:
                _, net, terminal = self.canvas._copper_target(cursor, include_pours=False)
                if terminal and net and routing.pair_for(self.context.layout, net) is None:
                    self.canvas.diffPairRequested.emit()
                    raise ProjectError(f'先在差分对管理器中为 {net} 设置正、负网络')
                if picked := self.ends_at(cursor):
                    definition, start = picked
                    self.pair = RouteDraft(start, self.editor.active_layer, definition=definition)
                    self.editor._announce(f'已选中差分对 {definition["name"]}')
                else:
                    raise ProjectError('请点击当前铜层上有网络的焊盘、过孔或走线')
            elif picked := self.ends_at(cursor):
                self.accept(self.pair_operation(finish=picked[1]), '已完成差分对布线')
            else:
                step = self.waypoint(cursor)
                operation = self.pair_operation(step)
                if complete:
                    self.accept(operation, '已完成差分对布线')
                else:
                    self.check(operation)
                    self.pair.steps.append(step)
        elif self.editor.tool == routing.STRETCH_TOOL:
            if self.stretch:
                self.apply_stretch(self.stretch, cursor)
            elif picked := self.stretch_selection(cursor):
                self.stretch = picked
                self.editor.select(('track', picked.track['id']))
            else:
                raise ProjectError('请点击当前铜层的走线或拐点')
        elif self.tune:
            self.accept(self.tune_operation(cursor)[0], '已应用等长调节')
        elif picked := self.tune_selection(cursor):
            self.tune = picked[0]
        else:
            raise ProjectError('请点击当前铜层的走线直线段')

    def apply_stretch(self, draft, cursor):
        operation, _ = self.stretch_feedback(draft, cursor)
        if operation:
            self.accept(operation, '已拉伸走线')

    def finish(self, cursor):
        if self.single:
            operation, _ = self.single_feedback(cursor)
            if operation:
                self.accept(operation, '已完成走线')
        elif self.pair:
            operation, _ = self.pair_feedback(cursor)
            if operation:
                self.accept(operation, '已完成差分对布线')
        elif self.stretch and cursor is not None:
            self.apply_stretch(self.stretch, cursor)
        elif self.tune and cursor is not None:
            self.accept(self.tune_operation(cursor)[0], '已应用等长调节')

    def insert_vias(self, cursor, layer):
        if layer == self.editor.active_layer:
            return
        draft = self.single or self.pair
        if not draft:
            self.editor.setLayer(layer)
            return
        if cursor is None:
            raise ProjectError('请先在画布上选择过孔的位置')
        step = self.single_waypoint(self.canvas._snapped(cursor)) if self.single else self.waypoint(cursor)
        step['layer'] = layer
        if not self.editor.via_through:
            step['span'] = [self.editor.active_layer, layer]
        self.check(self.single_operation(step) if self.single else self.pair_operation(step))
        draft.steps.append(step)
        self.editor.setLayer(layer)
        self.editor._announce(f'已预览{"两个" if self.pair else "一个"}过孔，继续在 {layer} 布线')

    def back(self):
        draft = self.single or self.pair
        if draft and draft.steps:
            draft.steps.pop()
            self.editor.setLayer(draft.current_layer)
        else:
            self.clear()
