import argparse
from pathlib import Path
from zipfile import ZipFile

from gerbonara import ExcellonFile, GerberFile
from gerbonara.graphic_objects import Arc, Flash, Line, Region
from gerbonara.utils import MM
from shapely import union_all
from shapely.geometry import Point, Polygon

from tests.verify_library_gerber import flash_geometry, mm_point, segment, stroke_geometry


def verify(target):
    with ZipFile(target) as archive:
        layers = {name: GerberFile.from_string(archive.read(name).decode('ascii'), filename=name)
                  for name in archive.namelist() if name.endswith('.gbr')}
        drill = ExcellonFile.from_string(archive.read('PTH.drl').decode('ascii'), filename='PTH.drl')

    def flashes(name):
        return sorted(flash_geometry(obj) for obj in layers[name].objects if isinstance(obj, Flash))

    def polygons(name):
        result = [Polygon([mm_point(at, region.unit) for at in region.outline])
                  for region in layers[name].objects if isinstance(region, Region)]
        assert result and all(shape.is_valid and shape.area > 0 for shape in result), name
        return union_all(result)

    top = [((11, 19), 'rect', (1, 2), 0), ((9.5, 14), 'oval', (1.5, 1), 0)]
    bottom = [((33, 14), 'rect', (1, 2), 0), ((31.5, 19), 'oval', (1.5, 1), 0)]
    drilled = [((41.75, 11), 'circle', (1.6, 1.6), 0), ((44.25, 11), 'circle', (1.6, 1.6), 0)]
    via = [((20, 19), 'circle', (0.65, 0.65), 0)]
    for face, pads in (('F', top), ('B', bottom)):
        assert flashes(f'{face}.Paste.gbr') == sorted(pads)
        assert flashes(f'{face}.Cu.gbr') == sorted([*pads, *drilled, *via])
        assert flashes(f'{face}.Mask.gbr') == sorted((at, shape, tuple(round(value + 0.1, 6) for value in size), hole)
                                                     for at, shape, size, hole in (*pads, *drilled))
    for name in ('In1.Cu.gbr', 'In2.Cu.gbr'):
        assert flashes(name) == sorted([*drilled, *via])
    plated = sorted((mm_point((hole.x, hole.y), hole.unit), round(hole.tool.equivalent_width(MM), 6), hole.plated)
                    for hole in drill.objects)
    assert plated == [((20, 19), 0.3, True), ((41.75, 11), 0.8, True), ((44.25, 11), 0.8, True)]
    assert polygons('B.Cu.gbr').covers(Point(33, 14)) and not polygons('B.Cu.gbr').covers(Point(31.5, 19))

    strokes = {
        'F.SilkS.gbr': [segment((5, 26), (18, 26), 0.18), segment((18, 26), (18, 24), 0.18), segment((12, 20.8), (12, 19.2), 0.16)],
        'B.SilkS.gbr': [segment((38, 4), (31, 4), 0.22), segment((31, 4), (31, 6), 0.22), segment((34, 12.2), (34, 13.8), 0.16)],
    }
    for name, side, arc_center in (('F.SilkS.gbr', 'Top', (12.5, 20)), ('B.SilkS.gbr', 'Bot', (34.5, 13))):
        layer = layers[name]
        assert layer.file_attrs['.FileFunction'] == ('Legend', side)
        assert all(obj.polarity_dark for obj in layer.objects)
        assert sorted(stroke_geometry(obj) for obj in layer.objects if isinstance(obj, Line)) == sorted(strokes[name])
        assert [mm_point(obj.center, obj.unit) for obj in layer.objects if isinstance(obj, Arc)] == [arc_center] * 4
    top_letters, bottom_letters = (polygons(name) for name in ('F.SilkS.gbr', 'B.SilkS.gbr'))
    left, lower, right, upper = top_letters.bounds
    assert (left, lower, upper) == (7, 22, 23.25) and top_letters.area > 0.1
    assert not top_letters.covers(Point((left + right) / 2, (lower + upper) / 2)), 'O must keep its hole'
    assert bottom_letters.bounds[1:] == (7, 38, 8.25) and bottom_letters.area > 0.25


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Verify the Gerber archive from the double-sided assembly example.')
    parser.add_argument('archive', type=Path)
    parser.add_argument('--compare', type=Path, help='Verify that this second export has the same fabrication files')
    options = parser.parse_args()
    verify(options.archive)
    if options.compare:
        verify(options.compare)
        with ZipFile(options.archive) as original, ZipFile(options.compare) as updated:
            assert sorted(original.namelist()) == sorted(updated.namelist())
            for name in original.namelist():
                assert original.read(name) == updated.read(name), name
    print('CAM verified: mirrored silk, O counter, opposing copper/mask/paste, through holes and bottom copper contacts.')
