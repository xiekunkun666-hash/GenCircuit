import json

from .validation import ProjectError, array, mapping


KEY = 'editor-toolbar/v3'
LEGACY_KEYS = {'editor-toolbar/v2': ('similarButton',), 'editor-toolbar/v1': ('arrayButton', 'similarButton')}
CONFIG_FORMAT = 'gencircuit.toolbars'
CONFIG_VERSION = 1
MAX_CONFIG_SIZE = 64 * 1024
SEPARATOR = 'divider'
SPACE = 'space'
LIMIT = 72

FILE = ('fileNew', 'fileOpen', 'fileSave', 'editUndo', 'editRedo', 'arrayButton', 'similarButton', 'filterButton', 'findButton')
ZOOM = ('zoomIn', 'zoomOut', 'zoomFit', 'zoomSelection', 'zoomArea')
ELECTRICAL = ('tool-part', 'tool-wire', 'tool-bus', 'tool-label', 'tool-port', 'tool-connector', 'tool-noconnect', 'tool-block')
GRAPHICS = tuple(f'tool-graphic-{kind}' for kind in ('bezier', 'polyline', 'arc', 'circle', 'ellipse', 'rect'))
PCB_PLACE = ('tool-via', 'tool-outline', 'tool-cutout', 'tool-pour', 'tool-keepout', 'tool-silkline', 'tool-silktext', 'tool-measure')

DEFAULTS = {
    'schematic': (*FILE, SEPARATOR, 'tool-select', 'tool-pan', *ZOOM, 'rulerButton', 'gridChoice', 'gridButton',
                  SEPARATOR, *ELECTRICAL, *GRAPHICS, 'tool-text', 'tool-graphic-image',
                  SEPARATOR, 'syncButton', 'checkButton', 'rotateButton', 'alignButton', 'distributeButton', SPACE, SEPARATOR, 'pdfButton', 'bomButton'),
    'pcb': (*FILE, SEPARATOR, 'pcbPreviewButton', 'tool-select', *ZOOM, 'flipBoardViewButton', 'rulerButton', 'gridChoice', 'unitChoice', 'gridButton',
            SEPARATOR, *PCB_PLACE, SEPARATOR, 'syncButton', 'checkButton', 'tool-route', 'routeAngle',
            SEPARATOR, 'rotateButton', 'flipButton', 'alignButton', 'distributeButton', 'toolbarRules', 'toolbarPours', SPACE, SEPARATOR, 'gerberButton', 'cplButton', 'bomButton'),
}

CATALOG = {
    'fileNew': ('新建工程或图页', 'new'), 'fileOpen': ('打开工程', 'open', 'Ctrl+O'),
    'fileSave': ('保存工程', 'save', 'Ctrl+S'), 'editUndo': ('撤销', 'undo', 'Ctrl+Z'), 'editRedo': ('重做', 'redo', 'Ctrl+Y'),
    'editCopy': ('复制', 'copy', 'Ctrl+C'), 'editCut': ('剪切', 'cut', 'Ctrl+X'), 'editPaste': ('粘贴', 'paste', 'Ctrl+V'),
    'arrayButton': ('阵列对象', 'array'),
    'similarButton': ('查找相似对象', 'similar', 'Ctrl+Shift+F'),
    'filterButton': ('选择过滤', 'filter'), 'findButton': ('查找替换', 'find', 'Ctrl+F'),
    'tool-select': ('选择 / 移动', 'select'), 'tool-pan': ('平移', 'pan'), 'selectAllButton': ('全选', 'selectAll', 'Ctrl+A'),
    'pcbPreviewButton': ('2D / 3D 预览', ''), 'zoomIn': ('放大', 'zoomIn'), 'zoomOut': ('缩小', 'zoomOut'),
    'zoomFit': ('适应全部', 'fit'), 'zoomSelection': ('适应选中', 'fitSelection'), 'zoomArea': ('适应框选', 'zoomArea'),
    'flipBoardViewButton': ('翻转板子', 'flipView', 'F'), 'rulerButton': ('显示 / 隐藏标尺', 'ruler'),
    'gridChoice': ('吸附网格间距', 'grid'), 'unitChoice': ('PCB 坐标显示单位', 'ruler'), 'gridButton': ('显示 / 隐藏网格', 'grid'),
    'tool-part': ('放置器件', 'part'), 'tool-wire': ('导线', 'wire', 'W'), 'tool-bus': ('总线', 'bus', 'Alt+B'),
    'tool-label': ('网络标签', 'label', 'L'), 'tool-port': ('网络端口', 'port', 'Tab'),
    'tool-connector': ('跨页连接标识', 'connector', 'Shift+L'), 'tool-noconnect': ('非连接标识', 'noconnect', 'N'),
    'tool-block': ('复用模块 / 层次图', 'block'), 'tool-text': ('文本', 'text', 'T'),
    'tool-graphic-bezier': ('贝塞尔曲线', 'bezier', 'Alt+Z'), 'tool-graphic-polyline': ('折线', 'polyline', 'Alt+L'),
    'tool-graphic-arc': ('圆弧', 'arc', 'Alt+A'), 'tool-graphic-circle': ('圆形', 'circle'), 'tool-graphic-ellipse': ('椭形', 'ellipse'),
    'tool-graphic-rect': ('矩形', 'rect', 'Alt+R'), 'tool-graphic-image': ('放置图片', 'image'),
    'tool-via': ('过孔', 'terminal', 'V'), 'tool-outline': ('板框', 'outline'), 'tool-cutout': ('挖槽区域', 'cutout'),
    'tool-pour': ('铺铜区域', 'pour', 'E'), 'tool-keepout': ('禁止区域', 'keepout'),
    'tool-silkline': ('线条 / 丝印折线', 'line'), 'tool-silktext': ('丝印文本', 'text', 'T'),
    'tool-measure': ('测量距离', 'measure', 'Alt+M'), 'syncButton': ('从原理图导入变更', 'sync', 'Alt+I'),
    'checkButton': ('设计检查', 'check', 'F8'), 'tool-route': ('单线布线', 'route', 'X'), 'routeAngle': ('布线角度', 'route'),
    'rotateButton': ('旋转 90°', 'rotate', 'R'), 'flipButton': ('翻到对面层', 'flip'),
    'alignButton': ('对齐', 'align'), 'distributeButton': ('分布', 'distribute'),
    'toolbarRules': ('网络类 / 设计规则', 'rules'), 'toolbarPours': ('铺铜管理器', 'layers'),
    'gerberButton': ('导出 Gerber ZIP', 'gerber'), 'cplButton': ('导出坐标文件', 'cpl'),
    'pdfButton': ('导出整份原理图 PDF', 'pdf'), 'bomButton': ('导出 BOM CSV', 'bom'),
    SEPARATOR: ('分隔符', 'divider'), SPACE: ('弹性空白', 'spacing'),
}
EXTRA = ('editCopy', 'editCut', 'editPaste', 'selectAllButton', 'tool-pan')
VIEWS = tuple(DEFAULTS)


def available(view):
    return tuple(dict.fromkeys((*DEFAULTS[view], *EXTRA)))


def item(view, key):
    name, glyph, *keys = CATALOG[key]
    if key == 'zoomFit':
        keys = ['Home' if view == 'pcb' else 'F']
    if key == 'checkButton':
        name = 'PCB 设计规则检查' if view == 'pcb' else '原理图电气检查'
    if key == 'findButton' and view == 'pcb':
        name = '查找'
    return {'key': key, 'label': name, 'glyph': glyph, 'shortcut': keys[0] if keys else ''}


def validate_order(view, order):
    if view not in DEFAULTS:
        raise ProjectError('未知的工具栏类型')
    values = array(order, '工具栏按钮顺序')
    if not values or len(values) > LIMIT:
        raise ProjectError(f'工具栏需要 1–{LIMIT} 项')
    catalog = set(available(view))
    seen = set()
    for key in values:
        if not isinstance(key, str) or key not in catalog:
            raise ProjectError(f'不支持的工具栏按钮：{key}')
        if key in seen and key != SEPARATOR:
            raise ProjectError('同一个工具栏按钮只能放一次')
        seen.add(key)
    if not seen - {SEPARATOR, SPACE}:
        raise ProjectError('工具栏至少保留一个按钮')
    return list(values)


def validate_orders(values):
    mapping(values, '工具栏设置', VIEWS)
    return {view: validate_order(view, values[view]) for view in VIEWS}


def encode_config(values):
    config = {'format': CONFIG_FORMAT, 'version': CONFIG_VERSION, 'toolbars': validate_orders(values)}
    return (json.dumps(config, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def read_config(path):
    with path.open('rb') as stream:
        content = stream.read(MAX_CONFIG_SIZE + 1)
    if len(content) > MAX_CONFIG_SIZE:
        raise ProjectError('工具栏配置不能超过 64 KiB')
    try:
        config = json.loads(content.decode('utf-8-sig'))
    except (ValueError, RecursionError) as error:
        raise ProjectError('工具栏配置不是有效的 UTF-8 JSON') from error
    mapping(config, '工具栏配置', ('format', 'version', 'toolbars'))
    if config['format'] != CONFIG_FORMAT or type(config['version']) is not int or config['version'] != CONFIG_VERSION:
        raise ProjectError('不支持此工具栏配置格式或版本')
    return validate_orders(config['toolbars'])


class ToolbarSettings:
    def __init__(self, settings):
        self.settings = settings
        self.orders = {view: list(order) for view, order in DEFAULTS.items()}
        key = next((key for key in (KEY, *LEGACY_KEYS) if settings.contains(key)), KEY) if settings is not None else KEY
        try:
            saved = json.loads(settings.value(key, '{}', type=str)) if settings is not None else {}
        except (ValueError, RecursionError):
            saved = {}
        if isinstance(saved, dict):
            for view in VIEWS:
                if view in saved:
                    try:
                        order = validate_order(view, saved[view])
                        if order != [command for command in DEFAULTS[view] if command not in LEGACY_KEYS.get(key, ())]:
                            self.orders[view] = order
                    except ProjectError:
                        continue

    def save(self, values):
        orders = validate_orders(values)
        if self.settings is not None:
            self.settings.setValue(KEY, json.dumps(orders, ensure_ascii=False))
            self.settings.sync()
        self.orders = orders

    def items(self, view):
        result = []
        pending = None
        for key in self.orders[view]:
            if key in (SEPARATOR, SPACE):
                if result:
                    pending = SPACE if SPACE in (pending, key) else SEPARATOR
                continue
            if pending is not None:
                result.append(item(view, pending))
            result.append(item(view, key))
            pending = None
        return result
