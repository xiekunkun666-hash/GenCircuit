import argparse
from pathlib import Path
from zipfile import ZipFile

from gerbonara import ExcellonFile, GerberFile
from gerbonara.graphic_objects import Flash, Line, Region
from shapely.affinity import rotate, translate
from shapely.geometry import Polygon, box

from tests.verify_library_gerber import flash_geometry, mm_point, stroke_geometry


def check_region(layer, width, height, radius):
    regions = [item for item in layer.objects if isinstance(item, Region)]
    assert len(regions) == 1, len(regions)
    polygon = Polygon([mm_point(at, regions[0].unit) for at in regions[0].outline])
    center_box = box(-width / 2 + radius, -height / 2 + radius, width / 2 - radius, height / 2 - radius)
    expected = translate(rotate(center_box.buffer(radius, quad_segs=90), -30, (0, 0)), 12, 25)
    assert polygon.is_valid and polygon.symmetric_difference(expected).area < 0.0035, polygon.bounds


def verify(path):
    with ZipFile(path) as archive:
        def layer(name):
            return GerberFile.from_string(archive.read(name).decode('ascii'), filename=name)

        check_region(layer('F.Cu.gbr'), 3, 2, 0.4)
        check_region(layer('F.Mask.gbr'), 3.26, 2.26, 0.53)
        check_region(layer('F.Paste.gbr'), 2.6, 1.6, 0.2)
        for name in ('F.Cu.gbr', 'In1.Cu.gbr', 'In2.Cu.gbr', 'B.Cu.gbr'):
            obj = layer(name).objects
            widths = [stroke_geometry(line) for line in obj if isinstance(line, Line)]
            assert ((24.393782, 25.35), (25.606218, 24.65), 2.4) in widths, (name, widths)
            assert ((40, 11), 'circle', (1.8, 1.8), 0) in [flash_geometry(item) for item in obj if isinstance(item, Flash)]
        assert [flash_geometry(obj) for obj in layer('B.Paste.gbr').objects] == [((25, 13), 'circle', (2, 2), 0)]
        assert not any(isinstance(obj, Region) for obj in layer('B.Mask.gbr').objects)
        drill = ExcellonFile.from_string(archive.read('PTH.drl').decode('ascii'), filename='PTH.drl')
        assert len(drill.objects) == 2 and all(obj.plated for obj in drill.objects)
        plated_slot = next(obj for obj in drill.objects if isinstance(obj, Line))
        plated_round = next(obj for obj in drill.objects if isinstance(obj, Flash))
        assert tuple(sorted((mm_point(plated_slot.p1, plated_slot.unit), mm_point(plated_slot.p2, plated_slot.unit)))) == (
            (24.393782, 25.35), (25.606218, 24.65))
        assert plated_slot.tool.diameter == 1 and plated_round.tool.diameter == 0.8
        assert mm_point((plated_round.x, plated_round.y), plated_round.unit) == (40, 11)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('archive', type=Path)
    verify(parser.parse_args().archive)
    print('CAM verified: rotated roundrect copper/mask/paste, four copper layers, separate bottom paste, plated slot and round hole.')
