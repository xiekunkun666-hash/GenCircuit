import argparse
from pathlib import Path
from zipfile import ZipFile

from gerbonara import ExcellonFile, GerberFile
from gerbonara.graphic_objects import Flash, Line

from tests.verify_library_gerber import flash_geometry, mm_point, segment, stroke_geometry


def verify(path):
    with ZipFile(path) as archive:
        def read(name, parser=GerberFile):
            return parser.from_string(archive.read(name).decode('ascii'), filename=name).objects

        def verify_layer(name, pads, traces=()):
            objects = read(name)
            assert len(objects) == len(pads) + len(traces), name
            assert {flash_geometry(item) for item in objects if isinstance(item, Flash)} == {
                (at, 'circle', (size, size), 0) for at, size in pads}, name
            assert {stroke_geometry(item) for item in objects if isinstance(item, Line)} == set(traces), name

        top_pads = [((8.58, 27.1), 0.95), ((10.18, 27.1), 0.95)]
        bottom_pads = [((19.58, 27.1), 0.95), ((21.18, 27.1), 0.95)]
        via, probe = ((16.38, 27.1), 0.8), ((15.38, 30.1), 1.8)
        verify_layer('F.Cu.gbr', [*top_pads, via], [segment((10.18, 27.1), via[0], 0.35)])
        verify_layer('B.Cu.gbr', [*bottom_pads, via, probe], [segment(start, end, 0.35) for start, end in (
            (via[0], (16.38, 24.1)), ((16.38, 24.1), (21.18, 24.1)), ((21.18, 24.1), bottom_pads[1][0]),
            (bottom_pads[0][0], (19.58, 30.1)), ((19.58, 30.1), probe[0]),
        )])
        verify_layer('F.Mask.gbr', [(at, 1.05) for at, _ in top_pads])
        verify_layer('B.Mask.gbr', [*((at, 1.05) for at, _ in bottom_pads), (probe[0], 1.9)])
        verify_layer('F.Paste.gbr', top_pads)
        verify_layer('B.Paste.gbr', bottom_pads)
        assert read('F.SilkS.gbr')
        holes = read('PTH.drl', ExcellonFile)
        assert len(holes) == 1 and holes[0].plated and holes[0].tool.diameter == 0.4
        assert mm_point((holes[0].x, holes[0].y), holes[0].unit) == via[0]
        assert {stroke_geometry(item) for item in read('Edge.Cuts.gbr')} == {
            segment(start, end, 0.05) for start, end in (((0, 0), (50, 0)), ((50, 0), (50, 35)),
                                                       ((50, 35), (0, 35)), ((0, 35), (0, 0)))}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Verify translated RC module copper, mask, paste and plated drill.')
    parser.add_argument('archive', type=Path)
    verify(parser.parse_args().archive)
    print('CAM: top and bottom copper, 6 trace segments, bottom test point, mask/paste, plated via, silkscreen and the target board outline verified.')
