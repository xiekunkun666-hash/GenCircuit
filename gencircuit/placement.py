import csv
import io
from pathlib import Path
from xml.etree.ElementTree import Element, SubElement, tostring
import zipfile

from . import board, library, profile, references, schematic
from .storage import atomic_write
from .validation import ProjectError

COLUMNS = ('Designator', 'Comment', 'Footprint', 'Mid X', 'Mid Y', 'Ref X', 'Ref Y', 'Pad X', 'Pad Y', 'Layer', 'Rotation', 'SMD')
REQUIRED_COLUMNS = ('Designator', 'Mid X', 'Mid Y', 'Layer', 'Rotation')
FILE_TYPES = ('csv', 'txt', 'xlsx')
UNITS = {'mm': 1, 'mil': 0.0254}
DELIMITERS = {'comma': ',', 'tab': '\t'}
SPREADSHEET = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
DOCUMENT_RELS = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
PACKAGE_RELS = 'http://schemas.openxmlformats.org/package/2006/relationships'
CONTENT_TYPES = 'http://schemas.openxmlformats.org/package/2006/content-types'


def is_smd(footprint):
    return not any(pad.drill for pad in footprint.pads)


def statistics(layout, catalog):
    result = {'top': 0, 'bottom': 0, 'smd_top': 0, 'smd_bottom': 0}
    for place in layout['placements']:
        side = place['side']
        result[side] += 1
        if is_smd(catalog.footprints[place['footprint']]):
            result['smd_' + side] += 1
    return result


def rows(project, unit='mm', mirror_bottom_x=False, mirror_bottom_rotation=False, smd_only=False):
    if unit not in UNITS:
        raise ProjectError('坐标单位只能是 mm 或 mil')
    layout = project['pcb']
    stack = board.copper_layers(layout)
    placements = layout['placements']
    catalog = library.Catalog(project['library'])
    parts = {part['ref']: part for part in schematic.active_parts(project['schematic'], catalog, purpose='to_pcb')}
    if not references.synchronized(parts.values(), placements):
        raise ProjectError('原理图与 PCB 的元件不一致，请先更新 PCB 或回传原理图，再导出坐标')
    references.require_assigned(parts.values())
    references.require_assigned(placements)
    left, bottom = board.origin(layout)
    right = profile.bounds(layout['outline'])[2]
    divisor = UNITS[unit]
    for place in sorted(placements, key=lambda item: item['ref']):
        ref, side = place['ref'], place['side']
        bottom_side = side == 'bottom'
        footprint = catalog.footprints[place['footprint']]
        smd = is_smd(footprint)
        if smd_only and not smd:
            continue
        pads = list(board.placed_pads(place, footprint))
        if not pads:
            raise ProjectError(f'{ref} 没有焊盘，无法导出装配坐标')
        face = board.component_layer(place)
        limits = [pad.at_layer(face, stack).bounds(at) for at, pad in pads]
        center = ((min(bounds[0] for bounds in limits) + max(bounds[2] for bounds in limits)) / 2,
                  (min(bounds[1] for bounds in limits) + max(bounds[3] for bounds in limits)) / 2)

        def coords(at):
            at_x, at_y = at
            offset_x = right - at_x if bottom_side and mirror_bottom_x else at_x - left
            return round(offset_x / divisor, 6) + 0.0, round((bottom - at_y) / divisor, 6) + 0.0

        rotation = place['rotation'] * (1 if bottom_side and mirror_bottom_rotation else -1) % 360
        yield dict(zip(COLUMNS, (ref, parts[ref]['value'], place['footprint'], *coords(center), *coords(place['at']),
                                 *coords(pads[0][0]), side.title(), rotation, 'Yes' if smd else 'No')))


def spreadsheet(table, sheet_name='Pick and Place'):
    sheet = Element('worksheet', xmlns=SPREADSHEET)
    SubElement(sheet, 'dimension', ref=f'A1:{chr(64 + len(table[0]))}{len(table)}')
    sheet_data = SubElement(sheet, 'sheetData')
    for row_index, entry in enumerate(table, 1):
        row = SubElement(sheet_data, 'row', r=str(row_index))
        for col_index, value in enumerate(entry):
            address = f'{chr(65 + col_index)}{row_index}'
            if isinstance(value, str):
                cell = SubElement(row, 'c', r=address, t='inlineStr')
                SubElement(SubElement(cell, 'is'), 't').text = value
            else:
                SubElement(SubElement(row, 'c', r=address), 'v').text = str(value)
    book = Element('workbook', {'xmlns': SPREADSHEET, 'xmlns:r': DOCUMENT_RELS})
    SubElement(SubElement(book, 'sheets'), 'sheet', {'name': sheet_name, 'sheetId': '1', 'r:id': 'rId1'})
    package = Element('Relationships', xmlns=PACKAGE_RELS)
    SubElement(package, 'Relationship', Id='rId1', Type=DOCUMENT_RELS + '/officeDocument', Target='xl/workbook.xml')
    relations = Element('Relationships', xmlns=PACKAGE_RELS)
    SubElement(relations, 'Relationship', Id='rId1', Type=DOCUMENT_RELS + '/worksheet', Target='worksheets/sheet1.xml')
    types = Element('Types', xmlns=CONTENT_TYPES)
    SubElement(types, 'Default', Extension='rels', ContentType='application/vnd.openxmlformats-package.relationships+xml')
    SubElement(types, 'Default', Extension='xml', ContentType='application/xml')
    SubElement(types, 'Override', PartName='/xl/workbook.xml', ContentType='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml')
    SubElement(types, 'Override', PartName='/xl/worksheets/sheet1.xml', ContentType='application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml')
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, xml in (('[Content_Types].xml', types), ('_rels/.rels', package), ('xl/workbook.xml', book),
                          ('xl/_rels/workbook.xml.rels', relations), ('xl/worksheets/sheet1.xml', sheet)):
            archive.writestr(name, tostring(xml, encoding='utf-8', xml_declaration=True))
    return payload.getvalue()


def write_placement(project, target, file_type=None, unit='mm', delimiter=None, suffix_unit=False,
                    mirror_bottom_x=False, mirror_bottom_rotation=False, smd_only=False, columns=None):
    target = Path(target)
    file_type = file_type or target.suffix.lower().removeprefix('.') or 'csv'
    if file_type not in FILE_TYPES:
        raise ProjectError('坐标文件类型只能是 CSV、TXT 或 XLSX')
    delimiter = delimiter or ('tab' if file_type == 'txt' else 'comma')
    if delimiter not in DELIMITERS:
        raise ProjectError('分隔符只能是逗号或 Tab')
    columns = tuple(COLUMNS if columns is None else columns)
    if (any(column not in COLUMNS for column in columns) or len(set(columns)) != len(columns)
            or any(column not in columns for column in REQUIRED_COLUMNS)):
        raise ProjectError('坐标列不能重复，且须包含 ' + '、'.join(REQUIRED_COLUMNS))
    table = [columns]
    for entry in rows(project, unit, mirror_bottom_x, mirror_bottom_rotation, smd_only):
        table.append(tuple(f'{entry[column]:.6f}{unit}' if suffix_unit and column.endswith((' X', ' Y')) else entry[column]
                           for column in columns))
    if len(table) == 1:
        raise ProjectError('没有符合条件的 PCB 元件可导出')
    if file_type == 'xlsx':
        payload = spreadsheet(table)
    else:
        output = io.StringIO(newline='')
        csv.writer(output, delimiter=DELIMITERS[delimiter]).writerows(table)
        payload = output.getvalue().encode('utf-8-sig')
    atomic_write(target, payload)
