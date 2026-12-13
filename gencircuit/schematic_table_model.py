from bisect import bisect_left, bisect_right
from itertools import accumulate, product

from .schematic_graphics import color
from .validation import ProjectError, array, identifier, lookup, mapping, number, point


MAX_AXIS = 40
MIN_SIZE, MAX_SIZE = 20, 10000
ROWS, COLUMNS = 3, 4
ROW_HEIGHT, COLUMN_WIDTH = 48, 96
TEXT_LIMIT = 4096
AXES = {'row': 'row_heights', 'column': 'column_widths'}
SIDES = ('top', 'right', 'bottom', 'left')
HORIZONTAL = {'left': '左对齐', 'center': '水平居中', 'right': '右对齐'}
VERTICAL = {'top': '顶端对齐', 'middle': '垂直居中', 'bottom': '底端对齐'}
STYLE = {'border': '#3f5370', 'borders': list(SIDES), 'line_width': 1, 'fill': None, 'text_color': '#23334a',
         'font': '', 'size': 15, 'bold': False, 'italic': False, 'underline': False,
         'line_spacing': 1, 'horizontal': 'center', 'vertical': 'middle'}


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
        return self.owners(self.coord(value) for value in values)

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
