# GenCircuit

GenCircuit 是一个中文原理图和多层 PCB 桌面编辑器。界面用 Qt Quick / QML，工程与编辑逻辑用 Python / PySide6，编辑画布和 PCB 预览用 OpenGL。桌面和 CLI 共用同一套工程模型；助手可以读写工程，不用模拟鼠标。功能对照和待做项在 [功能对照表](ROADMAP.md)。

## 打开软件

这台 Windows 电脑已经有项目自己的 `.venv`，可以双击 `Start-GenCircuit.cmd`。不带参数进入**开始页**；点右上方的**打开 LED 示例**试用，或用 `gui --demo` 直接打开示例。

换电脑时，在装有 Python 3.10+、支持 OpenGL 的环境里运行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m gencircuit gui
```

PySide6-Essentials 要求 6.9 或以上，铺铜几何使用 Shapely 2.1 或以上。macOS / Linux 把上述虚拟环境中的 Python 路径换成 `.venv/bin/python`。

## 桌面操作

两个编辑器都从顶部菜单和横向工具栏开始：左边是打开、保存、撤销、查找和视图，中间随图纸切换成原理图的元件／导线／网络标签，或 PCB 的过孔／焊盘／板框／区域／布线。图纸页签在画布上方；左侧是**图页、网络、元件、对象**。右侧原理图默认显示**属性**，PCB 默认显示**图层**。两边可收起，也可拖动分隔线调整宽度。

Windows 把工程名和窗口按钮放进蓝色菜单栏。拖菜单栏空白处可移动窗口，双击可最大化或还原。最小化、最大化和还原使用 Windows 的窗口动画；Windows 11 悬停最大化按钮可选择贴靠布局。

工具栏最右的齿轮（**设置 → 顶部工具栏**）能分别调整原理图和 PCB 的按钮。选一个位置，添加、移除或上移／下移；点**应用**立即生效，或点**确定**保存并关闭。左下的**导入配置／导出配置**可用同一个 JSON 文件带走两套布局，导入后先预览列表再应用。窄窗口先缩紧按钮，放不下的工具自动收进右侧**更多**。

要一边看原理图一边改 PCB，右键 **PCB1** 页签，选**垂直分割**；选**水平分割**则把它放到下方。原理图、PCB、符号、封装、2D 和 3D 预览都能在同一个工作区分屏。拖分隔线调整大小，拖页签把文档移到另一格。点哪格就在哪格编辑，顶部工具和右侧属性随浅蓝色页签切换；**设计 → 交叉定位**会在另一边居中并选中对应元件。

- **视图 → 窗口排列**可平铺或合并。也可以在画布上依次按 `V`、`W`，再按 `H` 水平平铺、`V` 垂直平铺、`T` 平铺所有、`M` 合并。PCB 正在布线时，`V` 直接插过孔。
- 页签栏右侧的下拉按钮可切换和关闭页签；双击也能关闭单个页签。关闭图纸页签后，可以从左侧**图页**重新打开。
- 原理图选中一组元件后，点**设计 → 布局传递**、元件右键，或按 `Ctrl+Shift+X`。对应封装在 PCB 上保持原理图的相对位置并跟随鼠标，点击一起放置，`Esc` 取消。两边改过位号也按固定元件 ID 匹配；有未同步的元件时先更新 PCB。只移动封装，原走线留在原处，摆放后按 `F8` 查看需要重接的线。

左、右、底栏的工具面板可以单独拖动。按住页签往画布拖，松手变成浮窗；拖浮窗的标题移动，拖边或角调整大小。鼠标靠近编辑区左、右、下边会出现蓝色吸附预览；拖到另一个浮窗上会合并，合并后可拖页签分开。栏内页签也能拖动排序。用 **视图 → 面板** 找回关掉的面板，按 `S` 展开或收起底栏。下次启动会恢复面板的摆放、尺寸、显隐和页签顺序；**视图 → 恢复默认面板布局**可一键复原。

1. 切到**原理图**，用顶部的元件按钮或底部的**元件库**打开库。搜索器件后，右边可以预览符号和封装；双击表格或点**放置**，再点画布。选中对象后，右侧可修改元件值、位置、旋转和兼容封装。
2. `W` 画导线：点引脚开始，点空白处加拐点，点另一个引脚或已有导线连接。`L` 放网络标签，先在属性栏填网名。同名标签会把不同位置的导线接到同一网络。
3. 在原理图选 **设计 → 更新/转换原理图到PCB**，在 PCB 选 **设计 → 从原理图导入变更**，也可以按 `Alt+I`。确认窗口里可以分组、过滤、逐项勾选和导出报告。封装位置、旋转和走线路径会保留；要同步面别，在原理图选中元件设置右侧的 **PCB 面别**，导入时勾选翻面项。勾选**同时更新导线的网络**时，焊盘一一对应的网名会同步到走线、过孔和铺铜。翻面、拆分或合并网络后，按 `F8` 检查需要重接的线路。
4. 用 **板框** 和 **挖槽区域** 工具选矩形、圆形或多边形。矩形点对角，圆形点圆心和圆周，多边形点完按 `Enter` 闭合；选中多边形轮廓，可拖动方形顶点。矩形尺寸和圆形半径也可在右侧直接输入。
5. 在 PCB 按 `E` 绘制**铺铜区域**。画之前可选铜层、网络、全填充或两种网格、直连或热焊盘。铺铜可以画到板外，生成时会按板框、挖槽、异网间距和禁区裁剪。选中后可以调优先级、保留孤岛或锁定轮廓。**工具 → 铺铜管理器**可按层调整顺序；移动器件或布线会自动重建，也可按 `Shift+B` 手动重建。
6. 用**放置 → 禁止区域**绘制禁区，在右侧选择适用铜层和禁止放置的对象：走线、过孔、铺铜、元件或独立焊盘。给已有线路画上禁区，会在检查里标出来。
7. **设计 → 设计规则**修改 PCB 默认规则。**设计 → 网络类管理器**可创建网络类，单独设线宽、间距和默认过孔尺寸。走线工具不手填线宽时会自动用该网络的规则；异网铜箔按两边较大的间距检查，板级最小值始终适用。
8. `F8` 在原理图检查所有图页，在 PCB 检查当前板。点检查结果可定位到对象或图页。铺铜参与连通性和飞线计算；Gerber 导出遇到错误会停下。

滚轮缩放，中键拖动平移；原理图按 `F` 看全图，PCB 按 `Home`。`R` 旋转，`Delete` 删除，`Enter` 结束当前导线或走线，`Esc` 取消。工程用 `.gcp` 保存。

- `Ctrl+F` 在原理图打开**查找和替换**，在 PCB 打开**查找**。可以按对象类型和属性筛选，结果在底部面板，可逐项定位或在右侧批改共同属性。`Ctrl+Shift+F` 从选中对象的属性查找相似对象。右侧**过滤**只控制哪些类型能用鼠标选中。
- **编辑 → 跳转（J）**可居中到画布原点、坐标或元件；原理图还能跳转网络和图页。坐标支持四则运算，PCB 跟随 `mm`／`mil`。右上角定位框支持 `*`、`?`，边输入边定位，命中位置显示蓝色十字。`Enter` 看下一项，焦点在画布时可用 `P`／`N` 循环切换。
- **设计 → 分配位号**可清除、只补未编号元件或全部重排，先看预览再应用。原理图可选全图、当前页、选中元件，也可带上层次图、加图页前缀和按 BOM 连续编号；PCB 可按全部、顶层、底层或选中元件操作。右侧属性可以改一个位号。两边独立编号，改号后仍能交叉定位。
- 在 PCB 右侧可以修改位号、数值和引脚兼容的器件或封装。选 **设计 → 更新PCB到原理图**，或在原理图选 **设计 → 从PCB导入变更**，勾选要回传的属性后应用。元件增删和连线差异会列为提示，日志可以点到对应图页和元件。
- **导出 → 导出 BOM**先预览，可按器件、数值或封装把同组元件合为一行。清除位号后会显示 `R?` 这类待编号提示，分配完再导出 BOM 或坐标文件。
- PCB 顶部可选择 45°、90°或任意角度布线。`mm` / `mil` 切换坐标、标尺和网格数值的显示单位；属性中标明 `mm` 的字段和工程文件仍用毫米。
- 底部**检查**显示当前编辑器的 ERC 或 DRC，点结果可定位；**日志**显示最近的操作和错误。

### PCB 独立焊盘

- 点**放置 → 焊盘**、顶栏过孔旁的焊盘图标，或按 `P`。在右侧选顶层、底层或多层，设置圆形、矩形、圆角矩形或长圆形。焊盘在画布上跟随鼠标，点击放置；`R` 转 90°，也可直接输入角度。多层焊盘的槽长为 `0` 时打圆孔，大于孔宽时导出金属化槽孔。非金属化孔用**挖槽区域**。
- 焊盘放到已有铜箔上时，只有一个匹配网络才会自动分配。也可选中后在右侧选择网络、点**拾取网络**再点板上的铜对象，或点**新建网络**不经原理图直接布线。PCB 左侧**网络**页可新建本地网络、右键改名或移除；已连线的本地网络需先解除引用。
- 阻焊扩展和助焊扩展是每边增减的毫米数；填负值缩小开口，留空沿用默认。铺铜连接可选跟随区域、直连、热焊或不连接。独立焊盘参与飞线、设计检查、测量、2D／3D 和制造输出，不占 BOM／坐标文件的一行。

### 多层焊盘尺寸

- PCB 选中独立多层焊盘，或在封装编辑器选中多层焊盘，右侧显示**焊盘尺寸 → 通用／自定义**。通用的「所有」行控制全板铜层；自定义逐层设圆形、矩形或长圆形。圆形宽高联动，矩形圆角用 0–100% 调整。点击层名查看对应轮廓；改完立即更新画布。
- 自定义模式共用一个镀通孔或槽孔。新内层沿用顶层尺寸；移除的内层以删除线显示，再加回来可恢复。切回通用使用顶层尺寸，可撤销。翻面交换顶底和内层顺序，原走线留在原层。PCB 与封装互粘保留尺寸；布线、检查、铺铜、预览、Gerber 和双面阻焊／锡膏按各层尺寸计算。

### PCB 与封装的异形焊盘

- 在 PCB 或封装点**放置 → 异形焊盘**，或点普通焊盘旁的异形图标。逐点画轮廓；`L` 在 45°、90°和任意角度之间切换，`Backspace` 退一步，右键、`Enter` 或点回起点闭合。弹窗里可设编号、位置、角度、顶层／底层／多层镀孔、锁定和开口；PCB 还能指定网络和铺铜连接。
- 选中后点右侧**编辑焊盘形状**。拖动顶点，双击顶点输入绝对坐标，双击边加点，选中顶点按 `Delete` 删点。`Enter` 或 `Esc` 退出编辑。异形焊盘可以在 PCB 和封装间互粘，也能参与 PCB 布线、铺铜、DRC、翻面、2D／3D 和 Gerber。

### PCB 测试点

- **放置 → 测试点 → 单个**在「线条」下方。单击放置，默认取落点下唯一的铜网。在右侧编辑编号、网络、顶／底层或多层、形状、孔径、旋转和开口；阻焊默认开窗，锡膏默认不开窗。属性里的「锁定」可以防止误移动、翻面和删除，独立焊盘也支持。
- **放置 → 测试点 → 自动…**在右侧筛选勾选网络，直接编辑每网数量，也可给筛选后的已选网络统一设数量。左侧选层、是否允许放在元件下、是否重建和是否忽略 DRC。新增按目标总数补齐；移除会清除此范围内未锁定的测试点。点底部日志能跳到位置，`Ctrl+Z` 撤销整批操作。
- **导出 → 导出测试点报告**选择 XLSX 或 CSV，可改文件名、目录。坐标与 Gerber 同用板框左下原点，单位取 PCB 当前显示的 `mm` 或 `mil`。原理图里的测试点元件随 BOM 和装配坐标走；这份报告列的是在 PCB 上直接放置的测试点。

### PCB 翻面、丝印和坐标文件

- 选中 PCB 元件，在**布局 → 翻面**，或点顶栏旋转旁边的翻面按钮；右侧**面别**也能切换。贴片焊盘和封装丝印随元件镜像到对应面，通孔仍贯穿铜层。原走线留在原位；翻面后按 `F8` 检查需要重新连接的网络。
- 在右侧**图层**选**顶层丝印**或**底层丝印**。顶栏禁区右边是折线和文字，也可从**放置 → 线条 → 折线**或**放置 → 文本**进入。折线逐点点击、按 `Enter` 结束，选中后可拖整条线或拖顶点；`T` 放文字，右侧可改内容、字高和旋转。两种对象都能翻面，底层字从板的背面看是正的。
- **导出 → 坐标文件**也在顶栏 Gerber 旁边。可选 CSV、TXT、XLSX、毫米或 mil，可按面统计、调整列顺序，或只输出全贴片器件。坐标和 Gerber 共用板框左下原点；交嘉立创贴片时用默认设置：逗号 CSV、mm、两个底层镜像选项留空。上传时用工厂的装配预览检查极性和 1 脚方向。

### PCB 测量距离

- 丝印文本右侧的斜尺按钮是**工具 → 测量距离**（`Alt+M`，也可用 `Ctrl+M`）。点起点和终点，画布和右侧显示直线距离、带正负号的 X/Y 差和角度。右侧可以在候选焊盘中心、铜边、孔边、走线和板形端点之间切换，或关闭对象吸附改用网格点。
- 打开**保留测量结果**可以连续比对多组尺寸；`Shift+C`、右键**清除测量结果**或右侧删除按钮清空。换单位会刷新读数。完成的结果也记在底部**日志**中，测量不会写入 `.gcp`。

### PCB 翻板与预览

- **视图 → 翻转板子**（`F`）镜像编辑画布。从底面看时，可以照常选点、拖动或走线。切换视角不改变元件所在面或当前铜层。`Home` 在 PCB、2D 和 3D 里适应全部。
- PCB 顶栏左侧的 **2D ▾** 和**视图**菜单都能打开 2D／3D 预览，各自占一个页签。2D 右侧可选顶面或底面、背景色、板色、金／银焊盘和丝印显隐；`Shift+F` 切面。
- 3D 用左键拖动旋转、中键拖动平移，右上方可切换六个方向或露铜视图，右侧可调层发散。3D 显示板材、铜层、钻孔和丝印，器件 3D 模型还未接入。
- 2D 和 3D 可以并排看，各自保留缩放、方向和颜色。用顶栏或**导出 → 导出图片**保存当前预览的透明 PNG。

### 开始页和最近工程

- **开始页**固定在图纸页签左侧。上方可新建或打开 `.gcp`、进示例或工程库编辑；回到开始页后，点原来的编辑页签或**返回编辑**就能继续。
- 最近打开或保存的本地工程会出现在左侧工程列表、底部**最近设计**和**文件 → 最近工程**。左栏可按名称或路径筛选；双击表格可打开。右键移除记录或在文件菜单清除历史，不会删除文件。

### 多页原理图

- **放置 → 网络标识**在短接符和网络端口之间，顶栏也有下拉按钮。选 VCC、+5V、地、模拟地或保护地，点击引脚或导线放置。`R` 旋转，右侧可改样式、角度和网名。同名电源在整个工程内相连。
- **设置 → 原理图设置 → 导线多网络**：严谨模式弹出「网络合并」，可选网名、改用短接符或取消；灵活模式会保留所有名称，选中导线时在右侧列出。画线时按 `Tab` 可先填名称，双击导线或标签可改名。导线右键可选中本页同网导线、高亮或取消高亮。
- **放置 → 差分对标识**在连接点标识下面，顶栏在贝塞尔曲线和圆形之间。在同前缀的 `_P/_N` 或 `+/-` 网络上各放一个，**设计 → 差分对管理器**会列出配对，也可手工定义。标识的显示文字不改变配对。
- 用原理图的**设计 → PCB 设计规则**预设最小、默认、最大线宽。更新 PCB 时勾选**包含设计规则**，可分别选中线宽和差分对。PCB 管理器显示正、负网的铜走线累计长度和长度差。样板见 `examples/schematic-networks.json`。
- **放置 → 测试点**在差分对标识下方，顶栏按钮在跨页标识后。探针吸附到引脚或导线，`R` 旋转；每个测试点有自己的位号和焊盘封装，更新 PCB 时像其他元件一样导入，再用走线接到对应网络。
- **放置 → 屏蔽区域**在测试点下方，顶栏按钮位于椭圆和矩形之间。点两个对角绘制，按住 `Shift` 画正方形。完全框住的元件、导线和层次模块不参加网表、BOM 或 PCB 同步；也可以只屏蔽器件的一部分引脚。点区域左上的标记即可收起、恢复电气连接，或再次展开。选中区域后可拖角、改宽高和颜色，与图纸一起导出 PDF。
- **放置 → 元件屏蔽**可分别设「加入 BOM」与「转到 PCB」。确认后点选或框选器件，按 `Tab` 改规则，按住 `Shift` 暂时反转两项。右侧属性可修改单个或多个选中的元件。这个操作保留原理图的电气连接。已有 PCB 元件的去留会出现在同步预览里。

- 用左侧**图页**旁的 `+`，或顶部**新建 → 新建图页**增加图页。上方页签和左侧图页都能切换；右键图页可重命名、上移、下移、删除，也可用 `F2` 改当前页名。图页切换会记住各自的缩放和位置。
- **放置 → 总线**（`Alt+B`）在导线按钮右边。右侧输入 `NET[0:7]` 这样的名称，点击画路径，按 `Enter` 完成。用 `W` 在导线与总线之间连线，会按编号顺序产生短斜分支；右键线段可批量扇出，选择成员、间距、方向、顺序和是否跳过已有分支。点**预览**先看效果，确认后能一次撤销。
- **放置 → 网络端口**连接本页同名端口。放置时按 `Tab` 改名字和数字增量，例如 `IN01` 每放一次递增为 `IN02`。要跨普通图页连线，用相邻的**跨页连接标识**（`Shift+L`），同名标识会相连，右键可跳到关联图页。普通同名标签跨页连接默认开启，可在**设置 → 原理图设置**关闭。
- **放置 → 短接符**紧跟网络标签。可插在横向或纵向导线上，也可放在空白处，用两端连接要合并的网络；`R` 旋转。比如 `DGND` 和 `VSS` 会合成 `DGND`，原来的两个标签还看得见，左侧网络列表显示别名。更新 PCB 时，完整合并的旧网络可保留走线、过孔和铺铜的位置，跟随最终网名。
- **放置 → 连接点标识**在非连接标识下面；也可按 `Alt+J`。移到未连接的交叉导线附近，蓝点吸附后点击。用选择工具在交叉点附近双击也能连接。连接点属于导线，不单独出现在对象列表。
- **放置 → 复用模块 / 层次图**：填名称，在画布点一下创建模块。双击模块进子图页，放置网络端口就能生成模块引脚；右侧点**返回父图页**回到原符号。已有子图页可在左侧右键选**放置模块符号**。重复放置会复制出独立图页和位号，删除符号时子图页保留。
- **文件 → 另存为 → 复用模块另存为**把根图页、子图页和用到的器件库存成 `.gcm`。其他工程从底部**元件库 → 复用模块**搜索、导入和放置；导入后可独立改图，同名但定义不同的库条目会另取 ID。模块库记住本地文件位置，移出列表不会删除文件。
- 用专用工程做模板时，先同步 PCB，保存 `.gcm` 时勾选**保留 PCB 的布局和布线**。在目标工程放置模块并导入原理图变更，然后在 PCB 选**设计 → 从复用模板更新布局布线**。鼠标跟随预览封装、走线、过孔和焊盘，点击时检查板框、禁区和铜箔冲突；每个实例放置一份，整批可以撤销。

### 网络分组与面别同步

- 原理图和 PCB 的**设计**菜单依次是**网络类管理器、差分对管理器、等长网络组管理器**。左侧**网络**也能展开分组、点选网络高亮，或点组标题右边的 `+` 新建。PCB 可在分组右键菜单按布线长度排序。
- 管理器左栏新建或选组，中栏选网络，点 `→` 加到右栏；从右栏选网络后点 `←` 移出。三栏各有过滤框。**应用**保存并留在窗口，**确认**保存关闭，**取消**放弃尚未应用的修改。
- 等长组设置最大长度差。PCB 右栏显示每个网络的累计铜走线长度，布完后 `F8` 会检查组内差值。长度按走线中心线累计，不含过孔深度。
- 原理图里的网络类和等长组，在导入窗口顶部勾选**包含设计规则**后可逐组同步。板上手工分组保留；重名或占用同一网络会出现在预览里。同步过来的分组从原理图修改。元件面别是单独的翻面项，不需要勾选设计规则；原理图属性选**跟随 PCB**可清除面别要求。
- `N` 在故意留空的引脚上放非连接标识；已标记的引脚再接线会报错。`T` 放说明文字，可改字高、旋转和位置。选中元件后，右侧的**在 PCB 定位**／**在原理图定位**可在两边互跳。
- **导出 → 导出整份原理图 PDF**按图页顺序输出 A4 横版；也可以只导出当前图页。导出不会带上编辑网格和选中高亮。

### PCB 布线、拉伸和等长调节

- 在 PCB **布线**菜单和默认工具栏中，依次是单路布线、拉伸导线、差分对布线、等长调节、差分对等长调节。`W` 或 `X` 从带网名的铜箔开始单路布线，单路和差分都能用空格换拐弯方向，`V`、`T` 或 `B` 预放过孔并换层。确认时整段走线和过孔一起写入；`Backspace` 退一步，`Esc` 取消未完成的草稿。
- 在**布线 → 布线模式**或画布右键切换：**推挤**把挡路的普通走线绕开，保住原焊盘、过孔和分支；**阻挡**标出能走到的最远位置，挡路的走线不能提交；**环绕**找路避开禁区、挖槽和其他网络的铜箔；**忽略**跳过与周围铜箔的间距检查，DRC 仍会报出冲突。四种模式都保护板边、挖槽和禁区；推挤不会移动焊盘、过孔或拆散差分对。
- `Shift+W` 拉伸导线。点线段或拐点、移动看蓝色预览、再点一次确认；也可以选中走线后按住拖动。拉伸保留铜连接，需要时会加短线接回原来的分支。相邻的平行差分段可成对拉伸，保持铜间距。
- 差分布线先在**设计 → 差分对管理器**配对；**设计规则**中可设默认差分线宽与铜间距，空白沿用板级和网络类。
- `Alt+D` 开始差分布线。点当前层的一个端点，预览会找同层最近的另一根线的端点。点击空白处定拐点、空格换当前走向；`V` 走右侧设置的目标层，`T`／`B` 分别走顶／底层。点目标端点或按 `Enter` 提交，`Backspace` 退一步，`Esc` 取消。两根线和过孔一起撤销或重做。
- `Shift+A` 单线等长；成对等长用菜单或顶栏。点一段直线，沿这段线移动选范围，鼠标偏向哪侧就往哪侧绕。`Tab` 或右键改增加长度、45°／直角／圆角、单边／双边、间距 W 和最小振幅 H；增加长度可输入 `5+2`，留空时按其他较长网络算。小键盘 `+`／`−` 微调间距。成对等长给两线增加相同长度，保留原来的长度差。
- 布线、拉伸和等长都在光标旁显示走线长度和挡路的规则，成对操作也显示长度差。圆角等长以细折线保存和输出；长度按中心线累计。
- **布线 → 扇出布线**打开可移动的设置面板。可在面板打开时框选元件、用 `Shift` 加选，或勾选「逐个点选焊盘」。可选 BGA、盘中孔、八个固定方向、向内、向外及交替扇出；设置间距、网络类或自定义线宽／孔径及盲孔跨度。蓝色是待新增的铜箔，橙色虚线是待移除的旧扇出。结果逐个列出跳过原因，应用后整批可撤销。无网焊盘目前会跳过；已接到其他走线或铺铜的扇出先用「清除布线」处理。
- **布线 → 自动布线**可对所有网络、高亮／选中的网络或选中器件的网络生成 45°／90°候选走线。先看蓝色预览和逐条结果，再应用；每批能一次撤销。内置寻路按飞线连接关系避开异网铜箔、铺铜 DRC、板边和禁区；可选在端点焊盘内加通孔换层。关闭换层孔时，两端没有共同铜层的连接会留在报告里；当前不会在板内搜索中途过孔位置。JSON 和 CLI 可用 `route.auto`：`gencircuit route-preview 工程.gcp --query examples/autoroute.json`；示例默认处理所有网络，也可传入 `{"op":"route.auto","nets":["SIG"],"angle":45,"layer":"auto","allow_vias":true}` 只预览指定网络并允许端点落孔。应用仍走带 revision 检查的 `apply`。
- **移除回路**在布线菜单、布线时右键和右侧属性里都能开关。新线接回同网时会移除可替换的旧线和旧过孔；旧路径上有焊盘、分支或铺铜接点时保留。**清除布线**是另一条命令：在顶部或走线右键按连接／网络删除，按连接时从点中的线段到焊盘或分支为止；清除全部会先确认。独立过孔和仍与焊盘或铺铜相连的过孔会保留。
- **布线 → 导出自动布线文件 (DSN)**生成 Specctra 设计文件，可交给 FreeRouting 等外部工具；**导入自动布线结果 (SES)**会核对来源 DSN、网络、铜层、尺寸和新增 DRC 错误，再一次性导入且可撤销。命令行可用 `gencircuit export 工程.gcp --format dsn --out 板子.dsn` 和 `gencircuit import-ses 工程.gcp 板子.ses --dsn 板子.dsn`。

### 绘图、框选和复制

- 原理图顶部在电气工具之后放了折线、圆弧、贝塞尔曲线、圆形、椭形、矩形、文字和图片。也可以用**放置**菜单，或按 `Alt+L` 画折线、`Alt+A` 画三点圆弧、`Alt+Z` 画贝塞尔，`Alt+R/C/E` 画矩形、圆形和椭形。折线用右键或 `Enter` 结束；选中图形后拖动控制点，右侧可改线色、线宽、线型和填充。
- **模块信号指示图**用现有的矩形、圆形或椭圆形来画。双击图形写居中文字，右侧可改字体、字号、颜色、行距、粗体、斜体和下划线；矩形还能调圆角和方向。点「关联」选择原理图、某张图页或 PCB。`Ctrl` 加双击、右键「跳转至关联」或点右侧箭头可直接打开。删除关联图页会清空链接，框图本身可跨页复制、右键复制为透明图片并随图纸导出 PDF。
- **放置 → 图片**可选 PNG、JPEG 等本地图片，也可直接粘贴剪贴板里的图。先看跟随光标的预览，再点击放置。拖动图片角点可调整尺寸，按住 `Shift` 保持比例。图片嵌入 `.gcp`，随图纸一起导出 PDF。
- **放置 → 表格**在图片下面，顶栏按钮也紧跟图片。填行列数后，在画布上点两个对角；在「更多设置」关掉「鼠标决定单元格尺寸」后，改用指定行高和列宽，点一次落位。放置时按 `Tab` 可改参数。表格只用于图纸说明，不进入网表或电气检查。
- 点表格边框选整表，可拖动外边移动、拖边线调行列尺寸，拖角时按 `Shift` 保持比例。点格子进入编辑，双击、`F2` 或 `Enter` 可写多行文字。拖选、`Shift` 连选、`Ctrl` 加减选；方向键和 `Tab` 切格，`Esc` 逐级退出。
- 浮动「表格设置」可拖到一边，支持插入和删除行列、合并拆分、边框和文字对齐。合并保留左上格。右侧可改尺寸、描边、填充和字体；支持带格式复制或仅粘贴文本，表格可跨页复制并随图页导出 PDF。
- 原理图和 PCB 都能用鼠标框选，`Shift` 点击加选，`Ctrl+A` 全选。**编辑 → 选择对象**还有矩形或多边形内外选择和划线选择。多选后可一起移动或删除；顶部缩放组可以适应选中对象或指定区域。
- 用 `Ctrl+C/X/V` 复制、剪切、粘贴，或按住 `Ctrl` 拖动复制。粘贴先预览，点一下放置，可一次撤销。原理图复制会给元件分配新位号，保留选中对象内部的连线；PCB 可复制走线、过孔、区域和丝印，封装仍由原理图更新。
- 原理图和符号可互粘折线、圆弧、贝塞尔曲线、圆形、椭圆和矩形，保留线色、线型和填充。PCB 和封装可互粘同一丝印层的折线、矩形和圆形；由封装粘到 PCB 时用当前选择的丝印层。PCB 可从**放置 → 线条**直接绘制这三种图元。
- 符号、封装里也可框选、用 `Shift` 加选及整组移动。PCB 独立焊盘和封装焊盘可互粘，保留形状、孔、旋转和开口；封装里不会带入 PCB 网名，编号碰到已有的会分配空号。引脚在符号之间复制。

### 对齐和分布

- 两个编辑器都可从**布局 → 对齐**或顶部旋转组旁的按钮进入。选中至少两项可按左、右、顶、底边或水平／垂直中心对齐；单项也可以对齐网格。勾选相应的**选择参考对象**选项后，执行命令再在画布点参照对象。
- **布局 → 分布**可保持两端不动、均分中间间距，或按左／上边沿等距排列。选「指定间距」可以按中心或边沿给出数值，两项即可用。原理图支持器件、模块、文字和图形；PCB 支持封装、走线、过孔、丝印和区域。移动 PCB 封装后用 `F8` 查原走线是否需要重接。

### 阵列与元件区域分布

- 原理图或 PCB 选中对象后，点**编辑 → 阵列对象**、顶栏撤销／重做旁的四宫格，或**布局 → 分布 → 阵列分布**。右侧可设矩形行列、间距和编号顺序，或设圆心、数量和方向。支持在图上取间距、取圆心并看蓝色预览，点**应用阵列**或按 `Enter` 提交，`Esc` 退出。阵列总数包括原件，原件留在原位。
- 原理图导线跟随副本对应的引脚。PCB 封装复制时会建一张 `PCB 阵列` 原理图页，分配新位号，新元件引脚暂不接线；带网铜对象和封装请分开阵列。对象旋转支持 90° 的倍数。
- PCB 选中至少两个元件，点**布局 → 分布 → 元件区域分布**或按 `Shift+P`。在板上拖出矩形，可以调整最小间距。蓝色虚线显示摆放结果，单次应用或撤销全部元件；放不下时可以重新框选。原走线留在原处，摆放后按 `F8` 查需要重接的线。
- 对刚创建的空白工程应用 `examples/array-and-layout.json`，即可生成带挖槽和禁区、双面放置的演示板。

### 工程库：符号、封装和器件

1. 从**文件 → 新建 → 符号**（顶部新建按钮也有同样的入口）打开符号编辑页。用顶部的**引脚、直线、矩形、圆形**绘制；左侧**引脚编辑器**可定位对象，右侧可改编号、名称、方向、长度和电气类型。引脚坐标取接线端，方向指向元件。按 `R` 旋转引脚，按 `Delete` 删除选中对象。
2. 从**文件 → 新建 → 封装**打开封装编辑页。**放置 → 焊盘 → 单焊盘**绘制圆形、矩形或长圆焊盘。孔径为 `0` 是贴片，可选顶层或底层；有孔的焊盘贯穿所有铜层。左侧**封装向导**可按间距生成单列或双列焊盘；顶部直线、矩形、圆形工具画的是顶层丝印。选中对象后可拖动，也可在右侧输入精确尺寸和位置。
3. 从**文件 → 新建 → 器件**把符号和封装关联起来。符号引脚编号必须在封装里有对应焊盘，也可填兼容封装。底部**工程库**可看、建、编辑和放置工程器件；自建器件也出现在**元件库**。和内置元件一样，可以连导线、更新 PCB、布线和导出。

库编辑和原理图、PCB 一起撤销／重做，用 `Ctrl+S` 保存到同一 `.gcp`。图纸上用到的器件、器件依赖的符号或封装不能直接删除。ERC 会报出不同输出引脚直接相连，或接了类型为「不可连接」的引脚。符号和封装的 `F8` 检查当前库页。

## 助手怎么接入

从仓库根目录运行下面的命令。示例批次会创建两个原理图测试点元件，画原理图导线，把网络带到 PCB，再完成顶层走线。

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m gencircuit new testpoints.gcp --name '双测试点'
& $py -m gencircuit schema
& $py -m gencircuit library
& $py -m gencircuit apply testpoints.gcp --ops examples/two-testpoints.json
& $py -m gencircuit inspect testpoints.gcp
& $py -m gencircuit sheets testpoints.gcp
& $py -m gencircuit netlist testpoints.gcp
& $py -m gencircuit check testpoints.gcp --strict
& $py -m gencircuit export testpoints.gcp --format gerber --out testpoints.zip
& $py -m gencircuit gui testpoints.gcp
```

- `schema` 返回可用操作及参数；`library` 返回内置器件和模板，`library 工程.gcp` 还会返回工程库与版本号，包括引脚、焊盘、编号、图形、孔径和铜层。原理图用绘图单位，PCB 用毫米，两者都是 X 向右、Y 向下。
- `inspect` 返回工程、`format` 和 `revision`。把刚读到的 `revision` 写进批次的 `base_revision`，再通过 `apply --ops 文件.json` 或 `apply --ops -` 提交 UTF-8 JSON。每个批次按顺序执行，出错整批不保存。
- `find 工程.gcp --query 查询.json` 可查文字或相似属性；例如 `{"type":"text","field":"ref","text":"R*","match":"wildcard","scope":"project"}`。用 `--limit`／`--offset` 分页，结合 `search.replace` 或 `selection.properties` 批量修改。字段和支持的范围在 `schema` 中。
- `jump 工程.gcp --query 查询.json` 返回定位结果、所在图页和画布坐标。例如 `{"kind":"object","field":"net","text":"SIG*"}`；可用 `view: "pcb"` 查 PCB 元件。`{"kind":"point","view":"pcb","unit":"mil","at":["500+500",250]}` 返回 PCB 毫米坐标。两种命令都支持 `--query -` 从标准输入读 JSON。
- `sheets` 返回图页 ID、名称、顺序和对象数量；`netlist` 汇总所有页的网络，并在 `part_sheets` 标出各元件归属。原理图操作可带 `"sheet": "P2"`；省略时落在工程顺序的第一页。`sheet.add` / `sheet.update` / `sheet.remove` 管理图页，`sheet.update` 的 `index` 从 `0` 开始。跨页工程建议明确传 `sheet`。
- 原理图点可以用 `[x, y]`，也可以写成 `{"pin": ["R1", "1"]}` 绑定同页引脚，脚号是字符串。坐标相同的不同页不会因此电气相连；导线交叉处须有顶点、引脚或网络标识才连接。
- `{"op":"junction.add","sheet":"P1","at":[-121,132]}` 在两条导线的实际交叉处插入导线顶点。`short.add` 可用 `at` 和可选的 `rotation` 放置短接符，端点在短接符中心左右各 20 个绘图单位，随旋转改变。`short.insert` 另用 `wire` 和从零开始的 `segment` 指定要拆开的线段。`short.update` / `.remove` 编辑已有短接符；`netlist` 的 `short_aliases` 列出合并前后的网名映射。
- `connector.add` / `connector.update` / `connector.remove` 编辑跨页标识。`direction` 是 `input`、`output` 或 `bidirectional`，只改变样式；`schematic.settings` 的 `global_labels: false` 把普通标签限制在本页。页内网表名为 `N$图页ID/标签名`，避免与其他页重名。`noconnect.set` 用 `ref`、`pin`、`enabled` 改引脚的非连接状态；`text.add` / `text.update` / `text.remove` 改非电气文字。
- `bus.add` / `bus.update` / `bus.remove` 管理总线路径。名称写作 `P0.[0:7]` 或 `DATA[7:0]`；`busentry.add` 用 `bus`、整数 `member`、总线上的 `at` 和导线侧的 `anchor` 指定一个分支。`bus.fanout` 输入总线 `id`、从 `0` 开始的 `segment`，可指定 `members`、`at`、`spacing`、`length`、`side`（`1` 或 `-1`）、`reverse`、`skip_existing`。总线本体不导通，分支按成员名接入本页网络。
- `port.add` / `port.update` / `port.remove` 编辑网络端口。`block.add` 在父页放模块，`child` 是子图页 ID；`copy: true` 复制整个子图树并分配新位号。父页导线用 `{"block": ["Block1", "Port1"]}` 吸附模块引脚。`sheets` 的 `parent` 返回父页 ID；`netlist --objects` 返回导线、标识、分支、模块引脚对应的网名。子页内部的同名网不会自己连到别的实例。
- `graphic.add` / `.update` / `.remove` 编辑原理图图形：`type` 是 `polyline`、`arc`、`bezier`、`circle`、`ellipse`、`rect` 或 `image`。`points` 为坐标数组；圆弧是起点、终点、经过点，圆形用圆心和圆周点，贝塞尔用起点加每段的两个控制点和一个终点。图片用两个对角点和 `data`（Base64 PNG）。图形可传 `width`、`style`（`solid`/`dash`/`dot`）、`color` 和封闭图形的可选 `fill`；颜色用 `#RRGGBB`。
- 矩形、圆形和椭圆形可设 `caption: {"text":"采样接口","bold":true}` 和 `link: "sheet:Detail"`，链接也可以是 `"schematic"`、`"pcb"` 或 `null`。矩形另有 `corner_radius` 和 `rotation: 0` 或 `90`。`jump` 查询 `{"kind":"association","sheet":"P1","id":"InputStage"}` 解析框图关联。空白工程应用 `examples/schematic-signals.json` 可生成跳转、连接点和短接示例。
- `table.add` 指定 `at`，可填 `rows`、`columns` 或直接传 `row_heights`、`column_widths`。`table.cell` 的 `cells` 是从零开始的 `[行, 列]` 数组，可更新 `text` 和 `style`。例如 `{"op":"table.cell","id":"Table1","cells":[[0,0]],"text":"电源接口","style":{"bold":true,"fill":"#dfedff"}}`。`table.merge` 的 `range` 是含两端的 `[顶行, 左列, 底行, 右列]`；其他行列和样式参数见 `schema`。
- `copy-cells 工程.gcp --sheet P1 --table Table1 --range 0 0 1 2` 返回带文字、样式与合并信息的 JSON；也可重复指定 `--cell 行 列`。把它原样用作 `table.paste` 的 `fragment`，传入目标 `id`、`sheet` 和起始 `cell`；加 `text_only: true` 只写文本。对 `new --demo` 得到的工程应用 `examples/schematic-table.json`，即可生成两页中文接线和调试表。
- `copy 工程.gcp --sheet P1 --object part:TP1 --object wire:W1` 返回独立的 JSON 对象片段。把它传给 `selection.paste` 的 `fragment`，指定 `offset: [x, y]`，原理图可指定目标 `sheet`。片段包含所需的工程库和层次子页；外部引脚锚点会变成普通坐标。
- `copy 工程.gcp --view symbol --entry PigtailSymbol --object graphics:G1` 复制工程库的选中对象；`--view footprint` 可复制封装。想跨编辑器粘贴，用 `selection.paste` 的 `view` 指定目标类型；目标是符号／封装时传 `entry`，封装粘到 PCB 时可用 `layer: "B.SilkS"` 指定底层丝印。
- 同工程用 `selection.duplicate`、`selection.move`、`selection.remove` 批量编辑，`objects` 填 `[ ["part", "TP1"], ["wire", "W1"] ]`；复制和移动另传 `offset`，跨页复制可用 `source` 和 `sheet`。PCB 用 `view: "pcb"`，可复制对象类型见 `schema`，携带的网络须在目标板上存在。
- `selection.align` 和 `selection.distribute` 使用相同的 `objects`、`view` 和 `sheet`。例如 `{"op":"selection.align","objects":[["part","TP1"],["part","TP2"]],"mode":"top","reference":["part","TP1"]}`。`mode: "grid"` 用 `grid` 指定步长；`horizontal-edge-step` 等指定间距模式用 `spacing`。模式和适用对象见 `schema`；PCB 批次的数值用毫米。
- `selection.array` 也使用 `objects`、`view` 和 `sheet`。`pattern` 可写 `{"type":"rect","rows":2,"columns":3,"pitch_x":160,"pitch_y":80,"order":"rows"}`，或写 `{"type":"circle","count":4,"center":[20,15],"direction":"clockwise"}`。`order` 支持 `rows`（先水平）和 `columns`（先垂直）；圆阵列可指定 `angle_step`。两种阵列都可指定 `rotation`，圆阵列的 `follow: true` 要用 90° 倍数的角间距。一次最多 144 个阵列位置。
- `pcb.place_region` 接受 `refs` 位号数组和 `bounds: [左, 上, 右, 下]`，可选 `spacing` 和 `grid`，单位是 mm。按封装外形大小排布 2–256 个元件，绕开板边、挖槽、放置禁区和未选元件；不移动原走线。没有找到空位时整条操作失败。
- `layout-transfer 工程.gcp --sheet P1 --ref R1 --ref C1 --at 10 15` 预览落点并检查元件禁区。预览返回匹配的元件 ID、位号、相对偏移和 PCB 坐标。写入用 `{"op":"pcb.transfer_layout","sheet":"P1","refs":["R1","C1"],"at":[10,15]}`；`at` 把选中元件原点的最小 X 和最小 Y 映射到 PCB 毫米坐标，`scale` 默认每个原理图单位换算为 `0.1` mm。
- `measure 工程.gcp --from 2 6 --to 5 2 --unit mm` 只读取工程并返回两点距离、`dx`、`dy` 和角度。输入是工程毫米坐标（X 向右、Y 向下），输出可选 `mm` 或 `mil`，角度从 +X 朝 +Y 为正。
- `pcb.sync` 一次导入所有原理图变更，保留摆放位置、角度、面别与走线路径。想选改动时，用 `sync-preview 工程.gcp --to pcb` 或 `sync-preview 工程.gcp --to schematic`，可加 `--csv 报告.csv`。返回的 `rows` 含行 ID、`allowed`、`requires` 和定位对象；把要勾选的 `id` 列表、方向 `target` 和原样的 `preview` 放进 `{"op":"sync.apply","target":"pcb","preview":"<预览值>","changes":["<行 ID>"]}`，再以预览的 `revision` 为 `base_revision` 提交。只更新焊盘网络时传 `update_track_nets: false`，该字段只用于导入 PCB。
- `export 工程.gcp --format pdf --out 原理图.pdf` 导出整份原理图；带 `--sheet P2` 只导出该页。PDF 使用系统字体，导出中文页需要系统有中文字体。
- `stackup` 返回工程铜层顺序、铜厚、介质厚度与总板厚。`pcb.stackup` 可用 `count` + `thickness` 选预设，或用 `stackup: {"copper": [...], "dielectric": [...]}` 传入从顶到底的厚度明细。
- `pcb.outline` 接受旧格式的矩形 `[左, 上, 右, 下]`，也接受 `{ "type": "rect", "bounds": [...] }`、`{ "type": "circle", "center": [x, y], "radius": r }` 和 `{ "type": "polygon", "points": [...] }`。`cutout.add` / `cutout.update` 的 `shape` 字段使用相同结构，挖槽必须全部在板框内且互不重叠。`via.add` / `via.update` 的 `span` 是两个铜层 ID，默认 `F.Cu` 到 `B.Cu`。
- 可对一个新建空白工程使用 `examples/four-layer-profile.json`，生成带异形板框、挖槽和三种孔跨度的四层样例。格式 1–19 的 `.gcp` 都能打开，下次保存改动时写成格式 20。旧工程未记录面别的元件按顶面加载。两边的元件靠 `uid` 关联；用 `ref` 写编辑命令，改号不会改变 `uid`。
- `pad.add` / `.update` / `.remove` 编辑 `pcb.pads` 中的独立焊盘，`pcb.flip` 可传 `kind: "pad"`。例：`{"op":"pad.add","id":"Mount","at":[25,10],"shape":"oval","size":[3.8,2.4],"drill":1,"slot":2.4,"rotation":30,"net":null}`。`slot` 沿焊盘局部 X 轴；`drill: 0` 时用 `side` 选 `F.Cu` 或 `B.Cu`。矩形可传 `corner`（短边的 0–50%）；`mask`、`paste` 是每边扩展，`null` 恢复默认。`connection` 是 `inherit`、`solid`、`thermal` 或 `none`。添加时省略 `net` 会拾取脚下的网络，显式 `null` 表示无网。
- 异形焊盘用 `shape: "polygon"` 和 `outline`。顶点按轮廓顺序写相对 `at` 的局部毫米坐标，在旋转前定义；`[0,0]` 必须在铜轮廓内，`size` 由轮廓算出，省略 `drill` 时为贴片。比如 `{"op":"pad.add","at":[12,10],"shape":"polygon","outline":[[-2,-1],[2,-1],[2,0.5],[0.7,0.5],[0.7,2],[-2,2]]}`。`examples/pcb-shaped-pads.json` 可生成含缺口、双面和镀槽的四层样板。
- 多层独立焊盘及封装的 `pads` 支持 `layer_shapes`，例如 `{"op":"pad.update","id":"Mount","layer_shapes":{"F.Cu":{"shape":"rect","size":[4,3],"corner":25},"B.Cu":{"shape":"oval","size":[5,2.5]}}}`。未列出的层沿用顶层；没有顶层行时沿用焊盘基本尺寸。修改时传完整映射，或传 `null` 回到通用。JSON 的 `corner` 仍是短边的 0–50%，右侧尺寸表显示最大圆角半径的 0–100%。`examples/pcb-layered-pads.json` 可生成四层轮廓各异、含底面封装和镀槽的样板。
- `pcb.net.add` / `.rename` / `.remove` 管理 `pcb.local_nets`，用 `name` 和（改名时）`new_name`。`copy --view pcb --object pad:Mount` 可取出焊盘片段。在空白工程应用 `examples/independent-pads.json` 可生成一块带双面贴片、镀槽和本地网络的四层板。
- `testpoint.add` / `.update` / `.remove` 编辑 PCB 测试点，和独立焊盘共用尺寸、角度、开口和网络设置。`testpoints 工程.gcp` 列出测试点；加 `--query 选项.json` 预览批量新增、移除和未放够的网络。例如 `{"nets":{"DATA":2},"layers":"top","prefix":"TP"}`。把同样的选项交给 `testpoint.generate` 提交；`apply` 返回 `reports`，包含加减的编号和坐标。
- `export 工程.gcp --format testpoints --out 测试点.xlsx` 导出报告（也可用 `.csv`）；默认单位 `mil`，可用 `--unit mm`。`examples/pcb-testpoints.json` 在空白工程生成四层样板，覆盖手动放置、双面生成、通孔和报告坐标。
- `pour.add` / `pour.update` / `pour.remove` 编辑铺铜。`shape` 使用板形格式，`layer` 为单个铜层，`net` 可写 `null`；`priority` 数值大先铺，同优先级按建区顺序。`connection` 是 `solid` 或 `thermal`，后者可设置 `thermal_gap` 和 `spoke_width`。`fill_style` 是 `solid`、`grid90` 或 `grid45`，网格可改 `grid_pitch` 和 `grid_width`。`locked: true` 锁几何；先解锁再改 `shape`。无网铜皮须开启 `keep_islands` 才会保留。
- `keepout.add` / `keepout.update` / `keepout.remove` 编辑禁区。`layers` 用 `"all"` 或铜层 ID 数组；`blocks` 是 `track`、`via`、`pour`、`placement`、`pad` 的非空数组。`netclass.add` / `netclass.update` / `netclass.remove` 编辑网络类，用 `nets` 指定成员，规则字段为 `track_width`、`clearance`、`via_diameter`、`via_drill`。
- `pours 工程.gcp` 返回实际铜皮面积、孤岛数和直接接触的对象；加 `--geometry` 返回多边形外环和孔。对新建工程应用 `examples/copper-pours.json` 会生成含热焊盘、顶层禁区和内层铺铜的四层样板；再应用 `examples/grid-pours.json` 可将地铜改成两种网格。
- `pcb.place` 的 `side` 可指定 `top` 或 `bottom`。`pcb.flip` 用 `kind` 和 `id` 翻面：`placement` 的 ID 是位号，`silkline`、`silkshape` 和 `silktext` 的 ID 是对象 ID。这三种丝印都支持 `.add` / `.update` / `.remove`；`layer` 选 `F.SilkS` 或 `B.SilkS`，默认顶层。折线传 `points`，矩形或圆形传 `shape`，都可指定 `width`。文字传 `text`、`at`，可选 `size` 和 `rotation`。中文丝印使用系统字体。
- `export 工程.gcp --format cpl --out 坐标.csv` 导出装配位置。文件类型按 `.csv`、`.txt` 或 `.xlsx` 后缀推断；可用 `--unit mil`、`--delimiter tab`、`--suffix-unit`、`--smd-only`、`--mirror-bottom-x`、`--mirror-bottom-rotation`，多次用 `--column` 可选列和排序。`Mid` 取焊盘外框中心，`Ref` 是封装原点，`Pad` 是封装首个焊盘中心，`Rotation` 逆时针为正。
- `designators 工程.gcp --query 位号选项.json` 只预览并返回工程版本和改号列表。选项如 `{"view":"pcb","scope":"bottom","action":"renumber","start":21,"local":true}`；同样的选项可交给 `designator.assign`。单独改号用 `designator.rename`，传 `ref`、`new_ref` 和 `view`。省略 `local` 或单独改号的 `view` 时沿用旧接口、同时改两边。用 `pcb.component.update` 写 PCB 上的 `symbol`、`value` 或 `footprint`，再用反向预览决定回传哪些属性。
- `export 工程.gcp --format bom --group-by symbol --group-by value --out 物料.csv` 合并器件和数值都相同的元件，也可以加 `--group-by footprint`。省略分组选项则每个位号一行。
- `preview 工程.gcp --side bottom --out 底面.png` 直接生成 PCB 预览图，默认背景透明。可用 `--width`、`--height`、`--board-color`、`--background`、`--finish silver` 和 `--hide-silk` 调整图片；命令只读取工程。
- 桌面打开同一个工程时会自动载入 CLI 保存的新版本。有未保存的桌面改动时，可以另存一份或手动载入磁盘版。旧版本写入会返回 `revision_conflict`，重新 `inspect` 再修改。
- CLI 正常结果是标准输出里的 JSON，调用错误写到标准错误并返回 `2`；`check --strict` 有设计错误时返回 `1`，同时输出检查结果。

### 网络标识、差分对与规则

- `power.add` / `.update` / `.remove` 编辑电源符号，`style` 可用 `vcc`、`5v`、`gnd`、`agnd`、`pe`，传 `anchor` 和可选的 `name`、`rotation`。`diffmarker.add` / `.update` / `.remove` 编辑差分对标识，传 `anchor`、可选的显示 `name` 和 `rotation`。
- `schematic.settings` 的 `wire_mode` 可设 `strict` 或 `flexible`。`wire.name` 给导线 `id` 添加 `name`；`netlist --objects` 的 `wire_names` 返回每根导线的名称，`wire_conflicts` 列出冲突和候选网名。用 `network.merge` 传其中一个标识的 `sheet`、`kind`、`id` 和最终 `name` 来确认合并。`net_aliases` 返回 PCB 同步会识别的网名映射。
- `diffpairs 工程.gcp --view schematic` 列出自动配对和手工配对；`--view pcb` 读取板上配对和铜走线累计长度。用 `diffpair.set` 按 `view` 写入完整手工列表 `pairs`，每项有 `id`、`name`、`positive`、`negative`，传空数组清除手工项。
- `sync-preview 工程.gcp --to pcb --include-rules` 预览线宽、网络类、差分对和等长组，`sync.apply` 或 `pcb.sync` 传 `include_rules: true` 应用。`schematic.pcb_widths` 的 `widths` 传最小 `track_width`、默认 `route_width`、最大 `max_track_width`（mm）；传 `null` 取消从原理图同步线宽。PCB 上可用 `pcb.rules` 直接改规则。
- `netgroups 工程.gcp --view schematic` 或 `--view pcb` 查看网络类、等长组、缺失成员与 PCB 长度。`netclass.set` 和 `lengthgroup.set` 用 `view` 指定编辑器、`groups` 提交该编辑器的完整手工分组列表；每组有 `id`、`name`、`nets`，再填网络类的四个规则字段或等长组的 `max_delta`（mm）。来自原理图的 PCB 分组由同步处理，不传 `source`。
- `part.add`、`part.update` 和 `selection.properties` 可以设 `pcb_side: "top"` 或 `"bottom"`，`null` 清除偏好。新元件按指定面放置；已放置的元件在预览里单独出现翻面项。`examples/network-rules.json` 生成双面样板，四段规则线宽走线和两个规则尺寸的镀通孔连接偏心贴片焊盘。
- `examples/schematic-networks.json` 应用于新建的空白工程，生成两页图纸和双面 PCB 样板，包含五种电源标识、差分对和线宽规则。
- `part.testpoint` 用 `anchor` 指定探针接线端，可传 `sheet`、`ref`、`value` 和 `rotation`。`netlist` 的 `testpoints` 返回位号、图页、接线坐标、网络和 `to_pcb`；像普通元件一样用 `part.update` 编辑，`pcb.sync` 生成封装。
- `mask.add` 的 `points` 为两个对角坐标，可传 `enabled`、`width`、`style`、`color` 和 `fill`；`mask.update` 传 `id` 和要改的字段，`enabled: false` 收起。`mask.remove` 删除区域。`netlist` 只列出仍参与电气计算的对象，`masked_sheets` 列出被父级屏蔽的子图页。
- `part.shield` 用 `refs` 指定同页元件，`in_bom`、`to_pcb` 分别为布尔值；单个元件也可以用 `part.update`。`schematic.settings` 可传 `shield_style: {"color":"#77869a","pattern":"cross"}`，图样还可选 `diagonal` 和 `solid`。`examples/schematic-shields.json` 演示两个探针、元件不加入 BOM，以及屏蔽备用电路后如何同步和导出。

### 脚本布线、拉伸和等长

- `route-preview 工程.gcp --query 操作.json` 使用和桌面一样的几何与规则检查，返回走线、过孔、修改前后长度和当前 `revision`。把同一条操作放入 `apply --ops` 的事务中写入。
- `route.single` 指定 `net`、起始 `layer`、`start: [x,y]` 和 `steps`。每步可填坐标，或用 `{"at":[x,y],"angle":90,"reverse":true}` 指定拐点方向；加 `layer` 和可选的 `span` 在该点换层。`route.stretch` 指定走线 `track`、从 `0` 开始的 `segment` 或 `vertex`、位移 `offset: [dx,dy]`（mm）；成对拉伸加 `mate: {"track":"T2","segment":1}`。单路、差分和拉伸用 `mode: "push" | "block" | "walk" | "ignore"`，默认 `block`。
- `route.pair` 指定 `pair`、起始 `layer` 和正负端点 `start: [[xP,yP],[xN,yN]]`，可传 `end` 指定落在目标铜箔上的正负端点。`steps` 每项是坐标或 `{"at":[x,y],"reverse":true}`，换层再加 `layer` 和可选 `span`。可选 `width`、`gap` 与 `angle` 用毫米和度（`45`、`90`、`0` 表示任意角度）；`pcb.rules` 中用 `diff_width`、`diff_gap` 设置板上默认值，或传 `null` 清除。
- `route.tune` 的 `track` 是走线 ID，`segment` 从 `0` 开始，`range` 是这段线上的两个比例（`0` 到 `1`），`side` 是 `-1` 或 `1`。可传 `add`、`corner: "miter" | "square" | "round"`、`both_sides`、`spacing` 和 `amplitude`。带 `mate: {"track":"T2","segment":1}` 时两线一起调节；原走线 ID 和端点保留。
- `route.fanout` 的目标是 `refs: ["U1"]` 和／或 `pads: [["J1","1"],["Pad1"]]`。`action` 默认为 `add`，也可用 `remove`。新增时可传 `type`、`direction: 45 | 90`、`distance_mode: "midpoint" | "gap"`、`gap`、`channel`、`span`、`width`、`via_diameter`、`via_drill`、`outer_rows` 和 `ignore_drc`。`schema` 列出类型名称；预览和提交报告均逐焊盘返回 `status`、几何或跳过原因。
- `route.clear` 用 `scope: "connection" | "network" | "all"`。前两者可给 `objects: [["track","T1"],["via","V1"]]`，按连接选择单个对象时还可给拾取坐标 `at`；按网络也可以直接传 `nets`。单路和差分可显式传 `remove_loop: true`；预览返回 `removed_tracks`、`trimmed_tracks` 和 `removed_vias`。
- 空板先应用 `examples/network-rules.json`，再应用 `examples/differential-routing.json`。第二批把手画的走线换成双面差分走线和圆角蛇形，方便检查和导出。
- `examples/routing-edit.json` 也接在 `examples/network-rules.json` 后：差分线绕障并换层，再成对拉伸；单线地网绕过另一个禁区，生成可导出制板文件的双面样板。
- `examples/pcb-fanout.json` 接在同一网络规则样板后：先清线，再生成顶面到内层一和底面到内层一的两组盲孔扇出，并从内层接通。`tests.verify_fanout_gerber` 用独立解析器核对输出铜层和孔跨度。

### 复用模块

- `module-export 模板.gcp --sheet P1 --with-pcb --out 滤波.gcm` 保存模块和 PCB 模板；省略 `--with-pcb` 只保存原理图。`module-info 滤波.gcm` 查看端口和模板对象。
- `module-place 主板.gcp 滤波.gcm --sheet P1 --at 0 0 --base-revision 1` 放模块，返回新图页 `root`、模块符号 `block` 和当前版本。`module.place` 支持嵌入文件 JSON，`module.new` 用 `name`、`at` 和可选的 `sheet` 建空白模块。
- 更新 PCB 后，用 `modules 主板.gcp` 查实例，`module-preview 主板.gcp --root P2 --at 8 4` 预览并检查模板落位。`module.layout` 用相同的 `root` 和 `at: [8,4]` 写入工程；坐标单位为 mm，锚点是封装与铜图元的左上角。`examples/reuse-module.json` 可建带子图页、反面电容、过孔和测试点的 RC 滤波模块。

### 批量建库

- `library.symbol.add` / `.update` / `.remove` 管理符号，字段有 `id`、`name`、`prefix`、`pins`、`graphics`。每个引脚最少填 `number` 和 `at`，可加 `name`、`rotation`、`length`、`electrical`；方向从接线端算起，`0` 向右、`90` 向下。
- `library.footprint.add` / `.update` / `.remove` 管理封装。每个焊盘填 `number`、`at`；`circle`、`rect`、`oval`（长圆）还要填毫米宽高 `size`，`polygon` 改填 `outline`。`drill` 为 `0` 是贴片，`side` 选 `F.Cu` 或 `B.Cu`。图形支持 `line`、`rect` 的 `start` / `end`、`circle` 的 `center` / `radius` 和 `polyline` 的 `points`，可指定线宽 `width`。符号库图形另支持 `arc`、`bezier`、`ellipse` 的 `points` 和描边、线型、填充选项。
- `library.device.add` / `.update` / `.remove` 管理器件，指定 `symbol`、`footprint`，可加 `category`、`value`、`alternates`。将器件 ID 传给 `part.add` 的 `symbol` 字段。`update` 按字段更新；若传 `pins`、`pads` 或 `graphics`，会替换该列表。
- 对刚创建的空白工程执行 `apply 工程.gcp --ops examples/project-library.json`，会建好一个双页同轴转接板：贴片矩形焊盘、长圆通孔焊盘、丝印、一路走线和一路铺铜都包含在内。

## 这版的范围

Gerber ZIP 包含每层铜（含实际铺铜）、外层阻焊、贴片焊盘锡膏开口、顶底层丝印、板框和挖槽，以及按跨度分开的镀铜钻孔。打样前用独立 Gerber 查看器复核丝印、锡膏和钻孔，并向工厂确认叠层和盲埋孔工艺。项目导入、自动布线进阶功能和 3D 器件模型等待补项见 `ROADMAP.md`。

开发时，`python -m unittest discover -s tests` 跑工程回归。`python -m tests.gui_workspace`、`python -m tests.gui_pours`、`python -m tests.gui_sheets`、`python -m tests.gui_bus_hierarchy`、`python -m tests.gui_schematic_editing`、`python -m tests.gui_library`、`python -m tests.gui_assembly`、`python -m tests.gui_preview` 和 `python -m tests.gui_start` 用真实 Qt 窗口检查编辑布局和操作。安装 Gerbonara 后，可用 `python -m tests.verify_assembly_gerber 制造.zip` 验证 `examples/double-sided-assembly.json` 的制板文件。

`python -m tests.gui_toolbar`、`python -m tests.gui_measurement`、`python -m tests.gui_arrange` 和 `python -m tests.gui_array_region` 分别检查工具栏配置导入导出、测量卡片与吸附、两种编辑器的对齐和分布、阵列与元件摆放。

`python -m tests.gui_search` 和 `python -m tests.gui_jump` 检查查找替换、跨页定位、键盘操作和窄窗口。Windows 可用 `python -m tests.gui_caption --pointer` 验证自绘标题栏的按钮、拖动、最大化还原和未保存提示。

`python -m tests.gui_window_arrangement` 检查分割、平铺、拖动页签、交叉定位和跨图页粘贴；`python -m tests.gui_designators` 实测两套位号对话框、保存重开和分组 BOM。用 `python -m tests.verify_assembly_gerber 改号前.zip --compare 改号后.zip` 可核对双面样板改号前后的制造文件。

`python -m tests.gui_panel_layout` 检查工具面板的拖动、缩放、合并、吸附、菜单显隐、窄栏和重启恢复；`python -m unittest tests.test_panel_layout` 检查布局的排序、保存和错误配置处理。

`python -m tests.gui_sync` 实测两个设计菜单、`Alt+I`、勾选、筛选、CSV 报告、预览过期、撤销和日志定位。`python -m unittest tests.test_exchange` 核对格式 9 迁移、跨页位号、互换冲突、走线网名选项、JSON 写入和 Gerber 内容。

`python -m tests.gui_layout_clipboard` 实测布局传递的菜单、右键和热键，以及分屏中的符号和丝印互粘；`tests.test_layout_transfer`、`tests.test_library_clipboard`、`tests.test_silk_shapes` 核对 UID、格式 10 迁移、命令行和精确丝印几何。

`python -m tests.gui_testpoints` 实测 PCB 测试点菜单、属性、自动生成、日志定位、撤销重做和 CSV／XLSX 保存。`python -m tests.verify_testpoints_gerber 测试点样板.zip` 用 Gerbonara 核对四层铜箔、阻焊开窗、指定的锡膏开口和镀通孔。

`python -m tests.gui_shaped_pads` 实测 PCB 和封装的异形焊盘菜单、顶点编辑、布线、预览和跨编辑器粘贴。`python -m tests.verify_shaped_pads_gerber 异形焊盘样板.zip` 独立核对铜层缺口与底面镜像、阻焊、分开的锡膏开口和金属化槽孔。

`python -m tests.gui_layered_pads` 实测 PCB 和封装逐层编辑、切层布线、撤销、叠层增减、2D／3D、窄窗和保存重开。`python -m tests.verify_layered_pads_gerber 分层焊盘样板.zip` 用 Gerbonara 核对每层铜、翻面后的封装、双面开窗和单次镀槽。

`python -m tests.gui_schematic_signals` 实测蓝色菜单、短接符与连接点、框图文字及属性、关联选择与跳转、跨页复制、窄窗和保存重开。`tests.test_wire_markers` 和 `tests.test_signal_diagrams` 验证网表与 PCB 合并、旧工程和剪贴板、链接迁移、图片与 PDF。

`python -m tests.gui_schematic_shields` 实测原理图测试点、屏蔽区域、元件屏蔽、菜单顺序和 PCB 同步。`python -m tests.verify_schematic_shields_gerber 样板.zip` 用 Gerbonara 核对 `examples/schematic-shields.json` 导出的焊盘、阻焊和走线。

`python -m tests.gui_reuse .artifacts/reuse-modules-ui` 实测复用模块菜单、文件选择、底部库、原理图和 PCB 两边落位、撤销和保存重开。`python -m unittest tests.test_reuse` 检查跨工程依赖重名、多个实例的 UID 和网络区分、PCB 规则和 CLI 版本校验。

`python -m tests.gui_netgroups .artifacts/design-rules-ui` 检查两边菜单和三栏位置、筛选、分组、逐项导入、面别、等长检查、撤销和重开。`python -m unittest tests.test_netgroups` 验证网络改名与冲突、格式 20 迁移和规则生效。安装 Gerbonara 后可用 `python -m tests.verify_network_rules_gerber 样板.zip` 核对样板的双面铜、阻焊、锡膏及镀孔。

`python -m tests.gui_routing .artifacts/routing-ui` 实测 PCB 菜单、顶栏、成对换层、两种等长、阻挡提示、撤销和重开。`python -m unittest tests.test_routing` 核对长度差、铜间距、禁止区域、盲孔和旧格式。`python -m tests.verify_differential_gerber 样板.gcp 样板.zip` 独立核对差分制板文件。