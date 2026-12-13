from collections import defaultdict
from dataclasses import dataclass

from PySide6.QtCore import QBuffer, QIODevice, QPointF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPolygonF
from shapely import union_all
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.base import BaseGeometry

from . import board, library, pours, profile, silk
from .fabrication import drill_spans, legend_primitives, pad_opening, shaped_openings, surface_pads
from .storage import atomic_write
from .validation import ProjectError

SIDES = ('top', 'bottom')
DEFAULT_BOARD_COLOR = '#16579d'
FINISHES = {'gold': '#ebc474', 'silver': '#d5deeb'}
LAMINATE = '#b99863'
INK = '#f6f6ed'


@dataclass(frozen=True)
class Surface:
    substrate: BaseGeometry
    copper: BaseGeometry
    opening: BaseGeometry
    pads: BaseGeometry
    legend: BaseGeometry


@dataclass(frozen=True)
class PreviewBoard:
    limits: tuple
    outline: BaseGeometry
    drills: dict
    surfaces: tuple[Surface, Surface]
    copper_planes: tuple
    inner_copper: tuple

    @property
    def thickness(self):
        return self.copper_planes[0][0] - self.copper_planes[-1][1]

    @property
    def center(self):
        left, top, right, bottom = self.limits
        return (left + right) / 2, (top + bottom) / 2


def cut_profile(shape):
    return pours.rounded(Point(shape['center']), shape['radius']) if shape['type'] == 'circle' else Polygon(profile.vertices(shape))


def copper_planes(stackup):
    z = board.total_thickness(stackup) / 2
    planes = []
    for index, foil in enumerate(stackup['copper']):
        planes.append((round(z, 6), round(z - foil, 6)))
        if index < len(stackup['dielectric']):
            z -= foil + stackup['dielectric'][index]
    return tuple(planes)


def make_board(layout, catalog=library.BUILTIN, fills=None):
    outline = cut_profile(layout['outline']).difference(union_all([cut_profile(item['shape']) for item in layout['cutouts']]))
    layers = board.copper_layers(layout)
    pads = [(at, pad) for at, pad, _ in board.pad_targets(layout, catalog).values()]
    drills = {span: union_all([pours.rounded(Point(start) if start == end else LineString((start, end)), diameter / 2)
                              for diameter, start, end in holes]).intersection(outline)
              for span, holes in drill_spans(layout, pads, layers).items()}
    shapes = tuple(board.copper_shapes(layout, catalog))
    fills = board.fill_pours(layout, shapes, catalog) if fills is None else fills
    layer_areas = defaultdict(list)
    for shape in shapes:
        area = pours.copper_area(shape)
        for layer in shape.layers:
            layer_areas[layer].append(area)
    for zone in layout['pours']:
        layer_areas[zone['layer']].extend(island.polygon for island in fills[zone['id']])
    strokes, circles = legend_primitives(layout, catalog)
    ink = defaultdict(list)
    for item in layout['silk_texts']:
        ink[item['layer']].extend(silk.text_regions(item, for_export=False))

    def conductor(index):
        bore = union_all([area for (start, end), area in drills.items() if start <= index <= end])
        substrate = outline.difference(bore)
        copper = union_all(layer_areas[layers[index]]).intersection(substrate)
        return substrate, copper

    def surface(index, silk_layer):
        substrate, copper = conductor(index)
        openings = []
        for at, pad in surface_pads(pads, layers[index], layers):
            if pad.outline:
                openings.extend(shaped_openings(at, pad, 'mask'))
            elif (opening := pad_opening(pad, 'mask')) is not None:
                openings.append(pours.copper_area(board.pad_shape(at, opening)))
        clearance = union_all(openings).intersection(substrate)
        pads_exposed = copper.intersection(clearance)
        legend = list(ink[silk_layer])
        for width, start, end in strokes[silk_layer]:
            core = Point(start) if start == end else LineString((start, end))
            legend.append(pours.rounded(core, width / 2))
        for width, at, radius in circles[silk_layer]:
            ring = pours.rounded(Point(at), radius + width / 2)
            if radius > width / 2:
                ring = ring.difference(pours.rounded(Point(at), radius - width / 2))
            legend.append(ring)
        return Surface(substrate, copper, clearance, pads_exposed, union_all(legend).intersection(substrate))

    faces = tuple(surface(index, layer) for index, layer in zip((0, len(layers) - 1), board.SILK_LAYERS))
    inner_copper = tuple(conductor(index)[1] for index in range(1, len(layers) - 1))
    return PreviewBoard(profile.bounds(layout['outline']), outline, drills, faces, copper_planes(layout['stackup']), inner_copper)


def path_for(geometry):
    path = QPainterPath()
    path.setFillRule(Qt.FillRule.OddEvenFill)
    for polygon in pours.polygons(geometry):
        for ring in (polygon.exterior, *polygon.interiors):
            path.addPolygon(QPolygonF([QPointF(*at) for at in ring.coords]))
            path.closeSubpath()
    return path


def surface_paths(surface):
    return {name: path_for(getattr(surface, name)) for name in ('substrate', 'copper', 'opening', 'pads', 'legend')}


def view_colors(options):
    mask = QColor(options.get('board_color', DEFAULT_BOARD_COLOR))
    if not mask.isValid():
        raise ProjectError('板子颜色须为有效的颜色值')
    finish = FINISHES.get(options.get('finish', 'gold'))
    if not finish:
        raise ProjectError('焊盘喷镀须为 gold 或 silver')
    bare = not options.get('show_mask', True)
    return {'substrate': QColor(LAMINATE) if bare else mask, 'copper': QColor('#c78b51') if bare else mask.lighter(129),
            'opening': QColor('#846e4c'), 'pads': QColor(finish), 'legend': QColor(INK),
            'edge': QColor(LAMINATE), 'barrel': QColor(finish).darker(125), 'foil': QColor('#c78b51')}


def fit_scale(limits, width, height, margin=0.10):
    left, top, right, bottom = limits
    return min(width / (right - left), height / (bottom - top)) * (1 - 2 * margin)


def draw_face(painter, paths, colors, origin, scale, side, show_silk=True, show_mask=True):
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.translate(*origin)
    painter.scale(-scale if side == 'bottom' else scale, scale)
    for face in ('substrate', 'copper', 'opening', 'pads', 'legend'):
        if (face == 'legend' and not show_silk) or (face in ('opening', 'pads') and not show_mask):
            continue
        painter.fillPath(paths[face], colors[face])


def write_image(target, image):
    data = QBuffer()
    if image.isNull() or not data.open(QIODevice.OpenModeFlag.WriteOnly) or not image.save(data, 'PNG'):
        raise ProjectError('没有取得可导出的预览图片')
    atomic_write(target, bytes(data.data()))


def write_preview(project, target, side='top', width=2160, height=None, background=None, **options):
    if side not in SIDES:
        raise ProjectError('板面须为 top 或 bottom')
    height = round(width * 0.625) if height is None else height
    if not (128 <= width <= 4096 and 128 <= height <= 4096):
        raise ProjectError('图片宽高须在 128–4096 像素之间')
    bg = QColor(background) if background is not None else QColor(Qt.GlobalColor.transparent)
    if not bg.isValid():
        raise ProjectError('背景颜色须为有效的颜色值')
    preview = make_board(project['pcb'], library.Catalog(project['library']))
    scale = fit_scale(preview.limits, width, height)
    center_x, center_y = preview.center
    origin = width / 2 - center_x * scale * (-1 if side == 'bottom' else 1), height / 2 - center_y * scale
    paths, colors = surface_paths(preview.surfaces[SIDES.index(side)]), view_colors(options)
    image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(bg)
    painter = QPainter(image)
    try:
        draw_face(painter, paths, colors, origin, scale, side, options.get('show_silk', True), options.get('show_mask', True))
    finally:
        painter.end()
    write_image(target, image)
    return {'side': side, 'width': width, 'height': height, 'thickness_mm': round(preview.thickness, 6)}
