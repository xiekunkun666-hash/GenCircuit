import csv
from io import StringIO

from .schematic_table_edit import edit_cells
from .schematic_table_model import MAX_AXIS, MIN_SIZE, Grid, cell_records, coordinates, enclosing, integer, merged_areas, text_value
from .validation import ProjectError, mapping


MIME = 'application/x-gencircuit-table-cells+json'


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
