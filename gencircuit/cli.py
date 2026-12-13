import argparse
import json
import os
from pathlib import Path
import sys

from . import __version__, annotation, arrange, arraying, board, bom, exchange, fanout, fragments, jump, layout_transfer, library, measurement, netgroups, network_marks, pad_outline, placement, pours, profile, project, references, region_layout, route_cleanup, routing, schematic, schematic_graphics, schematic_masks, schematic_table, search, specctra, storage, testpoints, wire_markers
from .demo import led_demo
from .export import write_bom, write_gerber
from . import reuse


def parser():
    root = argparse.ArgumentParser(prog='gencircuit', description='Editor and JSON interface for GenCircuit projects.')
    root.add_argument('--version', action='version', version=__version__)
    commands = root.add_subparsers(dest='command')
    gui = commands.add_parser('gui', help='Open the desktop editor')
    gui.add_argument('project', nargs='?', type=Path)
    gui.add_argument('--demo', action='store_true', help='Open the LED example instead of the start page')
    create = commands.add_parser('new', help='Create a project file without overwriting')
    create.add_argument('project', type=Path)
    create.add_argument('--name')
    create.add_argument('--demo', action='store_true')
    for command, help_text in [('inspect', 'Read the project and its revision'), ('netlist', 'Derive connectivity across schematic sheets'),
                               ('sheets', 'List schematic sheet IDs and object counts'),
                               ('stackup', 'Read copper layer IDs and physical thicknesses')]:
        read = commands.add_parser(command, help=help_text)
        read.add_argument('project', type=Path)
        if command == 'netlist':
            read.add_argument('--objects', action='store_true', help='Include network names for schematic objects and block pins')
    zones = commands.add_parser('pours', help='Report rebuilt copper areas and electrical contacts')
    zones.add_argument('project', type=Path)
    zones.add_argument('--geometry', action='store_true', help='Include filled polygons and their holes in board coordinates')
    probes = commands.add_parser('testpoints', help='List PCB test points or preview automatic generation')
    probes.add_argument('project', type=Path)
    probes.add_argument('--query', help='UTF-8 JSON generation options, or - for stdin')
    route = commands.add_parser('route-preview', help='Preview PCB routing, fanout, cleanup or length adjustment without writing')
    route.add_argument('project', type=Path)
    route.add_argument('--query', required=True, help='UTF-8 JSON route.* operation (including route.fanout and route.clear), or - for stdin')
    ses = commands.add_parser('import-ses', help='Import an external Specctra routing session')
    ses.add_argument('project', type=Path)
    ses.add_argument('session', type=Path)
    ses.add_argument('--dsn', type=Path, required=True, help='The DSN file used to create this session')
    measure = commands.add_parser('measure', help='Measure two PCB coordinates without editing the project')
    measure.add_argument('project', type=Path)
    measure.add_argument('--from', dest='start', nargs=2, type=float, metavar=('X', 'Y'), required=True, help='Start in project millimeters')
    measure.add_argument('--to', dest='end', nargs=2, type=float, metavar=('X', 'Y'), required=True, help='End in project millimeters')
    measure.add_argument('--unit', choices=placement.UNITS, default='mm', help='Output unit for distances')
    parts = commands.add_parser('library', help='List built-in and optionally project library entries')
    parts.add_argument('project', nargs='?', type=Path)
    modules = commands.add_parser('modules', help='List PCB layout templates in the current project')
    modules.add_argument('project', type=Path)
    module_info = commands.add_parser('module-info', help='Inspect a reusable module file')
    module_info.add_argument('module', type=Path)
    module_export = commands.add_parser('module-export', help='Save a schematic tree as a reusable module')
    module_export.add_argument('project', type=Path)
    module_export.add_argument('--sheet', required=True, help='Root schematic sheet ID')
    module_export.add_argument('--name', help='Module name; defaults to the name of its root sheet')
    module_export.add_argument('--with-pcb', action='store_true', help='Include the synchronized PCB of a dedicated module')
    module_export.add_argument('--out', type=Path, required=True, help='Destination .gcm file')
    module_export.add_argument('--force', action='store_true', help='Replace an existing module file')
    module_place = commands.add_parser('module-place', help='Place a module from a file with revision checking')
    module_place.add_argument('project', type=Path)
    module_place.add_argument('module', type=Path)
    module_place.add_argument('--sheet', help='Destination schematic sheet ID')
    module_place.add_argument('--at', nargs=2, type=float, metavar=('X', 'Y'), required=True)
    module_place.add_argument('--base-revision', type=int, required=True)
    module_preview = commands.add_parser('module-preview', help='Check the proposed location and net mapping of a PCB template')
    module_preview.add_argument('project', type=Path)
    module_preview.add_argument('--root', required=True, help='Module instance root sheet ID (see modules)')
    module_preview.add_argument('--at', nargs=2, type=float, metavar=('X', 'Y'), required=True, help='Template top-left in PCB millimeters')
    commands.add_parser('schema', help='List supported batch operations and their fields')
    edit = commands.add_parser('apply', help='Apply an atomic JSON batch with revision checking')
    edit.add_argument('project', type=Path)
    edit.add_argument('--ops', required=True, help='UTF-8 JSON batch file, or - for stdin')
    find = commands.add_parser('find', help='Find text or similar object attributes without changing the project')
    find.add_argument('project', type=Path)
    find.add_argument('--query', required=True, help='UTF-8 JSON query file, or - for stdin')
    find.add_argument('--limit', type=int, default=1000, help=f'Rows per page (1–{search.MAX_ROWS})')
    find.add_argument('--offset', type=int, default=0, help='Zero-based result offset')
    locate = commands.add_parser('jump', help='Resolve jump targets and their canvas coordinates without editing the project')
    locate.add_argument('project', type=Path)
    locate.add_argument('--query', required=True, help='UTF-8 JSON jump query file, or - for stdin')
    designators = commands.add_parser('designators', help='Preview designator assignment without writing the project')
    designators.add_argument('project', type=Path)
    designators.add_argument('--query', required=True, help='UTF-8 JSON allocation options, or - for stdin')
    changes = commands.add_parser('sync-preview', help='Preview selectable schematic or PCB changes without editing the project')
    changes.add_argument('project', type=Path)
    changes.add_argument('--to', choices=exchange.TARGETS, required=True, help='Which editor receives the changes')
    changes.add_argument('--include-rules', action='store_true', help='Include schematic PCB widths and differential pairs in a forward sync')
    changes.add_argument('--csv', type=Path, help='Also export the full comparison report as CSV')
    pairs = commands.add_parser('diffpairs', help='List manual and generated differential pairs')
    pairs.add_argument('project', type=Path)
    pairs.add_argument('--view', choices=exchange.TARGETS, default='schematic')
    groups = commands.add_parser('netgroups', help='List network classes, length groups and measured PCB lengths')
    groups.add_argument('project', type=Path)
    groups.add_argument('--view', choices=exchange.TARGETS, default='pcb')
    transfer = commands.add_parser('layout-transfer', help='Preview selected schematic components on the PCB without editing')
    transfer.add_argument('project', type=Path)
    transfer.add_argument('--ref', dest='refs', action='append', required=True, help='Schematic designator; repeat for each component')
    transfer.add_argument('--sheet', help='Source schematic sheet ID')
    transfer.add_argument('--scale', type=float, default=layout_transfer.DEFAULT_SCALE, help='PCB millimeters per schematic unit')
    transfer.add_argument('--at', nargs=2, type=float, metavar=('X', 'Y'), help='Preview and check the given PCB anchor in millimeters')
    copy = commands.add_parser('copy', help='Read selected objects as a self-contained JSON fragment')
    copy.add_argument('project', type=Path)
    copy.add_argument('--view', choices=fragments.CLIPBOARD_VIEWS, default='schematic')
    copy.add_argument('--sheet', help='Schematic source sheet ID')
    copy.add_argument('--entry', help='Source project library symbol or footprint ID')
    copy.add_argument('--object', dest='objects', metavar='KIND:ID', action='append', required=True, help='Repeat for each object')
    copy_cells = commands.add_parser('copy-cells', help='Read schematic table cells as a formatted JSON fragment')
    copy_cells.add_argument('project', type=Path)
    copy_cells.add_argument('--sheet', help='Schematic source sheet ID')
    copy_cells.add_argument('--table', required=True, help='Schematic table ID')
    cell_scope = copy_cells.add_mutually_exclusive_group(required=True)
    cell_scope.add_argument('--cell', nargs=2, metavar=('ROW', 'COLUMN'), type=int, action='append', help='Zero-based cells; repeat for each cell')
    cell_scope.add_argument('--range', nargs=4, metavar=('TOP', 'LEFT', 'BOTTOM', 'RIGHT'), type=int, dest='cell_range', help='Inclusive zero-based rectangle')
    check = commands.add_parser('check', help='Run ERC and/or PCB DRC')
    check.add_argument('project', type=Path)
    check.add_argument('--view', choices=('all', 'schematic', 'pcb'), default='all')
    check.add_argument('--strict', action='store_true', help='Exit with status 1 if there are design errors')
    preview = commands.add_parser('preview', help='Render a top or bottom PCB preview to PNG')
    preview.add_argument('project', type=Path)
    preview.add_argument('--out', type=Path, required=True)
    preview.add_argument('--side', choices=('top', 'bottom'), default='top')
    preview.add_argument('--width', type=int, default=2160)
    preview.add_argument('--height', type=int)
    preview.add_argument('--board-color', default='#16579d')
    preview.add_argument('--background', help='Background color; default is transparent')
    preview.add_argument('--finish', choices=('gold', 'silver'), default='gold')
    preview.add_argument('--hide-silk', action='store_true')
    export = commands.add_parser('export', help='Export Gerber, BOM, schematic PDF, component coordinates or PCB test points')
    export.add_argument('project', type=Path)
    export.add_argument('--format', choices=('gerber', 'bom', 'pdf', 'cpl', 'testpoints', 'dsn'), required=True)
    export.add_argument('--out', type=Path, required=True)
    export.add_argument('--sheet', help='Export only this schematic sheet ID (PDF only)')
    export.add_argument('--force', action='store_true', help='Export Gerber even when there are design errors')
    export.add_argument('--group-by', action='append', choices=bom.FIELDS, help='BOM grouping field; repeat to combine fields')
    cpl = export.add_argument_group('Coordinates (--format cpl or testpoints)')
    cpl.add_argument('--file-type', choices=placement.FILE_TYPES, help='Default: inferred from the output extension')
    cpl.add_argument('--unit', choices=placement.UNITS, help='Default: mm for cpl, mil for testpoints')
    cpl.add_argument('--delimiter', choices=placement.DELIMITERS, help='Default: comma for CSV, tab for TXT')
    cpl.add_argument('--suffix-unit', action='store_true', help='Append mm or mil to coordinate cells')
    cpl.add_argument('--mirror-bottom-x', action='store_true', help='Reflect bottom placements across the board centerline')
    cpl.add_argument('--mirror-bottom-rotation', action='store_true', help='Reverse the angle sign for bottom placements')
    cpl.add_argument('--smd-only', action='store_true', help='Exclude footprints with drilled pads')
    cpl.add_argument('--column', action='append', choices=placement.COLUMNS, help='Select and order columns; repeat for each column')
    return root


def library_report(document=None):
    index = library.Catalog(document['library']) if document is not None else library.BUILTIN
    return {'symbols': library.catalog(index), 'templates': [
        {'id': key, 'name': template.name, 'prefix': template.prefix, 'pins': [library.pin_record(pin) for pin in template.pins],
         'graphics': list(template.graphics), 'project': key not in library.SYMBOLS}
        for key, template in index.templates.items()
    ], 'footprints': [
        {'id': key, 'name': footprint.name, 'graphics': list(footprint.graphics), 'project': key not in library.FOOTPRINTS,
         'pads': [{'number': pad.number, 'at': list(pad.at), 'diameter': pad.diameter, 'size': list(pad.size), 'shape': pad.shape,
                   'drill': pad.drill, 'layers': list(pad.layers), 'all_copper': bool(pad.drill),
                   **({'layer_shapes': {layer: {'shape': shape, 'size': [width, height], **({'corner': corner} if corner else {})}
                                       for layer, (shape, width, height, corner) in pad.layer_shapes.items()}}
                      if pad.layer_shapes is not None else {}),
                   **({'outline': pad.outline, 'rotation': pad.rotation} if pad.outline else {})} for pad in footprint.pads]}
        for key, footprint in index.footprints.items()
    ], **({'revision': document['revision'], 'project_library': document['library']} if document is not None else {})}


def execute(args):
    match args.command:
        case 'library':
            return library_report(storage.load(args.project)[0] if args.project is not None else None), 0
        case 'module-info':
            return {'module_format': reuse.FORMAT, **reuse.info(reuse.load(args.module))}, 0
        case 'schema':
            return {'format': project.FORMAT, 'readable_project_formats': list(project.READABLE_FORMATS), 'units': {'schematic': 'drawing unit', 'pcb': 'mm'},
                    'schematic': {'default_sheet': schematic.DEFAULT_SHEET, 'implicit_sheet': 'first sheet in document order',
                                  'connector_directions': list(schematic.CONNECTOR_DIRECTIONS), 'global_labels_default': True,
                                  'bus_name_example': 'P0.[0:7]', 'port_scope': 'sheet',
                                  'wire_network_modes': list(network_marks.WIRE_MODES), 'wire_network_mode_default': 'strict',
                                  'wire_name_operation': 'wire.name', 'wire_conflict_operation': 'network.merge',
                                  'power_styles': {key: {'label': label, 'net': net} for key, (label, net) in network_marks.POWER_STYLES.items()},
                                  'wire_markers': {'junction': {'op': 'junction.add', 'at': ['x', 'y'], 'inserts_wire_vertices': True},
                                                   'short': {'collection': 'shorts', 'terminal_offsets': [-wire_markers.SHORT_HALF_SPAN,
                                                                                                       wire_markers.SHORT_HALF_SPAN],
                                                             'segment_index_base': 0, 'explicit_aliases_in_netlist': True}},
                                  'graphics': {'types': list(schematic_graphics.TYPES), 'styles': list(schematic_graphics.STYLES),
                                               'arc_points': ['start', 'end', 'through'],
                                               'bezier_points': ['start', 'control1', 'control2', 'end', '...'],
                                               'circle_points': ['center', 'rim'], 'image_data': 'base64 PNG',
                                               'signal_diagrams': {'types': list(schematic_graphics.CLOSED),
                                                                   'link': ['schematic', 'pcb', 'sheet:SHEET_ID', None],
                                                                   'text_limit': schematic_graphics.CAPTION_LIMIT,
                                                                   'caption_style': schematic_graphics.CAPTION_STYLE,
                                                                   'rectangle_rotation': [0, 90], 'rounded_rectangle': 'corner_radius'}},
                                  'tables': {'collection': 'tables', 'cell': ['row', 'column'], 'index_base': 0,
                                             'range_inclusive': ['top_row', 'left_column', 'bottom_row', 'right_column'],
                                             'max_rows_or_columns': schematic_table.MAX_AXIS,
                                             'cell_size_range': [schematic_table.MIN_SIZE, schematic_table.MAX_SIZE],
                                             'style_defaults': schematic_table.STYLE, 'cell_fragment_format': 1, 'copy_command': 'copy-cells',
                                             'horizontal': list(schematic_table.HORIZONTAL), 'vertical': list(schematic_table.VERTICAL)},
                                  'mask_regions': {'collection': 'mask_regions', 'points': [['x1', 'y1'], ['x2', 'y2']],
                                                   'defaults': schematic_masks.DEFAULTS},
                                  'part_shield': {'operation': 'part.shield', 'defaults': dict.fromkeys(schematic_masks.PART_FIELDS, True),
                                                  'patterns': list(schematic_masks.PATTERNS), 'style_defaults': schematic_masks.SHIELD_STYLE},
                                  'testpoints': {'operation': 'part.testpoint', 'kind': 'part', 'symbol': schematic.PROBE_SYMBOL,
                                                 'pin': '1', 'synchronizes_to_pcb': True},
                                  'anchors': {'coordinate': ['x', 'y'], 'pin': {'pin': ['reference', 'number']},
                                              'block': {'block': ['block_id', 'child_port_id']}}},
                    'selection': {'fragment_format': fragments.FORMAT, 'object': ['kind', 'id'],
                                  'schematic_kinds': list(fragments.SHEET_OBJECTS), 'pcb_kinds': list(fragments.BOARD_OBJECTS),
                                  'pcb_copy_kinds': list(fragments.BOARD_RECORDS), 'align_modes': list(arrange.ALIGN),
                                  'library_copy_kinds': fragments.LIBRARY_OBJECTS,
                                  'cross_editor_pairs': fragments.DESIGN_LIBRARY_PAIRS,
                                  'distribute_modes': list(arrange.DISTRIBUTE), 'arrange_kinds': arrange.KINDS},
                     'measure': {'input_unit': 'mm', 'output_units': list(placement.UNITS), 'angle': '+X toward +Y, degrees'},
                     'array': {'max_cells': arraying.MAX_CELLS, 'max_new_objects': arraying.MAX_OBJECTS,
                               'rect': {'required': ['rows', 'columns', 'pitch_x', 'pitch_y'], 'optional': ['order', 'rotation']},
                               'circle': {'required': ['count', 'center'], 'optional': ['angle_step', 'direction', 'rotation', 'follow']},
                               'orders': list(arraying.ORDERS), 'directions': list(arraying.DIRECTIONS)},
                     'placement_region': {'max_components': region_layout.MAX_PARTS, 'unit': 'mm',
                                          'bounds': ['left', 'top', 'right', 'bottom'], 'default_grid': 0.1},
                     'search': {'types': ['text', 'similar'], 'scopes': search.SCOPES, 'text_matches': search.TEXT_MATCH,
                                'property_matches': search.PROPERTY_MATCH, 'kinds': search.KINDS, 'fields': search.KIND_FIELDS,
                                'replaceable': search.REPLACEABLE, 'batch_editable': search.EDITABLE,
                                'query_fields': search.QUERY_FIELDS, 'within_item': ['sheet', 'kind', 'id'],
                                'target': ['sheet', 'kind', 'id', 'field'], 'max_rows': search.MAX_ROWS},
                     'jump': {'kinds': jump.KINDS, 'fields': jump.VIEW_FIELDS,
                              'point_units': {view: list(units) for view, units in jump.UNITS.items()}},
                     'designators': {'scopes': annotation.SCOPES, 'actions': annotation.ACTIONS, 'orders': annotation.ORDERS,
                                     'maximum_start': annotation.MAX_START, 'pending_prefix_field': references.PENDING},
                      'sync': {'targets': list(exchange.TARGETS), 'uid_field': references.UID,
                               'apply_operation': 'sync.apply', 'update_track_nets_default': True, 'include_rules_default': False},
                      'differential_pairs': {'suffixes': [['_P', '_N'], ['+', '-']], 'marker_operation': 'diffmarker.add',
                                             'set_operation': 'diffpair.set', 'list_command': 'diffpairs',
                                             'manual_fields': ['id', *network_marks.PAIR_FIELDS]},
                      'network_groups': {'list_command': 'netgroups', 'views': list(exchange.TARGETS),
                                         'kinds': {kind: {'collection': field, 'set_operation': f'{kind}.set',
                                                          'fields': ['id', 'name', 'nets', *rules]}
                                                   for kind, (field, _, _, rules) in netgroups.KINDS.items()},
                                         'unit': 'mm', 'length_metric': 'cumulative track centerline length',
                                         'default_max_delta': netgroups.DEFAULT_DELTA,
                                         'schematic_side': {'field': netgroups.SIDE_FIELD, 'choices': [None, *board.PLACEMENT_SIDES]}},
                      'pcb_width_rules': {'source_operation': 'schematic.pcb_widths', 'fields': list(network_marks.WIDTH_FIELDS)},
                      'pcb_routing': {'preview_command': 'route-preview', 'pair_operation': 'route.pair', 'tune_operation': 'route.tune',
                                      'single_operation': 'route.single', 'stretch_operation': 'route.stretch', 'modes': routing.MODES,
                                      'default_mode': routing.DEFAULT_MODE, 'stretch_indices': 'zero-based segment or vertex',
                                      'remove_loop': 'optional boolean for route.single and route.pair',
                                      'fanout': {'operation': 'route.fanout', 'actions': ['add', 'remove'], 'types': fanout.TYPES,
                                                 'targets': {'refs': '[ref, ...]', 'pads': '[[pad_id], [ref, pad_number], ...]'},
                                                 'distance_modes': ['midpoint', 'gap'], 'max_pads': fanout.MAX_PADS,
                                                 'default_gap': fanout.DEFAULT_GAP, 'default_channel': fanout.DEFAULT_CHANNEL},
                                      'cleanup': {'operation': 'route.clear', 'scopes': route_cleanup.CLEAR_SCOPES,
                                                  'objects': '[["track", id], ["via", id], ...]'},
                                      'pair_rules': ['diff_width', 'diff_gap'], 'angles': routing.ANGLES, 'corners': routing.CORNERS,
                                      'tune_defaults': routing.DEFAULT_TUNE, 'unit': 'mm', 'tune_range': 'fraction along a zero-based track segment'},
                     'layout_transfer': {'apply_operation': 'pcb.transfer_layout', 'uid_field': references.UID,
                                         'default_scale': layout_transfer.DEFAULT_SCALE, 'max_components': layout_transfer.MAX_PARTS,
                                         'anchor': 'minimum schematic X and Y mapped to PCB X and Y in mm'},
                     'reusable_modules': {'file_format': reuse.FORMAT, 'extension': reuse.SUFFIX,
                                          'commands': ['modules', 'module-info', 'module-export', 'module-place', 'module-preview'],
                                          'place_operation': 'module.place', 'layout_operation': 'module.layout',
                                          'pcb_anchor': 'top-left of template footprints and copper in mm',
                                          'copy_pcb_objects': ['placement', *reuse.COPIED_KINDS]},
                     'bom_groups': bom.FIELDS,
                    'library': {'pin_types': list(library.PIN_TYPES), 'pad_shapes': list(library.PAD_SHAPES),
                                'pad_sides': list(library.PAD_SIDES), 'graphics': list(library.GRAPHICS),
                                'graphics_by_editor': {kind: list(types) for kind, types in library.GRAPHIC_TYPES.items()},
                                'pin': {'required': ['number', 'at'], 'optional': ['name', 'rotation', 'length', 'electrical']},
                                'pad': {'required': ['number', 'at'], 'regular_required': ['size'],
                                        'optional': ['shape', 'size', 'drill', 'side', *library.PAD_EXTRAS]},
                                'graphic': {'line/rect': ['type', 'start', 'end'], 'circle': ['type', 'center', 'radius'],
                                            'point_path': ['type', 'points'], 'optional': ['id', 'width'],
                                            'symbol_style': list(library.GRAPHIC_STYLE)}},
                    'layers': list(board.OUTER_LAYERS), 'copper_layer_counts': list(board.LAYER_COUNTS),
                    'placement_sides': list(board.PLACEMENT_SIDES), 'silk_layers': list(board.SILK_LAYERS),
                    'flip_kinds': ['placement', 'pad', *project.SILK_FIELDS],
                    'pcb_pad': {'collection': 'pads', 'defaults': project.PAD_DEFAULTS, 'connections': list(project.PAD_CONNECTIONS),
                                'net': 'omit on add to infer under center; null for unassigned',
                                'local_net_collection': 'local_nets', 'drill': 'diameter or slot width in mm; 0 for SMD',
                                'slot': 'total length along pad local X in mm; omit or 0 for round',
                                'rotation': 'degrees, clockwise on the top view', 'corner': 'percent of shorter edge (0–50)',
                                'mask_paste': 'mm per side; null follows default, negative shrinks'},
                    'layer_shapes': {'field': 'layer_shapes', 'on': ['pad.add', 'pad.update', 'library.footprint pads'],
                                     'layers': list(library.PAD_STACK_LAYERS), 'shapes': list(library.BASIC_PAD_SHAPES),
                                     'entry': {'required': ['shape', 'size'], 'optional': ['corner']},
                                     'size': '[width, height] in mm; circular width and height must match',
                                     'corner': 'percent of shorter edge (0–50); right-side table displays 0–100% of maximum radius',
                                     'fallback': 'missing layers use F.Cu or the common profile; removed layers are retained',
                                     'update': 'replace map, or null to return to common using the top profile',
                                     'drill': 'one plated hole or slot shared by all layers; not for SMD, polygon or testpoint'},
                    'shaped_pad': {'shape': pad_outline.SHAPE, 'required': ['at', 'outline'],
                                   'outline': 'ordered, non-self-intersecting [x,y] vertices in local mm before rotation; at is inside copper',
                                   'size': 'derived from the local bounds', 'max_vertices': pad_outline.MAX_VERTICES,
                                   'size_range_mm': [pad_outline.MIN_SIZE, pad_outline.MAX_SIZE], 'drill_default': 0,
                                   'edit_operations': ['pad.add', 'pad.update', 'library.footprint.add', 'library.footprint.update']},
                    'cpl': {'types': list(placement.FILE_TYPES), 'columns': list(placement.COLUMNS),
                            'required_columns': list(placement.REQUIRED_COLUMNS), 'origin': 'outline lower left'},
                    'testpoints': {'collection': 'pcb.pads', 'flag': 'testpoint', 'defaults': testpoints.DEFAULTS,
                                   'actions': ['add', 'remove'], 'layers': list(testpoints.LAYERS),
                                   'nets': 'PCB net names mapped to target totals; remove clears matching test points',
                                   'max_per_net': testpoints.MAX_PER_NET, 'max_batch': testpoints.MAX_BATCH,
                                   'report': {'types': list(testpoints.FILE_TYPES), 'columns': list(testpoints.COLUMNS),
                                              'origin': 'outline lower left, Y up', 'default_unit': 'mil'}},
                    'internal_layer_id': 'In{n}.Cu', 'default_via_span': list(board.OUTER_LAYERS),
                    'profile_types': list(profile.KINDS), 'keepout_blocks': list(board.KEEPOUT_BLOCKS),
                    'keepout_layers': 'all or an array of copper layer IDs', 'pour_connections': list(project.POUR_CONNECTIONS),
                    'pour_fill_styles': list(pours.FILL_STYLES), 'pour_defaults': project.POUR_DEFAULTS,
                    'default_pcb_rules': board.DEFAULT_RULES, 'operations': {
                        op: {'required': list(required), 'optional': list(optional)}
                        for op, (required, optional) in project.OPERATIONS.items()
                    }}, 0
        case 'new':
            document = led_demo() if args.demo else project.blank(args.name or args.project.stem, wire_mode='strict')
            if args.name:
                document = project.apply(document, [{'op': 'project.rename', 'name': args.name}])
            saved, _ = storage.save(args.project, document)
            return {'path': str(args.project.resolve()), 'revision': saved['revision']}, 0

    document, stamp = storage.load(args.project)
    match args.command:
        case 'inspect':
            return document, 0
        case 'modules':
            return {'revision': document['revision'], 'templates': reuse.layouts(document)}, 0
        case 'module-export':
            if args.out.resolve() == args.project.resolve():
                raise project.ProjectError('导出目标不能是工程文件本身')
            module = reuse.capture(document, args.sheet, args.name, with_pcb=args.with_pcb)
            reuse.save(args.out, module, force=args.force)
            return {'revision': document['revision'], 'path': str(args.out.resolve()), **reuse.info(module)}, 0
        case 'module-place':
            if args.base_revision != document['revision']:
                raise storage.RevisionConflict(f'当前 revision 是 {document["revision"]}，请重新读取工程')
            operation = {'op': 'module.place', 'module': reuse.load(args.module), 'at': args.at}
            if args.sheet is not None:
                operation['sheet'] = args.sheet
            reports = []
            updated = project.apply(document, [operation], reports=reports)
            saved, _ = storage.save(args.project, updated, stamp)
            return {'revision': saved['revision'], **reports[0]}, 0
        case 'module-preview':
            _, objects = reuse.plan_layout(document, args.root, args.at)
            return {'revision': document['revision'], 'root': args.root, 'at': args.at, 'objects': objects}, 0
        case 'testpoints':
            layout = document['pcb']
            if args.query is not None:
                content = sys.stdin.buffer.read() if args.query == '-' else Path(args.query).read_bytes()
                query = json.loads(content.decode('utf-8-sig'))
                result = testpoints.plan(layout, query, library.Catalog(document['library']))
            else:
                result = {'testpoints': testpoints.entries(layout)}
            return {'revision': document['revision'], **result}, 0
        case 'measure':
            start, end = project.point(args.start, '测量起点'), project.point(args.end, '测量终点')
            return {'revision': document['revision'], **measurement.report(start, end, args.unit)}, 0
        case 'import-ses':
            if args.session.resolve() == args.project.resolve():
                raise project.ProjectError('SES 文件不能覆盖工程文件')
            if args.dsn.suffix.lower() != '.dsn' or args.dsn.resolve() == args.project.resolve():
                raise project.ProjectError('--dsn 必须指向对应的 .dsn 文件')
            if not args.dsn.is_file():
                raise project.ProjectError('请提供生成这个 SES 会话的 DSN 文件')
            updated, operations = specctra.apply_session(document, args.session.read_text(encoding='utf-8-sig'), args.dsn.stem)
            saved, _ = storage.save(args.project, updated, stamp)
            return {'revision': saved['revision'], 'tracks': sum(item['op'] == 'track.add' for item in operations),
                    'vias': sum(item['op'] == 'via.add' for item in operations)}, 0
        case 'route-preview':
            content = sys.stdin.buffer.read() if args.query == '-' else Path(args.query).read_bytes()
            operation = json.loads(content.decode('utf-8-sig'))
            result, context = project.plan_routing(document['pcb'], operation, library.Catalog(document['library']))
            return {'revision': document['revision'], 'mode': result.mode, 'tracks': result.tracks, 'vias': result.vias, **result.changes(),
                    'lengths': {net: {'before': before, 'after': after, 'added': after - before}
                                for net, (before, after) in result.preview_lengths(context.totals, context.tracks).items()}}, 0
        case 'copy':
            objects = [value.split(':', 1) for value in args.objects]
            return fragments.capture(document, args.view, objects, args.sheet, entry_id=args.entry), 0
        case 'copy-cells':
            page = fragments.section_for(document, 'schematic', args.sheet)
            item = project.find(page['tables'], 'id', args.table)
            grid = schematic_table.Grid(item)
            cells = grid.owners(schematic_table.coordinates(grid.rect(args.cell_range))) if args.cell_range else grid.chosen(args.cell)
            return schematic_table.cell_fragment(item, cells), 0
        case 'find':
            content = sys.stdin.buffer.read() if args.query == '-' else Path(args.query).read_bytes()
            query = json.loads(content.decode('utf-8-sig'))
            return {'revision': document['revision'], **search.report(document, query, limit=args.limit, offset=args.offset)}, 0
        case 'jump':
            content = sys.stdin.buffer.read() if args.query == '-' else Path(args.query).read_bytes()
            return {'revision': document['revision'], **jump.report(document, json.loads(content.decode('utf-8-sig')))}, 0
        case 'designators':
            content = sys.stdin.buffer.read() if args.query == '-' else Path(args.query).read_bytes()
            return {'revision': document['revision'], **project.designator_plan(document, json.loads(content.decode('utf-8-sig')))}, 0
        case 'sync-preview':
            report = exchange.Transfer(document, args.to, include_rules=args.include_rules).report()
            if args.csv is not None:
                if args.csv.resolve() == args.project.resolve():
                    raise project.ProjectError('导出目标不能是工程文件本身')
                exchange.write_report(report, args.csv)
            return report, 0
        case 'diffpairs':
            section = document[args.view]
            if args.view == 'pcb':
                names, generated = board.net_names(section), ()
            else:
                details = {}
                nets, _, _ = schematic.analyze(section, catalog=library.Catalog(document['library']), wire_data=details)
                names, generated = {net['name'] for net in nets}, details['pairs']
            return {'revision': document['revision'], 'view': args.view, 'networks': sorted(names),
                    'pairs': network_marks.pair_rows(section, names, generated, pcb=args.view == 'pcb')}, 0
        case 'netgroups':
            section = document[args.view]
            is_pcb = args.view == 'pcb'
            names = (board.net_names(section) if is_pcb else
                     {net['name'] for net in schematic.analyze(section, catalog=library.Catalog(document['library']))[0]})
            return {'revision': document['revision'], 'view': args.view, **netgroups.report(section, names, pcb=is_pcb)}, 0
        case 'layout-transfer':
            rows = layout_transfer.plan(document, args.refs, args.sheet, args.scale)
            if args.at is not None:
                layout = document['pcb']
                catalog = library.Catalog(document['library'])
                placements = layout_transfer.positioned(rows, args.at, {item[references.UID]: item for item in layout['placements']})
                layout_transfer.check(placements, board.Keepouts(layout, catalog), board.copper_layers(layout))
                rows = [{**row, 'at': item['at'], 'rotation': item['rotation'], 'side': item['side']} for row, item in zip(rows, placements)]
            return {'revision': document['revision'], 'scale': args.scale, 'rows': rows}, 0
        case 'sheets':
            diagram = document['schematic']
            return {'revision': document['revision'], 'global_labels': diagram['global_labels'], 'sheets': schematic.sheet_index(diagram)}, 0
        case 'netlist':
            diagram = document['schematic']
            membership = {} if args.objects else None
            aliases, wire_data = {}, {}
            nets, issues, _ = schematic.analyze(diagram, membership, library.Catalog(document['library']), short_aliases=aliases, wire_data=wire_data)
            return {'revision': document['revision'], 'nets': nets, 'issues': issues,
                    'part_sheets': wire_data['part_sheets'], 'testpoints': wire_data['testpoints'], 'masked_sheets': wire_data['masked_sheets'],
                    'short_aliases': aliases, 'net_aliases': {**aliases, **wire_data['aliases']},
                    'wire_mode': diagram.get('wire_mode', 'strict'), 'wire_conflicts': wire_data['conflicts'], 'diff_pairs': wire_data['pairs'],
                    **({'objects': membership, 'wire_names': wire_data['wire_names']} if membership is not None else {})}, 0
        case 'stackup':
            layout = document['pcb']
            stack = layout['stackup']
            return {'revision': document['revision'], 'layers': list(board.copper_layers(layout)),
                    'thickness': board.total_thickness(stack), **stack}, 0
        case 'pours':
            layout = document['pcb']
            fills = board.fill_pours(layout, catalog=library.Catalog(document['library']))
            regions = []
            for zone in sorted(layout['pours'], key=lambda item: -item['priority']):
                islands = fills[zone['id']]
                entry = {key: zone[key] for key in ('id', 'name', 'net', 'layer', 'priority')}
                entry.update({key: zone.get(key, value) for key, value in pours.FILL_DEFAULTS.items()})
                entry.update(area_mm2=round(sum(island.polygon.area for island in islands), 6), islands=len(islands),
                             contacts=sorted({contact for island in islands for contact in island.contacts}))
                if args.geometry:
                    entry['polygons'] = [{'outer': list(island.polygon.exterior.coords),
                                         'holes': [list(ring.coords) for ring in island.polygon.interiors]}
                                         for island in islands]
                regions.append(entry)
            return {'revision': document['revision'], 'pours': regions}, 0
        case 'apply':
            content = sys.stdin.buffer.read() if args.ops == '-' else Path(args.ops).read_bytes()
            batch = project.mapping(json.loads(content.decode('utf-8-sig')), '批次', ('base_revision', 'ops'))
            base_revision = batch['base_revision']
            if type(base_revision) is not int or base_revision != document['revision']:
                raise storage.RevisionConflict(f'当前 revision 是 {document["revision"]}，请重新读取工程')
            reports = []
            updated = project.apply(document, batch['ops'], reports=reports)
            if updated != document:
                updated, _ = storage.save(args.project, updated, stamp)
            return {'revision': updated['revision'], 'operations': len(batch['ops']), 'changed': updated != document,
                    **({'reports': reports} if reports else {})}, 0
        case 'check':
            findings = project.check(document, args.view)
            errors = sum(issue['severity'] == 'error' for issues in findings.values() for issue in issues)
            warnings = sum(issue['severity'] == 'warning' for issues in findings.values() for issue in issues)
            return {'revision': document['revision'], 'errors': errors, 'warnings': warnings, 'issues': findings}, int(args.strict and errors > 0)
        case 'preview':
            if args.out.resolve() == args.project.resolve():
                raise project.ProjectError('导出目标不能是工程文件本身')
            from .preview import write_preview

            result = write_preview(document, args.out, side=args.side, width=args.width, height=args.height,
                                   background=args.background, board_color=args.board_color, finish=args.finish,
                                   show_silk=not args.hide_silk)
            return {'path': str(args.out.resolve()), 'format': 'png', 'revision': document['revision'], **result}, 0
        case 'export':
            if args.out.resolve() == args.project.resolve():
                raise project.ProjectError('导出目标不能是工程文件本身')
            if args.sheet is not None and args.format != 'pdf':
                raise project.ProjectError('--sheet 仅用于原理图 PDF')
            if args.group_by is not None and args.format != 'bom':
                raise project.ProjectError('--group-by 仅用于 BOM')
            if args.format not in ('cpl', 'testpoints') and any((args.file_type, args.unit)):
                raise project.ProjectError('文件类型和单位选项只能用于 --format cpl 或 testpoints')
            if args.format != 'cpl' and any((args.delimiter, args.suffix_unit, args.mirror_bottom_x,
                                            args.mirror_bottom_rotation, args.smd_only, args.column)):
                raise project.ProjectError('坐标导出选项只能用于 --format cpl')
            if args.format == 'gerber':
                write_gerber(document, args.out, args.force)
            elif args.format == 'bom':
                write_bom(document, args.out, args.group_by)
            elif args.format == 'cpl':
                placement.write_placement(document, args.out, file_type=args.file_type, unit=args.unit or 'mm', delimiter=args.delimiter,
                                          suffix_unit=args.suffix_unit, mirror_bottom_x=args.mirror_bottom_x,
                                          mirror_bottom_rotation=args.mirror_bottom_rotation, smd_only=args.smd_only, columns=args.column)
            elif args.format == 'testpoints':
                rows = testpoints.write_report(document['pcb'], args.out, file_type=args.file_type, unit=args.unit or 'mil')
                return {'path': str(args.out.resolve()), 'format': args.format, 'revision': document['revision'], 'rows': rows}, 0
            elif args.format == 'dsn':
                specctra.write_dsn(document, args.out)
            else:
                from PySide6.QtGui import QGuiApplication

                from .paper import write_schematic_pdf

                if sys.platform.startswith('linux') and not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
                    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
                app = QGuiApplication.instance() or QGuiApplication([sys.argv[0]])
                write_schematic_pdf(document, args.out, args.sheet)
            return {'path': str(args.out.resolve()), 'format': args.format, 'revision': document['revision']}, 0
    raise project.ProjectError(f'未知命令 {args.command}')


def main(argv=None):
    args = parser().parse_args(argv)
    if args.command in (None, 'gui'):
        from .app import run
        if getattr(args, 'demo', False) and args.project is not None:
            raise SystemExit('gui: 请在项目路径和 --demo 中选一个')
        return run(getattr(args, 'project', None), demo=getattr(args, 'demo', False))
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    try:
        response, status = execute(args)
    except (OSError, ValueError, RecursionError) as error:
        kind = 'revision_conflict' if isinstance(error, storage.RevisionConflict) else 'invalid_request'
        print(json.dumps({'error': kind, 'message': str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return status
