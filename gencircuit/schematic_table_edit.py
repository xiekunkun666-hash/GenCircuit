from .schematic_table_model import AXES, MAX_AXIS, MAX_SIZE, MIN_SIZE, Grid, bounds, coordinates, enclosing, integer, style_fields, text_value
from .validation import ProjectError, array, lookup


def merge_range(item, cells):
    grid = Grid(item)
    if len(cells) < 2:
        return None
    area = grid.expanded(cells)
    rect = enclosing(area)
    return rect if set(coordinates(rect)) == area else None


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


def update_table(item, data):
    values = {key: value for key, value in data.items() if key != 'id'}
    for field in AXES.values():
        if field in values:
            array(values[field], field, len(item[field]))
    if 'style' in values:
        fields = style_fields(values['style'])
        values['style'] = {**item['style'], **fields}
        values['cells'] = [{**cell, 'style': {key: value for key, value in cell['style'].items() if key not in fields}}
                           for cell in item['cells']]
    return {**item, **values}


def merge_cells(grid, raw):
    rect = grid.rect(raw)
    area = set(coordinates(rect))
    if len(grid.owners(area)) < 2 or grid.expanded(grid.owners(area)) != area:
        raise ProjectError('合并需要多个完整单元格组成的矩形')
    keep = [list(span) for key, span in grid.merges.items() if key not in area]
    cells = [cell for key, cell in grid.records.items() if key not in area or key == rect[:2]]
    return {**grid.item, 'merges': [*keep, list(rect)], 'cells': cells}


def split_cells(grid, cells):
    chosen = set(grid.chosen(cells))
    return {**grid.item, 'merges': [list(rect) for key, rect in grid.merges.items() if key not in chosen]}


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
