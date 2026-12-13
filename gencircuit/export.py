from collections import defaultdict
import csv
import io
import zipfile

from . import board, bom, library, pours, profile
from .fabrication import drill_spans, legend_primitives, pad_opening, shaped_openings, surface_pads
from .project import ProjectError, check
from .storage import atomic_write


def write_bom(project, target, group_by=None):
    rows = io.StringIO(newline='')
    writer = csv.writer(rows)
    fields = None if group_by is None else bom.grouping(group_by)
    columns = ('references', 'value', 'symbol', 'footprint')
    if fields is None:
        writer.writerow(('Reference', 'Value', 'Symbol', 'Footprint'))
    else:
        columns = ('references', 'quantity', *columns[1:])
        writer.writerow(('References', 'Quantity', 'Value', 'Symbol', 'Footprint'))
    for row in bom.grouped_rows(project, fields, require_assigned=True):
        writer.writerow(tuple(row[key] for key in columns))
    atomic_write(target, rows.getvalue().encode('utf-8-sig'))


def manufacturing_layers(layout, fills=None, catalog=library.BUILTIN):
    left, bottom = board.origin(layout)
    layers = board.copper_layers(layout)

    def position(at):
        return round((at[0] - left) * 1e6), round((bottom - at[1]) * 1e6)

    def coords(at):
        at_x, at_y = position(at)
        return f'X{at_x}Y{at_y}'

    def circular(width):
        return 'C', round(width, 6), 0

    def pad_features(pads):
        features, regions = [], []
        for at, pad in pads:
            width, height = pad.size
            if pad.outline:
                regions.extend(pours.polygons(pours.copper_area(board.pad_shape(at, pad))))
            elif pad.shape == 'circle':
                features.append((circular(width), at, at))
            elif not pad.corner and pad.rotation % 90 == 0:
                if pad.rotation % 180:
                    width, height = height, width
                features.append((('R' if pad.shape == 'rect' else 'O', width, height), at, at))
            else:
                shape = board.pad_shape(at, pad)
                if shape.corners:
                    regions.append(pours.copper_area(shape))
                else:
                    features.append((circular(shape.radius * 2), shape.start, shape.end))
        return features, regions

    def header(function, apertures):
        lines = ['G04 GenCircuit RS-274X*', '%FSLAX66Y66*%', '%MOMM*%', f'%TF.FileFunction,{function}*%', '%LPD*%']
        for (shape, width, height), code in apertures.items():
            dimensions = f'{width:.6f}X{height:.6f}' if height else f'{width:.6f}'
            lines.append(f'%ADD{code}{shape},{dimensions}*%')
        return lines

    def draw_circle(center, radius):
        center_x, center_y = center
        quadrants = [(center_x + radius, center_y), (center_x, center_y - radius),
                     (center_x - radius, center_y), (center_x, center_y + radius)]
        yield coords(quadrants[0]) + 'D02*'
        yield 'G03*'
        origin_x, origin_y = position(center)
        for start, end in profile.edges(quadrants):
            start_x, start_y = position(start)
            yield coords(end) + f'I{origin_x - start_x}J{origin_y - start_y}D01*'

    def gerber(function, features, regions=(), circles=()):
        tools = {key for key, _, _ in (*features, *circles)}
        if regions:
            tools.add(circular(0.01))
        apertures = {key: index + 10 for index, key in enumerate(sorted(tools))}
        lines = header(function, apertures)
        lines.append('G01*')
        if regions:
            lines.append(f'D{apertures[circular(0.01)]}*')
            for region in regions:
                for ring in pours.region_rings(region):
                    lines.extend(('G36*', coords(ring[0]) + 'D02*'))
                    lines.extend(coords(at) + 'D01*' for at in ring[1:])
                    lines.append('G37*')
        selected = None
        for tool, start, end in features:
            if tool != selected:
                lines.append(f'D{apertures[tool]}*')
                selected = tool
            if start == end:
                lines.append(coords(start) + 'D03*')
            else:
                lines.extend((coords(start) + 'D02*', coords(end) + 'D01*'))
        if circles:
            lines.append('G75*')
            for tool, center, radius in circles:
                if tool != selected:
                    lines.append(f'D{apertures[tool]}*')
                    selected = tool
                lines.extend(draw_circle(center, radius))
        return '\n'.join(lines + ['M02*', ''])

    def profiles_gerber():
        lines = header('Profile,NP', {circular(0.05): 10}) + ['G75*', 'D10*']
        profiles = [layout['outline'], *(cutout['shape'] for cutout in layout['cutouts'])]
        for outline in profiles:
            lines.append('G01*')
            if outline['type'] == 'circle':
                lines.extend(draw_circle(outline['center'], outline['radius']))
            else:
                points = profile.vertices(outline)
                lines.append(coords(points[0]) + 'D02*')
                lines.extend(coords(at) + 'D01*' for at in (*points[1:], points[0]))
        return '\n'.join(lines + ['M02*', ''])

    def plated_drills(holes, start, end, kind):
        def drill_coords(at):
            return f'X{at[0] - left:.6f}Y{bottom - at[1]:.6f}'

        tools = {width: index + 1 for index, width in enumerate(sorted({width for width, _, _ in holes}))}
        lines = ['M48', ';TYPE=PLATED', f'; #@! TF.FileFunction,Plated,{start},{end},{kind}', 'METRIC']
        lines.extend(f'T{tool:02d}C{width:.6f}' for width, tool in tools.items())
        lines.append('%')
        active_tool = None
        for width, first, last in holes:
            if width != active_tool:
                lines.append(f'T{tools[width]:02d}')
                active_tool = width
            stop = f'G85{drill_coords(last)}' if first != last else ''
            lines.append(drill_coords(first) + stop)
        return '\n'.join(lines + ['M30', ''])

    pads = [(at, pad) for at, pad, _ in board.pad_targets(layout, catalog).values()]
    shapes = list(board.copper_shapes(layout, catalog))
    fills = board.fill_pours(layout, shapes) if fills is None else fills
    regions = defaultdict(list)
    for zone in layout['pours']:
        regions[zone['layer']].extend(island.polygon for island in fills[zone['id']])
    result = {}
    for index, layer in enumerate(layers, 1):
        side = 'Top' if index == 1 else 'Bot' if index == len(layers) else 'Inr'
        features, pad_regions = pad_features((at, pad.at_layer(layer, layers)) for at, pad in pads
                                             if layer in board.pad_layers(pad, layers))
        features.extend((circular(shape.radius * 2), shape.start, shape.end) for shape in shapes
                        if layer in shape.layers and shape.key[0] != 'pad')
        result[f'{layer}.gbr'] = gerber(f'Copper,L{index},{side}', features, [*regions[layer], *pad_regions])
    for layer, side in zip(board.OUTER_LAYERS, ('Top', 'Bot')):
        face_pads = tuple(surface_pads(pads, layer, layers))
        for surface, extension, function in (('mask', 'Mask', 'Soldermask'), ('paste', 'Paste', 'Paste')):
            features, openings = pad_features((at, opening) for at, pad in face_pads
                                              if (opening := pad_opening(pad, surface)) is not None)
            openings.extend(opening for at, pad in face_pads if pad.outline
                            for opening in shaped_openings(at, pad, surface))
            if surface == 'mask' or features or openings:
                result[f'{layer[0]}.{extension}.gbr'] = gerber(f'{function},{side}', features, openings)
    strokes, circles = legend_primitives(layout, catalog)
    ink = defaultdict(list)
    if layout['silk_texts']:
        from .silk import text_regions

        for item in layout['silk_texts']:
            ink[item['layer']].extend(text_regions(item))
    for layer, side in zip(board.SILK_LAYERS, ('Top', 'Bot')):
        if strokes[layer] or circles[layer] or ink[layer]:
            features = [(circular(width), start, end) for width, start, end in strokes[layer]]
            rings = [(circular(width), at, radius) for width, at, radius in circles[layer]]
            result[f'{layer}.gbr'] = gerber(f'Legend,{side}', features, ink[layer], rings)
    result['Edge.Cuts.gbr'] = profiles_gerber()
    for (start, end), holes in drill_spans(layout, pads, layers).items():
        is_through = start == 0 and end == len(layers) - 1
        kind = 'PTH' if is_through else 'Blind' if start == 0 or end == len(layers) - 1 else 'Buried'
        filename = 'PTH.drl' if is_through else f'PTH-L{start + 1:02d}-L{end + 1:02d}.drl'
        result[filename] = plated_drills(holes, start + 1, end + 1, kind)
    return result


def write_gerber(project, target, force=False):
    catalog = library.Catalog(project['library'])
    fills = board.fill_pours(project['pcb'], catalog=catalog)
    findings = check(project, 'all', fills, catalog)
    errors = [issue for issues in findings.values() for issue in issues if issue['severity'] == 'error']
    if errors and not force:
        raise ProjectError(f'设计检查有 {len(errors)} 个错误：{errors[0]["message"]}。请修正后再导出')
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as output:
        for filename, text in manufacturing_layers(project['pcb'], fills, catalog).items():
            output.writestr(filename, text)
    atomic_write(target, archive.getvalue())
