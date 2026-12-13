import argparse
from pathlib import Path
from zipfile import ZipFile

from gerbonara import ExcellonFile, GerberFile
from gerbonara.graphic_objects import Flash, Line, Region
from shapely import union_all
from shapely.geometry import LineString, Point, Polygon, box

from tests.verify_library_gerber import flash_geometry, mm_point, segment, stroke_geometry


def land(center, shape, size, radius=0, expansion=0):
    width, height = [value + 2 * expansion for value in size]
    if shape == 'circle':
        return Point(center).buffer(width / 2, quad_segs=128)
    fillet = min(width / 2, height / 2, max(0, radius + expansion)) if radius else 0
    if shape == 'oval':
        fillet = min(width, height) / 2
    center_x, center_y = center
    left, right = center_x - width / 2 + fillet, center_x + width / 2 - fillet
    bottom, top = center_y - height / 2 + fillet, center_y + height / 2 - fillet
    if left == right and bottom == top:
        core = Point(center)
    elif left == right or bottom == top:
        core = LineString(((left, bottom), (right, top)))
    else:
        core = box(left, bottom, right, top)
    return core.buffer(fillet, quad_segs=128) if fillet else core


def verify(path):
    stack, lead = (12, 25), (35.5, 18)
    profiles = (
        (('rect', (4, 2.8), 0.7), ('oval', (1.5, 4.8))),
        (('circle', (2, 2)), ('oval', (3.4, 2.8))),
        (('rect', (5, 1.8)), ('circle', (2.6, 2.6))),
        (('oval', (2.4, 4.2)), ('rect', (2, 4), 0.25)),
    )
    top_contact = ((5, 25), 'rect', (1.2, 1.2))
    bottom_contact = ((12, 16), 'circle', (1.2, 1.2))
    with ZipFile(path) as archive:
        def copper(name, function, expected, strokes=()):
            gerber = GerberFile.from_string(archive.read(name).decode('ascii'), filename=name)
            assert gerber.file_attrs['.FileFunction'] == function, name
            assert all(item.polarity_dark and isinstance(item, (Region, Flash, Line)) for item in gerber.objects), name
            assert sorted(stroke_geometry(item) for item in gerber.objects if isinstance(item, Line)) == sorted(strokes), name
            polygons = [Polygon([mm_point(at, item.unit) for at in item.outline]) if isinstance(item, Region)
                        else land(*flash_geometry(item)[:3]) for item in gerber.objects if not isinstance(item, Line)]
            assert len(polygons) == len(expected) and all(shape.is_valid for shape in polygons), name
            delta = union_all(polygons).symmetric_difference(union_all(expected)).area
            assert delta < 0.006, (name, delta)

        for index, (layer, pair) in enumerate(zip(('F.Cu', 'In1.Cu', 'In2.Cu', 'B.Cu'), profiles), 1):
            expected = [land(stack, *pair[0]), land(lead, *pair[1])]
            side, strokes = 'Inr', ()
            if index == 1:
                side, strokes = 'Top', (segment((5, 25), (10.25, 25), 0.3),)
                expected.append(land(*top_contact))
            if index == 4:
                side, strokes = 'Bot', (segment((12, 16), (12, 23), 0.3),)
                expected.append(land(*bottom_contact))
            copper(layer + '.gbr', ('Copper', f'L{index}', side), expected, strokes)

        for face, side, pair, contact in (('F', 'Top', profiles[0], top_contact), ('B', 'Bot', profiles[-1], bottom_contact)):
            copper(face + '.Mask.gbr', ('Soldermask', side), [land(stack, *pair[0], expansion=0.12),
                   land(lead, *pair[1], expansion=0.05), land(*contact, expansion=0.05)])
            copper(face + '.Paste.gbr', ('Paste', side), [land(stack, *pair[0], expansion=-0.1),
                   land(lead, *pair[1], expansion=-0.05), land(*contact)])

        holes = ExcellonFile.from_string(archive.read('PTH.drl').decode('ascii'), filename='PTH.drl').objects
        assert len(holes) == 2 and all(isinstance(item, Line) and item.plated for item in holes)
        slots = {segment(mm_point(item.p1, item.unit), mm_point(item.p2, item.unit), item.tool.diameter) for item in holes}
        assert slots == {((11.65, 25), (12.35, 25), 0.8), ((35.5, 17.4), (35.5, 18.6), 0.8)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Verify four layer-specific pad shapes, openings and plated slots.')
    parser.add_argument('archive', type=Path)
    verify(parser.parse_args().archive)
    print('CAM: four copper layers, mirrored footprint, both mask and paste faces, one slot per pad verified.')
