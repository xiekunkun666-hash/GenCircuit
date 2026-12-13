import argparse
from pathlib import Path
from zipfile import ZipFile

from gerbonara import ExcellonFile, GerberFile
from gerbonara.graphic_objects import Line, Region
from shapely import union_all
from shapely.affinity import rotate, scale, translate
from shapely.geometry import Point, Polygon

from tests.verify_library_gerber import mm_point


def cam_pad(outline, at, angle=0, mirror=False):
    polygon = Polygon(outline)
    if mirror:
        polygon = scale(polygon, xfact=-1, origin=(0, 0))
    rotated = rotate(polygon, angle, (0, 0))
    return translate(scale(rotated, yfact=-1, origin=(0, 0)), *at)


def verify(path):
    notch = [(-3, -2), (3, -2), (3, 2), (1, 2), (1, 0.5), (-1, 0.5), (-1, 2), (-3, 2)]
    bridge = [(-2, -1), (-0.6, -1), (-0.6, -0.1), (0.6, -0.1), (0.6, -1), (2, -1),
              (2, 1), (0.6, 1), (0.6, 0.1), (-0.6, 0.1), (-0.6, 1), (-2, 1)]
    top = cam_pad(notch, (12, 25))
    plated = cam_pad(notch, (30, 22), 30)
    stencil = cam_pad(bridge, (12, 10))
    bottom = cam_pad([(-2, -1), (2, -1), (2, 0.5), (0.7, 0.5), (0.7, 2), (-2, 2)], (37.5, 13), 65, mirror=True)
    with ZipFile(path) as archive:
        def regions(name):
            gerber = GerberFile.from_string(archive.read(name).decode('ascii'), filename=name)
            shapes = [Polygon([mm_point(at, item.unit) for at in item.outline]) for item in gerber.objects if isinstance(item, Region)]
            assert shapes and all(shape.is_valid for shape in shapes), name
            return union_all(shapes)

        for name, expected in (('F.Cu.gbr', (top, plated, stencil)), ('In1.Cu.gbr', (plated,)),
                               ('In2.Cu.gbr', (plated,)), ('B.Cu.gbr', (plated, bottom))):
            assert regions(name).symmetric_difference(union_all(expected)).area < 0.00003, name
        assert not regions('F.Cu.gbr').covers(Point(12, 23.5))
        for name, expected in (
            ('F.Mask.gbr', union_all([shape.buffer(amount, quad_segs=128) for shape, amount in ((top, 0.15), (plated, 0.05), (stencil, 0.05))])),
            ('B.Mask.gbr', union_all([shape.buffer(0.05, quad_segs=128) for shape in (plated, bottom)])),
            ('F.Paste.gbr', union_all((top.buffer(-0.1, quad_segs=128), stencil.buffer(-0.12, quad_segs=128)))),
            ('B.Paste.gbr', bottom),
        ):
            actual = regions(name)
            assert actual.symmetric_difference(expected).area < 0.006, name
        assert len(regions('F.Paste.gbr').geoms) == 3
        holes = ExcellonFile.from_string(archive.read('PTH.drl').decode('ascii'), filename='PTH.drl').objects
        assert len(holes) == 1 and isinstance(holes[0], Line) and holes[0].plated and holes[0].tool.diameter == 0.6
        assert tuple(sorted((mm_point(holes[0].p1, holes[0].unit), mm_point(holes[0].p2, holes[0].unit)))) == (
            (29.350481, 22.375), (30.649519, 21.625))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('archive', type=Path)
    verify(parser.parse_args().archive)
    print('CAM: concave top copper, bottom mirrored footprint, four-layer plated slot, mask offsets and split paste verified.')
