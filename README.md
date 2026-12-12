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

两个编辑器都从顶部菜单和横向工具栏开始：左边是打开、保存、撤销、查找和视图，中间随图纸切换成原理图的元件／导线／网络标签，或 PCB 的过孔／板框／区域／布线。图纸页签在画布上方；左侧是**图页、网络、元件、对象**。右侧原理图默认显示**属性**，PCB 默认显示**图层**。两边可收起，也可拖动分隔线调整宽度。

工具栏最右的齿轮（**设置 → 顶部工具栏**）能分别调整原理图和 PCB 的按钮。选一个位置，添加、移除或上移／下移；点**应用**立即生效，或点**确定**保存并关闭。左下的**导入配置／导出配置**可用同一个 JSON 文件带走两套布局，导入后先预览列表再应用。窄窗口先缩紧按钮，放不下的工具自动收进右侧**更多**。

1. 切到**原理图**，用顶部的元件按钮或底部的**元件库**打开库。搜索器件后，右边可以预览符号和封装；双击表格或点**放置**，再点画布。选中对象后，右侧可修改元件值、位置、旋转和兼容封装。
2. `W` 画导线：点引脚开始，点空白处加拐点，点另一个引脚或已有导线连接。`L` 放网络标签，先在属性栏填网名。同名标签会把不同位置的导线接到同一网络。
3. 点 **更新 PCB** 导入元件和网络。右侧 **图层管理器** 设置 2–32 偶数铜层和板厚；从图层列表选当前铜层。`X` 从带网络的焊盘走线；在右侧设好换层目标和过孔类型，再把鼠标放到换层位置按 `V`。选「按起止层」会按指定跨度生成通孔、盲孔或埋孔。
4. 用 **板框** 和 **挖槽区域** 工具选矩形、圆形或多边形。矩形点对角，圆形点圆心和圆周，多边形点完按 `Enter` 闭合；选中多边形轮廓，可拖动方形顶点。矩形尺寸和圆形半径也可在右侧直接输入。
5. 在 PCB 按 `E` 绘制**铺铜区域**。画之前可选铜层、网络、全填充或两种网格、直连或热焊盘。铺铜可以画到板外，生成时会按板框、挖槽、异网间距和禁区裁剪。选中后可以调优先级、保留孤岛或锁定轮廓。**工具 → 铺铜管理器**可按层调整顺序；移动器件或布线会自动重建，也可按 `Shift+B` 手动重建。
6. 用**放置 → 禁止区域**绘制禁区，在右侧选择适用铜层、禁止走线／过孔／铺铜／器件中的哪些项。桌面会阻止新走线和器件进入禁区；给已有线路画上禁区，会在检查里标出来。
7. **设计 → 网络类管理器**可编辑默认规则，也能创建网络类、勾选成员并单独设线宽、间距和默认过孔尺寸。走线工具不手填线宽时会自动用该网络的规则。异网之间检查两边更大的间距，板级最小值始终适用。
8. `F8` 在原理图检查所有图页，在 PCB 检查当前板。点检查结果可定位到对象或图页。铺铜参与连通性和飞线计算；Gerber 导出遇到错误会停下。

滚轮缩放，中键拖动平移；原理图按 `F` 看全图，PCB 按 `Home`。`R` 旋转，`Delete` 删除，`Enter` 结束当前导线或走线，`Esc` 取消。工程用 `.gcp` 保存。

- `Ctrl+F` 打开左侧对象查找，输入位号或对象 ID，按 `Enter` 定位第一项。左侧点网络可高亮该网。右侧**过滤**决定哪些类型能用鼠标选中，不改变工程内容。
- PCB 顶部可选择 45°、90°或任意角度布线。`mm` / `mil` 切换坐标、标尺和网格数值的显示单位；属性中标明 `mm` 的字段和工程文件仍用毫米。
- 底部**检查**显示当前编辑器的 ERC 或 DRC，点结果可定位；**日志**显示最近的操作和错误。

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
- 两个预览都能从顶栏或**导出 → 导出图片**保存当前视图的透明 PNG。

### 开始页和最近工程

- **开始页**固定在图纸页签左侧。上方可新建或打开 `.gcp`、进示例或工程库编辑；回到开始页后，点原来的编辑页签或**返回编辑**就能继续。
- 最近打开或保存的本地工程会出现在左侧工程列表、底部**最近设计**和**文件 → 最近工程**。左栏可按名称或路径筛选；双击表格可打开。右键移除记录或在文件菜单清除历史，不会删除文件。

### 多页原理图

- 用左侧**图页**旁的 `+`，或顶部**新建 → 新建图页**增加图页。上方页签和左侧图页都能切换；右键图页可重命名、上移、下移、删除，也可用 `F2` 改当前页名。图页切换会记住各自的缩放和位置。
- **放置 → 总线**（`Alt+B`）在导线按钮右边。右侧输入 `NET[0:7]` 这样的名称，点击画路径，按 `Enter` 完成。用 `W` 在导线与总线之间连线，会按编号顺序产生短斜分支；右键线段可批量扇出，选择成员、间距、方向、顺序和是否跳过已有分支。点**预览**先看效果，确认后能一次撤销。
- **放置 → 网络端口**连接本页同名端口。在放置时按 `Tab` 可以改名字和数字增量，例如 `IN01` 每放一次递增为 `IN02`。端口可作为同一条线的另一名称，导线上现有的标签不用改。要跨普通图页连线，用相邻的**跨页连接标识**（`Shift+L`），同名标识会相连，右键可跳到关联图页。**设计 → 工程设置**决定普通同名标签是否跨页，默认开启。
- **放置 → 复用模块 / 层次图**：先在子图页放网络端口，再回父页放模块符号，端口会成为符号引脚。也可右键左侧的子图页选择**放置模块符号**。重复放置会复制出独立图页和位号，修改互不影响。双击模块进子页，右侧点**返回父图页**回到原符号；删除模块符号后，子图页会保留为独立图页。
- `N` 在故意留空的引脚上放非连接标识；已标记的引脚再接线会报错。`T` 放说明文字，可改字高、旋转和位置。选中元件后，右侧的**在 PCB 定位**／**在原理图定位**可在两边互跳。
- **导出 → 导出整份原理图 PDF**按图页顺序输出 A4 横版；也可以只导出当前图页。导出不会带上编辑网格和选中高亮。

### 绘图、框选和复制

- 原理图顶部在电气工具之后放了贝塞尔曲线、折线、圆弧、圆形、椭形、矩形、文字和图片。也可以用**放置**菜单，或按 `Alt+L` 画折线、`Alt+A` 画三点圆弧、`Alt+Z` 画贝塞尔、`Alt+R` 画矩形。折线用右键或 `Enter` 结束；选中图形后拖动控制点，右侧可改线色、线宽、线型和填充。
- **放置 → 图片**可选 PNG、JPEG 等本地图片，也可直接粘贴剪贴板里的图。先看跟随光标的预览，再点击放置。拖动图片角点可调整尺寸，按住 `Shift` 保持比例。图片嵌入 `.gcp`，随图纸一起导出 PDF。
- 原理图和 PCB 都能用鼠标框选，`Shift` 点击加选，`Ctrl+A` 全选。**编辑 → 选择对象**还有矩形或多边形内外选择和划线选择。多选后可一起移动或删除；顶部缩放组可以适应选中对象或指定区域。
- 用 `Ctrl+C/X/V` 复制、剪切、粘贴，或按住 `Ctrl` 拖动复制。粘贴先预览，点一下放置，可一次撤销。原理图复制会给元件分配新位号，保留选中对象内部的连线；PCB 可复制走线、过孔、区域和丝印，封装仍由原理图更新。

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

从仓库根目录运行下面的命令。示例批次会创建两个测试点，画原理图导线，把网络带到 PCB，再完成顶层走线。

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
- `sheets` 返回图页 ID、名称、顺序和对象数量；`netlist` 汇总所有页的网络，并在 `part_sheets` 标出各元件归属。原理图操作可带 `"sheet": "P2"`；省略时落在工程顺序的第一页。`sheet.add` / `sheet.update` / `sheet.remove` 管理图页，`sheet.update` 的 `index` 从 `0` 开始。跨页工程建议明确传 `sheet`。
- 原理图点可以用 `[x, y]`，也可以写成 `{"pin": ["R1", "1"]}` 绑定同页引脚，脚号是字符串。坐标相同的不同页不会因此电气相连；导线交叉处须有顶点、引脚或网络标识才连接。
- `connector.add` / `connector.update` / `connector.remove` 编辑跨页标识。`direction` 是 `input`、`output` 或 `bidirectional`，只改变样式；`schematic.settings` 的 `global_labels: false` 把普通标签限制在本页。页内网表名为 `N$图页ID/标签名`，避免与其他页重名。`noconnect.set` 用 `ref`、`pin`、`enabled` 改引脚的非连接状态；`text.add` / `text.update` / `text.remove` 改非电气文字。
- `bus.add` / `bus.update` / `bus.remove` 管理总线路径。名称写作 `P0.[0:7]` 或 `DATA[7:0]`；`busentry.add` 用 `bus`、整数 `member`、总线上的 `at` 和导线侧的 `anchor` 指定一个分支。`bus.fanout` 输入总线 `id`、从 `0` 开始的 `segment`，可指定 `members`、`at`、`spacing`、`length`、`side`（`1` 或 `-1`）、`reverse`、`skip_existing`。总线本体不导通，分支按成员名接入本页网络。
- `port.add` / `port.update` / `port.remove` 编辑网络端口。`block.add` 在父页放模块，`child` 是子图页 ID；`copy: true` 复制整个子图树并分配新位号。父页导线用 `{"block": ["Block1", "Port1"]}` 吸附模块引脚。`sheets` 的 `parent` 返回父页 ID；`netlist --objects` 返回导线、标识、分支、模块引脚对应的网名。子页内部的同名网不会自己连到别的实例。
- `graphic.add` / `.update` / `.remove` 编辑原理图图形：`type` 是 `polyline`、`arc`、`bezier`、`circle`、`ellipse`、`rect` 或 `image`。`points` 为坐标数组；圆弧是起点、终点、经过点，圆形用圆心和圆周点，贝塞尔用起点加每段的两个控制点和一个终点。图片用两个对角点和 `data`（Base64 PNG）。图形可传 `width`、`style`（`solid`/`dash`/`dot`）、`color` 和封闭图形的可选 `fill`；颜色用 `#RRGGBB`。
- `copy 工程.gcp --sheet P1 --object part:TP1 --object wire:W1` 返回独立的 JSON 对象片段。把它传给 `selection.paste` 的 `fragment`，指定 `offset: [x, y]`，原理图可指定目标 `sheet`。片段包含所需的工程库和层次子页；外部引脚锚点会变成普通坐标。
- 同工程用 `selection.duplicate`、`selection.move`、`selection.remove` 批量编辑，`objects` 填 `[ ["part", "TP1"], ["wire", "W1"] ]`；复制和移动另传 `offset`，跨页复制可用 `source` 和 `sheet`。PCB 用 `view: "pcb"`，可复制对象类型见 `schema`，携带的网络须在目标板上存在。
- `selection.align` 和 `selection.distribute` 使用相同的 `objects`、`view` 和 `sheet`。例如 `{"op":"selection.align","objects":[["part","TP1"],["part","TP2"]],"mode":"top","reference":["part","TP1"]}`。`mode: "grid"` 用 `grid` 指定步长；`horizontal-edge-step` 等指定间距模式用 `spacing`。模式和适用对象见 `schema`；PCB 批次的数值用毫米。
- `selection.array` 也使用 `objects`、`view` 和 `sheet`。`pattern` 可写 `{"type":"rect","rows":2,"columns":3,"pitch_x":160,"pitch_y":80,"order":"rows"}`，或写 `{"type":"circle","count":4,"center":[20,15],"direction":"clockwise"}`。`order` 支持 `rows`（先水平）和 `columns`（先垂直）；圆阵列可指定 `angle_step`。两种阵列都可指定 `rotation`，圆阵列的 `follow: true` 要用 90° 倍数的角间距。一次最多 144 个阵列位置。
- `pcb.place_region` 接受 `refs` 位号数组和 `bounds: [左, 上, 右, 下]`，可选 `spacing` 和 `grid`，单位是 mm。按封装外形大小排布 2–256 个元件，绕开板边、挖槽、放置禁区和未选元件；不移动原走线。没有找到空位时整条操作失败。
- `measure 工程.gcp --from 2 6 --to 5 2 --unit mm` 只读取工程并返回两点距离、`dx`、`dy` 和角度。输入是工程毫米坐标（X 向右、Y 向下），输出可选 `mm` 或 `mil`，角度从 +X 朝 +Y 为正。
- `pcb.sync` 汇总所有图页的元件与网络，保留摆放位置、角度、面别和走线。原理图删元件、改封装或改网络后，先同步再检查；原来的走线可能需要重画。`examples/cross-page.json` 是已布线的跨页样板；`examples/bus-hierarchy.json` 是总线接入两个模块的三页样板，同样可以从空白工程用 `apply` 生成。
- `export 工程.gcp --format pdf --out 原理图.pdf` 导出整份原理图；带 `--sheet P2` 只导出该页。PDF 使用系统字体，导出中文页需要系统有中文字体。
- `stackup` 返回工程铜层顺序、铜厚、介质厚度与总板厚。`pcb.stackup` 可用 `count` + `thickness` 选预设，或用 `stackup: {"copper": [...], "dielectric": [...]}` 传入从顶到底的厚度明细。
- `pcb.outline` 接受旧格式的矩形 `[左, 上, 右, 下]`，也接受 `{ "type": "rect", "bounds": [...] }`、`{ "type": "circle", "center": [x, y], "radius": r }` 和 `{ "type": "polygon", "points": [...] }`。`cutout.add` / `cutout.update` 的 `shape` 字段使用相同结构，挖槽必须全部在板框内且互不重叠。`via.add` / `via.update` 的 `span` 是两个铜层 ID，默认 `F.Cu` 到 `B.Cu`。
- 可对一个新建空白工程使用 `examples/four-layer-profile.json`，生成带异形板框、挖槽和三种孔跨度的四层样例。格式 1–7 的 `.gcp` 都能打开；旧工程未记录面别的元件按顶面加载，下次保存改动时写成格式 8。
- `pour.add` / `pour.update` / `pour.remove` 编辑铺铜。`shape` 使用板形格式，`layer` 为单个铜层，`net` 可写 `null`；`priority` 数值大先铺，同优先级按建区顺序。`connection` 是 `solid` 或 `thermal`，后者可设置 `thermal_gap` 和 `spoke_width`。`fill_style` 是 `solid`、`grid90` 或 `grid45`，网格可改 `grid_pitch` 和 `grid_width`。`locked: true` 锁几何；先解锁再改 `shape`。无网铜皮须开启 `keep_islands` 才会保留。
- `keepout.add` / `keepout.update` / `keepout.remove` 编辑禁区。`layers` 用 `"all"` 或铜层 ID 数组；`blocks` 是 `track`、`via`、`pour`、`placement` 的非空数组。`netclass.add` / `netclass.update` / `netclass.remove` 编辑网络类，用 `nets` 指定成员，规则字段为 `track_width`、`clearance`、`via_diameter`、`via_drill`。
- `pours 工程.gcp` 返回实际铜皮面积、孤岛数和直接接触的对象；加 `--geometry` 返回多边形外环和孔。对新建工程应用 `examples/copper-pours.json` 会生成含热焊盘、顶层禁区和内层铺铜的四层样板；再应用 `examples/grid-pours.json` 可将地铜改成两种网格。
- `pcb.place` 的 `side` 可指定 `top` 或 `bottom`。`pcb.flip` 用 `kind` 和 `id` 翻面：`placement` 的 ID 是位号，`silkline` 和 `silktext` 的 ID 是对象 ID。丝印用 `silkline.add` / `.update` / `.remove` 和 `silktext.add` / `.update` / `.remove` 编辑；`layer` 选 `F.SilkS` 或 `B.SilkS`，默认顶层。折线传 `points`、可选 `width`；文字传 `text`、`at`，可选 `size` 和 `rotation`。中文丝印使用系统字体。
- `export 工程.gcp --format cpl --out 坐标.csv` 导出装配位置。文件类型按 `.csv`、`.txt` 或 `.xlsx` 后缀推断；可用 `--unit mil`、`--delimiter tab`、`--suffix-unit`、`--smd-only`、`--mirror-bottom-x`、`--mirror-bottom-rotation`，多次用 `--column` 可选列和排序。`Mid` 取焊盘外框中心，`Ref` 是封装原点，`Pad` 是封装首个焊盘中心，`Rotation` 逆时针为正。
- `preview 工程.gcp --side bottom --out 底面.png` 直接生成 PCB 预览图，默认背景透明。可用 `--width`、`--height`、`--board-color`、`--background`、`--finish silver` 和 `--hide-silk` 调整图片；命令只读取工程。
- 桌面打开同一个工程时会自动载入 CLI 保存的新版本。有未保存的桌面改动时，可以另存一份或手动载入磁盘版。旧版本写入会返回 `revision_conflict`，重新 `inspect` 再修改。
- CLI 正常结果是标准输出里的 JSON，调用错误写到标准错误并返回 `2`；`check --strict` 有设计错误时返回 `1`，同时输出检查结果。

### 批量建库

- `library.symbol.add` / `.update` / `.remove` 管理符号，字段有 `id`、`name`、`prefix`、`pins`、`graphics`。每个引脚最少填 `number` 和 `at`，可加 `name`、`rotation`、`length`、`electrical`；方向从接线端算起，`0` 向右、`90` 向下。
- `library.footprint.add` / `.update` / `.remove` 管理封装。每个焊盘填 `number`、`at`、毫米宽高 `size`；`shape` 支持 `circle`、`rect`、`oval`（长圆），`drill` 为 `0` 是贴片，`side` 选 `F.Cu` 或 `B.Cu`。图形支持 `line`、`rect` 的 `start` / `end`，或 `circle` 的 `center` / `radius`，可指定线宽 `width`。
- `library.device.add` / `.update` / `.remove` 管理器件，指定 `symbol`、`footprint`，可加 `category`、`value`、`alternates`。将器件 ID 传给 `part.add` 的 `symbol` 字段。`update` 按字段更新；若传 `pins`、`pads` 或 `graphics`，会替换该列表。
- 对刚创建的空白工程执行 `apply 工程.gcp --ops examples/project-library.json`，会建好一个双页同轴转接板：贴片矩形焊盘、长圆通孔焊盘、丝印、一路走线和一路铺铜都包含在内。

## 这版的范围

Gerber ZIP 包含每层铜（含实际铺铜）、外层阻焊、贴片焊盘锡膏开口、顶底层丝印、板框和挖槽，以及按跨度分开的镀铜钻孔。打样前用独立 Gerber 查看器复核丝印、锡膏和钻孔，并向工厂确认叠层和盲埋孔工艺。项目导入、自动布线和 3D 器件模型等待补项见 `ROADMAP.md`。

开发时，`python -m unittest discover -s tests` 跑工程回归。`python -m tests.gui_workspace`、`python -m tests.gui_pours`、`python -m tests.gui_sheets`、`python -m tests.gui_bus_hierarchy`、`python -m tests.gui_schematic_editing`、`python -m tests.gui_library`、`python -m tests.gui_assembly`、`python -m tests.gui_preview` 和 `python -m tests.gui_start` 用真实 Qt 窗口检查编辑布局和操作。安装 Gerbonara 后，可用 `python -m tests.verify_assembly_gerber 制造.zip` 验证 `examples/double-sided-assembly.json` 的制板文件。

`python -m tests.gui_toolbar`、`python -m tests.gui_measurement`、`python -m tests.gui_arrange` 和 `python -m tests.gui_array_region` 分别检查工具栏配置导入导出、测量卡片与吸附、两种编辑器的对齐和分布、阵列与元件摆放。