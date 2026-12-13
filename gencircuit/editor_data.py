from . import board, fragments, project, routing, schematic_graphics
from .pad_outline_tool import DRAW_OUTLINE, EDIT_OUTLINE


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
COLLECTION = {kind: (view, field, identity) for view, kinds in fragments.VIEWS.items()
              for kind, (field, identity, _) in kinds.items()}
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
