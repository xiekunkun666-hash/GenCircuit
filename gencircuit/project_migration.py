from . import board, library, netgroups, references, schematic
from .project_pcb_validation import shape
from .project_schema import (
    DIAGRAM_NET_FIELDS, FORMAT, PCB_PAD_FIELDS, PCB_REGION_FIELDS, PCB_SILK_FIELDS, PCB_V2_FIELDS, PCB_V6_SILK_FIELDS,
    READABLE_FORMATS,
)
from .validation import array, identifier, mapping


def migrate(document):
    if (not isinstance(document, dict) or type(document.get('format')) is not int
            or document['format'] not in READABLE_FORMATS[:-1]):
        return document
    version = document['format']
    fields = ('format', 'name', 'revision', 'schematic', 'pcb')
    root = dict(mapping(document, '工程', (*fields, 'library') if version >= 5 else fields))
    if version < 5:
        root['library'] = library.empty()
    if version < 4:
        saved_sheet = mapping(root['schematic'], '旧版原理图', ('parts', 'wires', 'labels'))
        root['schematic'] = {'sheets': [{**schematic.new_sheet(), **saved_sheet}], 'global_labels': True}
    else:
        optional = (references.COUNTER, *DIAGRAM_NET_FIELDS, *(('module_layouts',) if version >= 20 else ()),
                    *(netgroups.FIELDS if version >= 21 else ()))
        diagram = mapping(root['schematic'], '旧版原理图', ('sheets', 'global_labels'), optional)
        sheet_fields = (('next_port_slot', *schematic.SHORT_CONTENTS) if version >= 17 else
                        ('next_port_slot', *schematic.TABLE_CONTENTS) if version == 16 else
                        ('next_port_slot', *schematic.GRAPHIC_CONTENTS) if version >= 8 else
                        ('next_port_slot', *schematic.HIERARCHY_CONTENTS) if version == 7 else schematic.LEGACY_CONTENTS)
        root['schematic'] = {**diagram, 'sheets': [
            {**schematic.new_sheet(), **mapping(sheet, '旧版图页', ('id', 'name', *sheet_fields), ('power_flags', 'diff_markers', 'mask_regions'))}
            for sheet in array(diagram['sheets'], '图页列表')]}
    pcb_fields = ('outline', 'placements', 'nets', 'tracks', 'vias', 'rules') if version == 1 else PCB_V2_FIELDS
    if version >= 3:
        pcb_fields = (*pcb_fields, *PCB_REGION_FIELDS)
    if version >= 6:
        pcb_fields = (*pcb_fields, *(PCB_SILK_FIELDS if version >= 11 else PCB_V6_SILK_FIELDS))
    if version >= 12:
        pcb_fields = (*pcb_fields, *PCB_PAD_FIELDS)
    layout = dict(mapping(root['pcb'], '旧版 PCB', pcb_fields, ('diff_pairs', *(('length_groups',) if version >= 21 else ()))))
    if version == 1:
        array(layout['outline'], '旧版板框', 4)
        vias = [{**mapping(via, '旧版过孔', ('id', 'net', 'at', 'diameter', 'drill')), 'span': list(board.OUTER_LAYERS)}
                for via in array(layout['vias'], '过孔列表')]
        layout.update(outline=shape(layout['outline'], '板框', 1, legacy=True), stackup=board.preset_stackup(), cutouts=[], vias=vias)
    if version < 3:
        layout.update({field: [] for field in PCB_REGION_FIELDS})
    if version < 6:
        layout['placements'] = [{**mapping(place, '旧版封装', ('ref', 'footprint', 'at', 'rotation'),
                                          (references.UID, references.PENDING, 'symbol', 'value')), 'side': 'top'}
                                for place in array(layout['placements'], '封装列表')]
        layout.update({field: [] for field in PCB_V6_SILK_FIELDS})
    layout.setdefault('silk_shapes', [])
    if version < 12:
        layout.update({field: [] for field in PCB_PAD_FIELDS})
    if version >= 10:
        return {**root, 'format': FORMAT, 'pcb': layout}
    migrated_parts = {}
    for sheet in root['schematic']['sheets']:
        migrated = []
        for part in array(sheet['parts'], '旧版元件列表'):
            mapping(part, '旧版元件', ('ref', 'symbol', 'footprint', 'value', 'at', 'rotation'), (references.PENDING, references.UID))
            ref = identifier(part['ref'], '位号')
            updated = {references.UID: references.legacy_uid(ref), **part}
            migrated.append(updated)
            migrated_parts[ref] = updated
        sheet['parts'] = migrated
    migrated_places = []
    for place in array(layout['placements'], '旧版封装列表'):
        mapping(place, '旧版封装', ('ref', 'footprint', 'at', 'rotation', 'side'), (references.UID, references.PENDING, 'symbol', 'value'))
        ref = identifier(place['ref'], '位号')
        source = migrated_parts.get(ref, {})
        migrated_places.append({references.UID: source.get(references.UID, references.legacy_uid(ref)),
                                **{key: source[key] for key in ('symbol', 'value') if key in source}, **place})
    layout['placements'] = migrated_places
    root['schematic'].setdefault(references.COUNTER, references.next_serial(
        item[references.UID] for item in (*migrated_parts.values(), *migrated_places)))
    return {**root, 'format': FORMAT, 'pcb': layout}
