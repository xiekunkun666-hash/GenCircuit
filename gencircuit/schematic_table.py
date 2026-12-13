from bisect import bisect_left, bisect_right
from itertools import accumulate, product

from .schematic_graphics import color
from .validation import ProjectError, array, identifier, lookup, mapping, number, point


MAX_AXIS = 40
MIN_SIZE, MAX_SIZE = 20, 10000
ROWS, COLUMNS = 3, 4
ROW_HEIGHT, COLUMN_WIDTH = 48, 96
TEXT_LIMIT = 4096
MIME = 'application/x-gencircuit-table-cells+json'
AXES = {'row': 'row_heights', 'column': 'column_widths'}
SIDES = ('top', 'right', 'bottom', 'left')
HORIZONTAL = {'left': '左对齐', 'center': '水平居中', 'right': '右对齐'}
VERTICAL = {'top': '顶端对齐', 'middle': '垂直居中', 'bottom': '底端对齐'}
STYLE = {'border': '#3f5370', 'borders': list(SIDES), 'line_width': 1, 'fill': None, 'text_color': '#23334a',
         'font': '', 'size': 15, 'bold': False, 'italic': False, 'underline': False,
         'line_spacing': 1, 'horizontal': 'center', 'vertical': 'middle'}
OPERATIONS = {
    'table.add': (('at',), ('id', 'rows', 'columns', *AXES.values(), 'style', 'cells', 'merges')),
    'table.update': (('id',), ('at', *AXES.values(), 'style')), 'table.remove': (('id',), ()),
    'table.cell': (('id', 'cells'), ('text', 'style', 'replace_style')),
    'table.insert': (('id', 'axis', 'index'), ()), 'table.delete': (('id', 'axis', 'indices'), ()),
    'table.merge': (('id', 'range'), ()), 'table.split': (('id', 'cells'), ()),
    'table.paste': (('id', 'cell', 'fragment'), ('text_only',)),
}


def integer(value, field, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ProjectError(f'{field}必须是 {minimum} 到 {maximum} 之间的整数')
    return value


def text_value(value):
    if not isinstance(value, str) or len(value) > TEXT_LIMIT or any(not char.isprintable() and char not in '\n\t' for char in value):
        raise ProjectError(f'单元格文字最多 {TEXT_LIMIT} 字，可换行')
    return value


def style_fields(values):
    result = dict(mapping(values, '表格样式', (), STYLE))
    for key in ('border', 'fill', 'text_color'):
        if key in result and not (key == 'fill' and result[key] is None):
            result[key] = color(result[key])
    if 'borders' in result:
        sides = array(result['borders'], '边框方向')
        if len(sides) > 4 or any(side not in SIDES for side in sides):
            raise ProjectError('边框只接受上、右、下、左四个方向')
        result['borders'] = [side for side in SIDES if side in sides]
    for key, label, low, high in (('line_width', '边框线宽', 0.1, 20), ('size', '字高', 4, 200),
                                   ('line_spacing', '行间距', 0.7, 3)):
        if key in result:
            result[key] = round(number(result[key], label, low, high), 6)
    for key in ('bold', 'italic', 'underline'):
        if key in result and type(result[key]) is not bool:
            raise ProjectError('字体样式必须为布尔值')
    if 'font' in result:
        value = result['font']
        if not isinstance(value, str) or len(value) > 96 or any(not char.isprintable() for char in value):
            raise ProjectError('字体名称必须是 0 到 96 个可显示字符')
        result['font'] = value.strip()
    for key, labels in (('horizontal', HORIZONTAL), ('vertical', VERTICAL)):
        if key in result:
            lookup(result[key], labels, '文字对齐方式')
    return result


def dimensions(values, label):
    values = array(values, label)
    integer(len(values), label + '数量', 1, MAX_AXIS)
    return [round(number(value, label, MIN_SIZE, MAX_SIZE), 6) for value in values]


def spans(dimensions):
    return tuple(round(value, 6) for value in accumulate(dimensions, initial=0))


def bounds(item):
    left, top = item['at']
    return left, top, round(left + sum(item['column_widths']), 6), round(top + sum(item['row_heights']), 6)


def coordinates(rect):
    top, left, bottom, right = rect
    return product(range(top, bottom + 1), range(left, right + 1))


class Grid:
    def __init__(self, item):
        self.item = item
        self.rows, self.columns = len(item['row_heights']), len(item['column_widths'])
        self.x = spans(item['column_widths'])
        self.y = spans(item['row_heights'])
        self.records = {(cell['row'], cell['column']): cell for cell in item['cells']}
        self.merges = {tuple(rect[:2]): tuple(rect) for rect in item['merges']}
        self.covered = {coord: key for key, rect in self.merges.items() for coord in coordinates(rect)}

    def coord(self, raw):
        row, column = array(raw, '单元格坐标（行、列）', 2)
        return integer(row, '行号', 0, self.rows - 1), integer(column, '列号', 0, self.columns - 1)

    def rect(self, raw):
        rect = array(raw, '单元格范围', 4)
        top, left = self.coord(rect[:2])
        bottom, right = self.coord(rect[2:])
        if bottom < top or right < left:
            raise ProjectError('单元格范围必须从左上到右下')
        return top, left, bottom, right

    def owner(self, coord):
        return self.covered.get(coord, coord)

    def span(self, coord):
        owner = self.owner(coord)
        return self.merges.get(owner, (*owner, *owner))

    def owners(self, coords):
        return sorted({self.owner(coord) for coord in coords})

    def chosen(self, values):
        values = array(values, '选中单元格')
        integer(len(values), '选中单元格数量', 1, MAX_AXIS ** 2)
        return self.owners(self.coord(coord) for coord in values)

    def expanded(self, cells):
        return {coord for cell in cells for coord in coordinates(self.span(cell))}

    def style(self, coord):
        return {**self.item['style'], **self.records.get(self.owner(coord), {}).get('style', {})}

    def area(self, rect):
        top, left, bottom, right = rect
        origin_x, origin_y = self.item['at']
        return origin_x + self.x[left], origin_y + self.y[top], origin_x + self.x[right + 1], origin_y + self.y[bottom + 1]

    def cell_at(self, at, *, clamp=False):
        left, top = self.item['at']
        local_x, local_y = at[0] - left, at[1] - top
        if not clamp and not (0 <= local_x <= self.x[-1] and 0 <= local_y <= self.y[-1]):
            return None
        return (min(self.rows - 1, max(0, bisect_right(self.y, local_y) - 1)),
                min(self.columns - 1, max(0, bisect_right(self.x, local_x) - 1)))

    def edge_at(self, at, tolerance):
        left, top = self.item['at']
        local_x, local_y = at[0] - left, at[1] - top
        if not (-tolerance <= local_x <= self.x[-1] + tolerance and -tolerance <= local_y <= self.y[-1] + tolerance):
            return None
        row, column = self.cell_at(at, clamp=True)
        hits = []
        for axis, offset, edges in (('column', local_x, self.x), ('row', local_y, self.y)):
            next_edge = bisect_left(edges, offset)
            for index in range(max(0, next_edge - 1), min(len(edges), next_edge + 1)):
                distance = abs(offset - edges[index])
                if distance > tolerance:
                    continue
                outer = index in (0, len(edges) - 1)
                neighbors = ((row, index - 1), (row, index)) if axis == 'column' else ((index - 1, column), (index, column))
                if outer or self.owner(neighbors[0]) != self.owner(neighbors[1]):
                    hits.append((distance, axis, index, outer))
        return min(hits)[1:] if hits else None


def enclosing(cells):
    rows, columns = zip(*cells)
    return min(rows), min(columns), max(rows), max(columns)


def merged_areas(values, grid):
    merges, used = [], set()
    values = array(values, '已合并单元格列表')
    integer(len(values), '合并区域数量', 0, grid.rows * grid.columns // 2)
    for raw in values:
        rect = grid.rect(raw)
        area = set(coordinates(rect))
        if len(area) < 2 or area & used:
            raise ProjectError('合并区域至少包含两个单元格，而且不能重叠')
        merges.append(list(rect))
        used.update(area)
    return sorted(merges)


def cell_records(values, grid):
    values = array(values, '单元格数据')
    integer(len(values), '单元格数据数量', 0, grid.rows * grid.columns)
    cells = {}
    for record in values:
        mapping(record, '单元格', ('row', 'column'), ('text', 'style'))
        coord = grid.coord([record['row'], record['column']])
        if coord in cells or grid.owner(coord) != coord:
            raise ProjectError('单元格不能重复，已合并单元格只保留左上格')
        cells[coord] = {'row': coord[0], 'column': coord[1], 'text': text_value(record.get('text', '')),
                        'style': style_fields(record.get('style', {}))}
    return cells


def sparse_cell(cell, base):
    return {**cell, 'style': {key: value for key, value in cell['style'].items() if value != base[key]}}


def sparse_cells(values, base):
    return [cell for raw in values if (cell := sparse_cell(raw, base))['text'] or cell['style']]


def normalized(item):
    mapping(item, '原理图表格', ('id', 'at', *AXES.values()), ('style', 'cells', 'merges'))
    result = {'id': identifier(item['id'], '表格 ID'), 'at': point(item['at'], '表格坐标'),
              'row_heights': dimensions(item['row_heights'], '行高'), 'column_widths': dimensions(item['column_widths'], '列宽'),
              'style': style_fields({**STYLE, **mapping(item.get('style', {}), '表格样式', (), STYLE)}), 'merges': [], 'cells': []}
    point(bounds(result)[2:], '表格右下角')
    result['merges'] = merged_areas(item.get('merges', []), Grid(result))
    cells = cell_records(item.get('cells', []), Grid(result))
    result['cells'] = sparse_cells((cells[key] for key in sorted(cells)), result['style'])
    return result


def create(identity, data):
    data = dict(data)
    for field, dimensions_key, default_count, default_size in (('rows', 'row_heights', ROWS, ROW_HEIGHT),
                                                               ('columns', 'column_widths', COLUMNS, COLUMN_WIDTH)):
        count = integer(data.pop(field), field, 1, MAX_AXIS) if field in data else None
        if dimensions_key in data:
            if count is not None:
                array(data[dimensions_key], dimensions_key, count)
        else:
            data[dimensions_key] = [default_size] * (count or default_count)
    return normalized({'id': identity, **data})


def merge_range(item, cells):
    grid = Grid(item)
    if len(cells) < 2:
        return None
    area = grid.expanded(cells)
    rect = enclosing(area)
    return rect if set(coordinates(rect)) == area else None


def cell_fragment(item, cells):
    grid = Grid(item)
    top, left, bottom, right = enclosing(grid.expanded(cells))
    records, merges = [], []
    for row, column in cells:
        record = grid.records.get((row, column), {})
        records.append({'row': row - top, 'column': column - left, 'text': record.get('text', ''), 'style': grid.style((row, column))})
        if (rect := grid.merges.get((row, column))) is not None:
            merges.append([row - top, column - left, rect[2] - top, rect[3] - left])
    return {'format': 1, 'rows': bottom - top + 1, 'columns': right - left + 1,
            'cells': records, 'merges': merges}


def read_fragment(data):
    mapping(data, '单元格剪贴板', ('format', 'rows', 'columns', 'cells', 'merges'))
    integer(data['format'], '单元格剪贴板版本', 1, 1)
    rows = integer(data['rows'], '剪贴板行数', 1, MAX_AXIS)
    columns = integer(data['columns'], '剪贴板列数', 1, MAX_AXIS)
    source = {'row_heights': [MIN_SIZE] * rows, 'column_widths': [MIN_SIZE] * columns, 'cells': [], 'merges': []}
    source['merges'] = merged_areas(data['merges'], Grid(source))
    merges = Grid(source)
    cells = cell_records(data['cells'], merges)
    if not cells or any(key not in cells for key in merges.merges):
        raise ProjectError('单元格剪贴板需要可粘贴的内容和合并起点')
    return cells, merges


def plain_fragment(text):
    import csv
    from io import StringIO

    value = text.replace('\r\n', '\n').replace('\r', '\n')
    if '\t' not in value:
        records = [[text_value(value)]]
    else:
        try:
            records = list(csv.reader(StringIO(value, newline=''), delimiter='\t', strict=True))
        except csv.Error as error:
            raise ProjectError('读不出剪贴板的制表符分隔数据') from error
        integer(len(records), '剪贴板行数', 1, MAX_AXIS)
        integer(max(map(len, records)), '剪贴板列数', 1, MAX_AXIS)
    return {'format': 1, 'rows': len(records), 'columns': max(map(len, records)), 'merges': [],
            'cells': [{'row': row, 'column': column, 'text': text_value(value)}
                      for row, line in enumerate(records) for column, value in enumerate(line)]}


def fragment_text(fragment):
    import csv
    from io import StringIO

    cells, grid = read_fragment(fragment)
    if grid.rows == grid.columns == 1:
        return cells[0, 0]['text']
    output = StringIO(newline='')
    writer = csv.writer(output, delimiter='\t', lineterminator='\n')
    writer.writerows([cells.get((row, column), {}).get('text', '') for column in range(grid.columns)] for row in range(grid.rows))
    return output.getvalue().removesuffix('\n')


def paste(item, source, cell, text_only):
    source_cells, source_grid = read_fragment(source)
    grid = Grid(item)
    start = grid.owner(grid.coord(cell))
    if source_grid.rows == source_grid.columns == 1:
        record = source_cells[0, 0]
        return edit_cells(item, [start], record['text'], None if text_only else record['style'], not text_only)

    def shift(coord):
        return coord[0] + start[0], coord[1] + start[1]

    def fits(coord):
        return coord[0] < grid.rows and coord[1] < grid.columns

    if text_only:
        destination = dict(grid.records)
        used = set()
        for key, record in sorted(source_cells.items()):
            if fits(shift(key)):
                row, column = target = grid.owner(shift(key))
                if target not in used:
                    destination[target] = {'row': row, 'column': column, 'text': record['text'],
                                           'style': destination.get(target, {}).get('style', {})}
                    used.add(target)
        return {**item, 'cells': list(destination.values())}

    written = {shift(coord) for coord in source_grid.expanded(source_cells) if fits(shift(coord))}
    destination = dict(grid.records)
    merges = []
    for key, rect in grid.merges.items():
        area = set(coordinates(rect))
        if not (area & written):
            merges.append(list(rect))
        elif key != start and not area <= written:
            raise ProjectError('粘贴范围与目标的合并单元格冲突')
    new_merges = []
    for key, rect in source_grid.merges.items():
        row, column = shift(key)
        if fits((row, column)):
            end_row, end_column = shift(rect[2:])
            end_row, end_column = min(grid.rows - 1, end_row), min(grid.columns - 1, end_column)
            if (row, column) != (end_row, end_column):
                new_merges.append([row, column, end_row, end_column])
    for coord in written:
        destination.pop(coord, None)
    for key, record in source_cells.items():
        row, column = shift(key)
        if fits((row, column)):
            destination[row, column] = {**record, 'row': row, 'column': column}
    return {**item, 'cells': list(destination.values()), 'merges': [*merges, *new_merges]}


def edit_cells(item, cells, text, style, replace_style):
    grid = Grid(item)
    records = dict(grid.records)
    style = style_fields(style) if style is not None else {}
    if type(replace_style) is not bool:
        raise ProjectError('replace_style 必须为布尔值')
    for row, column in grid.chosen(cells):
        current = records.get((row, column), {})
        records[row, column] = {'row': row, 'column': column,
                                'text': current.get('text', '') if text is None else text_value(text),
                                'style': style if replace_style else {**current.get('style', {}), **style}}
    return {**item, 'cells': list(records.values())}


def reshape(item, action, axis, data):
    field = lookup(axis, AXES, '表格方向')
    sizes = item[field]
    stride = 0 if axis == 'row' else 1
    if action == 'insert':
        integer(len(sizes) + 1, '行列数量', 1, MAX_AXIS)
        index = integer(data['index'], '插入位置', 0, len(sizes))
        updated_sizes = [*sizes[:index], sizes[min(index, len(sizes) - 1)], *sizes[index:]]
        mapping_by_index = {old: old + (old >= index) for old in range(len(sizes))}
    else:
        values = array(data['indices'], '要删除的行列')
        integer(len(values), '删除行列数量', 1, len(sizes))
        deleted = {integer(index, '删除位置', 0, len(sizes) - 1) for index in values}
        keep = [index for index in range(len(sizes)) if index not in deleted]
        integer(len(keep), '剩余行列数量', 1, MAX_AXIS)
        updated_sizes = [sizes[index] for index in keep]
        mapping_by_index = {old: new for new, old in enumerate(keep)}
    remapped, merges = {}, []
    grid = Grid(item)
    for rect in grid.merges.values():
        keep = [mapping_by_index[index] for index in range(rect[stride], rect[stride + 2] + 1) if index in mapping_by_index]
        old = rect[:2]
        if not keep:
            remapped[old] = None
            continue
        updated = list(rect)
        updated[stride], updated[stride + 2] = keep[0], keep[-1]
        remapped[old] = updated[:2]
        if updated[:2] != updated[2:]:
            merges.append(updated)
    records = []
    for coord, cell in grid.records.items():
        if coord in remapped:
            destination = remapped[coord]
        elif coord[stride] in mapping_by_index:
            destination = list(coord)
            destination[stride] = mapping_by_index[coord[stride]]
        else:
            destination = None
        if destination is not None:
            records.append({**cell, 'row': destination[0], 'column': destination[1]})
    return {**item, field: updated_sizes, 'cells': records, 'merges': merges}


def change(item, action, data):
    grid = Grid(item)
    if action == 'update':
        values = {key: value for key, value in data.items() if key != 'id'}
        for field in AXES.values():
            if field in values:
                array(values[field], field, len(item[field]))
        if 'style' in values:
            fields = style_fields(values['style'])
            values['style'] = {**item['style'], **fields}
            values['cells'] = [{**cell, 'style': {key: value for key, value in cell['style'].items() if key not in fields}}
                               for cell in item['cells']]
        result = {**item, **values}
    elif action == 'cell':
        if 'text' in data:
            text_value(data['text'])
        if 'style' in data:
            style_fields(data['style'])
        result = edit_cells(item, data['cells'], data.get('text'), data.get('style'), data.get('replace_style', False))
    elif action in ('insert', 'delete'):
        result = reshape(item, action, data['axis'], data)
    elif action == 'merge':
        rect = grid.rect(data['range'])
        area = set(coordinates(rect))
        if len(grid.owners(area)) < 2 or grid.expanded(grid.owners(area)) != area:
            raise ProjectError('合并需要多个完整单元格组成的矩形')
        keep = [list(span) for key, span in grid.merges.items() if key not in area]
        cells = [cell for key, cell in grid.records.items() if key not in area or key == rect[:2]]
        result = {**item, 'merges': [*keep, list(rect)], 'cells': cells}
    elif action == 'split':
        chosen = set(grid.chosen(data['cells']))
        result = {**item, 'merges': [list(rect) for key, rect in grid.merges.items() if key not in chosen]}
    else:
        mode = data.get('text_only', False)
        if type(mode) is not bool:
            raise ProjectError('text_only 必须为布尔值')
        result = paste(item, data['fragment'], data['cell'], mode)
    return normalized(result)


def resize_edge(item, axis, index, at):
    field = AXES[axis]
    dim = int(axis == 'row')
    origin = list(item['at'])
    sizes = list(item[field])
    delta = at[dim] - origin[dim] - sum(sizes[:index])
    low, high = -MAX_SIZE, MAX_SIZE
    if index:
        low, high = MIN_SIZE - sizes[index - 1], MAX_SIZE - sizes[index - 1]
    if index < len(sizes):
        low, high = max(low, sizes[index] - MAX_SIZE), min(high, sizes[index] - MIN_SIZE)
    delta = min(max(delta, low), high)
    if index:
        sizes[index - 1] += delta
    else:
        origin[dim] += delta
    if index < len(sizes):
        sizes[index] -= delta
    return {**item, 'at': origin, field: sizes}


def fit_size(sizes, scale):
    return min(MAX_SIZE / max(sizes), max(MIN_SIZE / min(sizes), scale))


def resize_corner(item, corner, at, preserve=False):
    left, top, right, bottom = bounds(item)
    west, north = corner
    fixed_x, fixed_y = (right if west else left), (bottom if north else top)
    columns, rows = item['column_widths'], item['row_heights']
    scale_x = ((fixed_x - at[0]) if west else (at[0] - fixed_x)) / (right - left)
    scale_y = ((fixed_y - at[1]) if north else (at[1] - fixed_y)) / (bottom - top)
    if preserve:
        scale_x = scale_y = fit_size([*columns, *rows], max(scale_x, scale_y))
    else:
        scale_x, scale_y = fit_size(columns, scale_x), fit_size(rows, scale_y)
    columns, rows = [round(size * scale_x, 6) for size in columns], [round(size * scale_y, 6) for size in rows]
    return {**item, 'at': [fixed_x - sum(columns) if west else left, fixed_y - sum(rows) if north else top],
            'column_widths': columns, 'row_heights': rows}
