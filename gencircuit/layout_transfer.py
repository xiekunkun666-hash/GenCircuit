from . import board, library, schematic
from .references import UID
from .validation import ProjectError, array, identifier, lookup, mapping, number, point, unique


REQUIRED = ('refs', 'at')
OPTIONAL = ('sheet', 'scale')
DEFAULT_SCALE = 0.1
MAX_PARTS = 256


def _coordinates(value, field):
    return [number(coordinate, field) for coordinate in array(value, field, 2)]


def _pcb_index(layout):
    return {uid: place for place in layout['placements'] if isinstance(uid := place.get(UID), str)}


def _matched_placement(placements_by_uid, uid, source_ref):
    if not isinstance(uid, str) or not uid:
        raise ProjectError(f'原理图元件 {source_ref} 缺少有效的 UID')
    place = placements_by_uid.get(uid)
    if place is None:
        raise ProjectError(f'原理图元件 {source_ref} 在 PCB 中没有匹配的封装（UID {uid}），请先更新 PCB')
    return place


def plan(document, refs, sheet=None, scale=DEFAULT_SCALE, *, catalog=None):
    refs = array(refs, '所选元件位号')
    if not 1 <= len(refs) <= MAX_PARTS:
        raise ProjectError(f'请选择 1–{MAX_PARTS} 个原理图元件')
    refs = [identifier(ref, '所选元件位号') for ref in refs]
    unique(refs, '所选元件位号')
    scale = number(scale, '布局传递比例 (mm/原理图单位)', 0.000001, 100000)
    sheets = document['schematic']['sheets']
    page = sheets[0] if sheet is None else lookup(sheet, {page['id']: page for page in sheets}, '原理图图页')
    parts = {part['ref']: part for part in page['parts']}
    catalog = library.Catalog(document['library']) if catalog is None else catalog
    active = {part['ref'] for part in schematic.active_parts(document['schematic'], catalog, purpose='to_pcb')}
    placements_by_uid = _pcb_index(document['pcb'])
    rows, origins = [], []
    for ref in refs:
        if ref not in parts:
            raise ProjectError(f'图页 {page["id"]} 中找不到元件 {ref}')
        if ref not in active:
            raise ProjectError(f'{ref} 已屏蔽，不转到 PCB')
        part = parts[ref]
        uid = part.get(UID)
        place = _matched_placement(placements_by_uid, uid, ref)
        rows.append({'source_ref': ref, 'ref': place['ref'], UID: uid})
        origins.append(_coordinates(part['at'], f'原理图元件 {ref} 的坐标'))
    unique([row[UID] for row in rows], '所选元件 UID')
    anchor_x, anchor_y = map(min, zip(*origins))
    for row, (source_x, source_y) in zip(rows, origins):
        row['offset'] = point(((source_x - anchor_x) * scale, (source_y - anchor_y) * scale),
                              f'{row["source_ref"]} 的布局偏移 (mm)')
    return rows


def positioned(rows, at, placements_by_uid):
    anchor_x, anchor_y = _coordinates(at, 'PCB 布局锚点 (mm)')
    placements = []
    for row in rows:
        place = _matched_placement(placements_by_uid, row[UID], row['source_ref'])
        offset_x, offset_y = _coordinates(row['offset'], f'{row["source_ref"]} 的布局偏移 (mm)')
        destination = point((anchor_x + offset_x, anchor_y + offset_y), f'PCB 封装 {place["ref"]} 的坐标 (mm)')
        placements.append({**place, 'at': destination})
    return placements


def check(placements, keepouts, layers):
    for place in placements:
        if hits := keepouts.placement(place, layers):
            raise ProjectError(f'{place["ref"]} 进入禁止放置元件的区域 {hits[0]}')


def apply(document, data, catalog):
    mapping(data, '布局传递', REQUIRED, OPTIONAL)
    rows = plan(document, data['refs'], data.get('sheet'), data.get('scale', DEFAULT_SCALE), catalog=catalog)
    layout = document['pcb']
    placements_by_uid = _pcb_index(layout)
    placements = positioned(rows, data['at'], placements_by_uid)
    check(placements, board.Keepouts(layout, catalog), board.copper_layers(layout))
    for place in placements:
        placements_by_uid[place[UID]]['at'] = place['at']
