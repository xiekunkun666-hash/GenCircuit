from collections import defaultdict
import base64
import json
from math import dist
from pathlib import Path
import re

from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QMimeData, QObject, Property, QStandardPaths, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication, QImage, QImageReader

from . import annotation, arrange, board, bom, bus, exchange, fragments, jump, layout_transfer, library, netgroups, network_marks, pad_outline, placement, pours, profile, project, references, routing, schematic, schematic_graphics, schematic_masks, schematic_table, search, storage, testpoints, toolbar, wire_markers
from .demo import led_demo
from .export import write_bom, write_gerber
from .library_editor import LibraryEditor
from .pad_outline_tool import DRAW_OUTLINE, EDIT_OUTLINE
from .recent import RecentProjects
from . import reuse
from .workspace import BOARD, PREVIEWS, SHEET, DocumentLayout, library_tab

SCHEMATIC_SIDES = {'': '跟随 PCB', **board.PLACEMENT_SIDES}

TOOLS = {
    'select': ('选择', '拖动空白处框选，Shift 加选，Ctrl 拖动复制；滚轮缩放，中键平移'),
    'pan': ('平移', '按住左键拖动画布，滚轮缩放'),
    'paste': ('粘贴', '移动鼠标预览，点击放置，Esc 取消'),
    'part': ('放置元件', '点击放置，R 旋转，Esc 结束放置'),
    'wire': ('画导线', '点击起点和终点；空白处加拐点，Enter 结束'),
    'bus': ('总线', '点击绘制总线路径，Enter 结束；用 W 接入或右键扇出分支'),
    'busentry': ('总线分支', ''),
    'port': ('网络端口', '点击引脚或导线放置，Tab 设置名称和增序，R 旋转'),
    'block': ('复用模块 / 层次图', '在右侧选择子图页，点击画布放置；双击符号进入子图页'),
    'label': ('网络标签', '在属性里输入网名，点击引脚或导线放置'),
    'connector': ('跨页连接标识', '输入网名后点引脚或导线放置；同名跨页相连，R 旋转'),
    'noconnect': ('非连接标识', '点一个故意不接的引脚；选中标识后按 Delete 可清除'),
    'short': ('短接符', '点击直导线插入，或在空白处放置后接上两端；R 旋转'),
    'junction': ('连接点标识', '移动到未连通的导线交叉处，吸附后点击连接'),
    'power': ('网络标识', '点击引脚或导线放置 · R 旋转 · 右侧修改名称和样式'),
    'diffmarker': ('差分对标识', '在差分网络的两条导线上分别放置标识 · R 旋转'),
    'schematic-testpoint': ('放置测试点', '点击引脚或导线放置单引脚测试点 · R 旋转 · Esc 结束'),
    'mask': ('屏蔽区域', '点击两个对角点 · Shift 绘制正方形 · Esc 取消'),
    'part-shield': ('元件屏蔽', '点选或框选元件 · Tab 调整规则 · Shift 临时反转 · Esc 退出'),
    'text': ('文本', '在属性里修改文字和字高，点击画布放置，R 旋转'),
    'route': ('单路布线', '从有网络的焊盘开始；V 按属性中的目标层换层，Enter 结束'),
    'stretch': ('拉伸导线', '点击线段或拐点 · 移动预览 · 再次点击应用 · Esc 取消'),
    'route-diff': ('差分对布线', '点击差分端点 · 空格切换走向 · V 成对换层 · Enter 完成 · Esc 取消'),
    'tune': ('等长调节', '点选直线段并移动鼠标预览 · Tab 设置 · 点击或 Enter 完成'),
    'tune-diff': ('差分对等长调节', '点选一对平行走线 · 两根一起加长 · Tab 设置 · Esc 取消'),
    'via': ('放过孔', '点击有网络的焊盘或走线，放置一个过孔'),
    'pad': ('放置焊盘', '在右侧设置焊盘，点击放置 · R 旋转 · Esc 结束'),
    DRAW_OUTLINE: ('放置异形焊盘', '点击绘制顶点 · L 切换拐角 · 右键或 Enter 闭合'),
    EDIT_OUTLINE: ('编辑焊盘形状', '拖动顶点 · 双击顶点输入坐标 · 双击边加点 · Delete 删点'),
    'testpoint': ('放置测试点', '在右侧设置测试点，点击放置 · R 旋转 · Esc 结束'),
    'padpick': ('拾取铜箔网络', '点击带网络的焊盘、走线、过孔或铺铜 · Esc 取消'),
    'outline': ('板框', ''),
    'cutout': ('挖槽', ''),
    'pour': ('铺铜区域', ''),
    'keepout': ('禁止区域', ''),
    'silkline': ('丝印折线', '点击放置各顶点，按 Enter 结束，Esc 取消'),
    'silktext': ('丝印文本', '在右侧输入文字和字高，点击放置，R 旋转'),
    'silkshape': ('丝印图形', ''),
    'measure': ('测量距离', '依次点选两点 · Esc 退出 · Shift+C 清除读数'),
    'array': ('阵列对象', '在右侧设置阵列，先看蓝色预览，再应用 · Esc 退出'),
    'region': ('元件区域分布', '在板上拖出一个矩形，预览后按 Enter 或点击应用'),
    'transfer': ('布局传递', '移动鼠标预览封装位置 · 点击放置 · Esc 或右键取消'),
    'module-layout': ('复用布局布线', '移动鼠标预览封装和走线 · 点击检查并放置 · Esc 或右键取消'),
    'graphic-polyline': ('折线', '逐点点击；右键或 Enter 完成，Backspace 退一个点'),
    'graphic-arc': ('圆弧', '先点起点和终点，再拉出圆弧'),
    'graphic-bezier': ('贝塞尔曲线', '依次选择起点、两个控制点、终点；右键或 Enter 完成'),
    'graphic-circle': ('圆形', '先点圆心，再点圆周'),
    'graphic-ellipse': ('椭形', '点击两个对角点'),
    'graphic-rect': ('矩形', '点击两个对角点'),
    'graphic-image': ('图片', '移动鼠标预览，点击嵌入图页；拖动图片角点调整大小'),
    'table': ('表格', '点击画布绘制表格 · Tab 设置行列与样式 · Esc 结束'),
}
SHAPE_TOOLS = ('outline', 'cutout', 'pour', 'keepout')
PROFILE_OBJECTS = (*SHAPE_TOOLS, 'silkshape')
GRAPHIC_TOOLS = tuple(f'graphic-{kind}' for kind in schematic_graphics.TYPES)
SILK_TOOLS = tuple(project.SILK_FIELDS)
PAD_TOOLS = ('pad', 'testpoint')
COPPER_TOOLS = (*routing.TOOLS, 'via', *PAD_TOOLS, DRAW_OUTLINE, 'padpick', 'pour')
SILK_NAMES = {layer: name for layer, (name, _) in board.SILK_LAYERS.items()}
SILK_IDS = {name: layer for layer, name in SILK_NAMES.items()}
VIEW_TOOLS = {'schematic': ('select', 'pan', 'paste', 'array', 'part', 'wire', 'bus', 'label', 'short', 'power', 'port', 'connector',
                           'noconnect', 'junction', 'diffmarker', 'schematic-testpoint', 'mask', 'part-shield', 'block', 'text', *GRAPHIC_TOOLS, 'table'),
              'pcb': ('select', 'pan', 'paste', 'array', 'region', 'transfer', 'module-layout', *routing.TOOLS, 'via', *PAD_TOOLS, DRAW_OUTLINE, EDIT_OUTLINE,
                      'padpick', 'measure', *SHAPE_TOOLS, *SILK_TOOLS)}
SHAPE_NAMES = {'rect': '矩形', 'circle': '圆形', 'polygon': '多边形'}
SILK_SHAPE_IDS = {SHAPE_NAMES[kind]: kind for kind in project.SILK_SHAPE_TYPES}
AUTO_NET, NO_NET, NET_PREFIX = '根据区域自动选网', '不连接网络', '网络：'
AUTO_SELECTION = object()
DISPLAY_LAYERS = (
    *((layer, name, color) for layer, (name, color) in board.SILK_LAYERS.items()),
    ('Pads', '焊盘 / 过孔', '#edbb62'),
    ('Edge.Cuts', '板框', '#cf93ff'), ('Bodies', '元件轮廓', '#a9bacd'), ('Rats', '飞线', '#879fe3'),
    ('Pours', '铺铜区域', '#679fff'), ('Keepouts', '禁止区域', '#e1a96c'),
)
COLLECTION = {kind: (view, field, identity) for view, kinds in fragments.VIEWS.items() for kind, (field, identity, _) in kinds.items()}
OBJECTS = {'part': ('元件', 'part'), 'wire': ('导线', 'wire'), 'label': ('网络标签', 'label'),
           **{kind: (TOOLS[kind][0], kind) for kind in ('bus', 'busentry', 'port', 'connector', 'noconnect', 'short', 'power', 'diffmarker', 'mask', 'block', 'text')},
           'placement': ('元件', 'part'), 'track': ('走线', 'route'), 'via': ('过孔', 'via'), 'pad': ('焊盘', 'pad'),
           **{kind: (TOOLS[kind][0], kind) for kind in SHAPE_TOOLS},
           'silkline': (TOOLS['silkline'][0], 'line'), 'silktext': (TOOLS['silktext'][0], 'text'),
           'silkshape': (TOOLS['silkshape'][0], 'rect'), 'graphic': ('图形 / 图片', 'line'), 'table': ('表格', 'table')}
VIEW_OBJECTS = {view: tuple(kind for kind, entry in COLLECTION.items() if entry[0] == view)
                + (('outline',) if view == 'pcb' else ()) for view in VIEW_TOOLS}
ROUTE_ANGLES = routing.ANGLES
MM_PER_MIL = 0.0254


def copper_name(layer):
    return {'F.Cu': '顶层铜', 'B.Cu': '底层铜'}.get(layer, f'内层铜 {layer[2:-3]}')


class Workbench(QObject):
    documentChanged = Signal()
    settingsChanged = Signal()
    selectionChanged = Signal()
    noticeChanged = Signal()
    pointerChanged = Signal()
    diagnosticsChanged = Signal()
    navigationChanged = Signal()
    recentProjectsChanged = Signal()
    modulesChanged = Signal()
    toolbarChanged = Signal()
    searchChanged = Signal()
    findIndexChanged = Signal()
    fitRequested = Signal()
    resetViewport = Signal()
    centerRequested = Signal(float, float)
    wireMergeRequested = Signal('QVariantMap')

    def __init__(self, startup=None, *, demo=False, settings=None):
        super().__init__()
        self.doc = led_demo() if demo else project.blank()
        self.saved = self.doc
        self._project_open = demo
        self._recent = RecentProjects(settings)
        self._module_settings = settings
        self._module_rows = self._load_module_rows()
        self._module_export = None
        self.module_draft = self.module_layout_draft = None
        self.module_layout_feedback = None
        self._toolbars = toolbar.ToolbarSettings(settings)
        self.path = None
        self.stamp = None
        self.disk_signature = None
        self.external = False
        self.undo_stack, self.redo_stack = [], []
        self.view, self.tool = 'schematic', 'select'
        self._board_flipped = False
        self._preview_input, self._preview_geometry = None, None
        self.sheet_id = self.sheets[0]['id']
        self.selection = ()
        self.selection_mode = 'rect'
        self._find_query, self._find_document, self._find_result = None, None, {}
        self._find_index = -1
        self._designator_preview = None
        self._sync_preview = None
        self._wire_pending = None
        self.documentChanged.connect(self.searchChanged.emit)
        self.clipboard_state = (False, False)
        self.paste_data = None
        self.transfer_data = None
        self.symbol_key = 'resistor'
        self.place_rotation = 0
        self.probe_rotation = 0
        self.shield_options = dict.fromkeys(schematic_masks.PART_FIELDS, False)
        self.label_text = 'GND'
        self.wire_name = ''
        self.marker_options = {'power': {'style': 'vcc', 'name': 'VCC', 'rotation': 0},
                               'diffmarker': {'name': '', 'rotation': 0}}
        self.bus_name = 'NET[0:7]'
        self.port_options = {'name': 'PORT1', 'direction': 'bidirectional', 'rotation': 0}
        self.port_step = 0
        self.block_source_id = ''
        self.block_copy = False
        self.connector_name, self.connector_direction, self.connector_rotation = 'SIG', 'bidirectional', 0
        self.short_rotation = 0
        self.text_value, self.text_size, self.text_rotation = '说明文字', 18, 0
        self.graphic_options = dict(schematic_graphics.DEFAULTS)
        self.image_draft = None
        self.route_width = None
        self.route_angle = 45
        self._route_settings = settings
        mode = settings.value('pcb-routing/mode', routing.DEFAULT_MODE, type=str) if settings is not None else routing.DEFAULT_MODE
        self.route_mode = mode if mode in routing.MODES else routing.DEFAULT_MODE
        self.active_layer = 'F.Cu'
        self.silk_layer, self.silk_active = 'F.SilkS', False
        self.silk_width = project.SILK_FIELDS['silkline'][3]['width']
        self.silk_shape_kind = 'rect'
        self.silk_value = 'PCB 标识'
        self.silk_size, self.silk_rotation = (project.SILK_FIELDS['silktext'][3][key] for key in ('size', 'rotation'))
        self.next_layer = 'B.Cu'
        self.via_through = True
        self.pad_options = {key: value for key, value in project.PAD_DEFAULTS.items() if key != 'net'}
        self.pad_net = AUTO_SELECTION
        self.testpoint_options = dict(testpoints.DEFAULTS)
        self.testpoint_net = AUTO_SELECTION
        self.shape_kind = 'rect'
        self.pour_options = dict(project.POUR_DEFAULTS, net=AUTO_SELECTION)
        self.keepout_layers = 'all'
        self.keepout_blocks = list(board.KEEPOUT_BLOCKS)
        self._fill_layout = None
        self._library_data = None
        self.copper = board.copper_layers(self.doc['pcb'])
        self.shown_layers = dict.fromkeys((*self.copper, *(row[0] for row in DISPLAY_LAYERS)), True)
        self.grid_visible = True
        self.grid_options = {'schematic': (5, 10, 20, 50), 'pcb': (0.1, 0.25, 0.5, 1.0)}
        self.grids = {'schematic': 10, 'pcb': 0.25}
        self.units = 'mm'
        self.pick_filters = {view: set(kinds) for view, kinds in VIEW_OBJECTS.items()}
        self.highlighted_net = ''
        self.notice, self.failed = ('已载入 LED 示例' if demo else '准备就绪'), False
        self.log = [{'message': self.notice, 'error': False}]
        self.drawer = False
        self._coordinates, self._zoom = 'X 0   Y 0', '100%'
        self._derive()
        self.library_editor = LibraryEditor(self)
        self._known_designs = self._design_documents()
        self.document_layout = DocumentLayout(self._known_designs, self.activeDesignDocument, self)
        self.document_layout.changed.connect(self._activate_workspace_document)
        if startup is not None:
            self.openProject(QUrl.fromLocalFile(str(Path(startup).resolve())))
        self.timer = QTimer(self)
        self.timer.setInterval(650)
        self.timer.timeout.connect(self.refresh_disk)
        self.timer.start()
        app = QGuiApplication.instance()
        if isinstance(app, QGuiApplication):
            self.clipboard = app.clipboard()
            self.clipboard.dataChanged.connect(self._clipboard_changed)
            self._clipboard_changed()
        else:
            self.clipboard = None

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

    @property
    def sheets(self):
        return self.doc['schematic']['sheets']

    def get_sheet(self, identity=None):
        return next((sheet for sheet in self.sheets if sheet['id'] == (identity or self.sheet_id)), None)

    def view_section(self):
        return self.get_sheet() if self.view == 'schematic' else self.doc['pcb']

    def schematic_pins(self, sheet=None):
        return schematic.pin_positions(self.get_sheet() if sheet is None else sheet, catalog=self.catalog, pages=self.pages)

    def view_key(self):
        return self.view, self.sheet_id if self.view == 'schematic' else ''

    def _design_documents(self):
        return (BOARD, *(SHEET + page['id'] for page in self.sheets)) if self._project_open else ()

    def _sync_document_layout(self, reset):
        designs = self._design_documents()
        previous, self._known_designs = self._known_designs, designs
        if reset:
            self.document_layout.sync(designs, self.activeDesignDocument, reset=True)
        else:
            opened = self.document_layout.keys
            kept = tuple(key for key in designs if key in opened or key not in previous)
            additional = (key for key in opened if key in PREVIEWS or
                          ((tab := library_tab(key)) is not None and self.library_editor.entry(tab) is not None))
            active = self.document_layout.active
            replacement = self.activeDesignDocument if active.startswith(SHEET) and active not in designs and self.activeDesignDocument in kept else None
            self.document_layout.sync((*kept, *additional), replacement)

    def _activate_workspace_document(self):
        key = self.document_layout.active
        if key != BOARD and self.tool in ('transfer', 'module-layout'):
            self.setTool('select')
        self.library_editor.activate(library_tab(key))
        if key == BOARD:
            self._select_design_view('pcb', self.sheet_id)
        elif key.startswith(SHEET):
            self._select_design_view('schematic', key[len(SHEET):])

    @Slot(str, result=bool)
    def openDocument(self, key):
        if not self._project_open:
            return False
        tab = library_tab(key)
        if key not in (*self._known_designs, *PREVIEWS) and (tab is None or self.library_editor.entry(tab) is None):
            return False
        opened = self.document_layout.keys
        if key not in opened:
            if key in self._known_designs:
                opened = (*(design for design in self._known_designs if design == key or design in opened),
                          *(other for other in opened if other not in self._known_designs))
            else:
                opened = (*opened, key)
        self.document_layout.sync(opened, key)
        return True

    @Property('QVariantMap', notify=documentChanged)
    def documentTitles(self):
        names = {BOARD: 'PCB1', PREVIEWS[0]: '2D 预览', PREVIEWS[1]: '3D 预览'}
        names.update({SHEET + page['id']: page['id'] if page['id'] == page['name'] else f'{page["id"]} · {page["name"]}'
                      for page in self.sheets})
        names.update({f'{kind}:{item["id"]}': item['name'] for kind in ('symbol', 'footprint') for item in self.doc['library'][kind]})
        return names

    @Property(str, notify=settingsChanged)
    def activeDesignDocument(self):
        return BOARD if self.view == 'pcb' else SHEET + self.sheet_id

    @Property(DocumentLayout, constant=True)
    def documentLayout(self):
        return self.document_layout

    def preview_board(self):
        layout = self.doc['pcb']
        key = layout, self.catalog, self.fill
        if self._preview_input is None or any(old is not current for old, current in zip(self._preview_input, key)):
            from .preview import make_board

            self._preview_geometry = make_board(layout, self.catalog, self.fill)
            self._preview_input = key
        return self._preview_geometry

    def _announce(self, text, error=False, entries=()):
        self.notice, self.failed = text, error
        self.log = [{'message': text, 'error': error}, *entries, *self.log][:150]
        self.noticeChanged.emit()

    def _signature(self):
        status = self.path.stat()
        return status.st_mtime_ns, status.st_ctime_ns, status.st_size

    def _read(self, target):
        for _ in range(2):
            before = target.stat()
            document, stamp = storage.load(target)
            after = target.stat()
            signature = after.st_mtime_ns, after.st_ctime_ns, after.st_size
            if (before.st_mtime_ns, before.st_ctime_ns, before.st_size) == signature:
                return document, stamp, signature
        raise storage.RevisionConflict('磁盘工程正在更新，请重试')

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

    @property
    def wire_merge_pending(self):
        return self._wire_pending is not None

    def _request_wire_merge(self, updated):
        diagram = updated['schematic']
        if diagram.get('wire_mode', 'strict') != 'strict':
            return False
        details = {}
        catalog = self.catalog if updated['library'] == self._library_data else library.Catalog(updated['library'])
        schematic.analyze(diagram, catalog=catalog, wire_data=details)

        def signature(item):
            return frozenset((mark['sheet'], mark['kind'], mark['id'], mark['name']) for mark in item['marks'])

        existing = {signature(item) for item in self.wire_data['conflicts']}
        if conflict := next((item for item in details['conflicts'] if signature(item) not in existing), None):
            self._wire_pending = self.doc, updated, conflict
            self.wireMergeRequested.emit(conflict)
            return True
        return False

    @Slot(str, str)
    def answerWireMerge(self, choice, name):
        pending, self._wire_pending = self._wire_pending, None
        if not pending:
            return
        original, updated, conflict = pending
        self.refresh_disk()
        if choice == 'cancel':
            self.selectionChanged.emit()
            return
        if original is not self.doc or self.external or self.view != 'schematic':
            self._announce('工程已变化，请重新连接网络', True)
            return
        if choice == 'short':
            self.setTool('short')
            self._announce('请选择放置短接符的位置，再连接两个网络')
        elif choice == 'merge':
            mark = conflict['marks'][0]
            try:
                updated = project.apply(updated, [{'op': 'network.merge', 'name': name,
                                                   **{key: mark[key] for key in ('sheet', 'kind', 'id')}}])
            except project.ProjectError as error:
                self._announce(str(error), True)
                self.selectionChanged.emit()
                return
            if not self._request_wire_merge(updated):
                self._record_update(updated)
                self._announce(f'已合并网络为 {name}')

    def _record_update(self, updated):
        if updated != self.doc:
            self.undo_stack.append(self.doc)
            self.undo_stack = self.undo_stack[-100:]
            self.redo_stack.clear()
            self.doc = updated
            self._updated()

    def check_keepout_edits(self, layout, catalog):
        if not layout['keepouts']:
            return
        previous = self.doc['pcb']
        keepouts = board.Keepouts(layout, catalog)
        for kind, collection in (('track', 'tracks'), ('via', 'vias'), ('pad', 'pads')):
            old = {item['id']: item for item in previous[collection]}
            changed = {item['id'] for item in layout[collection] if item['id'] not in old or
                       any(item.get(key) != old[item['id']].get(key) for key in item.keys() | old[item['id']].keys() if key != 'locked')}
            if changed:
                for shape in board.copper_shapes(layout, catalog):
                    if shape.key[0] == kind and shape.key[1] in changed:
                        identity = next(keepouts.copper(shape), None)
                        if identity:
                            raise project.ProjectError(f'{shape.key[1]} 进入禁止{board.KEEPOUT_BLOCKS[kind]}的区域 {identity}')
        placements = {item['ref']: item for item in previous['placements']}
        for place in layout['placements']:
            if place != placements.get(place['ref']) and (hits := keepouts.placement(place, self.copper)):
                raise project.ProjectError(f'{place["ref"]} 进入禁止放置元件的区域 {hits[0]}')

    def pcb_nets(self):
        return [item['name'] for item in board.networks(self.doc['pcb'])]

    def view_nets(self):
        return self.nets if self.view == 'schematic' else board.networks(self.doc['pcb'])

    def width_for(self, net):
        return self.route_width if self.route_width is not None else self.route_rules.route_width(net)

    def refresh_disk(self):
        if self.path is None:
            return
        try:
            signature = self._signature()
        except OSError:
            if not self.external:
                self.external = True
                self._announce('找不到磁盘上的工程，可以另存为', True)
                self.documentChanged.emit()
            return
        if signature == self.disk_signature:
            return
        if self.dirty:
            if not self.external:
                self.external = True
                self._announce('磁盘上有新版本。本地改动可以另存为', True)
                self.documentChanged.emit()
            return
        try:
            document, stamp, signature = self._read(self.path)
        except (OSError, project.ProjectError) as error:
            self.disk_signature = signature
            self.external = True
            self._announce(f'无法载入磁盘上的版本：{error}', True)
            self.documentChanged.emit()
            return
        if stamp != self.stamp:
            self._replace(document, self.path, stamp, signature, keep_view=True)
            self._announce(f'已载入磁盘上的版本 r{document["revision"]}')
        else:
            self.disk_signature = signature
            if self.external:
                self.external = False
                self.documentChanged.emit()

    @staticmethod
    def object_identity(kind, item):
        return f'{item["ref"]}.{item["pin"]}' if kind == 'noconnect' else item[COLLECTION[kind][2]]

    def item(self, kind, identity, sheet_id=None):
        if kind == 'outline':
            return self.doc['pcb']['outline']
        section, name, _ = COLLECTION[kind]
        contents = self.get_sheet(sheet_id) if section == 'schematic' else self.doc['pcb']
        return next((item for item in contents[name] if self.object_identity(kind, item) == identity), None) if contents else None

    def profile_item(self, target):
        item = self.item(*target)
        return item['shape'] if item is not None and target[0] != 'outline' else item

    def profile_visible(self, target):
        kind, identity = target
        if kind == 'pour':
            return self.shown_layers['Pours'] and self.shown_layers[self.item(kind, identity)['layer']]
        if kind == 'keepout':
            layers = self.item(kind, identity)['layers']
            return self.shown_layers['Keepouts'] and (layers == 'all' or any(self.shown_layers[layer] for layer in layers))
        return self.shown_layers['Edge.Cuts']

    def profile_locked(self, target):
        return target[0] in ('pour', 'pad') and self.item(*target).get('locked', False)

    def suggested_pour_net(self, shape):
        boundary = profile.Boundary(shape)
        counts = {}
        nets = set(self.pcb_nets())
        for item in board.copper_shapes(self.doc['pcb'], self.catalog):
            if (item.net in nets and self.active_layer in item.layers and profile.bounds_overlap(boundary.bounds, item.limits)
                    and item.outside_gap(boundary) <= profile.EPS):
                counts.setdefault(item.net, set()).add(item.key)
        return min(counts, key=lambda net: (net.upper() != 'GND', -len(counts[net]), net)) if counts else None

    def set_profile(self, kind, identity, shape):
        if kind == 'outline':
            return self.commit([{'op': 'pcb.outline', 'outline': shape}], '已更新板框')
        name = TOOLS[kind][0]
        if identity is not None:
            return self.commit([{'op': f'{kind}.update', 'id': identity, 'shape': shape}], f'已更新{name}')
        if kind == 'silkshape':
            return self.commit([{'op': 'silkshape.add', 'shape': shape, 'layer': self.silk_layer,
                                 'width': self.silk_width}], '已放置丝印图形')
        layout = self.doc['pcb']
        identity = project.next_id(layout[COLLECTION[kind][1]], {'cutout': 'Cut', 'pour': 'Pour', 'keepout': 'Keepout'}[kind])
        operation = {'op': f'{kind}.add', 'id': identity, 'shape': shape}
        if kind == 'pour':
            net = self.pour_options['net']
            operation.update({key: value for key, value in self.pour_options.items() if key not in ('priority', 'net')})
            operation.update(layer=self.active_layer, net=self.suggested_pour_net(shape) if net is AUTO_SELECTION else net)
        elif kind == 'keepout':
            operation.update(layers=self.keepout_layers, blocks=self.keepout_blocks)
        if not self.commit([operation], f'已放置{name}'):
            return False
        if kind in ('pour', 'keepout'):
            self.shown_layers['Pours' if kind == 'pour' else 'Keepouts'] = True
            if kind == 'pour':
                self.setLayer(self.active_layer)
            self.setTool('select')
            self.select((kind, identity))
        return True

    def new_via_span(self):
        return list(board.OUTER_LAYERS if self.via_through else (self.active_layer, self.next_layer))

    def draft_pad(self, at):
        if self.tool == 'testpoint':
            return {'number': next(testpoints.numbers(self.doc['pcb']['pads'])), **self.testpoint_options, 'at': at, 'testpoint': True}
        return {**self.pad_options, 'at': at}

    def place_pad(self, at):
        probe = self.tool == 'testpoint'
        draft = self.draft_pad(at)
        draft.pop('testpoint', None)
        operation = {'op': f'{self.tool}.add', **draft}
        net = self.testpoint_net if probe else self.pad_net
        if net is not AUTO_SELECTION:
            operation['net'] = net
        if self.commit([operation], '已放置测试点' if probe else '已放置独立焊盘'):
            if probe:
                self.testpoint_options.pop('number', None)
                self.selectionChanged.emit()
            self.reveal_pad(self.doc['pcb']['pads'][-1])

    def reveal_pad(self, item):
        pad = library.make_pad(item)
        self.shown_layers['Pads'] = True
        for layer in board.pad_layers(pad, self.copper):
            self.shown_layers[layer] = True
        self.settingsChanged.emit()

    def outline_notice(self, message, error):
        self._announce(message, error)

    def outline_seed(self, geometry):
        entries = self.doc['pcb']['pads']
        taken = {item['number'] for item in entries}
        number = next(str(index) for index in range(1, len(entries) + 2) if str(index) not in taken)
        return {**geometry, 'id': project.next_id(entries, 'Pad'), 'number': number, 'drill': 0,
                'side': 'B.Cu' if self.active_layer == 'B.Cu' else 'F.Cu', 'nets': sorted(self.pcb_nets())}

    def outline_place(self, identity, geometry, options):
        operation = {'op': 'pad.add', 'id': identity, **geometry, 'connection': options.get('connection', 'inherit')}
        if options.get('netMode', 'auto') != 'auto':
            operation['net'] = options['net'] if options['netMode'] == 'named' else None
        if not self.commit([operation], '已放置异形焊盘'):
            raise project.ProjectError(self.statusText)
        self.reveal_pad(self.item('pad', identity))
        self.setTool('select')
        self.select(('pad', identity))
        return True

    def outline_record(self):
        if self.view == 'pcb' and self.selected and self.selected[0] == 'pad':
            item = self.item(*self.selected)
            if item and item['shape'] == pad_outline.SHAPE and not item.get('locked'):
                return item
        return None

    def outline_update(self, previous, changed):
        if not self.commit([{'op': 'pad.update', 'id': previous['id'], 'outline': changed['outline']}], '已更新异形焊盘轮廓'):
            raise project.ProjectError(self.statusText)
        return True

    @Property(bool, notify=selectionChanged)
    def canEditPadOutline(self):
        return self.tool in ('select', EDIT_OUTLINE) and self.outline_record() is not None

    @Slot()
    def togglePadOutline(self):
        if self.tool == EDIT_OUTLINE or self.canEditPadOutline:
            if self.tool == 'select':
                self.reveal_pad(self.outline_record())
            self.setTool('select' if self.tool == EDIT_OUTLINE else EDIT_OUTLINE)

    @Property(bool, notify=selectionChanged)
    def canPickPadNet(self):
        return self.tool == 'select' and bool(self.selected and self.selected[0] == 'pad')

    @Slot()
    def beginPadNetPick(self):
        if self.canPickPadNet:
            self.setTool('padpick')

    def assign_pad_net(self, net):
        if self.tool != 'padpick' or not self.selected or self.selected[0] != 'pad':
            self.setTool('select')
        elif net not in self.pcb_nets():
            self._announce('请点击带网络的铜对象', True)
        else:
            probe = self.item(*self.selected).get('testpoint')
            entity = 'testpoint' if probe else 'pad'
            if self.commit([{'op': f'{entity}.update', 'id': self.selected[1], 'net': net}], f'{"测试点" if probe else "焊盘"}已连接到 {net}'):
                self.setTool('select')

    @Slot(str, str, str, bool, result=bool)
    def editPcbNet(self, action, name, new_name, assign):
        if self.view != 'pcb' or action not in ('add', 'rename', 'remove'):
            return False
        operation = {'op': 'pcb.net.' + action, 'name': name}
        if action == 'rename':
            operation['new_name'] = new_name
        ops = [operation]
        if action == 'add' and assign and self.canPickPadNet:
            ops.append({'op': 'pad.update', 'id': self.selected[1], 'net': name})
        if not self.commit(ops, {'add': '已新建 PCB 网络', 'rename': '已重命名 PCB 网络', 'remove': '已移除 PCB 网络'}[action]):
            return False
        if action == 'add' and assign and self.tool in PAD_TOOLS:
            if self.tool == 'testpoint':
                self.testpoint_net = name.strip()
            else:
                self.pad_net = name.strip()
            self.selectionChanged.emit()
        return True

    @Property('QVariantList', notify=documentChanged)
    def testpointNets(self):
        return sorted(self.pcb_nets(), key=str.casefold)

    @Property(int, notify=documentChanged)
    def testpointCount(self):
        return len(testpoints.entries(self.doc['pcb']))

    @Property('QVariantMap', constant=True)
    def testpointLimits(self):
        return {'perNet': testpoints.MAX_PER_NET, 'batch': testpoints.MAX_BATCH}

    @Slot(str, result=str)
    def generateTestpoints(self, payload):
        if self.view != 'pcb':
            return '请先打开 PCB 编辑器'
        reports = []
        try:
            options = project.mapping(json.loads(payload), '自动测试点', testpoints.REQUIRED, testpoints.OPTIONAL)
            updated = project.apply(self.doc, [{'op': 'testpoint.generate', **options}], reports=reports)
        except ValueError as error:
            return str(error)
        report = reports[0]
        self._record_update(updated)
        entries = []
        for key, label in (('added', '新增'), ('removed', '移除'), ('locked', '保留锁定的')):
            for item in report[key]:
                at_x, at_y = item['at']
                layer = library.PAD_LAYERS[testpoints.layer_of(item)]
                focus = {'view': 'pcb', 'kind': '' if key == 'removed' else 'pad', 'ref': item['id'], 'type': 'testpoint', 'at': item['at']}
                entries.append({'message': f'{label} {item["number"]} · {item["net"]} · {layer} · ({at_x:g}, {at_y:g}) mm',
                                'error': False, 'focus': focus})
        missing = report['missing']
        entries[:0] = [{'message': f'{row["net"]}：找到 {row["placed"]}/{row["requested"]} 个位置，缺 {row["missing"]} 个', 'error': True}
                       for row in missing]
        extra = f'，{len(missing)} 个网络数量不足' if missing else ''
        if report['locked']:
            extra += f'，保留 {len(report["locked"])} 个已锁定点'
        self._announce(f'测试点：新增 {len(report["added"])} 个，移除 {len(report["removed"])} 个{extra}', bool(missing), entries)
        return ''

    @property
    def selected(self):
        return self.selection[0] if len(self.selection) == 1 else None

    def select_many(self, targets):
        selection = tuple(dict.fromkeys(targets))
        if selection != self.selection:
            previous = self.selected
            self.selection = selection
            self.selectionChanged.emit()
            if any(item and item[0] in SHAPE_TOOLS for item in (previous, self.selected)):
                self.settingsChanged.emit()

    def select(self, target):
        self.select_many((target,) if target else ())

    def toggle_selection(self, target):
        self.select_many((key for key in self.selection if key != target) if target in self.selection else (*self.selection, target))

    def _clipboard_changed(self):
        content = self.clipboard.mimeData()
        self.clipboard_state = (content.hasFormat(fragments.MIME), content.hasImage()) if content else (False, False)
        self.selectionChanged.emit()
        self.library_editor.changed.emit()

    def capture_selection(self, selection=None):
        keys = self.selection if selection is None else selection
        return fragments.capture(self.doc, self.view, [key for key in keys if key[0] != 'outline'],
                                 self.sheet_id if self.view == 'schematic' else None, self.catalog)

    @Slot(result=bool)
    def copySelection(self):
        if not self.clipboard or not self.canCopy:
            return False
        try:
            omitted = self.view == 'pcb' and any(kind == 'placement' for kind, _ in self.selection)
            message = '已复制选中图元；元件封装请从原理图复制' if omitted else '已复制选中对象'
            return self.copy_fragment(self.capture_selection(), message)
        except project.ProjectError as error:
            self._announce(str(error), True)
            return False

    def copy_fragment(self, fragment, message='已复制选中对象'):
        if self.clipboard is None:
            return False
        try:
            payload = json.dumps(fragment, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
            if len(payload) > fragments.CLIPBOARD_LIMIT:
                raise project.ProjectError('对象剪贴板不能超过 32 MiB')
        except project.ProjectError as error:
            self._announce(str(error), True)
            return False
        content = QMimeData()
        content.setData(fragments.MIME, payload)
        self.clipboard.setMimeData(content)
        self._announce(message)
        return True

    @Slot()
    def cutSelection(self):
        if self.canCut and self.copySelection():
            self.remove()

    def read_clipboard(self, view=None):
        if self.clipboard is None:
            return None
        view = self.view if view is None else view
        content = self.clipboard.mimeData()
        if content is None:
            return None
        if content.hasFormat(fragments.MIME):
            try:
                payload = content.data(fragments.MIME)
                if payload.size() > fragments.CLIPBOARD_LIMIT:
                    raise project.ProjectError('对象剪贴板不能超过 32 MiB')
                fragment = json.loads(bytes(payload))
                from_footprint = view == 'pcb' and isinstance(fragment, dict) and fragment.get('view') == 'footprint'
                prepared = fragments.prepare(fragment, view, self.silk_layer if from_footprint else None)
                if from_footprint and not self.shown_layers[self.silk_layer]:
                    self.shown_layers[self.silk_layer] = True
                    self.settingsChanged.emit()
                return prepared
            except (ValueError, TypeError, KeyError, RecursionError) as error:
                self._announce(str(error) if isinstance(error, project.ProjectError) else '读不出对象剪贴板', True)
        elif view == 'schematic' and content.hasImage():
            self.use_image(self.clipboard.image())
        return None

    def start_paste(self, data):
        self.paste_data = data
        self.setTool('paste')

    def select_added(self, operation, message):
        before = {key for key, _ in fragments.entries(self.view_section(), self.view)}
        if not self.commit([operation], message):
            return False
        self.setTool('select')
        self.select_many(key for key, _ in fragments.entries(self.view_section(), self.view) if key not in before)
        return True

    def selection_operation(self, action, **fields):
        view = {'sheet': self.sheet_id} if self.view == 'schematic' else {'view': 'pcb'} if action != 'paste' else {}
        return {'op': 'selection.' + action, **view, **fields}

    @Property('QVariantList', notify=settingsChanged)
    def findKinds(self):
        return [{'key': key, 'name': name} for key, name in search.KINDS[self.view].items()]

    @Property('QVariantList', notify=settingsChanged)
    def findFields(self):
        available = {key for kind in search.KINDS[self.view] for key in search.KIND_FIELDS[kind]}
        return [{'key': '', 'name': '全部属性'}, *({'key': key, 'name': label} for key, label in search.FIELDS.items() if key in available)]

    @Property('QVariantList', notify=settingsChanged)
    def findScopes(self):
        names = {'sheet': '当前图页', 'hierarchy': '当前层次树', 'project': '全部图页', 'selection': '当前选中对象', 'board': '当前 PCB'}
        return [{'key': key, 'name': names[key]} for key in search.SCOPES[self.view]]

    @Property(str, notify=selectionChanged)
    def findSampleKind(self):
        return self.selection[0][0] if self.selection else ('part' if self.view == 'schematic' else 'placement')

    @Slot(str, result='QVariantList')
    def similarFields(self, kind):
        if kind not in search.KINDS[self.view]:
            return []
        sample = next((key for key in self.selection if key[0] == kind), None)
        row = next(search.records(self.doc, self.catalog, self.view, 'selection', self.sheet_id, [sample], (kind,),
                                  self.net_membership), None) if sample else None
        values = row.values if row else {}
        first = next((key for key in ('symbol', 'footprint', 'net', 'name', 'type', 'shape', 'text', 'layer') if values.get(key)), '')
        return [{'key': key, 'name': search.FIELDS[key], 'value': search.display(values.get(key)), 'preset': key == first}
                for key in search.KIND_FIELDS[kind]]

    @Property('QVariantMap', notify=searchChanged)
    def findResult(self):
        if not self._find_result:
            return {}
        return {**self._find_result, 'stale': self._find_document is not self.doc}

    @Property(int, notify=findIndexChanged)
    def findIndex(self):
        return self._find_index

    def _set_find_index(self, index):
        if index != self._find_index:
            self._find_index = index
            self.findIndexChanged.emit()

    def _store_find(self, query):
        try:
            result = search.report(self.doc, query, self.catalog, self.net_membership)
        except project.ProjectError as error:
            return str(error)
        self._find_query, self._find_document, self._find_result = query, self.doc, result
        self._set_find_index(-1)
        self.searchChanged.emit()
        return ''

    @Slot('QVariantMap', result=str)
    def findObjects(self, options):
        query = {**options, 'view': self.view}
        if self.view == 'schematic':
            query['sheet'] = self.sheet_id
        if options.get('scope') == 'selection':
            query['objects'] = self.selection
        if query.pop('refine', False):
            result = self.findResult
            if result.get('view') != self.view or result['stale'] or result['limited'] or not result['rows']:
                return '请先查找，再在结果中筛选'
            query['within'] = list(dict.fromkeys(tuple(row['key'][:3]) for row in result['rows']))
        return self._store_find(query)

    @Slot(int, result=bool)
    def focusFindResult(self, index):
        rows = self._find_result.get('rows', ())
        if self._find_document is not self.doc or not 0 <= index < len(rows):
            return False
        if self._find_result['view'] != self.view:
            self.setView(self._find_result['view'])
        row = rows[index]
        kind, identity = row['object']
        if kind == 'pad':
            self.shown_layers['Pads'] = True
        self.focusObject(*row['selection'], row['sheet'])
        if kind == 'pin':
            self._center_points([self.schematic_pins()[tuple(identity.split('.', 1))]])
        elif kind == 'pad' and '.' in identity:
            ref, pin = identity.split('.', 1)
            placement = self.item('placement', ref)
            at, _ = next((at, pad) for at, pad in board.placed_pads(placement, self.catalog.footprints[placement['footprint']]) if pad.number == pin)
            self._center_points([at])
        self._set_find_index(index)
        return True

    @Slot(int, result=bool)
    def stepFindResult(self, direction):
        count = len(self._find_result.get('rows', ()))
        if direction not in (-1, 1) or count == 0 or self._find_result['view'] != self.view:
            return False
        if self._find_index < 0:
            index = 0 if direction > 0 else count - 1
        else:
            index = (self._find_index + direction) % count
        return self.focusFindResult(index)

    @Slot(result=int)
    def selectFindResults(self):
        if self._find_document is not self.doc or self._find_result['view'] != self.view:
            return 0
        sheet = self.sheet_id if self.view == 'schematic' else ''
        targets = {hit.record.selectable: None
                   for hit in search.matches(self.doc, self._find_query, self.catalog, self.net_membership) if hit.record.sheet == sheet}
        if targets:
            self.setTool('select')
            self.select_many(targets)
            self._announce(f'当前页选中 {len(targets)} 个匹配对象')
        return len(targets)

    @Slot(str, int, result=str)
    def replaceFind(self, replacement, index):
        if self._find_document is not self.doc or self.view != 'schematic' or not self._find_result.get('replaceable'):
            return '没有可替换的结果，请重新查找'
        query = self._find_query
        operation = {'op': 'search.replace', 'query': query, 'replacement': replacement, 'local': True}
        if index >= 0:
            rows = self._find_result['rows']
            if index >= len(rows) or not rows[index]['replaceable']:
                return '请选择可替换的结果行'
            operation['target'] = rows[index]['key']
        old, selected = self.doc, self.selection
        if not self.commit([operation], '已替换当前结果' if index >= 0 else '已替换所有匹配项'):
            return self.notice
        names = {before['ref']: after['ref'] for before, after in zip(schematic.all_parts(old['schematic']), schematic.all_parts(self.doc['schematic']))
                 if before['ref'] != after['ref']}
        if names:
            self.select_many(references.renamed_key(key, names) for key in selected)
            if 'objects' in query:
                query = {**query, 'objects': [references.renamed_key(key, names) for key in query['objects']]}
            if 'within' in query:
                query = {**query, 'within': [(sheet, *references.renamed_key(key, names)) for sheet, *key in query['within']]}
        self._store_find(query)
        return ''

    @Property('QVariantMap', constant=True)
    def designatorChoices(self):
        def rows(values):
            return [{'key': key, 'name': name} for key, name in values.items()]

        return {'orders': rows(annotation.ORDERS), 'scopes': {mode: rows(scopes) for mode, scopes in annotation.SCOPES.items()},
                'actions': rows(annotation.ACTIONS), 'maxStart': annotation.MAX_START, 'bomFields': rows(bom.FIELDS)}

    @Property(int, notify=selectionChanged)
    def designatorSelectionCount(self):
        kind = 'part' if self.view == 'schematic' else 'placement'
        return sum(selected == kind for selected, _ in self.selection)

    @Slot('QVariantMap', result='QVariantMap')
    def previewDesignators(self, options):
        query = {**options, 'view': self.view, 'local': True}
        if type(start := query.get('start')) is float and start.is_integer():
            query['start'] = int(start)
        if self.view == 'schematic':
            query['sheet'] = self.sheet_id
        if query.get('scope') == 'selection':
            kind = 'part' if self.view == 'schematic' else 'placement'
            query['refs'] = [identity for picked_kind, identity in self.selection if picked_kind == kind]
        try:
            report = project.designator_plan(self.doc, query, self.catalog)
        except project.ProjectError as error:
            self._designator_preview = None
            return {'error': str(error), 'rows': [], 'count': 0, 'changed': 0}
        self._designator_preview = self.doc, self.view_key(), self.selection, query, report
        return report

    @Slot()
    def clearDesignatorPreview(self):
        self._designator_preview = None

    @Slot(result=str)
    def applyDesignators(self):
        if not self._designator_preview:
            return '请先查看位号预览'
        document, view_key, selected, query, report = self._designator_preview
        if document is not self.doc or view_key != self.view_key() or (query.get('scope') == 'selection' and selected != self.selection):
            self.clearDesignatorPreview()
            return '工程或选择已变化，请重新查看预览'
        if not report['changed']:
            return ''
        if not self.commit([{'op': 'designator.assign', **query}], f"已更新 {report['changed']} 个位号"):
            return self.notice
        self.clearDesignatorPreview()
        names = {row['ref']: row['new_ref'] for row in report['rows'] if row['ref'] != row['new_ref']}
        if names:
            self.select_many(references.renamed_key(key, names) for key in selected)
        return ''

    @Slot('QVariantList', result='QVariantMap')
    def previewBom(self, fields):
        try:
            rows = bom.grouped_rows(self.doc, bom.grouping(fields) if fields else None)
            parts = bom.included_parts(self.doc, self.catalog)
            return {'rows': rows, 'parts': len(parts), 'pending': sum(references.PENDING in part for part in parts)}
        except project.ProjectError as error:
            return {'error': str(error), 'rows': [], 'parts': 0, 'pending': 0}

    def use_image(self, image):
        try:
            schematic_graphics.check_image_size(image.width(), image.height())
            payload = QByteArray()
            buffer = QBuffer(payload)
            if not buffer.open(QIODevice.OpenModeFlag.WriteOnly) or not image.save(buffer, 'PNG'):
                raise project.ProjectError('图片转换成 PNG 失败')
            if payload.size() > schematic_graphics.IMAGE_BYTE_LIMIT:
                raise project.ProjectError('嵌入的 PNG 不能超过 6 MiB')
            self.image_draft = (base64.b64encode(bytes(payload)).decode('ascii'), image.width(), image.height())
            self.setTool('graphic-image')
            self.selectionChanged.emit()
        except project.ProjectError as error:
            self._announce(str(error), True)

    @Slot(QUrl)
    def openSchematicImage(self, url):
        if self.view != 'schematic' or not url.isLocalFile():
            return
        reader = QImageReader(url.toLocalFile())
        reader.setAutoTransform(True)
        size = reader.size()
        try:
            schematic_graphics.check_image_size(size.width(), size.height())
            image = reader.read()
            if image.isNull():
                raise project.ProjectError(f'无法打开图片：{reader.errorString()}')
            self.use_image(image)
        except project.ProjectError as error:
            self._announce(str(error), True)

    def write_pointer(self, at, zoom):
        if self.view == 'pcb':
            factor = self.display_factor
            precision = 3 if self.units == 'mm' else 2
            coordinates = f'X {at[0] * factor:.{precision}f}   Y {at[1] * factor:.{precision}f} {self.units}'
        else:
            coordinates = f'X {at[0]:.0f}   Y {at[1]:.0f}'
        zoom_text = f'{round(zoom * 100)}%'
        if (coordinates, zoom_text) != (self._coordinates, self._zoom):
            self._coordinates, self._zoom = coordinates, zoom_text
            self.pointerChanged.emit()

    @Property(str, notify=documentChanged)
    def projectName(self):
        return self.doc['name']

    @Property(bool, notify=documentChanged)
    def hasProject(self):
        return self._project_open

    @Property('QVariantList', notify=recentProjectsChanged)
    def recentProjects(self):
        return self._recent.rows

    @Property(str, notify=documentChanged)
    def filePath(self):
        return str(self.path) if self.path else ''

    @Property(str, notify=documentChanged)
    def fileName(self):
        return self.path.name if self.path else '未保存.gcp'

    @Property(int, notify=documentChanged)
    def revision(self):
        return self.doc['revision']

    @Property(bool, notify=documentChanged)
    def dirty(self):
        return self.doc != self.saved

    @Property(bool, notify=documentChanged)
    def conflict(self):
        return self.external

    @Property(bool, notify=documentChanged)
    def canUndo(self):
        return bool(self.undo_stack)

    @Property(bool, notify=documentChanged)
    def canRedo(self):
        return bool(self.redo_stack)

    @Property('QVariantMap', notify=navigationChanged)
    def counts(self):
        left, top, right, bottom = profile.bounds(self.doc['pcb']['outline'])
        sheet = self.get_sheet()
        return {'parts': len(sheet['parts']), 'wires': len(sheet['wires']), 'sheets': len(self.sheets),
                'nets': len(self.nets), 'placements': len(self.doc['pcb']['placements']), 'tracks': len(self.doc['pcb']['tracks']),
                'airwires': len(self.airwires), 'size': f'{right - left:g} × {bottom - top:g} mm', 'copper': len(self.copper)}

    @Property('QVariantList', notify=documentChanged)
    def sheetRows(self):
        return schematic.sheet_index(self.doc['schematic'])

    @Property(str, notify=settingsChanged)
    def currentSheet(self):
        return self.sheet_id

    @Property(str, notify=documentChanged)
    def proposedSheetName(self):
        return project.next_id(self.sheets, 'P')

    @Property(bool, notify=documentChanged)
    def globalLabels(self):
        return self.doc['schematic']['global_labels']

    @Slot(bool, result=bool)
    def setGlobalLabels(self, enabled):
        return self.commit([{'op': 'schematic.settings', 'global_labels': enabled}], '已更新网络标签连接范围')

    @Slot(str, result=bool)
    def createSheet(self, name):
        identity = self.proposedSheetName
        if self.commit([{'op': 'sheet.add', 'id': identity, 'name': name or identity}], '已新建图页'):
            self.setSheet(identity)
            return True
        return False

    @Slot(str, str, result=bool)
    def renameSheet(self, identity, name):
        return self.commit([{'op': 'sheet.update', 'id': identity, 'name': name}], '已重命名图页')

    @Slot(str, int, result=bool)
    def moveSheet(self, identity, offset):
        sheet = self.get_sheet(identity)
        if sheet is None:
            return False
        return self.commit([{'op': 'sheet.update', 'id': identity, 'index': self.sheets.index(sheet) + offset}], '已调整图页顺序')

    @Slot(str, result=bool)
    def removeSheet(self, identity):
        return self.commit([{'op': 'sheet.remove', 'id': identity}], '已删除图页；PCB 的变更请手动同步')

    @Property(str, notify=navigationChanged)
    def parentSheet(self):
        return self.sheet_owners.get(self.sheet_id, ('', ''))[0] if self.view == 'schematic' else ''

    @Slot()
    def goParent(self):
        if self.parentSheet:
            sheet, block = self.sheet_owners[self.sheet_id]
            self.focusObject('block', block, sheet)

    def block_candidates(self):
        chain, current = {self.sheet_id}, self.sheet_id
        while current in self.sheet_owners:
            current = self.sheet_owners[current][0]
            chain.add(current)
        return [sheet for sheet in self.sheets if sheet['id'] not in chain]

    def block_source(self):
        if self.module_draft is not None:
            return self.module_draft[1]
        choices = self.block_candidates()
        return next((sheet for sheet in choices if sheet['id'] == self.block_source_id), choices[0] if choices else None)

    def place_block(self, at):
        source = self.block_source()
        if source is None:
            self._announce('请先新建子图页并放置网络端口', True)
            return False
        if self.module_draft is not None:
            template, _ = self.module_draft
            operation = {'op': 'module.new', 'name': source['name']} if template is None else {'op': 'module.place', 'module': template}
            blocks = self.get_sheet()['blocks']
            if self.commit([{**operation, 'sheet': self.sheet_id, 'at': at}], f'已放置模块「{source["name"]}」'):
                added = self.get_sheet()['blocks'][len(blocks)]
                if template is None:
                    self.setTool('select')
                self.select_many([('block', added['id'])])
                return True
            return False
        copy = self.block_copy or source['id'] in self.sheet_owners
        return self.commit([{'op': 'block.add', 'child': source['id'], 'at': at, 'copy': copy}], '已放置层次图符号')

    @Slot(str)
    def useBlock(self, identity):
        if not any(sheet['id'] == identity for sheet in self.block_candidates()):
            self._announce('请选择当前图页及其父页之外的模块', True)
            return
        self.block_source_id = identity
        self.module_draft = None
        self.setTool('block')
        self.selectionChanged.emit()

    def _load_module_rows(self):
        if self._module_settings is None:
            return []
        try:
            rows = json.loads(self._module_settings.value('reuse-modules/v1', '[]', type=str))
        except (ValueError, RecursionError):
            return []
        return [row for row in rows[:40] if isinstance(row, dict) and isinstance(row.get('name'), str)
                and isinstance(row.get('path'), str) and isinstance(row.get('ports'), list)] if isinstance(rows, list) else []

    def _write_module_rows(self, rows):
        self._module_rows = rows[:40]
        if self._module_settings is not None:
            self._module_settings.setValue('reuse-modules/v1', json.dumps(self._module_rows, ensure_ascii=False))
        self.modulesChanged.emit()

    def _remember_module(self, target, module):
        rows = [row for row in self._module_rows if Path(row['path']) != target]
        self._write_module_rows([{'path': str(target), **reuse.info(module)}, *rows])

    @Property('QVariantList', notify=modulesChanged)
    def reuseModules(self):
        return self._module_rows

    @Property('QVariantList', notify=documentChanged)
    def moduleLayouts(self):
        return reuse.layouts(self.doc)

    @Slot(str, result=str)
    def prepareNewModule(self, name):
        if self.view != 'schematic':
            return '请先打开一个原理图页'
        try:
            name = project.title(name, '模块名称', 64)
            if any(page['name'].casefold() == name.casefold() for page in self.sheets):
                raise project.ProjectError('图页名称不能重复')
        except project.ProjectError as error:
            return str(error)
        self.module_draft = None, schematic.new_sheet('DraftModule', name)
        self.setTool('block')
        self.selectionChanged.emit()
        self._announce('点击放置模块符号，双击进入子图页添加端口')
        return ''

    @Slot(str, str, bool, result=str)
    def prepareModuleExport(self, root, name, with_pcb):
        try:
            self._module_export = reuse.capture(self.doc, root, name, with_pcb=with_pcb)
        except project.ProjectError as error:
            self._module_export = None
            return str(error)
        return ''

    @Slot(QUrl, result=bool)
    def saveModule(self, url):
        template, self._module_export = self._module_export, None
        if template is None or not url.isLocalFile():
            return False
        try:
            target = Path(url.toLocalFile()).resolve()
            if target == self.path:
                raise project.ProjectError('不能覆盖当前工程文件')
            reuse.save(target, template, force=True)
        except (OSError, project.ProjectError) as error:
            self._announce(str(error), True)
            return False
        self._remember_module(target, template)
        self._announce(f'已保存复用模块：{target.name}')
        return True

    @Slot()
    def cancelModuleExport(self):
        self._module_export = None

    @Slot(QUrl, result=bool)
    def registerModule(self, url):
        if not url.isLocalFile():
            return False
        try:
            target = Path(url.toLocalFile()).resolve()
            template = reuse.load(target)
        except (OSError, project.ProjectError) as error:
            self._announce(f'无法加入模块库：{error}', True)
            return False
        self._remember_module(target, template)
        self._announce(f'模块库已加入「{template["project"]["name"]}」')
        return True

    @Slot(str)
    def removeModule(self, path):
        self._write_module_rows([row for row in self._module_rows if row['path'] != path])

    @Slot(str, result=bool)
    def useModule(self, path):
        if self.view != 'schematic' or not any(row['path'] == path for row in self._module_rows):
            return False
        try:
            template = reuse.load(path)
        except (OSError, project.ProjectError) as error:
            self._announce(f'无法读取模块文件：{error}', True)
            return False
        source = reuse.tree(template['project']['schematic'], template['root'])[template['root']]
        self.module_draft = template, source
        self.setTool('block')
        self.selectionChanged.emit()
        self._announce(f'点击放置「{source["name"]}」 · Esc 退出')
        return True

    @Slot(str, result=str)
    def beginModuleLayout(self, root):
        if self.view != 'pcb':
            return '请先打开 PCB'
        try:
            _, objects = reuse.plan_layout(self.doc, root, (0, 0), self.catalog, verify=False)
        except project.ProjectError as error:
            return str(error)
        self.module_layout_draft = self.doc, root, objects
        self.module_layout_feedback = None
        self.setTool('module-layout')
        self.selectionChanged.emit()
        self._announce('移动鼠标预览 PCB 模板，点击后检查并放置')
        return ''

    def finish_module_layout(self, at):
        original, root, objects = self.module_layout_draft
        if original is not self.doc:
            self._announce('工程已变化，请重新选择复用模板', True)
            return False
        if not self.commit([{'op': 'module.layout', 'root': root, 'at': at}],
                           f'已放置模块的 {len(objects["placement"])} 个封装与 {len(objects["track"])} 条走线'):
            self.module_layout_feedback = tuple(at), self.statusText
            self.selectionChanged.emit()
            return False
        self.setTool('select')
        self.select_many(('placement', item['ref']) for item in objects['placement'])
        return True

    @Property('QVariantMap', notify=selectionChanged)
    def portPlacement(self):
        return {**self.port_options, 'step': self.port_step}

    @Slot(str, str, result=bool)
    def setPortPlacement(self, name, step):
        try:
            name = project.label_name(name)
            step = project.number(int(step), '端口名称增量', 0, 1000)
        except ValueError as error:
            self._announce(str(error) if isinstance(error, project.ProjectError) else '端口名称增量须为 0–1000 的整数', True)
            return False
        self.port_options['name'], self.port_step = name, step
        self.selectionChanged.emit()
        return True

    def place_port(self, anchor):
        name = self.port_options['name']
        if self.commit([{'op': 'port.add', 'anchor': anchor, **self.port_options}], f'已放置端口 {name}') and self.port_step:
            match = re.search(r'[0-9]+\Z', name)
            next_name = (name[:match.start()] + str(int(match[0]) + self.port_step).zfill(len(match[0]))
                         if match else name + str(self.port_step))
            if len(next_name) <= 64:
                self.port_options['name'] = next_name
                self.selectionChanged.emit()
            else:
                self._announce('端口名称已达 64 字符，按 Tab 缩短名称后再增序', True)

    @Property('QVariantMap', notify=documentChanged)
    def stackInfo(self):
        stackup = self.doc['pcb']['stackup']
        rows = []
        for index, layer in enumerate(self.copper):
            rows.append({'name': f'L{index + 1}  {copper_name(layer)}', 'value': f'{stackup["copper"][index]:g} mm', 'color': board.layer_color(layer)})
            if index < len(stackup['dielectric']):
                rows.append({'name': f'介质 {index + 1}', 'value': f'{stackup["dielectric"][index]:g} mm', 'color': '#7189a2'})
        return {'count': len(self.copper), 'thickness': f'{board.total_thickness(stackup):g}', 'rows': rows}

    @Slot(int, str, result=bool)
    def setStackup(self, count, thickness):
        try:
            value = float(thickness)
        except ValueError:
            self._announce('总板厚请输入毫米数', True)
            return False
        return self.commit([{'op': 'pcb.stackup', 'count': count, 'thickness': value}], f'已更新为 {count} 层铜板')

    @Property('QVariantMap', notify=selectionChanged)
    def keepoutScope(self):
        layers = self.item(*self.selected)['layers'] if self.selected and self.selected[0] == 'keepout' else self.keepout_layers
        return {'all': layers == 'all', 'active': self.active_layer, 'ids': list(self.copper if layers == 'all' else layers),
                'options': [{'id': layer, 'name': copper_name(layer), 'color': board.layer_color(layer)} for layer in self.copper]}

    @Slot(bool, 'QVariantList', result=bool)
    def setKeepoutLayers(self, all_layers, layers):
        try:
            targets = project.region_layers('all' if all_layers else layers, self.copper, '禁区')
        except project.ProjectError as error:
            self._announce(str(error), True)
            return False
        if self.selected and self.selected[0] == 'keepout':
            return self.commit([{'op': 'keepout.update', 'id': self.selected[1], 'layers': targets}], '已更新禁区铜层')
        if self.tool != 'keepout':
            return False
        self.keepout_layers = targets
        self.selectionChanged.emit()
        return True

    @Property('QVariantList', notify=documentChanged)
    def pourRows(self):
        return [{**{key: zone[key] for key in ('id', 'name', 'layer', 'priority')}, 'net': zone['net'] or '无网络',
                 'area': f'{sum(island.polygon.area for island in self.fill[zone["id"]]):.3f} mm²',
                 'color': board.layer_color(zone['layer'])}
                for zone in sorted(self.doc['pcb']['pours'], key=lambda item: (self.copper.index(item['layer']), -item['priority']))]

    @Property(str, notify=selectionChanged)
    def selectedPour(self):
        return self.selected[1] if self.selected and self.selected[0] == 'pour' else ''

    @Slot(str)
    def focusPour(self, identity):
        if (zone := self.item('pour', identity)) is None:
            return
        self.setView('pcb')
        self.setTool('select')
        self.shown_layers['Pours'] = True
        self.setLayer(zone['layer'])
        self.select(('pour', identity))
        left, top, right, bottom = profile.bounds(zone['shape'])
        self.centerRequested.emit((left + right) / 2, (top + bottom) / 2)

    @Slot(str, int)
    def movePour(self, identity, offset):
        if (selected := self.item('pour', identity)) is None:
            return
        rows = [item for item in self.pourRows if item['layer'] == selected['layer']]
        index = next(index for index, item in enumerate(rows) if item['id'] == identity)
        target = index + offset
        if not 0 <= target < len(rows):
            return
        rows.insert(target, rows.pop(index))
        self.commit([{'op': 'pour.update', 'id': item['id'], 'priority': len(rows) - index}
                     for index, item in enumerate(rows) if item['priority'] != len(rows) - index], '已调整本层铺铜顺序')

    @Slot(str)
    def removePour(self, identity):
        if identity:
            self.commit([{'op': 'pour.remove', 'id': identity}], '已删除铺铜')

    @Slot()
    def rebuildPours(self):
        self._fill_layout = None
        self._derive()
        self.documentChanged.emit()
        self.selectionChanged.emit()
        self.diagnosticsChanged.emit()
        self._announce(f'已重建铺铜：{len(self.fill)} 个区域，{sum(map(len, self.fill.values()))} 片铜皮')

    @Slot(result='QVariantMap')
    def boardRuleDraft(self):
        rules = self.doc['pcb']['rules']
        return {'stamp': exchange.stamp(self.doc, 'board-rules'),
                **{key: f'{rules[key]:g}' if key in rules else '' for key in (*board.DEFAULT_RULES, *board.OPTIONAL_RULES)}}

    @Slot(str, 'QVariantMap', result=str)
    def saveBoardRules(self, stamp, data):
        self.refresh_disk()
        if self.external or stamp != exchange.stamp(self.doc, 'board-rules'):
            return '工程已变化，请重新打开 PCB 设计规则'
        try:
            values = {key: float(data[key]) for key in board.DEFAULT_RULES}
            values.update({key: float(data[key]) if data[key].strip() else None for key in board.OPTIONAL_RULES if key in data})
        except (KeyError, TypeError, ValueError):
            return '请输入有效的规则尺寸（mm）'
        return '' if self.commit([{'op': 'pcb.rules', 'rules': values}], '已应用 PCB 设计规则') else self.notice

    @Slot(str, str, result='QVariantMap')
    def netGroupDraft(self, view, kind):
        if view not in exchange.TARGETS or kind not in netgroups.KINDS:
            return {}
        field, label, prefix, fields = netgroups.KINDS[kind]
        names = set(self.pcb_nets()) if view == 'pcb' else {net['name'] for net in self.nets}
        lengths = network_marks.lengths(self.doc['pcb']) if view == 'pcb' and kind == 'lengthgroup' else None
        rows = self.doc[view].get(field, [])
        pcb_rules = self.doc['pcb']['rules']
        defaults = {'max_delta': netgroups.DEFAULT_DELTA, 'clearance': pcb_rules['clearance'],
                    'track_width': self.doc['schematic'].get('pcb_widths', pcb_rules)['track_width'] if view == 'schematic' else pcb_rules['track_width'],
                    'via_diameter': board.DEFAULT_VIA['diameter'], 'via_drill': board.DEFAULT_VIA['drill']}
        return {'rows': rows, 'networks': [{'name': name, 'length': round(lengths.get(name, 0), 6) if lengths is not None else None}
                                          for name in sorted(names, key=lambda name: (schematic.natural_name(name), name))],
                'label': label, 'prefix': prefix, 'defaults': {key: defaults[key] for key in fields},
                'stamp': exchange.stamp(self.doc, f'{view}:{kind}')}

    @Slot(str, str, str, 'QVariantList', result=str)
    def saveNetGroups(self, view, kind, stamp, rows):
        if view not in exchange.TARGETS or kind not in netgroups.KINDS:
            return '未知的网络分组或编辑器'
        self.refresh_disk()
        if self.external or stamp != exchange.stamp(self.doc, f'{view}:{kind}'):
            return '工程已变化，请重新打开管理器'
        _, label, _, fields = netgroups.KINDS[kind]
        try:
            groups = [{**row, **{key: float(row[key]) for key in fields}} for row in rows]
        except (KeyError, ValueError, TypeError):
            return '请输入有效的规则尺寸（mm）'
        return '' if self.commit([{'op': f'{kind}.set', 'view': view, 'groups': groups}], f'已更新{label}') else self.notice

    @Property('QVariantList', constant=True)
    def powerStyles(self):
        return [{'key': key, 'label': label, 'glyph': 'power-' + key} for key, (label, _) in network_marks.POWER_STYLES.items()]

    @Slot(str)
    def setPowerStyle(self, style):
        if style in network_marks.POWER_STYLES:
            self.marker_options['power'].update(style=style, name=network_marks.POWER_STYLES[style][1])
            self.setTool('power')
            self.selectionChanged.emit()

    @Property(str, notify=documentChanged)
    def wireNetworkMode(self):
        return self.doc['schematic'].get('wire_mode', 'strict')

    @Slot(bool, str, result=bool)
    def saveSchematicSettings(self, global_labels, wire_mode):
        return self.commit([{'op': 'schematic.settings', 'global_labels': global_labels, 'wire_mode': wire_mode}], '已更新原理图网络设置')

    @Slot(str, result='QVariantMap')
    def wireNameDraft(self, identity):
        names = self.wire_data['wire_names'][self.sheet_id].get(identity, [])
        name = self.wire_name if not identity else names[0] if len(names) == 1 else ''
        choices = {item['name'] for item in self.nets if not item['name'].startswith('N$')} | set(names)
        choices.update(mark['name'] for collection in schematic.MARK_COLLECTIONS.values() for mark in self.get_sheet()[collection])
        return {'name': name, 'names': names, 'choices': sorted(choices, key=lambda item: (schematic.natural_name(item), item))}

    @Property('QVariantMap', notify=selectionChanged)
    def wireContext(self):
        if self.view != 'schematic' or not self.selected or self.selected[0] != 'wire' or len(self.selection) != 1:
            return {}
        identity = self.selected[1]
        return {'id': identity, 'net': self.net_membership[self.sheet_id]['wire'].get(identity) or ''}

    @Slot(str)
    def actOnWireNetwork(self, action):
        name = self.wireContext.get('net')
        if not name:
            return
        if action == 'select':
            self.select_many(('wire', identity) for identity, net in self.net_membership[self.sheet_id]['wire'].items()
                             if net == name and self.can_pick('wire'))
        elif action == 'highlight':
            self.highlighted_net = name
            self.settingsChanged.emit()

    @Slot(str, str, result=str)
    def saveWireName(self, identity, text):
        try:
            name = project.label_name(text) if identity or text.strip() else ''
        except project.ProjectError as error:
            return str(error)
        if identity:
            saved = self.commit([{'op': 'wire.name', 'id': identity, 'name': name}], '已更新导线名称')
            return '' if saved or self.wire_merge_pending else self.notice
        self.wire_name = name
        self.selectionChanged.emit()
        return ''

    @Slot(str, str, result='QVariantMap')
    def markerNameDraft(self, kind, identity):
        item = self.item(kind, identity) if kind in schematic.ANCHOR_COLLECTIONS else None
        return {'name': item['name'] if item else '', 'choices': self.wireNameDraft('')['choices'] if kind != 'diffmarker' else []}

    @Slot(str, str, str, result=str)
    def saveMarkerName(self, kind, identity, text):
        if kind not in ('label', *self.marker_options):
            return '无法编辑该标识的名称'
        saved = self.commit([{'op': kind + '.update', 'id': identity, 'name': text}], '已更新标识名称')
        return '' if saved or self.wire_merge_pending else self.notice

    @Slot(str, result='QVariantMap')
    def diffPairDraft(self, view):
        names = set(self.pcb_nets()) if view == 'pcb' else {item['name'] for item in self.nets}
        generated = self.wire_data['pairs'] if view == 'schematic' else ()
        return {'networks': sorted(names), 'rows': network_marks.pair_rows(self.doc[view], names, generated, pcb=view == 'pcb'),
                'stamp': exchange.stamp(self.doc, 'diffpairs:' + view)}

    @Slot(str, result='QVariantList')
    def suggestDiffPairs(self, view):
        draft = self.diffPairDraft(view)
        used = {frozenset(network_marks.pair_nets(row)) for row in draft['rows']}
        return [{**pair, 'id': pair['id'].replace('Auto', 'Guess', 1)} for pair in network_marks.infer_pairs(draft['networks'])
                if frozenset(network_marks.pair_nets(pair)) not in used]

    @Slot(str, str, 'QVariantList', result=str)
    def saveDiffPairs(self, view, stamp, rows):
        self.refresh_disk()
        if self.external or stamp != exchange.stamp(self.doc, 'diffpairs:' + view):
            return '工程已变化，请重新打开差分对管理器'
        return '' if self.commit([{'op': 'diffpair.set', 'view': view, 'pairs': rows}], '已更新差分对') else self.notice

    @Slot(result='QVariantMap')
    def schematicWidthDraft(self):
        existing = self.doc['schematic'].get('pcb_widths')
        rules = self.doc['pcb']['rules']
        fallback = {'track_width': rules['track_width'], 'route_width': self.route_rules.route_width(None),
                    'max_track_width': self.route_rules.maximum_width()}
        return {'enabled': existing is not None, **{key: f'{value:g}' for key, value in (existing or fallback).items()}}

    @Slot(bool, 'QVariantMap', result=str)
    def saveSchematicWidths(self, enabled, values):
        try:
            widths = {key: float(values[key]) for key in network_marks.WIDTH_FIELDS} if enabled else None
        except (KeyError, TypeError, ValueError):
            return '请输入有效的线宽 (mm)'
        return '' if self.commit([{'op': 'schematic.pcb_widths', 'widths': widths}], '已保存原理图的 PCB 线宽规则') else self.notice

    @Property('QVariantList', notify=documentChanged)
    def symbols(self):
        return library.catalog(self.catalog)

    @Property(LibraryEditor, constant=True)
    def libraryEditor(self):
        return self.library_editor

    @Property('QVariantMap', notify=documentChanged)
    def projectLibrary(self):
        return self.doc['library']

    @Property('QVariantList', notify=documentChanged)
    def libraryTemplates(self):
        return [{'id': key, 'name': symbol.name, 'count': len(symbol.pins)} for key, symbol in self.catalog.templates.items()]

    @Property('QVariantList', notify=documentChanged)
    def libraryFootprints(self):
        return [{'id': key, 'name': footprint.name, 'count': len(footprint.pads)} for key, footprint in self.catalog.footprints.items()]

    @Slot(str, str, 'QVariantMap', bool, result=bool)
    def saveLibrary(self, kind, identity, fields, update):
        if kind not in library.KINDS:
            return False
        operation = {**fields, 'op': f'library.{kind}.{"update" if update else "add"}', 'id': identity}
        verb = '已修改' if update else '已新建'
        return self.commit([operation], f'{verb}工程{library.KINDS[kind]} {identity}')

    @Slot(str, str, result=bool)
    def removeLibrary(self, kind, identity):
        return kind in library.KINDS and self.commit([{'op': f'library.{kind}.remove', 'id': identity}], f'已删除工程{library.KINDS[kind]} {identity}')

    @Slot(str, str, result=str)
    def matchLibrary(self, symbol_id, footprint_id):
        symbol = self.catalog.templates.get(symbol_id)
        footprint = self.catalog.footprints.get(footprint_id)
        if symbol is None or footprint is None:
            return '找不到符号或封装'
        if not symbol.pins:
            return '符号至少需要一个引脚'
        missing = {pin.number for pin in symbol.pins} - {pad.number for pad in footprint.pads}
        return '缺少焊盘：' + '、'.join(sorted(missing)) if missing else ''

    @Property('QVariantList', notify=documentChanged)
    def projectItems(self):
        return [{'id': part['ref'], 'name': self.catalog.symbols[part['symbol']].name, 'value': part['value'], 'sheet': self.part_sheets[part['ref']]}
                for part in self.parts_by_ref.values() if part['ref'] in self.wire_data['part_sheets']]

    @Property(bool, notify=navigationChanged)
    def currentSheetMasked(self):
        return self.view == 'schematic' and self.sheet_id in self.wire_data['masked_sheets']

    @Property('QVariantMap', notify=selectionChanged)
    def shieldDraft(self):
        style = self.doc['schematic'].get('shield_style', schematic_masks.SHIELD_STYLE)
        return {**self.shield_options, **style, 'selected': sum(kind == 'part' for kind, _ in self.selection),
                'patterns': [{'key': key, 'name': name} for key, name in schematic_masks.PATTERNS.items()]}

    @Slot('QVariantMap', bool, result=str)
    def configurePartShield(self, data, apply_selected):
        if self.view != 'schematic':
            return '请在原理图中设置元件屏蔽'
        try:
            project.mapping(data, '屏蔽设置', (*schematic_masks.PART_FIELDS, 'pattern', 'color'))
            options = schematic_masks.preferences(data)
            style = schematic_masks.shield_style({key: data[key] for key in schematic_masks.SHIELD_STYLE})
        except project.ProjectError as error:
            return str(error)
        changes = []
        if style != self.doc['schematic'].get('shield_style', schematic_masks.SHIELD_STYLE):
            changes.append({'op': 'schematic.settings', 'shield_style': style})
        if apply_selected:
            refs = [ref for kind, ref in self.selection if kind == 'part']
            if not refs:
                return '请先选中要设置的元件'
            changes.append({'op': 'part.shield', 'refs': refs, **options})
        if changes and not self.commit(changes, '已更新元件屏蔽设置'):
            return self.notice
        self.shield_options = options
        self.setTool('select' if apply_selected else 'part-shield')
        self.selectionChanged.emit()
        return ''

    def shield_parts(self, refs, inverted):
        if not refs:
            self._announce('没有选到元件，请点选或框选元件', True)
            return False
        rules = {key: value != inverted for key, value in self.shield_options.items()}
        if self.commit([{'op': 'part.shield', 'refs': refs, **rules}], f'已设置 {len(refs)} 个元件的屏蔽规则'):
            self.select_many(('part', ref) for ref in refs)
            return True
        return False

    @Property('QVariantMap', notify=selectionChanged)
    def maskInfo(self):
        if self.view == 'schematic' and self.selected and self.selected[0] == 'mask':
            if item := self.item(*self.selected):
                return {'id': item['id'], 'enabled': item['enabled']}
        return {}

    @Slot(result=bool)
    def toggleMask(self):
        if not (region := self.maskInfo):
            return False
        return self.commit([{'op': 'mask.update', 'id': region['id'], 'enabled': not region['enabled']}],
                           '已收起屏蔽区域' if region['enabled'] else '已展开屏蔽区域')

    @Property('QVariantList', notify=navigationChanged)
    def navigatorNets(self):
        rows = []
        local = self.doc['pcb']['local_nets'] if self.view == 'pcb' else ()
        lengths = network_marks.lengths(self.doc['pcb']) if self.view == 'pcb' else None
        counts = defaultdict(int)
        aliases = defaultdict(list)
        if self.view == 'pcb':
            for pad in self.doc['pcb']['pads']:
                counts[pad['net']] += 1
        else:
            for alias, canonical in {**self.short_aliases, **self.wire_data['aliases']}.items():
                aliases[canonical].append(alias.removeprefix('N$'))
        for net in self.view_nets():
            name = net['name']
            display = name[2:] if name.startswith('N$') and '/' in name else name
            pages = len(self.net_pages.get(name, ())) if self.view == 'schematic' else 0
            count = len(net['pins']) + counts[name]
            detail = f"{count} {'焊盘' if self.view == 'pcb' else '引脚'}"
            if aliases[name]:
                detail += ' · 短接 ' + '、'.join(sorted(aliases[name], key=schematic.natural_name))
            rows.append({'id': name, 'name': display, 'detail': detail + (f' · {pages} 页' if pages > 1 else ''),
                         'glyph': 'wire', 'local': name in local, 'length': lengths.get(name, 0) if lengths is not None else 0})
        return rows

    @Property('QVariantList', notify=navigationChanged)
    def navigatorNetGroups(self):
        section = self.doc[self.view]
        classes = [{'id': item['id'], 'name': item['name'], 'nets': item['nets']} for item in section.get('net_classes', ())]
        pairs = [*section.get('diff_pairs', ()), *(self.wire_data['pairs'] if self.view == 'schematic' else ())]
        lengths = [{'id': item['id'], 'name': item['name'], 'nets': item['nets']} for item in section.get('length_groups', ())]
        rows = [{'key': 'netclass', 'title': '网络类', 'glyph': 'netclass', 'groups': classes}]
        if self.view == 'pcb':
            pins = board.pin_nets(section)
            pins.update({(pad['id'],): pad['net'] for pad in section['pads']})
            rows.append({'key': 'airwires', 'title': '飞线', 'glyph': 'eye',
                         'nets': sorted({pins[first] for first, _ in self.airwires if pins.get(first) is not None})})
        rows.extend(({'key': 'diffpair', 'title': '差分对', 'glyph': 'diffmarker',
                      'groups': [{'id': pair['id'], 'name': pair['name'], 'nets': [pair['positive'], pair['negative']]} for pair in pairs]},
                     {'key': 'lengthgroup', 'title': '等长网络组', 'glyph': 'lengthgroup', 'groups': lengths}))
        return rows

    @Property('QVariantList', notify=navigationChanged)
    def navigatorObjects(self):
        rows = []
        for section in self.sheets if self.view == 'schematic' else (self.doc['pcb'],):
            for kind in VIEW_OBJECTS[self.view]:
                name, glyph = OBJECTS[kind]
                if kind == 'outline':
                    rows.append({'kind': kind, 'id': 'Edge.Cuts', 'name': name, 'detail': '', 'glyph': glyph, 'sheet': ''})
                    continue
                _, collection, _ = COLLECTION[kind]
                for item in section[collection]:
                    identity = self.object_identity(kind, item)
                    if kind in ('part', 'placement') and item.get('symbol'):
                        detail = f"{self.catalog.symbols[item['symbol']].name}  {item.get('value', '')}"
                    elif kind == 'block':
                        detail = self.pages[item['child']]['name']
                    elif kind == 'busentry':
                        detail = bus.members(self.item('bus', item['bus'], section['id'])['name'])[item['member']]
                    elif kind == 'table':
                        detail = f'{len(item["row_heights"])} 行 × {len(item["column_widths"])} 列'
                    elif kind == 'mask':
                        detail = '已展开 · 正在屏蔽' if item['enabled'] else '已收起 · 未屏蔽'
                    else:
                        detail = item.get('name') or item.get('text') or item.get('net') or item.get('footprint') or name
                    sheet_id = section.get('id', '')
                    if sheet_id and len(self.sheets) > 1:
                        detail = f'{sheet_id} · {detail}'
                    display_name = references.display(item) if kind in ('part', 'placement') else identity
                    if kind == 'pad' and item.get('testpoint'):
                        display_name = item['number']
                        detail = f'测试点 · {item["net"] or "未连接"}'
                    rows.append({'kind': kind, 'id': identity, 'name': display_name, 'detail': detail, 'glyph': glyph, 'sheet': sheet_id,
                                 'masked': kind == 'part' and identity not in self.wire_data['part_sheets']})
        return rows

    @Property(str, notify=settingsChanged)
    def highlightedNet(self):
        return self.highlighted_net

    @Property('QVariantList', notify=settingsChanged)
    def selectionFilters(self):
        return [{'kind': kind, 'name': OBJECTS[kind][0], 'checked': self.can_pick(kind)}
                for kind in VIEW_OBJECTS[self.view]]

    def can_pick(self, kind):
        return kind in self.pick_filters[self.view]

    @Slot(str, bool)
    def setSelectionAllowed(self, kind, allowed):
        if kind in VIEW_OBJECTS[self.view] and allowed != self.can_pick(kind):
            filters = self.pick_filters[self.view]
            (filters.add if allowed else filters.discard)(kind)
            self._filters_changed()

    @Slot(bool)
    def setAllSelectionAllowed(self, allowed):
        self.pick_filters[self.view] = set(VIEW_OBJECTS[self.view]) if allowed else set()
        self._filters_changed()

    def _filters_changed(self):
        self.select_many(key for key in self.selection if self.can_pick(key[0]))
        self.settingsChanged.emit()

    @Property(str, notify=settingsChanged)
    def selectionMode(self):
        return self.selection_mode

    @Slot(str)
    def setSelectionMode(self, mode):
        if mode in ('rect', 'toggle', 'inside', 'outside', 'polygon', 'polygon-outside', 'fence', 'zoom'):
            self.setTool('select')
            self.selection_mode = mode
            self.settingsChanged.emit()

    @Property(str, notify=settingsChanged)
    def mode(self):
        return self.view

    @Slot(str, result='QVariantList')
    def toolbarItems(self, view):
        return self._toolbars.items(view) if view in toolbar.VIEWS else []

    @Slot(str, result='QVariantList')
    def toolbarOptions(self, view):
        return [toolbar.item(view, key) for key in toolbar.available(view)] if view in toolbar.VIEWS else []

    @Slot(str, result='QVariantList')
    def defaultToolbarOrder(self, view):
        return list(toolbar.DEFAULTS.get(view, ()))

    @Property('QVariantMap', notify=toolbarChanged)
    def toolbarOrders(self):
        return {view: list(order) for view, order in self._toolbars.orders.items()}

    @Slot('QVariantMap', result=bool)
    def saveToolbarOrders(self, values):
        try:
            self._toolbars.save(values)
        except project.ProjectError as error:
            self._announce(str(error), True)
            return False
        self.toolbarChanged.emit()
        return True

    @Slot(QUrl, result='QVariantMap')
    def importToolbarOrders(self, url):
        if not url.isLocalFile():
            return {'error': '请选择本地工具栏配置文件'}
        try:
            return {'orders': toolbar.read_config(Path(url.toLocalFile()))}
        except (OSError, project.ProjectError) as error:
            return {'error': f'导入失败：{error}'}

    @Slot(QUrl, 'QVariantMap', result=str)
    def exportToolbarOrders(self, url, values):
        if not url.isLocalFile():
            return '请选择本地配置文件路径'
        try:
            target = Path(url.toLocalFile()).resolve()
            if target == self.path:
                raise project.ProjectError('导出目标不能是工程文件本身')
            storage.atomic_write(target, toolbar.encode_config(values))
        except (OSError, project.ProjectError) as error:
            return f'导出失败：{error}'
        return ''

    @Property(str, notify=settingsChanged)
    def activeTool(self):
        return self.tool

    @Property(str, notify=settingsChanged)
    def toolName(self):
        return TOOLS[self.tool][0]

    @property
    def active_shape_kind(self):
        return self.silk_shape_kind if self.tool == 'silkshape' else self.shape_kind

    @Property(str, notify=settingsChanged)
    def hint(self):
        if self.tool in PROFILE_OBJECTS:
            return {'rect': '点击两个对角点', 'circle': '先点圆心，再点圆周',
                    'polygon': '逐个点击顶点，点回起点或按 Enter 闭合'}[self.active_shape_kind]
        if self.selected and self.selected[0] in SHAPE_TOOLS:
            if self.profile_locked(self.selected):
                return '铺铜轮廓已锁定，可在右侧解锁'
            if self.profile_item(self.selected)['type'] == 'polygon':
                return '拖动区域上的方形控制点可调整顶点'
        if self.tool == 'select' and self.selection_mode in ('polygon', 'polygon-outside', 'fence'):
            return '依次点选顶点，按 Enter 或右键完成，Esc 取消'
        if self.tool == 'select' and self.selection_mode in ('inside', 'outside', 'zoom'):
            return '在画布上拖出一个矩形'
        return TOOLS[self.tool][1]

    @Property(str, notify=settingsChanged)
    def copperLayer(self):
        return self.active_layer

    @Property(str, notify=settingsChanged)
    def copperColor(self):
        return board.layer_color(self.active_layer)

    @Property(str, notify=settingsChanged)
    def drawingLayer(self):
        return self.silk_layer if self.silk_active else self.active_layer

    @Property('QVariantList', notify=settingsChanged)
    def layers(self):
        copper_rows = [(key, copper_name(key), board.layer_color(key)) for key in self.copper]
        return [{'id': key, 'name': name, 'color': color, 'visible': self.shown_layers[key],
                 'copper': key in self.copper, 'editable': key in self.copper or key in SILK_NAMES}
                for key, name, color in (*copper_rows, *DISPLAY_LAYERS)]

    @Property(str, notify=settingsChanged)
    def gridText(self):
        return self.gridChoices[self.gridChoice] + (f' {self.units}' if self.view == 'pcb' else '')

    @property
    def display_factor(self):
        return 1 / MM_PER_MIL if self.view == 'pcb' and self.units == 'mil' else 1

    @Property('QStringList', notify=settingsChanged)
    def gridChoices(self):
        return [f'{step * self.display_factor:.4g}' for step in self.grid_options[self.view]]

    @Property(int, notify=settingsChanged)
    def gridChoice(self):
        return self.grid_options[self.view].index(self.grids[self.view])

    @Slot(int)
    def setGridChoice(self, index):
        options = self.grid_options[self.view]
        if 0 <= index < len(options) and self.grids[self.view] != options[index]:
            self.grids[self.view] = options[index]
            self.settingsChanged.emit()

    @Property(str, notify=settingsChanged)
    def displayUnit(self):
        return self.units if self.view == 'pcb' else ''

    @Slot(str)
    def setDisplayUnit(self, unit):
        if self.view == 'pcb' and unit in ('mm', 'mil') and unit != self.units:
            self.units = unit
            self.settingsChanged.emit()

    @Property(int, notify=settingsChanged)
    def angleChoice(self):
        return ROUTE_ANGLES.index(self.route_angle)

    @Slot(int)
    def setAngleChoice(self, index):
        if 0 <= index < len(ROUTE_ANGLES) and self.route_angle != ROUTE_ANGLES[index]:
            self.route_angle = ROUTE_ANGLES[index]
            self.settingsChanged.emit()

    @Property(str, notify=settingsChanged)
    def routeMode(self):
        return self.route_mode

    @Slot(str)
    def setRouteMode(self, mode):
        if mode not in routing.MODES or self.route_mode == mode:
            return
        self.route_mode = mode
        if self._route_settings is not None:
            self._route_settings.setValue('pcb-routing/mode', mode)
        self.settingsChanged.emit()
        self._announce('布线模式：' + routing.MODES[mode])

    @Property(bool, notify=settingsChanged)
    def showGrid(self):
        return self.grid_visible

    @Property(str, notify=pointerChanged)
    def cursorText(self):
        return self._coordinates

    @Property(str, notify=pointerChanged)
    def zoomText(self):
        return self._zoom

    @Property(str, notify=noticeChanged)
    def statusText(self):
        return self.notice

    @Property(bool, notify=noticeChanged)
    def statusError(self):
        return self.failed

    @Property('QVariantList', notify=noticeChanged)
    def noticeLog(self):
        return self.log

    @Slot()
    def clearNoticeLog(self):
        self.log = []
        self.noticeChanged.emit()

    @Property(bool, notify=diagnosticsChanged)
    def drawerOpen(self):
        return self.drawer

    @Property('QVariantList', notify=diagnosticsChanged)
    def diagnostics(self):
        return self.erc if self.view == 'schematic' else self.drc

    @Property(int, notify=diagnosticsChanged)
    def errorCount(self):
        return sum(issue['severity'] == 'error' for issue in self.diagnostics)

    @Property(str, notify=selectionChanged)
    def selectionTitle(self):
        if len(self.selection) > 1:
            return f'已选中 {len(self.selection)} 个对象'
        if self.selected is None:
            return ''
        kind, identity = self.selected
        if kind == 'graphic':
            return schematic_graphics.TYPES[self.item(kind, identity)['type']] + f' · {identity}'
        if kind == 'pad':
            item = self.item(kind, identity)
            if item.get('testpoint'):
                return f'测试点 · {item["number"]}'
            if item['shape'] == pad_outline.SHAPE:
                return f'异形焊盘 · {identity}'
        if kind in ('part', 'placement'):
            item = self.item(kind, identity)
            identity = references.display(item)
            if item.get('symbol') == schematic.PROBE_SYMBOL:
                return f'测试点 · {identity}'
        return OBJECTS[kind][0] + f' · {identity}'

    @Property('QStringList', notify=selectionChanged)
    def selectedObject(self):
        return list(self.selected or ())

    @Property(bool, notify=selectionChanged)
    def canRemove(self):
        return any(self.removable_object(key) for key in self.selection)

    def removable_object(self, key):
        return key[0] != 'outline' and not (key[0] == 'pad' and self.profile_locked(key))

    @Property(bool, notify=selectionChanged)
    def canCopy(self):
        return fragments.copyable(self.view, (key for key in self.selection if key[0] != 'outline'))

    @Property(bool, notify=selectionChanged)
    def canArray(self):
        if not self.selection or any(kind == 'outline' for kind, _ in self.selection):
            return False
        return self.canCopy or (self.view == 'pcb' and any(kind == 'placement' for kind, _ in self.selection))

    @Property(bool, notify=selectionChanged)
    def canPlaceInRegion(self):
        return self.view == 'pcb' and sum(kind == 'placement' for kind, _ in self.selection) >= 2

    @Property(bool, notify=selectionChanged)
    def canCut(self):
        if not self.canCopy:
            return False
        if self.view == 'pcb':
            return all(key[0] in fragments.BOARD_RECORDS and self.removable_object(key) for key in self.selection)
        selected = set(self.selection)
        for kind, identity in self.selection:
            item = self.item(kind, identity)
            if kind == 'noconnect' and ('part', item['ref']) not in selected:
                return False
            if kind == 'busentry' and ('bus', item['bus']) not in selected:
                return False
        return True

    @Property(bool, notify=selectionChanged)
    def canPaste(self):
        has_fragment, has_image = self.clipboard_state
        return has_fragment or (self.view == 'schematic' and has_image)

    @Property(int, notify=selectionChanged)
    def selectionCount(self):
        return len(self.selection)

    @Property(int, notify=selectionChanged)
    def layoutCount(self):
        if any(not arrange.can_arrange(self.view, kind, self.item(kind, identity)) for kind, identity in self.selection):
            return 0
        return len(self.selection)

    @Property('QVariantList', constant=True)
    def alignCommands(self):
        return [{'mode': mode, 'name': label, 'shortcut': keys, 'method': side, 'minimum': 1 if mode == 'grid' else 2}
                for mode, (label, keys, _, side) in arrange.ALIGN.items()]

    @Property('QVariantList', constant=True)
    def distributeCommands(self):
        return [{'mode': mode, 'name': label, 'shortcut': '', 'method': method, 'minimum': 2 if method.endswith('-step') else 3}
                for mode, (label, _, method) in arrange.DISTRIBUTE.items()]

    @Slot(str, 'QVariantList', result=bool)
    def alignSelection(self, mode, reference):
        if mode not in arrange.ALIGN:
            return False
        fields = {'grid': self.grids[self.view]} if mode == 'grid' else {'reference': reference} if reference else {}
        return self.commit([self.selection_operation('align', objects=self.selection, mode=mode, **fields)], f'已{arrange.ALIGN[mode][0]}')

    @Slot(str, str, result=bool)
    def distributeSelection(self, mode, spacing):
        if mode not in arrange.DISTRIBUTE:
            return False
        fields = {}
        if arrange.DISTRIBUTE[mode][2].endswith('-step'):
            try:
                fields['spacing'] = project.number(float(spacing) / self.display_factor, '分布间距', 0, 100000)
            except (ValueError, OverflowError):
                self._announce('请输入有效的分布间距', True)
                return False
        return self.commit([self.selection_operation('distribute', objects=self.selection, mode=mode, **fields)], f'已完成{arrange.DISTRIBUTE[mode][0]}')

    @Property(bool, notify=selectionChanged)
    def canFlip(self):
        return bool(self.selected and self.selected[0] in ('placement', 'pad', *SILK_TOOLS) and not self.profile_locked(self.selected))

    @Property('QVariantList', notify=selectionChanged)
    def connectorLinks(self):
        if not self.selected or self.selected[0] != 'connector':
            return []
        source = self.item(*self.selected)
        return [{'sheet': sheet['id'], 'id': mark['id'], 'title': f'{sheet["name"]} · {mark["id"]}'}
                for sheet in self.sheets for mark in sheet['connectors']
                if (sheet['id'] == self.sheet_id or not ({sheet['id'], self.sheet_id} & self.sheet_owners.keys()))
                and mark['name'] == source['name'] and (sheet['id'] != self.sheet_id or mark['id'] != source['id'])]

    def signal_graphic(self):
        if self.view == 'schematic' and self.selected and self.selected[0] == 'graphic':
            item = self.item(*self.selected)
            if item is not None and item['type'] in schematic_graphics.CLOSED:
                return item
        return None

    @Property('QVariantList', notify=documentChanged)
    def associationRows(self):
        name = self.doc['name']
        rows = [{'id': 'schematic', 'name': '原理图', 'path': f'{name} / 原理图', 'depth': 0, 'glyph': 'wire'}]
        children = defaultdict(list)
        for page in self.sheets:
            children[self.sheet_owners.get(page['id'], ('', ''))[0]].append(page)
        pending = [(page, rows[0]['path'], 1) for page in reversed(children[''])]
        while pending:
            page, parent, depth = pending.pop()
            identity, label = page['id'], page['name']
            path = f'{parent} / {label}'
            rows.append({'id': SHEET + identity, 'name': label, 'path': path, 'depth': depth, 'glyph': 'file'})
            pending.extend((child, path, depth + 1) for child in reversed(children[identity]))
        rows.append({'id': BOARD, 'name': 'PCB', 'path': f'{name} / PCB', 'depth': 0, 'glyph': 'route'})
        return rows

    @Property('QVariantMap', notify=selectionChanged)
    def graphicSignal(self):
        item = self.signal_graphic()
        if item is None:
            return {}
        link = item.get('link', '')
        path = next((row['path'] for row in self.associationRows if row['id'] == link), '') if link else ''
        return {'id': item['id'], 'sheet': self.sheet_id, 'link': link, 'path': path, 'limit': schematic_graphics.CAPTION_LIMIT,
                'caption': item.get('caption', {**schematic_graphics.CAPTION_STYLE, 'text': ''})}

    def update_signal_graphic(self, **changes):
        item = self.signal_graphic()
        return bool(item and self.commit([{'op': 'graphic.update', 'id': item['id'], **changes}], '已更新信号框图'))

    @Slot(str, result=bool)
    def linkGraphic(self, target):
        return self.update_signal_graphic(link=target or None)

    @Slot(result=bool)
    def jumpGraphicLink(self):
        if not (item := self.signal_graphic()) or not (target := jump.association_target(self.doc['schematic'], item)):
            return False
        self.openDocument(target['document'])
        return True

    @Slot(str, result=bool)
    def editSignalText(self, text):
        item = self.signal_graphic()
        return bool(item and self.update_signal_graphic(caption={**item.get('caption', {}), 'text': text}))

    @Slot(str, str, result=bool)
    def editSignalStyle(self, key, value):
        item = self.signal_graphic()
        if item is None or key not in schematic_graphics.CAPTION_STYLE:
            return False
        try:
            if key in ('size', 'line_spacing'):
                value = float(value)
            elif key in ('bold', 'italic', 'underline'):
                value = value == 'true'
            return self.update_signal_graphic(caption={'text': '', **item.get('caption', {}), key: value})
        except ValueError:
            self._announce('请输入有效的文字字号或行距', True)
            return False

    @Slot()
    def resetSignalStyle(self):
        if (item := self.signal_graphic()) is not None:
            self.update_signal_graphic(caption={'text': item.get('caption', {}).get('text', '')})

    @Slot(bool, result=bool)
    def copySignalImage(self, transparent):
        from .paper import graphic_image

        if (item := self.signal_graphic()) is None:
            return False
        QGuiApplication.clipboard().setImage(graphic_image(item, transparent))
        self._announce('已复制信号框图图片')
        return True

    @Property(str, notify=selectionChanged)
    def probeLabel(self):
        if self.selected:
            kind, identity = self.selected
            if kind == 'part' and self.parts_by_ref[identity][references.UID] in self.places_by_uid:
                return '在 PCB 定位'
            if kind == 'placement' and self.item(kind, identity)[references.UID] in self.parts_by_uid:
                return '在原理图定位'
            if kind == 'block':
                return '展开子图页'
        return ''

    @Slot()
    def crossProbe(self):
        if self.probeLabel:
            kind, identity = self.selected
            if kind == 'part':
                place = self.places_by_uid[self.parts_by_ref[identity][references.UID]]
                self.setView('pcb')
                self.focusObject('placement', place['ref'])
            elif kind == 'block':
                self.setSheet(self.item('block', identity)['child'])
            else:
                part = self.parts_by_uid[self.item(kind, identity)[references.UID]]
                self.focusObject('part', part['ref'], self.part_sheets[part['ref']])

    @Property(bool, notify=selectionChanged)
    def canTransferLayout(self):
        return self.view == 'schematic' and any(kind == 'part' for kind, _ in self.selection)

    @Slot(result=bool)
    def beginLayoutTransfer(self):
        if not self.canTransferLayout:
            return False
        refs = [ref for kind, ref in self.selection if kind == 'part']
        source = {'sheet': self.sheet_id, 'refs': refs}
        try:
            rows = layout_transfer.plan(self.doc, refs, self.sheet_id, catalog=self.catalog)
        except project.ProjectError as error:
            self._announce(str(error), True)
            return False
        self.setView('pcb')
        self.transfer_data = source, rows
        self.setTool('transfer')
        self.select_many(('placement', row['ref']) for row in rows)
        self._announce(f'已选中 {len(rows)} 个 PCB 元件，请点击放置')
        return True

    def preview_transfer(self, at):
        _, rows = self.transfer_data
        placements = []
        try:
            placements = layout_transfer.positioned(rows, at, self.places_by_uid)
            layout_transfer.check(placements, self.keepouts, self.copper)
        except project.ProjectError as error:
            return placements, str(error)
        return placements, ''

    def finish_transfer(self, at):
        source, rows = self.transfer_data
        if not self.commit([{'op': 'pcb.transfer_layout', **source, 'at': at}], f'已传递 {len(rows)} 个元件的布局'):
            return False
        self.transfer_data = None
        self.setTool('select')
        return True

    @Property('QVariantList', notify=selectionChanged)
    def fields(self):
        def field(key, name, value, choices=None, readonly=False, kind='input', placeholder=''):
            return {'key': key, 'name': name, 'value': f'{value:g}' if type(value) in (int, float) else str(value),
                    'choices': list(choices or ()), 'readonly': readonly, 'kind': kind, 'placeholder': placeholder}

        def pour_fields(options, placing):
            options = {**pours.FILL_DEFAULTS, **options}
            net = options['net']
            choices = [NO_NET, *(NET_PREFIX + name for name in self.pcb_nets())]
            if placing:
                choices.insert(0, AUTO_NET)
            current = AUTO_NET if net is AUTO_SELECTION else NO_NET if net is None else NET_PREFIX + net
            if current not in choices:
                choices.append(current)
            targets = [field('pourNet', '网络', current, choices),
                       field('routeLayer' if placing else 'layer', '铜层', self.active_layer if placing else options['layer'], self.copper),
                       field('fill_style', '填充样式', pours.FILL_STYLES[options['fill_style']], pours.FILL_STYLES.values())]
            if options['fill_style'] != 'solid':
                targets.extend((field('grid_pitch', '网格间距 (mm)', options['grid_pitch']),
                                field('grid_width', '网格线宽 (mm)', options['grid_width'])))
            targets.extend((field('connection', '焊盘连接', project.POUR_CONNECTIONS[options['connection']], project.POUR_CONNECTIONS.values()),
                            field('keep_islands', '保留孤岛', options['keep_islands'], kind='toggle')))
            if options['connection'] == 'thermal':
                targets.extend((field('thermal_gap', '热焊盘间隙 (mm)', options['thermal_gap']),
                                field('spoke_width', '辐条宽度 (mm)', options['spoke_width'])))
            if not placing:
                islands = self.fill[options['id']]
                area = sum(island.polygon.area for island in islands)
                targets = [field('name', '铺铜名称', options['name']), field('priority', '优先级', options['priority']),
                           field('filled_area', '铜皮面积', f'{area:.3f} mm² · {len(islands)} 片', readonly=True),
                           field('locked', '锁定轮廓', options['locked'], kind='toggle'), *targets]
            return targets

        def keepout_fields(layers, blocks):
            return [field('keepoutLayers', '适用铜层', '所有铜层' if layers == 'all' else '、'.join(layers), kind='layers'),
                    *(field('block_' + kind, '禁止' + label, kind in blocks, kind='toggle') for kind, label in board.KEEPOUT_BLOCKS.items())]

        def connector_fields(name, direction, rotation, name_key='name', name_label='网络名'):
            return [field(name_key, name_label, name),
                    field('direction', '样式', schematic.CONNECTOR_DIRECTIONS[direction], schematic.CONNECTOR_DIRECTIONS.values()),
                    field('rotation', '角度', rotation, ('0', '90', '180', '270'))]

        def silk_layer(layer):
            return field('silkLayer', '丝印层', SILK_NAMES[layer], SILK_IDS)

        def graphic_fields(kind, item):
            if kind == 'image':
                return []
            fields = [field('graphicWidth', '线宽', item['width']), field('graphicColor', '线色', item['color']),
                      field('graphicStyle', '线型', schematic_graphics.STYLES[item['style']], schematic_graphics.STYLES.values())]
            if kind in schematic_graphics.CLOSED:
                fields.append(field('graphicFill', '填充颜色', item['fill'] or '', placeholder='留空：不填充'))
            return fields

        def pad_fields(item, placing):
            probe = item.get('testpoint', False)
            locked = item.get('locked', False)
            shaped = item['shape'] == pad_outline.SHAPE
            value = (self.testpoint_net if probe else self.pad_net) if placing else item['net']
            nets = self.pcb_nets()
            if value is not AUTO_SELECTION and value is not None and value not in nets:
                nets.insert(0, value)
            names = ['落在铜箔上时取网'] if placing else []
            choices = [*names, NO_NET, *(NET_PREFIX + net for net in nets)]
            current = names[0] if value is AUTO_SELECTION else NO_NET if value is None else NET_PREFIX + value
            net_field = field('pad-net', '网络', current, choices)
            number_field = field('pad-number', '编号', item['number'])
            layer_field = field('pad-side', '铜层', library.PAD_LAYERS[testpoints.layer_of(item)], library.PAD_LAYERS.values(), readonly=locked)
            fields = [layer_field, number_field, net_field] if probe else [net_field, number_field, layer_field]
            if probe and not placing:
                length = sum(dist(start, end) for track in self.doc['pcb']['tracks'] if track['net'] == value
                             for start, end in zip(track['points'], track['points'][1:]))
                fields.append(field('pad-route-length', '布线长 (mm)', round(length, 4), readonly=True))
            if placing or not library.has_pad_layer_table(item):
                size_label = '直径 (mm)' if probe and item['shape'] == 'circle' else '宽度 (mm)'
                fields.extend((field('pad-shape', '形状', library.PAD_SHAPES[item['shape']],
                                     () if shaped else library.BASIC_PAD_SHAPES.values(), readonly=locked or shaped),
                               field('pad-size-x', size_label, item['size'][0], readonly=locked or shaped)))
                if item['shape'] != 'circle':
                    fields.append(field('pad-size-y', '高度 (mm)', item['size'][1], readonly=locked or shaped))
                if shaped:
                    fields.append(field('pad-vertices', '顶点数', len(item['outline']), readonly=True))
                if item['shape'] == 'rect':
                    fields.append(field('pad-corner', '圆角 (%)', item.get('corner', 0), readonly=locked))
            if item['drill']:
                fields.append(field('pad-drill', '孔径 (mm)' if probe else '孔宽 (mm)', item['drill'], readonly=locked))
                if not probe:
                    fields.append(field('pad-slot', '槽长 (mm)', item.get('slot', 0), placeholder='0：圆孔', readonly=locked))
            fields.append(field('pad-rotation', '角度 (°)', item.get('rotation', 0), readonly=locked))
            if not placing:
                fields.extend((field('pad-x', 'X (mm)', item['at'][0], readonly=locked), field('pad-y', 'Y (mm)', item['at'][1], readonly=locked),
                               field('pad-locked', '锁定', '是' if locked else '否', ('否', '是'))))
            fields.extend((field('pad-mask', '阻焊扩展 (mm)', item.get('mask', ''), placeholder='默认 +0.05'),
                           field('pad-paste', '助焊扩展 (mm)', item.get('paste', ''), placeholder='默认无锡膏' if probe or item['drill'] else '默认 0'),
                           field('pad-connection', '铺铜连接', project.PAD_CONNECTIONS[item['connection']], project.PAD_CONNECTIONS.values())))
            return fields

        if self.tool == 'label':
            return [field('labelText', '网络名', self.label_text)]
        if self.tool == 'bus':
            return [field('busName', '总线名称', self.bus_name, placeholder='NET[0:7]'),
                    field('members', '成员数', len(bus.members(self.bus_name)), readonly=True)]
        if self.tool == 'port':
            return [*connector_fields(**self.port_options, name_key='portName', name_label='端口名称'),
                    field('portStep', '名称增量', self.port_step)]
        if self.tool == 'block':
            source = self.block_source()
            if self.module_draft is not None:
                return [field('moduleDraftName', '模块名称', source['name'], readonly=True),
                        field('moduleDraftPorts', '端口数量', len(source['ports']), readonly=True)]
            if not source:
                return [field('blockMissing', '子图页', '请先新建图页', readonly=True)]
            fields = [field('blockSource', '子图页', source['name'], [sheet['name'] for sheet in self.block_candidates()]),
                      field('ports', '引脚数', len(source['ports']), readonly=True)]
            if source['id'] in self.sheet_owners:
                return fields + [field('instance', '放置方式', '复制出独立实例', readonly=True)]
            return fields + [field('blockCopy', '复制为独立实例', self.block_copy, kind='toggle')]
        if self.tool == 'connector':
            return connector_fields(self.connector_name, self.connector_direction, self.connector_rotation, 'connectorName')
        if self.tool == 'noconnect':
            return []
        if self.tool == 'text':
            return [field('text', '内容', self.text_value), field('size', '字高', self.text_size),
                    field('rotation', '角度', self.text_rotation, ('0', '90', '180', '270'))]
        if self.tool in GRAPHIC_TOOLS and (self.selected is None or self.selected[0] != 'graphic'):
            return graphic_fields(self.tool.removeprefix('graphic-'), self.graphic_options)
        if self.tool in ('paste', 'table') or (self.selected and self.selected[0] == 'table'):
            return []
        if self.tool in ('silkline', 'silkshape'):
            settings = [silk_layer(self.silk_layer), field('width', '线宽 (mm)', self.silk_width)]
            if self.tool == 'silkshape':
                settings.append(field('shapeKind', '形状', SHAPE_NAMES[self.silk_shape_kind], SILK_SHAPE_IDS))
            return settings
        if self.tool == 'silktext':
            return [silk_layer(self.silk_layer), field('text', '内容', self.silk_value), field('size', '字高 (mm)', self.silk_size),
                    field('rotation', '角度', self.silk_rotation, ('0', '90', '180', '270'))]
        if self.tool == DRAW_OUTLINE:
            layer = 'B.Cu' if self.active_layer == 'B.Cu' else 'F.Cu'
            return [field('pad-shape', '形状', library.PAD_SHAPES[pad_outline.SHAPE], readonly=True),
                    field('pad-side', '默认铜层', library.PAD_SIDES[layer], readonly=True)]
        if self.tool in PAD_TOOLS:
            return pad_fields(self.draft_pad([0, 0]), True)
        if self.selected and self.selected[0] == 'pad':
            return pad_fields(self.item(*self.selected), False)
        if self.tool in routing.TUNE_TOOLS:
            return [field('tune-layer', '当前铜层', self.active_layer, readonly=True),
                    field('tune-shortcut', '调节参数', 'Tab 或右键', readonly=True)]
        if self.tool in ('route', routing.PAIR_TOOL, 'via'):
            label = '差分线宽 (mm)' if self.tool == routing.PAIR_TOOL else '走线宽度 (mm)'
            settings = [field('routeWidth', label, self.route_width or '', placeholder='留空：按设计规则')] if self.tool != 'via' else []
            return settings + [field('routeLayer', '当前铜层', self.active_layer, self.copper),
                               field('nextLayer', '换层目标', self.next_layer, [layer for layer in self.copper if layer != self.active_layer]),
                               field('viaStyle', '过孔类型', '通孔' if self.via_through else '按起止层', ('通孔', '按起止层'))]
        if self.tool in SHAPE_TOOLS:
            settings = [field('shapeKind', '形状', SHAPE_NAMES[self.shape_kind], SHAPE_NAMES.values())]
            if self.tool == 'pour':
                settings.extend(pour_fields(self.pour_options, True))
            elif self.tool == 'keepout':
                settings.extend(keepout_fields(self.keepout_layers, self.keepout_blocks))
            return settings
        if self.tool in self.marker_options:
            draft = self.marker_options[self.tool]
            fields = [field('markerName', '名称', draft['name']), field('markerRotation', '角度', draft['rotation'], ('0', '90', '180', '270'))]
            if self.tool == 'power':
                fields.insert(0, field('powerStyle', '样式', network_marks.POWER_STYLES[draft['style']][0],
                                       [style[0] for style in network_marks.POWER_STYLES.values()]))
            return fields
        if self.tool == 'wire':
            return [field('wireDraftName', '导线名称', self.wire_name, placeholder='留空自动分配（Tab 设置）')]
        if self.tool == 'short':
            return [field('shortRotation', '角度', self.short_rotation, ('0', '90', '180', '270'))]
        if self.tool == 'part':
            symbol = self.catalog.symbols[self.symbol_key]
            return [field('librarySymbol', '符号', symbol.name, readonly=True), field('rotation', '角度', self.place_rotation, ('0', '90', '180', '270'))]
        if self.tool == 'schematic-testpoint':
            symbol = self.catalog.symbols[schematic.PROBE_SYMBOL]
            return [field('librarySymbol', '符号', symbol.name, readonly=True), field('probeFootprint', '封装', symbol.footprint, readonly=True),
                    field('rotation', '角度', self.probe_rotation, ('0', '90', '180', '270'))]
        if self.tool == 'part-shield':
            return [field('shieldBOM', '加入 BOM', '是' if self.shield_options['in_bom'] else '否', readonly=True),
                    field('shieldPCB', '转到 PCB', '是' if self.shield_options['to_pcb'] else '否', readonly=True)]
        if self.tool == 'mask':
            return []
        if len(self.selection) > 1:
            counts = defaultdict(int)
            for kind, _ in self.selection:
                counts[kind] += 1
            if len(counts) == 1:
                kind, = counts
                items = [self.item(*target) for target in self.selection]
                batch = []
                for key in search.editable_fields(kind, items):
                    choices = self._batch_choices(kind, key, items)
                    if key == 'footprint' and not choices:
                        continue
                    current = search.stored_property(items[0], key)
                    mixed = any(search.stored_property(item, key) != current for item in items[1:])
                    value = '' if mixed else choices.get(search.display(current), search.display(current))
                    label = search.FIELDS[key] + (' (mm)' if self.view == 'pcb' and key in ('width', 'size', 'diameter', 'drill') else '')
                    batch.append(field('batch-' + key, label, value, choices.values(), placeholder='多种值' if mixed else ''))
                if batch:
                    return batch
            return [field('count-' + kind, OBJECTS[kind][0], count, readonly=True) for kind, count in counts.items()]
        if self.selected is None:
            fields = [field('projectName', '工程名称', self.doc['name'])]
            if self.view == 'schematic':
                fields.append(field('sheetName', '图页名称', self.get_sheet()['name']))
            return fields
        kind, identity = self.selected
        item = self.item(kind, identity)
        if kind in PROFILE_OBJECTS:
            outline = self.profile_item(self.selected)
            shape_type = outline['type']
            locked = self.profile_locked(self.selected)
            fields = pour_fields(item, False) if kind == 'pour' else []
            if kind == 'keepout':
                fields.extend([field('name', '禁区名称', item['name']), *keepout_fields(item['layers'], item['blocks'])])
            elif kind == 'silkshape':
                fields.extend((silk_layer(item['layer']), field('width', '线宽 (mm)', item['width'])))
            fields.append(field('shape', '形状', SHAPE_NAMES[shape_type], readonly=True))
            if shape_type == 'rect':
                left, top, right, bottom = outline['bounds']
                return fields + [field('shapeX', '左边 X (mm)', left, readonly=locked), field('shapeY', '上边 Y (mm)', top, readonly=locked),
                                 field('shapeWidth', '宽 (mm)', right - left, readonly=locked), field('shapeHeight', '高 (mm)', bottom - top, readonly=locked)]
            if shape_type == 'circle':
                return fields + [field('shapeX', '圆心 X (mm)', outline['center'][0], readonly=locked),
                                 field('shapeY', '圆心 Y (mm)', outline['center'][1], readonly=locked),
                                 field('shapeRadius', '半径 (mm)', outline['radius'], readonly=locked)]
            return fields + [field('vertices', '顶点数', len(outline['points']), readonly=True)]
        fields = []
        if kind == 'part':
            fields.extend((field('ref', '位号', references.display(item)), field('value', '数值 / 型号', item['value']),
                           field('footprint', '封装', item['footprint'], self.catalog.choices[item['symbol']]),
                           field(netgroups.SIDE_FIELD, 'PCB 面别', SCHEMATIC_SIDES[item.get(netgroups.SIDE_FIELD, '')], SCHEMATIC_SIDES.values()),
                           field('in_bom', '加入 BOM', '是' if item.get('in_bom', True) else '否', ('是', '否')),
                           field('to_pcb', '转到 PCB', '是' if item.get('to_pcb', True) else '否', ('是', '否'))))
            if item['symbol'] == schematic.PROBE_SYMBOL:
                net = self.net_membership[self.sheet_id]['pin'].get(identity + '.1')
                fields.append(field('net', '网络', net or '—', readonly=True))
        elif kind == 'placement':
            part = self.parts_by_uid.get(item[references.UID])
            symbol = item.get('symbol') or (part['symbol'] if part else '')
            devices = [key for key in self.catalog.symbols if not symbol or exchange.compatible(self.catalog, symbol, key)]
            footprints = self.catalog.choices.get(symbol, ())
            fields.extend((field('ref', '位号', references.display(item)), field('symbol', '器件', symbol, devices),
                           field('value', '数值 / 型号', item.get('value', ''), readonly=not symbol),
                           field('footprint', '封装', item['footprint'], footprints, readonly=not footprints),
                           field('side', '面别', board.PLACEMENT_SIDES[item['side']], board.PLACEMENT_SIDES.values())))
            if part and references.display(part) != references.display(item):
                fields.append(field('sourceReference', '原理图位号', references.display(part), readonly=True))
        elif kind == 'label':
            fields.append(field('name', '网络名', item['name']))
        elif kind in ('power', 'diffmarker'):
            fields.append(field('name', '名称', item['name']))
            if kind == 'power':
                fields.append(field('powerStyle', '样式', network_marks.POWER_STYLES[item['style']][0],
                                    [style[0] for style in network_marks.POWER_STYLES.values()]))
            net = self.net_membership[self.sheet_id][kind].get(identity)
            fields.append(field('net', '全局网络名', net or '—', readonly=True))
        elif kind == 'connector':
            return connector_fields(item['name'], item['direction'], item['rotation'])
        elif kind == 'port':
            return connector_fields(item['name'], item['direction'], item['rotation'], name_label='端口名称')
        elif kind == 'bus':
            return [field('name', '总线名称', item['name']), field('members', '成员数', len(bus.members(item['name'])), readonly=True),
                    field('vertices', '路径顶点', len(item['points']), readonly=True)]
        elif kind == 'busentry':
            names = bus.members(self.item('bus', item['bus'])['name'])
            return [field('bus', '所属总线', item['bus'], readonly=True),
                    field('member', '网络', names[item['member']], names.values())]
        elif kind == 'block':
            child = self.pages[item['child']]
            fields.extend((field('child', '子图页', child['name'], readonly=True), field('ports', '引脚数', len(child['ports']), readonly=True)))
        elif kind == 'noconnect':
            return [field('pin', '引脚', identity, readonly=True)]
        elif kind == 'mask':
            (left, top), (right, bottom) = item['points']
            return [field('maskEnabled', '屏蔽', '是' if item['enabled'] else '否', ('是', '否')),
                    field('maskId', 'ID', identity, readonly=True), field('maskWidth', '宽度', round(right - left, 6)),
                    field('maskHeight', '高度', round(bottom - top, 6)), field('maskStroke', '线宽', item['width']),
                    field('maskStyle', '线型', schematic_graphics.STYLES[item['style']], schematic_graphics.STYLES.values()),
                    field('maskColor', '描边颜色', item['color']), field('maskFill', '填充颜色', item['fill'] or '', placeholder='留空无填充')]
        elif kind == 'graphic':
            fields = graphic_fields(item['type'], item)
            first = item['points'][0]
            fields.extend((field('graphicX', '基点 X', first[0]), field('graphicY', '基点 Y', first[1])))
            if item['type'] in ('rect', 'ellipse', 'image'):
                left, top, right, bottom = schematic_graphics.limits(item['points'])
                fields.extend((field('graphicSizeX', '宽度', round(right - left, 6)), field('graphicSizeY', '高度', round(bottom - top, 6))))
            elif item['type'] == 'circle':
                fields.append(field('graphicRadius', '半径', round(dist(*item['points']), 6)))
            if item['type'] == 'rect':
                fields.extend((field('graphicCorner', '圆角半径', item.get('corner_radius', 0)),
                               field('graphicRotation', '方向', item.get('rotation', 0), ('0', '90'))))
            return fields
        elif kind == 'text':
            fields.extend((field('text', '内容', item['text']), field('size', '字高', item['size'])))
        elif kind == 'silkline':
            fields.extend((silk_layer(item['layer']), field('width', '线宽 (mm)', item['width']),
                           field('vertices', '顶点数', len(item['points']), readonly=True)))
        elif kind == 'silktext':
            fields.extend((silk_layer(item['layer']), field('text', '内容', item['text']), field('size', '字高 (mm)', item['size'])))
        elif kind in ('track', 'via'):
            choices = self.pcb_nets()
            if choices and item['net'] not in choices:
                choices.insert(0, item['net'])
            fields.append(field('net', '网络', item['net'], choices, readonly=not choices))
            if kind == 'track':
                fields.extend((field('layer', '铜层', item['layer'], self.copper), field('width', '线宽 (mm)', item['width'])))
            else:
                start, end = sorted(item['span'], key=self.copper.index)
                fields.extend((field('viaStart', '起始铜层', start, self.copper[:self.copper.index(end)]),
                               field('viaEnd', '终止铜层', end, self.copper[self.copper.index(start) + 1:])))
                fields.extend((field('diameter', '外径 (mm)', item['diameter']), field('drill', '孔径 (mm)', item['drill'])))
        elif kind == 'wire':
            membership = self.net_membership[self.sheet_id]
            names = self.wire_data['wire_names'][self.sheet_id].get(identity)
            fields.append(field('wireNetNames', '网络名称', '已屏蔽', readonly=True) if names is None else
                          field('wireNetNames', '网络名称', '、'.join(names), readonly=True) if len(names) > 1 else
                          field('wireName', '名称', names[0] if names else '', placeholder='自动分配'))
            fields.append(field('net', '全局网络名', membership['wire'].get(identity) or '—', readonly=True))
            fields.append(field('vertices', '路径顶点', len(item['points']), readonly=True))
        elif kind == 'short':
            name = self.net_membership[self.sheet_id]['short'].get(identity)
            fields.append(field('net', '合并后的网络', name or '—', readonly=True))
        if 'at' in item:
            unit = ' (mm)' if self.view == 'pcb' else ''
            fields.extend((field('x', 'X' + unit, item['at'][0]), field('y', 'Y' + unit, item['at'][1])))
        if 'rotation' in item:
            fields.append(field('rotation', '角度', item['rotation'], ('0', '90', '180', '270')))
        return fields

    def _batch_choices(self, kind, key, items):
        if key in search.BOOLEANS:
            return {'true': '是', 'false': '否'}
        if key == 'rotation':
            return {str(value): str(value) for value in (0, 90, 180, 270)}
        if key == 'side':
            return board.PLACEMENT_SIDES
        if key == netgroups.SIDE_FIELD:
            return SCHEMATIC_SIDES
        if key == 'direction':
            return schematic.CONNECTOR_DIRECTIONS
        if key == 'style':
            return schematic_graphics.STYLES
        if key == 'locked':
            return {'true': '锁定', 'false': '解锁'}
        if key == 'layer':
            return SILK_NAMES if kind in project.SILK_FIELDS else {layer: layer for layer in self.copper}
        if key == 'footprint':
            choices = set.intersection(*(set(self.catalog.choices[item['symbol']]) for item in items))
            return {key: key for key in sorted(choices)}
        return {}

    def layer_pad(self):
        if self.view == 'pcb' and self.tool not in (*PAD_TOOLS, DRAW_OUTLINE) and self.selected and self.selected[0] == 'pad':
            return self.item(*self.selected)
        return None

    @Property('QVariantMap', notify=selectionChanged)
    def padLayerTable(self):
        pad = self.layer_pad()
        model = library.pad_layer_table(pad, self.copper, self.active_layer)
        return {**model, 'target': pad['id']} if model else {}

    @Slot(str, str)
    def previewPadLayer(self, target, layer):
        if (pad := self.layer_pad()) and pad['id'] == target and 'layer_shapes' in pad and layer in self.copper:
            self.setLayer(layer)

    @Slot(str, str, str, str, result=bool)
    def editPadLayer(self, target, layer, key, text):
        pad = self.layer_pad()
        if not pad or pad['id'] != target:
            return False
        try:
            changes = library.edit_pad_layer(pad, self.copper, layer, key, text)
        except (project.ProjectError, ValueError) as error:
            self._announce(str(error) if isinstance(error, project.ProjectError) else '请输入有效的尺寸或圆角', True)
            return False
        if changes and not self.commit([{'op': 'pad.update', 'id': target, **changes}], '已更新焊盘尺寸'):
            return False
        self.previewPadLayer(target, layer)
        return True

    def edit_pad(self, key, text):
        placing = self.tool in PAD_TOOLS
        if not placing and not (self.selected and self.selected[0] == 'pad'):
            return False
        old = {'id': 'Draft', 'net': None, **self.draft_pad([0, 0])} if placing else self.item(*self.selected)
        probe = old.get('testpoint', False)
        if key == 'net':
            if placing:
                value = text[len(NET_PREFIX):] if text.startswith(NET_PREFIX) else None if text == NO_NET else AUTO_SELECTION
                if value not in (AUTO_SELECTION, None, *self.pcb_nets()):
                    raise project.ProjectError(f'PCB 找不到网络 {value}')
                if probe:
                    self.testpoint_net = value
                else:
                    self.pad_net = value
                self.selectionChanged.emit()
                return True
            value = text.removeprefix(NET_PREFIX) if text.startswith(NET_PREFIX) else None
            if value == old['net']:
                return True
            changes = {'net': value}
        elif key in ('x', 'y'):
            at = list(old['at'])
            at[key == 'y'] = float(text)
            changes = {'at': at}
        elif key == 'connection':
            changes = {'connection': next((code for code, label in project.PAD_CONNECTIONS.items() if label == text), text)}
        elif key == 'locked' and not placing and text in ('否', '是'):
            changes = {'locked': text == '是'}
        else:
            if key in ('side', 'shape'):
                choices = library.PAD_LAYERS if key == 'side' else library.BASIC_PAD_SHAPES
                text = next((code for code, label in choices.items() if label == text), text)
            item = library.edit_pad_geometry(old, key, text)
            changes = {field: item.get(field, library.PAD_EXTRA_DEFAULTS.get(field))
                       for field in (*library.PAD_GEOMETRY, *library.PAD_EXTRAS) if item.get(field) != old.get(field)}
            if probe:
                changes.pop('slot', None)
        if placing:
            item = project.normalize_pad({**old, **changes})
            options = {field: value for field, value in item.items() if field not in ('id', 'at', 'net', 'testpoint')}
            if probe:
                if key != 'number' and 'number' not in self.testpoint_options:
                    options.pop('number', None)
                self.testpoint_options = options
            else:
                self.pad_options = options
            self.settingsChanged.emit()
            self.selectionChanged.emit()
            return True
        entity = 'testpoint' if probe else 'pad'
        if not self.commit([{'op': f'{entity}.update', 'id': old['id'], **changes}], '已更新测试点' if probe else '已更新焊盘'):
            return False
        self.reveal_pad(self.item('pad', old['id']))
        return True

    @Slot(str, str, result=bool)
    def editField(self, key, text):
        try:
            if key.startswith('pad-'):
                return self.edit_pad(key.removeprefix('pad-'), text)
            if key.startswith('batch-'):
                if len(self.selection) < 2 or len({kind for kind, _ in self.selection}) != 1:
                    return False
                kind = self.selection[0][0]
                key = key.removeprefix('batch-')
                items = [self.item(*target) for target in self.selection]
                choices = self._batch_choices(kind, key, items)
                value = next((code for code, label in choices.items() if label == text), text)
                operation = self.selection_operation('properties', objects=self.selection, fields={key: value})
                return self.commit([operation], f'已修改 {len(self.selection)} 个对象的{search.FIELDS.get(key, "属性")}')
            if key.startswith('graphic'):
                return self.edit_graphic(key, text)
            if key.startswith('mask'):
                return self.edit_mask(key, text)
            if self.tool == 'schematic-testpoint' and key == 'rotation':
                self.probe_rotation = project.angle(int(text))
                self.settingsChanged.emit()
                self.selectionChanged.emit()
                return True
            if key == 'projectName':
                return self.commit([{'op': 'project.rename', 'name': text}], '已重命名工程')
            if key == 'sheetName':
                return self.renameSheet(self.sheet_id, text)
            if key == 'labelText':
                self.label_text = project.label_name(text)
                self.selectionChanged.emit()
                return True
            if self.tool == 'bus' and key == 'busName':
                name = project.title(text, '总线名称', 64)
                bus.members(name)
                self.bus_name = name
                self.selectionChanged.emit()
                return True
            if self.tool == 'port' and key in ('portName', 'portStep', 'rotation', 'direction'):
                if key in ('portName', 'portStep'):
                    return self.setPortPlacement(text if key == 'portName' else self.port_options['name'],
                                                 text if key == 'portStep' else str(self.port_step))
                self.port_options[key] = self._direction(text) if key == 'direction' else project.angle(int(text))
                self.selectionChanged.emit()
                return True
            if self.tool == 'block' and key in ('blockSource', 'blockCopy'):
                if key == 'blockSource':
                    self.block_source_id = project.lookup(text, {sheet['name']: sheet['id'] for sheet in self.block_candidates()}, '子图页')
                else:
                    self.block_copy = text == 'true'
                self.selectionChanged.emit()
                return True
            if self.tool == 'connector' and key in ('connectorName', 'direction', 'rotation'):
                if key == 'connectorName':
                    self.connector_name = project.label_name(text)
                elif key == 'direction':
                    self.connector_direction = self._direction(text)
                else:
                    self.connector_rotation = project.angle(int(text))
                self.selectionChanged.emit()
                return True
            if self.tool == 'short' and key == 'shortRotation':
                self.short_rotation = project.angle(int(text))
                self.settingsChanged.emit()
                self.selectionChanged.emit()
                return True
            if key == 'wireDraftName' or key == 'wireName' and self.selected and self.selected[0] == 'wire':
                error = self.saveWireName('' if key == 'wireDraftName' else self.selected[1], text)
                if error:
                    self._announce(error, True)
                return not error
            if key == 'powerStyle':
                style = project.lookup(text, {label: key for key, (label, _) in network_marks.POWER_STYLES.items()}, '电源标识样式')
                if self.tool == 'power':
                    self.setPowerStyle(style)
                    return True
                if self.selected and self.selected[0] == 'power':
                    return self.commit([{'op': 'power.update', 'id': self.selected[1], 'style': style}], '已更新网络标识样式')
            if self.tool in self.marker_options and key in ('markerName', 'markerRotation'):
                draft = self.marker_options[self.tool]
                if key == 'markerName':
                    draft['name'] = project.label_name(text) if self.tool == 'power' else network_marks.caption(text)
                else:
                    draft['rotation'] = project.angle(int(text))
                self.settingsChanged.emit()
                self.selectionChanged.emit()
                return True
            if self.tool == 'text' and key in ('text', 'size', 'rotation'):
                if key == 'text':
                    self.text_value = project.title(text, '文本', 500)
                elif key == 'size':
                    self.text_size = project.number(float(text), '字高', 4, 200)
                else:
                    self.text_rotation = project.angle(int(text))
                self.selectionChanged.emit()
                return True
            if self.tool in SILK_TOOLS:
                if key == 'silkLayer':
                    self.setLayer(project.lookup(text, SILK_IDS, '丝印层'))
                elif key == 'shapeKind' and self.tool == 'silkshape':
                    self.setSilkShapeKind(project.lookup(text, SILK_SHAPE_IDS, '丝印图形'))
                    return True
                elif key == 'width' and self.tool in ('silkline', 'silkshape'):
                    self.silk_width = project.number(float(text), '丝印线宽', 0.01, 20)
                elif key == 'text' and self.tool == 'silktext':
                    self.silk_value = project.title(text, '丝印文本')
                elif key == 'size' and self.tool == 'silktext':
                    self.silk_size = project.number(float(text), '丝印字高', 0.1, 50)
                elif key == 'rotation' and self.tool == 'silktext':
                    self.silk_rotation = project.angle(int(text))
                else:
                    return False
                self.selectionChanged.emit()
                return True
            if key == 'routeWidth':
                self.route_width = project.number(float(text), '线宽', 0.01, 20) if text.strip() else None
                self.selectionChanged.emit()
                self.settingsChanged.emit()
                return True
            if key == 'routeLayer':
                self.setLayer(text)
                return True
            if key == 'nextLayer' and text in self.copper and text != self.active_layer:
                self.next_layer = text
                self.selectionChanged.emit()
                return True
            if key == 'viaStyle' and text in ('通孔', '按起止层'):
                self.via_through = text == '通孔'
                self.selectionChanged.emit()
                return True
            if key == 'shapeKind' and text in SHAPE_NAMES.values():
                self.shape_kind = next(kind for kind, name in SHAPE_NAMES.items() if name == text)
                self.settingsChanged.emit()
                self.selectionChanged.emit()
                return True
            if key == 'rotation' and self.tool == 'part':
                self.place_rotation = project.angle(int(text))
                self.selectionChanged.emit()
                self.settingsChanged.emit()
                return True
            kind, identity = self.selected or (self.tool, None)
            if kind == 'placement' and key == 'side':
                side = next((side for side, label in board.PLACEMENT_SIDES.items() if label == text), None)
                project.lookup(side, board.PLACEMENT_SIDES, '封装面别')
                return self.item(kind, identity)['side'] == side or self.flipSelected()
            if kind in SILK_TOOLS and key == 'silkLayer':
                layer = project.lookup(text, SILK_IDS, '丝印层')
                if self.commit([{'op': kind + '.update', 'id': identity, 'layer': layer}], '已更换丝印层'):
                    self.setLayer(layer)
                    return True
                return False
            if kind == 'pour' and key in ('pourNet', 'connection', 'keep_islands', 'thermal_gap', 'spoke_width', 'name', 'layer', 'priority', *pours.FILL_DEFAULTS):
                if key == 'pourNet':
                    key = 'net'
                    value = AUTO_SELECTION if text == AUTO_NET else None if text == NO_NET else text.removeprefix(NET_PREFIX)
                elif key == 'connection':
                    value = next((mode for mode, name in project.POUR_CONNECTIONS.items() if name == text), None)
                elif key == 'fill_style':
                    value = next((mode for mode, name in pours.FILL_STYLES.items() if name == text), None)
                elif key in ('keep_islands', 'locked'):
                    value = text == 'true'
                elif key in ('thermal_gap', 'spoke_width'):
                    value = project.number(float(text), '热焊盘参数', 0.05, 10)
                elif key == 'grid_pitch':
                    value = project.number(float(text), '网格间距', 0.1, 50)
                elif key == 'grid_width':
                    value = project.number(float(text), '网格线宽', 0.05, 20)
                elif key == 'priority':
                    value = int(text)
                else:
                    value = text
                if identity is None:
                    self.pour_options[key] = value
                    self.selectionChanged.emit()
                    return True
                return self.commit([{'op': 'pour.update', 'id': identity, key: value}], '已更新铺铜')
            if kind == 'keepout' and key.startswith('block_'):
                blocks = set(self.item(kind, identity)['blocks'] if identity else self.keepout_blocks)
                block = key.removeprefix('block_')
                (blocks.add if text == 'true' else blocks.discard)(block)
                rules = project.region_blocks(sorted(blocks))
                if identity:
                    return self.commit([{'op': 'keepout.update', 'id': identity, 'blocks': rules}], '已更新禁止项')
                self.keepout_blocks = rules
                self.selectionChanged.emit()
                return True
            if kind == 'keepout' and identity and key == 'name':
                return self.commit([{'op': 'keepout.update', 'id': identity, 'name': text}], '已重命名禁区')
            if self.selected is None:
                return False
            if key == 'ref' and kind in ('part', 'placement'):
                if text == references.display(self.item(kind, identity)):
                    return True
                if not self.commit([{'op': 'designator.rename', 'ref': identity, 'new_ref': text, 'view': self.view}], f'已将位号改为 {text}'):
                    return False
                self.select((kind, text))
                return True
            if kind == 'placement' and key in references.COMPONENT_FIELDS:
                return self.commit([{'op': 'pcb.component.update', 'ref': identity, key: text}], f'已修改 {identity} 的 PCB 器件属性')
            if kind == 'part' and key in schematic_masks.PART_FIELDS:
                value = project.lookup(text, {'是': True, '否': False}, '屏蔽规则')
                return self.commit([{'op': 'part.update', 'ref': identity, key: value}], '已更新元件屏蔽规则')
            if kind == 'part' and key == netgroups.SIDE_FIELD:
                value = project.lookup(text, {label: side or None for side, label in SCHEMATIC_SIDES.items()}, 'PCB 面别')
                return self.commit([{'op': 'part.update', 'ref': identity, key: value}], '已更新元件的 PCB 面别')
            if kind in ('track', 'via') and key == 'net' and self.item(kind, identity)['net'] == text:
                return True
            if kind in SHAPE_TOOLS or (kind == 'silkshape' and key.startswith('shape')):
                return self.edit_profile(key, float(text))
            action = {'part': 'part.update', 'placement': 'pcb.place', 'label': 'label.update', 'connector': 'connector.update',
                      'port': 'port.update', 'bus': 'bus.update', 'busentry': 'busentry.update', 'block': 'block.update',
                      'text': 'text.update', 'track': 'track.update', 'via': 'via.update', 'short': 'short.update',
                      'power': 'power.update', 'diffmarker': 'diffmarker.update',
                      **{tool: tool + '.update' for tool in SILK_TOOLS}}.get(kind)
            if action is None:
                return False
            if key in ('x', 'y'):
                at = list(self.item(kind, identity)['at'])
                at[key == 'y'] = float(text)
                key, value = 'at', at
            elif key in ('width', 'drill', 'diameter', 'size'):
                value = float(text)
            elif key == 'rotation':
                value = int(text)
            elif key == 'direction':
                value = self._direction(text)
            elif key == 'member' and kind == 'busentry':
                item = self.item(kind, identity)
                names = bus.members(self.item('bus', item['bus'])['name'])
                value = project.lookup(text, {name: index for index, name in names.items()}, '总线成员')
            elif key in ('viaStart', 'viaEnd') and kind == 'via':
                value = sorted(self.item(kind, identity)['span'], key=self.copper.index)
                value[key == 'viaEnd'] = text
                key = 'span'
            else:
                value = text
            return self.commit([{'op': action, COLLECTION[kind][2]: identity, key: value}])
        except ValueError as error:
            self._announce(str(error) if isinstance(error, project.ProjectError) else '请输入有效的数字', True)
            return False

    @staticmethod
    def _direction(label):
        return project.lookup(label, {name: key for key, name in schematic.CONNECTOR_DIRECTIONS.items()}, '跨页标识样式')

    def edit_mask(self, key, text):
        if not (region := self.maskInfo):
            return False
        identity = region['id']
        if key in ('maskWidth', 'maskHeight'):
            first, last = map(list, self.item('mask', identity)['points'])
            axis = int(key == 'maskHeight')
            last[axis] = first[axis] + project.number(float(text), '屏蔽区域尺寸', 1, 200000)
            field, value = 'points', [first, last]
        elif key == 'maskEnabled':
            field, value = 'enabled', project.lookup(text, {'是': True, '否': False}, '屏蔽状态')
        elif key == 'maskStroke':
            field, value = 'width', float(text)
        elif key == 'maskStyle':
            field, value = 'style', project.lookup(text, {label: name for name, label in schematic_graphics.STYLES.items()}, '线型')
        elif key in ('maskColor', 'maskFill'):
            field = 'color' if key == 'maskColor' else 'fill'
            value = text.strip() or (None if field == 'fill' else '')
        else:
            return False
        return self.commit([{'op': 'mask.update', 'id': identity, field: value}], '已更新屏蔽区域')

    def edit_graphic(self, key, text):
        item = self.item(*self.selected) if self.selected and self.selected[0] == 'graphic' else None
        if key == 'graphicWidth':
            field, value = 'width', project.number(float(text), '图形线宽', *schematic_graphics.STROKE_RANGE)
        elif key == 'graphicColor':
            field, value = 'color', schematic_graphics.color(text.strip())
        elif key == 'graphicStyle':
            field = 'style'
            value = project.lookup(text, {name: kind for kind, name in schematic_graphics.STYLES.items()}, '线型')
        elif key == 'graphicFill':
            field, value = 'fill', schematic_graphics.color(text.strip()) if text.strip() else None
        elif item and item['type'] == 'rect' and key in ('graphicCorner', 'graphicRotation'):
            field, value = ('corner_radius', float(text)) if key == 'graphicCorner' else ('rotation', int(text))
        elif item and key in ('graphicX', 'graphicY'):
            axis = int(key == 'graphicY')
            delta = [0, 0]
            delta[axis] = project.number(float(text), '图形坐标') - item['points'][0][axis]
            field, value = 'points', [fragments.shift(at, delta) for at in item['points']]
        elif item and key in ('graphicSizeX', 'graphicSizeY', 'graphicRadius'):
            requested = project.number(float(text), '图形尺寸', 0.000001, 100000)
            first, second = item['points']
            if key == 'graphicRadius':
                if item['type'] != 'circle':
                    return False
                scale = requested / dist(first, second)
                new_point = [first[axis] + (second[axis] - first[axis]) * scale for axis in (0, 1)]
            else:
                if item['type'] not in ('rect', 'ellipse', 'image'):
                    return False
                axis = int(key == 'graphicSizeY')
                new_point = list(second)
                new_point[axis] = first[axis] + (requested if second[axis] > first[axis] else -requested)
            field, value = 'points', [first, new_point]
        else:
            return False
        if item:
            return self.commit([{'op': 'graphic.update', 'id': item['id'], field: value}], '已更新图形')
        if self.tool in GRAPHIC_TOOLS and field in self.graphic_options:
            self.graphic_options[field] = value
            self.selectionChanged.emit()
            return True
        return False

    def edit_profile(self, key, value):
        kind, identity = self.selected
        outline = self.profile_item(self.selected)
        if outline['type'] == 'rect' and key in ('shapeX', 'shapeY', 'shapeWidth', 'shapeHeight'):
            left, top, right, bottom = outline['bounds']
            width, height = right - left, bottom - top
            left = value if key == 'shapeX' else left
            top = value if key == 'shapeY' else top
            width = value if key == 'shapeWidth' else width
            height = value if key == 'shapeHeight' else height
            return self.set_profile(kind, identity, profile.rectangle((left, top, left + width, top + height)))
        if outline['type'] == 'circle' and key in ('shapeX', 'shapeY', 'shapeRadius'):
            center_x, center_y = outline['center']
            return self.set_profile(kind, identity, {**outline, 'center': [value if key == 'shapeX' else center_x,
                                                                          value if key == 'shapeY' else center_y],
                                                     'radius': value if key == 'shapeRadius' else outline['radius']})
        return False

    @Slot(str)
    def setView(self, view):
        if view in VIEW_TOOLS:
            self.openDocument(BOARD if view == 'pcb' else SHEET + self.sheet_id)

    @Property(bool, notify=settingsChanged)
    def boardFlipped(self):
        return self._board_flipped

    @Slot()
    def flipBoardView(self):
        if self.view == 'pcb':
            self._board_flipped = not self._board_flipped
            self.settingsChanged.emit()

    @Slot(str)
    def setSheet(self, identity):
        if identity:
            self.openDocument(SHEET + identity)

    def _select_design_view(self, view, identity):
        if (view, identity) != (self.view, self.sheet_id):
            self.view, self.sheet_id = view, identity
            self._enter_view()

    def _enter_view(self):
        self.tool, self.selection, self.selection_mode = 'select', (), 'rect'
        self.paste_data = self.image_draft = self.transfer_data = None
        self.module_draft = self.module_layout_draft = None
        self.module_layout_feedback = None
        if all(net['name'] != self.highlighted_net for net in self.view_nets()):
            self.highlighted_net = ''
        self.settingsChanged.emit()
        self.navigationChanged.emit()
        self.selectionChanged.emit()
        self.diagnosticsChanged.emit()

    @Slot(str)
    def setTool(self, tool):
        if tool not in VIEW_TOOLS[self.view] or tool == self.tool or (tool == EDIT_OUTLINE and self.outline_record() is None):
            return
        if tool not in ('select', 'pan', 'array', 'region', 'transfer', 'padpick', 'stretch', EDIT_OUTLINE):
            self.selection = ()
        if tool != 'paste':
            self.paste_data = None
        cancelled_transfer = tool != 'transfer' and self.transfer_data is not None
        if tool != 'transfer':
            self.transfer_data = None
        if tool != 'block':
            self.module_draft = None
        if tool != 'module-layout':
            self.module_layout_draft = self.module_layout_feedback = None
        if tool != 'graphic-image':
            self.image_draft = None
        self.selection_mode = 'rect'
        if tool in SILK_TOOLS:
            self.silk_active = True
            self.shown_layers[self.silk_layer] = True
        elif tool in COPPER_TOOLS:
            self.silk_active = False
            self.shown_layers[self.active_layer] = True
        self.tool = tool
        self.settingsChanged.emit()
        self.selectionChanged.emit()
        if cancelled_transfer:
            self._announce('已取消布局传递')

    @Slot(str)
    def setSilkShapeKind(self, kind):
        if kind in project.SILK_SHAPE_TYPES and kind != self.silk_shape_kind:
            self.silk_shape_kind = kind
            self.settingsChanged.emit()
            self.selectionChanged.emit()

    @Slot(str)
    def useSymbol(self, symbol):
        if symbol not in self.catalog.symbols:
            return
        self.setView('schematic')
        self.symbol_key, self.place_rotation = symbol, 0
        if self.tool != 'part':
            self.setTool('part')
            return
        self.settingsChanged.emit()
        self.selectionChanged.emit()

    @Slot(str)
    def setLayer(self, layer):
        if layer not in (*self.copper, *SILK_NAMES) or (layer == self.drawingLayer and self.shown_layers[layer]):
            return
        self.silk_active = layer in SILK_NAMES
        if self.silk_active:
            self.silk_layer = layer
            if self.tool in COPPER_TOOLS:
                self.tool = 'select'
        else:
            if layer == self.next_layer:
                self.next_layer = self.active_layer
            self.active_layer = layer
            if self.tool in SILK_TOOLS:
                self.tool = 'select'
        self.shown_layers[layer] = True
        self.settingsChanged.emit()
        self.selectionChanged.emit()

    @Slot(str)
    def toggleLayer(self, layer):
        if layer in self.shown_layers:
            self.shown_layers[layer] = not self.shown_layers[layer]
            self.settingsChanged.emit()

    @Slot()
    def resetLayerVisibility(self):
        self.shown_layers = dict.fromkeys(self.shown_layers, True)
        self.settingsChanged.emit()

    @Slot()
    def toggleGrid(self):
        self.grid_visible = not self.grid_visible
        self.settingsChanged.emit()

    @Slot()
    def cycleGrid(self):
        self.setGridChoice((self.gridChoice + 1) % len(self.grid_options[self.view]))

    @Slot(str, result='QVariantMap')
    @Slot(str, bool, result='QVariantMap')
    def previewSync(self, target, include_rules=False):
        self.refresh_disk()
        self._sync_preview = None
        try:
            if self.external:
                raise project.ProjectError('磁盘工程已更新，请重新载入或另存为后再同步')
            report = exchange.Transfer(self.doc, target, self.catalog, include_rules=include_rules).report()
        except project.ProjectError as error:
            return {'rows': [], 'count': 0, 'warnings': 0, 'blocked': True, 'error': str(error)}
        self._sync_preview = self.doc, report
        if report['warnings']:
            entries = [{'message': f'{row["subject"]} · {row["detail"]}：{row["reason"]}' if row['detail'] else f'{row["subject"]}：{row["reason"]}',
                        'error': row['kind'] == 'erc', 'focus': row['focus']}
                       for row in report['rows'] if not row['allowed']]
            self._announce(f"同步预览 · {report['warnings']} 项需要检查", report['blocked'], entries)
        return report

    @Slot()
    def clearSyncPreview(self):
        self._sync_preview = None

    @Slot('QVariantList', bool, result=str)
    def applySync(self, changes, update_tracks):
        self.refresh_disk()
        if not self._sync_preview or self.external or self._sync_preview[0] is not self.doc:
            return '工程已变化，请重新预览变更'
        _, report = self._sync_preview
        target = report['target']
        operation = {'op': 'sync.apply', 'target': target, 'preview': report['preview'], 'changes': changes}
        if target == 'pcb':
            operation['update_track_nets'] = update_tracks
            operation['include_rules'] = report['include_rules']
        old = self.doc
        old_items = self.places_by_uid if target == 'pcb' else self.parts_by_uid
        selected = self.selection
        was_target = self.view == target
        message = f"已向{exchange.TARGETS[target]}导入 {len(changes)} 项变更" if changes else '没有需要应用的变更'
        if not self.commit([operation], message):
            return self.notice
        self.clearSyncPreview()
        self.setView(target)
        if was_target and self.doc is not old:
            new_items = self.places_by_uid if target == 'pcb' else self.parts_by_uid
            names = {item['ref']: new_items[uid]['ref'] for uid, item in old_items.items() if uid in new_items}
            self.select_many(references.renamed_key(key, names) for key in selected if self.item(*references.renamed_key(key, names)))
        return ''

    @Slot('QVariantMap', result=bool)
    def focusSyncChange(self, focus):
        view, kind, ref, sheet = (focus.get(key, '') for key in ('view', 'kind', 'ref', 'sheet'))
        if view not in exchange.TARGETS:
            return False
        if uid := focus.get('uid'):
            item = (self.parts_by_uid if view == 'schematic' else self.places_by_uid).get(uid)
            if item is None:
                return False
            ref = item['ref']
            sheet = self.part_sheets[ref] if view == 'schematic' else ''
        self.setView(view)
        if sheet:
            self.setSheet(sheet)
        if kind in VIEW_OBJECTS[view] and self.item(kind, ref, sheet):
            self.focusObject(kind, ref, sheet)
        elif at := focus.get('at'):
            self.centerRequested.emit(*at)
        else:
            return False
        return True

    @Slot(QUrl, 'QVariantList', result=str)
    def exportSyncReport(self, url, changes):
        try:
            if not self._sync_preview or self._sync_preview[0] is not self.doc:
                raise project.ProjectError('请重新预览变更后再导出')
            if not url.isLocalFile():
                raise project.ProjectError('请选择本地 CSV 文件')
            target = Path(url.toLocalFile()).resolve()
            if target == self.path:
                raise project.ProjectError('导出目标不能是工程文件本身')
            exchange.write_report(self._sync_preview[1], target, changes)
        except (OSError, project.ProjectError) as error:
            return str(error)
        self._announce(f'已导出变更报告 {target.name}')
        return ''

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

    @Slot()
    def rotate(self):
        if self.tool == 'schematic-testpoint':
            self.editField('rotation', str((self.probe_rotation + 90) % 360))
        elif self.tool == 'part':
            self.place_rotation = (self.place_rotation + 90) % 360
            self.settingsChanged.emit()
            self.selectionChanged.emit()
        elif self.tool in ('connector', 'port', 'text'):
            current = {'connector': self.connector_rotation, 'port': self.port_options['rotation'], 'text': self.text_rotation}[self.tool]
            self.editField('rotation', str((current + 90) % 360))
        elif self.tool == 'short':
            self.editField('shortRotation', str((self.short_rotation + 90) % 360))
        elif self.tool in self.marker_options:
            self.editField('markerRotation', str((self.marker_options[self.tool]['rotation'] + 90) % 360))
        elif self.tool == 'silktext':
            self.editField('rotation', str((self.silk_rotation + 90) % 360))
        elif self.tool in PAD_TOOLS or (self.selected and self.selected[0] == 'pad'):
            item = self.draft_pad([0, 0]) if self.tool in PAD_TOOLS else self.item(*self.selected)
            self.editField('pad-rotation', str((item.get('rotation', 0) + 90) % 360))
        elif (graphic := self.signal_graphic()) is not None and graphic['type'] == 'rect':
            self.editField('graphicRotation', '0' if graphic.get('rotation') else '90')
        elif self.selected and self.selected[0] in ('part', 'placement', 'connector', 'port', 'text', 'silktext', 'short', *self.marker_options):
            self.editField('rotation', str((self.item(*self.selected)['rotation'] + 90) % 360))

    @Slot(result=bool)
    def flipSelected(self):
        if not self.canFlip:
            return False
        kind, identity = self.selected
        if not self.commit([{'op': 'pcb.flip', 'kind': kind, 'id': identity}], f'已翻面 {identity}'):
            return False
        item = self.item(kind, identity)
        if kind == 'placement':
            self.shown_layers[board.component_layer(item)] = True
            self.shown_layers[board.component_layer(item, 'SilkS')] = True
            self.settingsChanged.emit()
        elif kind == 'pad':
            self.reveal_pad(item)
        else:
            self.setLayer(item['layer'])
        return True

    @Slot()
    def remove(self):
        if self.canRemove:
            keys = [key for key in self.selection if self.removable_object(key)]
            return self.commit([self.selection_operation('remove', objects=keys)], f'已删除 {len(keys)} 个对象')

    @Slot()
    def fit(self):
        self.fitRequested.emit()

    @Property('QVariantMap', constant=True)
    def jumpFields(self):
        return {view: [{'key': key, 'name': jump.FIELDS[key]} for key in fields] for view, fields in jump.VIEW_FIELDS.items()}

    @Slot('QVariantMap', result='QVariantMap')
    def jumpTargets(self, options):
        query = {**options, 'view': self.view}
        if query.get('kind') == 'point':
            query['unit'] = self.displayUnit or 'drawing'
        try:
            return jump.report(self.doc, query, self.catalog, self.net_membership)
        except project.ProjectError as error:
            return {'error': str(error), 'count': 0, 'rows': []}

    @Slot(str, result='QVariantMap')
    def jumpCoordinate(self, text):
        try:
            value = jump.coordinate(text, jump.UNITS[self.view][self.displayUnit or 'drawing'])
            return {'value': str(int(value)) if value == int(value) else str(value)}
        except project.ProjectError as error:
            return {'error': str(error)}

    @Slot(str)
    def focusPart(self, identity):
        if self.view == 'pcb' and self.item('placement', identity) is not None:
            self.focusObject('placement', identity)
        elif identity in self.part_sheets:
            self.focusObject('part', identity, self.part_sheets[identity])

    @Slot(str, str)
    @Slot(str, str, str)
    def focusObject(self, kind, identity, sheet_id=''):
        if sheet_id:
            if kind not in VIEW_OBJECTS['schematic'] or self.item(kind, identity, sheet_id) is None:
                return
            self.setSheet(sheet_id)
        if kind not in VIEW_OBJECTS[self.view] or (kind == 'outline' and identity != 'Edge.Cuts'):
            return
        item = self.item(kind, identity)
        if item is None:
            return
        self.setTool('select')
        section = self.view_section()
        if kind in SHAPE_TOOLS:
            left, top, right, bottom = profile.bounds(self.profile_item((kind, identity)))
            points = [(left, top), (right, bottom)]
            layer = {'pour': 'Pours', 'keepout': 'Keepouts'}.get(kind, 'Edge.Cuts')
            self.shown_layers[layer] = True
            if kind == 'pour':
                self.shown_layers[item['layer']] = True
            elif kind == 'keepout' and item['layers'] != 'all':
                for layer in item['layers']:
                    self.shown_layers[layer] = True
        elif kind in ('wire', *schematic.ANCHOR_COLLECTIONS, 'noconnect'):
            pins = self.schematic_pins(section)
            if kind == 'wire':
                points = schematic.wire_points(pins, item)
            elif kind == 'noconnect':
                points = [pins[(item['ref'], item['pin'])]]
            else:
                points = [schematic.anchor_at(pins, item['anchor'])]
        elif kind in ('bus', 'graphic'):
            points = item['points']
        elif kind == 'mask':
            points = schematic_masks.drawn_points(item)
        elif kind == 'short':
            points = wire_markers.terminals(item)
        elif kind == 'table':
            bounds = schematic_table.bounds(item)
            points = [bounds[:2], bounds[2:]]
        elif kind == 'busentry':
            points = [item['at'], item['anchor']]
        elif kind == 'block':
            _, _, width, height = schematic.block_geometry(self.pages[item['child']])[0]
            points = [item['at'], (item['at'][0] + width, item['at'][1] + height)]
        elif kind in ('track', 'silkline'):
            points = item['points']
            self.shown_layers[item['layer']] = True
        elif kind == 'silkshape':
            left, top, right, bottom = profile.bounds(item['shape'])
            points = [(left, top), (right, bottom)]
            self.shown_layers[item['layer']] = True
        else:
            points = [item['at']]
            if kind == 'placement':
                self.shown_layers['Bodies'] = True
                self.shown_layers[board.component_layer(item)] = True
                self.shown_layers[board.component_layer(item, 'SilkS')] = True
            elif kind == 'silktext':
                self.shown_layers[item['layer']] = True
            elif kind == 'via':
                self.shown_layers['Pads'] = True
                for layer in board.via_layers(item, self.copper):
                    self.shown_layers[layer] = True
            elif kind == 'pad':
                self.reveal_pad(item)
        self.select((kind, identity))
        self.settingsChanged.emit()
        self._center_points(points)

    @Slot(str)
    def focusNet(self, name):
        if not name:
            if self.highlighted_net:
                self.highlighted_net = ''
                self.settingsChanged.emit()
            return
        net = next((net for net in self.view_nets() if net['name'] == name), None)
        if net is None:
            return
        if self.view == 'schematic' and self.sheet_id not in self.net_pages[name]:
            for sheet in self.sheets:
                if sheet['id'] in self.net_pages[name]:
                    self.setSheet(sheet['id'])
                    break
        self.setTool('select')
        self.select(None)
        self.highlighted_net = name
        self.settingsChanged.emit()
        section = self.view_section()
        if self.view == 'schematic':
            pins = self.schematic_pins(section)
            points = [pins[tuple(pin)] for pin in net['pins'] if tuple(pin) in pins]
            memberships = self.net_membership[self.sheet_id]
            for wire in section['wires']:
                if memberships['wire'].get(wire['id']) == name:
                    points.extend(schematic.wire_points(pins, wire))
            for kind, collection in schematic.ANCHOR_COLLECTIONS.items():
                points.extend(schematic.anchor_at(pins, mark['anchor']) for mark in section[collection]
                              if memberships[kind].get(mark['id']) == name)
            points.extend(mark['anchor'] for mark in section['bus_entries'] if memberships['busentry'].get(mark['id']) == name)
            points.extend(item['at'] for item in section['shorts'] if memberships['short'].get(item['id']) == name)
        else:
            points = [at for at, _, target_net in board.pad_targets(section, self.catalog).values() if target_net == name]
            count = len(points)
            points.extend(point for track in section['tracks'] if track['net'] == name for point in track['points'])
            points.extend(via['at'] for via in section['vias'] if via['net'] == name)
        if points:
            self._center_points(points)
        self._announce(f"网络 {name} · {len(net['pins'])} 引脚" if self.view == 'schematic' else f'网络 {name} · {count} 焊盘')

    def _center_points(self, points):
        x_values, y_values = zip(*points)
        self.centerRequested.emit((min(x_values) + max(x_values)) / 2, (min(y_values) + max(y_values)) / 2)

    @Slot()
    def runChecks(self):
        self.drawer = True
        self.diagnosticsChanged.emit()
        self._announce(f'设计检查：{self.errorCount} 个错误，{len(self.diagnostics) - self.errorCount} 个警告')

    @Slot()
    def closeChecks(self):
        self.drawer = False
        self.diagnosticsChanged.emit()

    @Slot(int)
    def focusIssue(self, index):
        if 0 <= index < len(self.diagnostics):
            issue = self.diagnostics[index]
            if issue['code'] == 'schematic-errors' and self.view == 'pcb':
                self.setView('schematic')
                self.focusIssue(next(index for index, entry in enumerate(self.erc) if entry['severity'] == 'error'))
                return
            if 'sheet' in issue:
                self.setSheet(issue['sheet'])
            if 'object' in issue and self.item(*issue['object']) is not None:
                self.setTool('select')
                self.select(tuple(issue['object']))
            if 'at' in issue:
                self.centerRequested.emit(*issue['at'])

    @Slot(bool)
    def newProject(self, demo=False):
        self._replace(led_demo() if demo else project.blank(wire_mode='strict'))
        self._announce('已载入 LED 示例' if demo else '已新建工程')

    @Slot(str, result=bool)
    def createProject(self, name):
        try:
            document = project.blank(name, wire_mode='strict')
        except project.ProjectError as error:
            self._announce(str(error), True)
            return False
        self._replace(document)
        self._announce(f'已新建 {document["name"]}')
        return True

    @Slot()
    def closeProject(self):
        self._replace(project.blank(), open_project=False)
        self._announce('已关闭工程')

    def _remember_project(self):
        self._recent.remember(self.path, self.doc['name'])
        self.recentProjectsChanged.emit()

    @Slot(str, result=bool)
    def openRecentProject(self, path):
        if any(row['path'] == path for row in self._recent.rows):
            return self.openProject(QUrl.fromLocalFile(path))
        return False

    @Slot(str)
    def removeRecentProject(self, path):
        self._recent.remove(path)
        self.recentProjectsChanged.emit()

    @Slot()
    def clearRecentProjects(self):
        self._recent.clear()
        self.recentProjectsChanged.emit()

    @Slot(QUrl, result=bool)
    def openProject(self, url):
        try:
            if not url.isLocalFile():
                raise project.ProjectError('请选择本地工程文件')
            target = Path(url.toLocalFile()).resolve()
            document, stamp, signature = self._read(target)
            self._replace(document, target, stamp, signature)
            self._remember_project()
            self._announce(f'已打开 {target.name}')
            return True
        except (OSError, project.ProjectError) as error:
            self._announce(f'打开失败：{error}', True)
            return False

    @Slot()
    def reloadProject(self):
        if self.path:
            self.openProject(QUrl.fromLocalFile(str(self.path)))

    @Slot(result=bool)
    @Slot(QUrl, result=bool)
    def saveProject(self, url=None):
        target = Path(url.toLocalFile()).resolve() if url is not None else self.path
        if target is None:
            return False
        try:
            expected_stamp = self.stamp if target == self.path else None
            if expected_stamp and not self.dirty:
                self.refresh_disk()
                if self.external:
                    raise storage.RevisionConflict('请另存为或重新载入磁盘版')
                self._remember_project()
                self._announce(f'已保存 {target.name} · r{self.doc["revision"]}')
                return True
            current_find = self._find_document is self.doc
            self.doc, self.stamp = storage.save(target, self.doc, expected_stamp)
            if current_find:
                self._find_document = self.doc
            self.saved, self.path, self.external = self.doc, target, False
            self.disk_signature = None
            self.documentChanged.emit()
            self._remember_project()
            self._announce(f'已保存 {target.name} · r{self.doc["revision"]}')
            self.refresh_disk()
            return True
        except (OSError, project.ProjectError) as error:
            if isinstance(error, storage.RevisionConflict) and target == self.path:
                self.external = True
                self.documentChanged.emit()
            self._announce(f'保存失败：{error}', True)
            return False

    @Property('QVariantMap', notify=documentChanged)
    def placementStats(self):
        return placement.statistics(self.doc['pcb'], self.catalog)

    @Property('QVariantMap', constant=True)
    def placementColumns(self):
        return {'all': list(placement.COLUMNS), 'required': list(placement.REQUIRED_COLUMNS)}

    @Slot(str)
    def previewFailure(self, message):
        self._announce(message, True)

    @Slot(QUrl, QImage, result=bool)
    def savePreviewImage(self, url, image):
        from .preview import write_image

        try:
            if not url.isLocalFile():
                raise project.ProjectError('请选择本地 PNG 文件')
            target = Path(url.toLocalFile()).resolve()
            if target == self.path:
                raise project.ProjectError('导出目标不能是工程文件本身')
            write_image(target, image)
            self._announce(f'已导出预览图片 {target.name}')
            return True
        except (OSError, project.ProjectError) as error:
            self._announce(f'导出失败：{error}', True)
            return False

    @Slot(QUrl, 'QVariantMap', result=bool)
    def exportPlacement(self, url, options):
        try:
            target = Path(url.toLocalFile()).resolve()
            if target == self.path:
                raise project.ProjectError('导出目标不能是工程文件本身')
            placement.write_placement(self.doc, target, **options)
            self._announce(f'已导出坐标文件 {target.name}')
            return True
        except (OSError, project.ProjectError) as error:
            self._announce(f'导出失败：{error}', True)
            return False

    @Slot(result=QUrl)
    def testpointReportFolder(self):
        if self.path:
            return QUrl.fromLocalFile(str(self.path.parent))
        directory = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        return QUrl.fromLocalFile(directory if directory and Path(directory).is_dir() else str(Path.home()))

    @Slot(QUrl, result=str)
    def localFolderName(self, folder):
        return str(Path(folder.toLocalFile())) if folder.isLocalFile() else ''

    @Slot(QUrl, str, str, bool, result='QVariantMap')
    def exportTestpoints(self, folder, name, file_type, overwrite):
        try:
            if not folder.isLocalFile() or not Path(folder.toLocalFile()).is_dir():
                raise project.ProjectError('请选择有效的本地文件夹')
            if not name or re.search(r'[<>:"/\\|?*\x00-\x1f]', name) or Path(name).suffix != '.' + file_type:
                raise project.ProjectError('报告文件名或后缀无效')
            target = (Path(folder.toLocalFile()) / name).resolve()
            if target == self.path:
                raise project.ProjectError('导出目标不能是工程文件本身')
            if target.exists() and not overwrite:
                return {'exists': str(target)}
            unit = self.displayUnit if self.displayUnit in placement.UNITS else 'mm'
            rows = testpoints.write_report(self.doc['pcb'], target, file_type=file_type, unit=unit)
            self._announce(f'已导出 {rows} 个测试点 · {target.name}')
            return {'path': str(target)}
        except (OSError, project.ProjectError) as error:
            return {'error': str(error)}

    @Slot(str, QUrl, result=bool)
    @Slot(str, QUrl, 'QVariantList', result=bool)
    def exportProject(self, kind, url, grouping=()):
        try:
            target = Path(url.toLocalFile()).resolve()
            if target == self.path:
                raise project.ProjectError('导出目标不能是工程文件本身')
            if kind in ('pdf', 'pdf-sheet'):
                from .paper import write_schematic_pdf

                write_schematic_pdf(self.doc, target, self.sheet_id if kind == 'pdf-sheet' else None)
            elif kind == 'bom':
                write_bom(self.doc, target, grouping or None)
            else:
                project.lookup(kind, {'gerber': write_gerber}, '导出格式')(self.doc, target)
            self._announce(f'已导出 {target.name}')
            return True
        except (OSError, project.ProjectError) as error:
            self._announce(f'导出失败：{error}', True)
            return False
