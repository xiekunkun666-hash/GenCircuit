# 嘉立创 EDA 功能对照

对照目标：[嘉立创 EDA 专业版公开功能清单](https://prodocs.lceda.cn/cn/introduction/std-vs-pro/)。优先补齐从原理图到 PCB 制造文件的桌面流程，再逐项做格式兼容和服务集成。GenCircuit 的新编辑功能优先共享同一个工程模型，能用于桌面也能用于助手接口。

| 范围 | GenCircuit 现在能做 | 还需要做 |
| --- | --- | --- |
| 编辑器布局 | 深蓝菜单和浅色面板；Windows 标题栏并入菜单，原生窗口动画和贴靠；画布页签与标尺、左侧图页／网络／元件／对象、右侧图层／过滤／属性、底部元件库／工程库／日志／检查；顶栏顺序为重做 → 阵列 → 查找相似 → 过滤 → 查找，PCB 丝印后接测量；工具栏可自定义、溢出和导入导出配置；按[专业版面板操作](https://prodocs.lceda.cn/cn/schematic/panel-drag-dock/)支持页签排序、浮动、缩放、三边吸附、合并拆分、菜单显隐和布局恢复；`S` 开关底栏 | 两个编辑器其余按钮的位置与顺序、可命名的布局预设、开始页可定制快捷方式 |
| 文档排列 | [视图 → 窗口排列](https://prodocs.lceda.cn/cn/schematic/view-windows/) 和页签右键；原理图、PCB、符号、封装、2D 和 3D 预览可混合分割、平铺、合并、调整分隔线及拖动页签；浅蓝页签切换工具和属性，各视图独立缩放；右侧下拉列表、双击关闭、关闭其他／所有页签，工程树可重开；`V` → `W` → `H/V/T/M`、交叉定位和跨图页粘贴 | 将文档移到新窗口、多工程、跨工程互粘和依赖导入 |
| 布局传递和互粘 | [设计 → 布局传递](https://prodocs.lceda.cn/cn/schematic/design-placement-transfer/index.html)、右键和 `Ctrl+Shift+X`，按 UID 把当前页选中的元件相对布局传到 PCB，蓝色跟随预览、禁区检查、一次撤销；原理图 ↔ 符号可互粘六种非电气矢量图形并保留样式，PCB ↔ 封装可互粘独立焊盘及同层丝印折线、矩形和圆形；库编辑器可多选、移动、剪切和预览粘贴；JSON／CLI 共用 | 不经模块的跨板／跨工程布局互粘、更多可互粘图元、面板与面板库互粘 |
| 工程和编辑 | 本地工程、多图页新建／改名／重排／删除、撤销重做、自动读入外部改动、命令行版本检查、矩形／多边形／划线选择、组移动和删除；原理图和 PCB 非封装对象的剪切、复制、预览粘贴；对齐、分布、阵列和 PCB 区域分布；原理图查找替换、PCB 按属性查找、相似对象与批改共同属性；两边都能跳转原点、坐标、元件，原理图还有网络和图页 | 多工程窗口、图页拖拽与复制、扩充可批改属性、跟随圆周的任意角度旋转、库编辑器对齐分布、PCB 封装特殊复制、历史版本和跨工程复用 |
| 原理图 | 常用和自建器件、引脚吸附、导线、普通标签作用范围、跨页连接标识与跳转、同页网络端口及名称增序、命名总线与扇出预览、层次图和独立实例、非连接标识、单行文本、六种非电气图形、嵌入图片、跨页 ERC、更新 PCB、交叉定位、整份或单页 PDF | 更完整的 ERC、直接打印、多单元符号、电路仿真 |
| 复用模块 | `.gcm` 可保存和跨工程放置层次图、端口、库依赖和 PCB 模板；本地库位于底栏「元件库 → 复用模块」；自动分配位号、处理库重名，PCB 模板带封装、走线、过孔、焊盘及支持的区域和丝印；落位时蓝色预览、检查禁区与铜箔冲突、一次撤销，CLI 共用 | 自定义模块符号、替换／更新现有实例、批量复用、跨项目共享云库 |
| 原理图导线标识 | 短接符紧跟网络标签，五种[网络标识](https://prodocs.lceda.cn/cn/schematic/place-net-flag/)在短接符和网络端口之间，连接点紧跟非连接；吸附、属性、旋转、跨页同名电源、`Alt+J` 和双击连交叉导线；[导线多网络](https://prodocs.lceda.cn/cn/schematic/place-wire/)灵活模式可保留多个名字，严谨模式选名字、改放短接符或取消；Tab 设置、双击改名、右键选择与高亮；画布、网表、PDF 和 CLI 共用 | 自定义电源符号、单段和整根导线拾取切换、拖动连接的更多选项、导线拆分网名分配 |
| 差分对和设计规则 | [差分对标识](https://prodocs.lceda.cn/cn/schematic/place-differential-pairs-flag/)紧跟连接点，支持手工配对及按 `_P/_N`、`+/-` 自动生成；两边「设计」菜单依次为[网络类](https://prodocs.lceda.cn/cn/pcb/design-net-class-manager/)、差分对和[等长网络组](https://prodocs.lceda.cn/cn/pcb/design-equal-length-group-manager/)，左侧网络树可展开、定位和新建；三栏管理器可筛选、调成员和规则；[包含设计规则](https://prodocs.lceda.cn/cn/schematic/design-pcb-design-rule/)逐项导入分组、差分对和板级线宽，保留 PCB 手工分组；默认差分线宽、铜间距和网络类用于布线，DRC 检查已布通网络的累计铜走线长度差；CLI 共用 | 按差分对分配规则、焊盘对组、xNet 和单独的多规则分配编辑器 |
| 原理图测试点和屏蔽 | 「放置」顺序为差分对标识 → 测试点 → [屏蔽区域](https://prodocs.lceda.cn/cn/schematic/place-mask-region/) → [元件屏蔽](https://prodocs.lceda.cn/cn/schematic/place-device-shield/) → 复用模块。测试点吸附、旋转、按位号同步封装；区域可画矩形或正方形、拖角、收起、控制引脚和子模块是否参加网表、ERC、BOM 与同步；元件可独立设加入 BOM／转到 PCB，支持点选、框选、样式和批改；PDF、剪贴板、JSON 共用 | 屏蔽区域加入持久组合、每个区域统计影响范围、更多标识的覆盖边界对照验证 |
| 模块信号指示图 | 对照[专业版框图](https://prodocs.lceda.cn/cn/schematic/place-signal-indicator-diagram/)：矩形／圆形／椭圆形菜单与顶部快捷键、居中多行文字、字体样式、矩形圆角和旋转、关联选择及清除、`Ctrl` 双击与右键跳转、复制透明图、跨页复制、PDF、JSON 和 `jump` | 关联面板文档、AD／PADS 导出转换、可随主题保存的默认文字设置 |
| 原理图表格 | 对照[专业版表格](https://prodocs.lceda.cn/cn/schematic/place-table/)；菜单和顶栏紧跟图片，行列弹窗和更多设置、两点绘制或指定尺寸、拖边调尺寸、单元格遮罩、鼠标和键盘多选、浮动工具、行列增删、合并拆分、右侧样式、多行中文、带格式剪贴板与 TSV、跨页复制、PDF、JSON 批次与 `copy-cells` | 表格加入持久组合、格内选中文字的独立富文本样式、更多边框组合与文件互通 |
| 位号与同步 | 两边可独立编号、分面和按图页或层次图分配；固定元件 ID 支持改号后的交叉定位；[设计 → 从原理图导入变更](https://prodocs.lceda.cn/cn/pcb/design-import-changes-from-schematic/) 与[更新 PCB 到原理图](https://prodocs.lceda.cn/cn/pcb/design-update-pcb-to-schematic/)支持逐项勾选、分组、排序、筛选、导出 CSV 和撤销；原理图设置 PCB 面别，提前给新元件定面或在预览中勾选翻面；保留位置、旋转与走线路径，网名一一对应时铜箔可跟随更新；回传位号、器件、封装与数值；CLI 共用 | 网络增删后按铜箔连接关系辅助分配旧走线、同一工程中多块 PCB 的同步目标 |
| 器件库 | 工程内新建和编辑符号、封装、器件；引脚／焊盘和直线、矩形、圆形编辑；符号可粘贴曲线和填充，封装可粘贴丝印折线或独立焊盘；单列／双列焊盘向导；默认和兼容封装检查；浏览、放置、共享命令行操作 | 独立库文件与导入、IPC 系列封装向导、多单元与电源符号、规格书提取、直接绘制曲线和控制点编辑、3D 模型、器件参数和选型服务 |
| PCB 板形和层 | 2–32 偶数铜层、板厚、矩形/圆形/多边形板框和挖槽、拖动多边形顶点 | 板框圆角/倒角、DXF、叠层材料参数和更细的桌面叠层编辑、阻抗与板材设置 |
| PCB 放置和布线 | [放置 → 焊盘](https://prodocs.lceda.cn/cn/pcb/place-pad/) 和 `P`，右侧编辑顶／底层贴片和多层焊盘、圆角、任意角度、金属化圆孔和槽孔、阻焊／锡膏、铺铜连接和铜箔取网；本地网络可不经原理图直接布线；多层走线、通孔／盲孔／埋孔、飞线、铜间距和板形 DRC；网络类和分层禁区；顶底层丝印折线、矩形、圆形和单行文字可放置、移动、改属性和翻面；可在翻转后的画布上编辑 | 走线／区域等更多对象的翻面、分区和网络对规则、更多丝印图形和尺寸 |
| 拉伸和布线模式 | [拉伸导线](https://prodocs.lceda.cn/cn/pcb/route-stretch-track/)的菜单和按钮位于单路布线与差分对布线之间；`Shift+W`、两次点击、选中拖动、拐点和相邻平行差分段拉伸，保留焊盘／过孔和分支连接；[布线模式](https://prodocs.lceda.cn/cn/pcb/route-routing-mode/)位于布线角度前、也可从画布右键切换。单路阻挡预览显示间距边界；推挤普通走线、单路／差分环绕、忽略外部铜间距；单路和差分换层、走线与推挤可整次撤销，JSON／CLI 共用 | 原生圆弧的相切拉伸、多段联合拉伸、推挤过孔和成组铜箔、同网融合与沿障碍滑动、复杂密集走线避障 |
| 差分布线和等长 | [差分对布线](https://prodocs.lceda.cn/cn/pcb/route-differential-pair-routing/)、[等长调节](https://prodocs.lceda.cn/cn/pcb/route-equal-length-tuning/)和[差分对等长调节](https://prodocs.lceda.cn/cn/pcb/route-differential-pair-equal-length-tuning/)；`Alt+D`、空格、`T/B/V`、`Shift+A`、`Tab` 和小键盘间距键；蓝色长度预览、端点扇出、成对换层、违规阻止提交；直角／45°／圆角蛇形、单侧／双侧、按等长组补长、差分两线保留长度差；`route-preview` 与批量提交共用检查；支持 Specctra DSN 导出和 SES 导入，导入前检查 DRC；原生自动布线可按全板、所选网络或所选器件网络预览 45°／90° 路径，选择在异层端点加通孔，应用后可撤销；`route.auto` 与 CLI 共用并拒绝新增 DRC 错误 | 板内换层孔位置搜索、草图自动布线、网格参数、迭代结果切换和自定义网络排序 |
| 批量扇出与清理 | [扇出布线](https://prodocs.lceda.cn/cn/pcb/route-fanout-routing/)在布线模式前；选封装、独立焊盘和封装内焊盘，支持 BGA、盘中孔、固定方向、向内外、最小通道间距、全层孔／盲孔和自定尺寸；非模态设置、蓝色新增预览、逐项原因和一次撤销。按[清除布线](https://prodocs.lceda.cn/cn/pcb/route-unroute/)提供连接、网络、全部三种范围；[移除回路](https://prodocs.lceda.cn/cn/pcb/route-remove-loop/)在顶部、布线右键和右侧属性，单路和差分共用并保留分支与铺铜连接，JSON 可预览和提交 | 无网络焊盘扇出、盲孔工艺预设、含分支的复杂回路局部替换 |
| 分层焊盘 | 对照[焊盘每层尺寸](https://prodocs.lceda.cn/cn/footprint/pad-layer-size/)，PCB 独立焊盘和封装右侧均有「焊盘尺寸 → 通用／自定义」表。每层可设圆形、矩形、长圆形和尺寸、圆角；内层增减、锁定、互粘、翻面、布线、测量、铺铜、DRC 和 2D／3D 读取对应铜层，Gerber 与 CLI 已接通 | 在 PCB 直接编辑器件内部焊盘并按单个器件保存尺寸 |
| 异形焊盘 | [PCB](https://prodocs.lceda.cn/cn/pcb/place-shaped-pad/) 和[封装](https://prodocs.lceda.cn/cn/footprint/place-shaped-pad/)的菜单、工具栏都紧跟普通焊盘；右键闭合后弹出属性，`L` 切换拐角，右侧按钮编辑顶点；支持凹多边形、顶底层与多层镀孔、网络、锁定、翻面、阻焊／锡膏、PCB 与封装互粘及 JSON 操作；缺口真实参与布线、铺铜、预览和 Gerber | 弧段轮廓、每个铜层各设轮廓、在 PCB 直接修改器件内部焊盘 |
| PCB 测量 | 丝印旁按钮、工具菜单和 `Alt+M`；两点预览、距离／轴向差／角度、mm／mil、焊盘／过孔／走线／板形／丝印折线吸附、切换端点、多个结果、日志和只读 CLI | 其他图元吸附、更多吸附设置及自定义热键、写入工程的尺寸标注 |
| PCB 测试点 | 「线条」后、文本前的[放置 → 测试点](https://prodocs.lceda.cn/cn/pcb/place-test-point/)有单个和自动；属性可改编号、网络、顶／底／多层、形状、角度、开口和[锁定](https://prodocs.lceda.cn/cn/pcb/edit-lock-unlock/)；按面和网络批量补足或移除，可设元件区域、DRC 和重建选项，保留锁定点，日志定位和整批撤销；[导出 → 测试点报告](https://prodocs.lceda.cn/cn/pcb/export-test-point-report/)支持 CSV/XLSX，自定义名称和目录，CLI 共用 | 组合属性、复杂板的探针布点比较 |
| PCB 预览 | 顶栏左侧与视图菜单的 2D／3D 预览入口；可并排显示，各自保存视角和外观；2D 双面、3D 实际板形与钻孔、六向查看、叠层发散，窄窗保留视角菜单；导出当前预览的透明 PNG、CLI 双面图 | 绑定并显示器件模型、3D 外壳及模型编辑、基板工艺选项和更多图层显示方式 |
| PCB 铺铜 | 全填充、45°/90° 网格、直连/热焊盘、优先级、锁定、孤岛、自动重建；独立焊盘可单独选直连、热焊或不接；参与连通性和 Gerber | 制造优化、缝合孔、专用内电层、区域布尔编辑和批量优先级操作 |
| 制造与装配 | 各铜层 Gerber（含实际铺铜）、双面阻焊／锡膏／封装与板上丝印、焊盘开口调节、板形和挖槽、按跨度分组的镀铜钻孔和焊盘镀槽、BOM 预览与分组 CSV、双面坐标 CSV/TXT/XLSX、测试点报告 | BOM 价格计算和交互式装配、更多钢网参数、丝印对焊盘与板边检查、拼板和 Mark 点坐标、装配图、Gerber 查看、STEP、ODB++ 等 |
| 格式和集成 | `.gcp` 工程、批量 JSON 命令、Specctra DSN/SES 布线互通 | 嘉立创标准版/专业版、KiCad 原理图/板图、Altium、DXF 等格式逐项验证 |
| 其他专业版功能 | — | 仿真、面板设计、账号与云库、多人协作、商城/制造下单；接入外部服务前查清公开接口和授权流程 |

## 后续顺序

1. PCB 自动布局和草图布线；扩展自动布线的换层过孔和迭代预览；补齐无网焊盘扇出、圆弧拉伸和过孔推挤。
2. 嘉立创标准版／专业版工程导入、独立器件库、3D 器件模型和外壳。
3. 继续对照原理图和 PCB 剩余菜单、制造导出、仿真和协作流程。

## 验收方式

- `0.28.0`（工程格式 22）：220 项单测通过；源码和 wheel 安装版均在 Windows/OpenGL 实窗验证四种布线模式、间距边界、过孔撤销、按钮顺序、`Shift+W`、拖动和重开。1000 像素宽的原理图、PCB 顶栏及 Windows 自绘标题栏通过回归。`examples/routing-edit.json` 样板 ERC／DRC 零错误零警告；Gerbonara 读回两条各 39.747122 mm 的差分线、0.45 mm 铜间距、两枚 0.35 mm 镀孔、绕开两个禁区的铜线、锡膏和板框。安装包、截图和样板见 `.artifacts/release-0.28.0/final/`。
- `0.27.0`（工程格式 22）：210 项单测通过，覆盖板边、挖槽、禁区、双面及盲孔、三种拐角、旧工程和 CLI。源码版和安装版均在 Windows/OpenGL 窗口验证菜单、按钮、走向、过孔、阻挡、调节参数、撤销和保存重开。`examples/differential-routing.json` 接在网络规则样板后生成圆角等长，两条线各约 41.144 mm，样板 ERC／DRC 零错误零警告；Gerbonara 核对了 0.38 mm 线宽、0.45 mm 差分铜间距、双面阻焊和锡膏、两个 0.8／0.35 mm 镀孔及板框。安装包、样板和截图在 `.artifacts/release-0.27.0/final/`。
- `0.26.0`（工程格式 21）：201 项单测通过。Windows/OpenGL 源码版和安装版均实测三栏、两个编辑器的菜单顺序、左侧网络树、面别、逐项导入、长度差报错、撤销及保存重开；原生窗口另测了命中区、最大化、还原和最小化。安装包、截图和样板在 `.artifacts/release-0.26.0/final/`。安装版样板 ERC／DRC 零错误零警告，两条网各 34 mm；Gerbonara 核对四段 0.36 mm 走线、双面偏心贴片焊盘、两枚直径 0.8／孔径 0.35 mm 的镀孔、阻焊、锡膏和板框。
- `0.25.0` 复用模块：`tests.test_reuse` 验证模块文件、跨工程复制、重名库、PCB 落位和 CLI；`tests.gui_reuse` 实测文件选择、原理图和 PCB 放置、撤销与重开。用格式 21 的程序重读 `.artifacts/release-0.25.0/final/sample/controller.gcp`，保留了落位记录且 ERC／DRC 全过；Gerbonara 复核六段双面走线、测试点、阻焊、锡膏和镀孔。
- `0.23.0` 验证：181 项单测通过；Windows/OpenGL 实窗跑通新网络工具、信号框图、双向同步、多页原理图、总线／层次图、原生窗口。最终安装包、实窗截图、两页 PDF 及样板工程在 `.artifacts/release-0.23.0/final/`。样板 ERC／DRC 零错误零警告；Gerbonara 独立核对 10 个焊盘、两条顶层差分线和一条底层电源线，线宽均为 0.26 mm。
- `tests.test_network_marks` 核对格式 17 迁移、引脚和剪贴板锚点、异名合并保留旧铜、差分标识不接通交叉线，以及按项同步。`tests.gui_schematic_networks` 复测窄窗、放置下拉菜单、两种导线模式、差分对管理器、线宽和保存后的两页 PDF。

- 编辑操作用实际桌面窗口走通，保存后重新打开核对；能批处理的操作用 JSON 调用走一遍。
- 制造导出用独立 CAM 解析器确认层、轮廓、孔和坐标。用公开格式说明与能合法使用的工程样本验证导入。
- 按功能逐项记录覆盖范围，不以界面上有按钮作为完成标准。

`examples/copper-pours.json` 和 `examples/grid-pours.json` 是四层验证样板。它们验证了铺铜接通原来未布线的焊盘、不同网络的优先级和间距、禁区只清除指定层铜皮，以及热焊盘和网格输出到实际 Gerber。

`examples/cross-page.json` 是双页验证样板，包含跨页信号、故意未连接的引脚和非电气文字。用它检查全工程网表、BOM、板上布线、Gerber，以及整份和单页 PDF。

`examples/project-library.json` 验证工程库从自绘符号和封装到两页原理图、PCB、BOM、PDF 和制板文件。用 `tests.verify_library_gerber` 核对铜层、实际铺铜、阻焊、锡膏、丝印、板框及镀铜钻孔。

`examples/double-sided-assembly.json` 是偏离画布原点的四层双面样板。上下两面用相同的不对称贴片封装，另有底面通孔器件。用 `tests.gui_assembly` 跑翻面、丝印编辑、坐标导出、保存重开；`tests.verify_assembly_gerber` 用独立解析器核对两面焊盘、锡膏、阻焊、丝印、镀铜孔和铺铜接触。

`tests.gui_preview` 在双面样板基础上加圆孔和异形挖槽，检查底面坐标、吸附／走线、2D 与 OpenGL 3D 的画面、叠层、透明 PNG 和预览页签。`tests.test_preview` 另查盲孔与埋孔、CLI 图像和三角网格。`tests.gui_start` 验证开始页的宽窄窗口、两种文件对话框、最近工程的重启保存、未保存改动提示和文件菜单位置。

`examples/bus-hierarchy.json` 验证总线扇出至两组同源模块后，成员按编号独立连到 PCB。`tests.test_bus_hierarchy` 查网名、模块复制、删端口后引脚位置、旧版工程、CLI、PDF 和 Gerber；`tests.gui_bus_hierarchy` 查工具栏按钮顺序、快捷键、预览与撤销、模块跳转和保存重开。用 `tests.verify_bus_gerber` 独立解析并核对两个网络的走线、焊盘、锡膏和板框。

`tests.test_schematic_editing` 查图形坐标、网表不受图形影响、格式 7 和 8 迁移、跨工程的库依赖与图页复制、PCB 对象和 CLI；`tests.gui_schematic_editing` 查绘图、图片对话框和缩放、系统剪贴板、复制后的连线、撤销和重开、两种工具栏的窄布局及 PDF。

`tests.gui_toolbar` 验证添加、移除、排序、两编辑器独立设置、恢复默认和窄窗口溢出；`tests.gui_measurement` 从菜单和工具栏实际量电路板，核对小窗读数、对象吸附、单位、清除和日志；`tests.gui_arrange` 核对原理图和 PCB 的菜单位置、对齐快捷键、参考对象、间距和保存后的坐标。`tests.test_measurement` 和 `tests.test_arrange` 还验证不修改工程的测量命令、批量布局、引脚锚点和禁区。

`examples/array-and-layout.json` 从原理图阵列生成八个 PCB 元件，验证在挖槽和禁区旁做双面排布。`tests.test_array_region` 查完整原理图连线、PCB 阵列位号、禁区、板边与挖槽、命令行保存；`tests.gui_array_region` 查阵列菜单和顶栏位置、取圆心、框选预览、无效参数、撤销重做、保存重开及 1000 px 宽工具栏。`tests.gui_toolbar` 和 `tests.test_toolbar_config` 用实际文件选择器和坏文件验证工具栏配置可携带、可预览后取消，旧自定义布局可读取。

`tests.verify_array_gerber` 用 Gerbonara 核对阵列样板的两面铜层和阻焊、16 个镀铜孔、圆形挖槽与板框，再核对八个位号的装配坐标、首个焊盘、面别和旋转。

`tests.gui_search` 核对查找菜单与顶栏顺序、跨页替换、相似选择、批改、撤销和保存重开；`tests.test_search` 另查命令行分页和改位号后的网络引用。`tests.gui_jump` 核对**编辑 → 跳转（J）**及两种编辑器的选项、坐标运算、跨页十字标记、循环切换和缩放；`tests.test_jump` 用 JSON 测同一套定位规则。

`tests.gui_caption` 检查自绘标题栏的原生命中区、真实鼠标拖动、最大化／还原尺寸、最小化和未保存提示。在 Windows 11 上实测过 125% 缩放、贴靠面板和三种过渡动画，画面和合成器采样在 `.artifacts/window-chrome/`。

`tests.gui_window_arrangement` 实测七格混合分屏、库图形实时更新、两种预览独立缩放和透明 PNG、窄屏的视角菜单、拖动、`V W` 快捷键、双击和批量关页、工程树重开、交叉定位和跨页粘贴。`tests.test_window_arrangement` 检查空窗合并、删除图页后的焦点，以及关页签是否保留工程数据和撤销记录。分屏截图在 `.artifacts/window-arrangement/`。

`tests.test_designators` 检查跨页、层次图、分组连续编号、保存后的待分配状态、匿名网络和 CLI 导出；`tests.gui_designators` 用桌面菜单实测位号预览、按面分配、属性改号及分组 CSV。双面装配样板改号前后用 Gerbonara 分别解析铜、锡膏、阻焊、丝印、板框和钻孔，并逐项比对归档内文件；BOM 和坐标使用改后的位号。

`tests.gui_panel_layout` 在 Windows Qt/OpenGL 窗口逐项检查三边的蓝色吸附预览、浮窗四边四角缩放、置顶、合并拆分、排序、检查和查找、1000 px 分屏与重启恢复。`tests.test_panel_layout` 检查设置保存、重开和损坏数据处理。截图在 `.artifacts/panel-layout/`。

`tests.gui_sync` 核对专业版双向同步菜单、蓝色确认窗口、勾选依赖、报告、过期提示、跨编辑器撤销和日志定位。`tests.test_exchange` 查旧格式、同名元件重建、跨层次图位号、器件替换和 CLI 版本校验，双面样板在回传前后逐项比对 Gerber 归档内容。截图在 `.artifacts/board-sync/`。

`tests.gui_layout_clipboard` 核对布局传递的三个入口、双面 PCB 禁区、一次撤销，以及分屏的符号图形和 PCB 丝印互粘。`tests.test_layout_transfer` 检查改过位号仍按 UID 匹配、网和走线不动、CLI 预览与提交一致；`tests.test_library_clipboard` 检查几何、线型和填充、粘贴前后的网表及错误回滚；`tests.test_silk_shapes` 核对格式 10 迁移和圆弧进入实际 Gerber。截图在 `.artifacts/layout-clipboard/`。

`tests.gui_independent_pads` 在 Windows Qt/OpenGL 窗口检查放置入口、网路拾取、属性、禁区、走线、撤销重做、封装互粘、存盘和板面开孔。`tests.test_independent_pads` 覆盖格式 11 迁移、本地网络、热焊盘和 CLI。`.artifacts/independent-pads/` 有操作截图；`tests.verify_independent_pads_gerber` 可用 Gerbonara 核对 `examples/independent-pads.json` 导出的四层铜箔、双面阻焊／锡膏和 Excellon 镀槽。

`tests.gui_testpoints` 实测测试点菜单、1000 px 窗口、批量数量、定位、撤销重做、报告的覆盖确认和重开。`tests.test_testpoints` 核对格式 12 迁移、网名更改、铺铜、禁区、元件区域、钻孔和 CLI。`tests.verify_testpoints_gerber` 用 Gerbonara 检查 `examples/pcb-testpoints.json` 的铜层、双面开窗和镀孔。实窗截图在 `.artifacts/testpoints-ui/`。

`tests.gui_shaped_pads` 验证异形绘制菜单与按钮、`L`、右键弹窗、拖点及双击、从铜箔上布线、实窗 2D／3D、封装和互粘。`tests.test_shaped_pads` 查格式 13 迁移、锁定、铺铜缺口、翻面、阵列与 CLI；`tests.verify_shaped_pads_gerber` 独立解析 `examples/pcb-shaped-pads.json` 的四层铜、双面开口、锡膏分片和镀槽。截图在 `.artifacts/shaped-pads-ui/`。

`tests.test_layered_pads` 核对分层铜箔、通过同一镀孔连通、规则、测量、互粘和格式 14 迁移；`tests.gui_layered_pads` 在 Windows 实窗改形状与尺寸、预览、按层布线、增减内层、撤销和保存重开。`tests.verify_layered_pads_gerber` 独立解析 `examples/pcb-layered-pads.json` 的四层铜、翻面封装、阻焊、锡膏和两道镀槽。截图在 `.artifacts/layered-pads-ui/`。

`examples/schematic-table.json` 给 LED 指示板增加接线表和调试页。`tests.test_schematic_table` 核对合并/拆分、带格式或纯文本粘贴、范围冲突和裁剪、格式 15 迁移、网表与 ERC、颜色和边框渲染；`tests.gui_schematic_table` 实测表格入口、两种落位、键鼠编辑、浮窗拖动、保存重开、窄窗和两页 PDF。

`examples/schematic-signals.json` 把 `VSS` 和 `DGND` 短接，展示交叉导线节点，以及跳到采样图页和 PCB 的框图。`tests.test_wire_markers` 核对格式 16 迁移、ERC、网名合并、选择性同步和旧铜几何；`tests.test_signal_diagrams` 查关联复制、删除图页和 PDF。`tests.gui_schematic_signals` 在 Windows/OpenGL 实窗验证菜单、实际交叉点位置、跨页剪贴板、窄窗图标和保存重开；截图在 `.artifacts/schematic-signals-ui/`。`.artifacts/release-0.22.0/` 的安装包生成了 `signal-board.gcp`、两页 PDF 和 Gerber；样板 ERC／DRC 均通过，Gerbonara 核对了顶层三个焊盘和三段走线的坐标。
