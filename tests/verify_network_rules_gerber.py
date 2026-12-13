import argparse
from pathlib import Path
from zipfile import ZipFile

from gerbonara import ExcellonFile, GerberFile
from gerbonara.graphic_objects import Flash, Line

from tests.verify_library_gerber import flash_geometry, loop_segments, mm_point, segment, stroke_geometry


def verify(path):
    with ZipFile(path) as archive:
        def objects(filename, reader=GerberFile):
            return reader.from_string(archive.read(filename).decode('ascii'), filename=filename).objects

        rows = (17, 25)
        probe = ((24, 8), 'circle', (1.8, 1.8), 0)
        top = [((8, height), 'rect', (1.4, 1.1), 0) for height in rows]
        bottom = [((42, height), 'rect', (1.4, 1.1), 0) for height in rows]
        vias = [((32, height), 'circle', (0.8, 0.8), 0) for height in rows]
        flashes = {'F.Cu.gbr': [*top, *vias, probe], 'B.Cu.gbr': [*bottom, *vias],
                   'F.Paste.gbr': [*top, probe], 'B.Paste.gbr': bottom}
        for side, pads in (('F', [*top, probe]), ('B', bottom)):
            flashes[f'{side}.Mask.gbr'] = [(at, shape, tuple(round(value + 0.1, 6) for value in size), hole)
                                          for at, shape, size, hole in pads]
        strokes = {'F.Cu.gbr': [segment((8, height), (32, height), 0.36) for height in rows],
                   'B.Cu.gbr': [segment((32, height), (42, height), 0.36) for height in rows],
                   'Edge.Cuts.gbr': loop_segments(((0, 0), (50, 0), (50, 35), (0, 35)), 0.05)}
        for filename in flashes.keys() | strokes.keys():
            layer = objects(filename)
            expected_pads, expected_lines = flashes.get(filename, []), strokes.get(filename, [])
            assert len(layer) == len(expected_pads) + len(expected_lines), filename
            assert {flash_geometry(item) for item in layer if isinstance(item, Flash)} == set(expected_pads), filename
            assert {stroke_geometry(item) for item in layer if isinstance(item, Line)} == set(expected_lines), filename
        holes = objects('PTH.drl', ExcellonFile)
        assert len(holes) == 2 and all(hole.plated and abs(hole.tool.diameter - 0.35) < 1e-9 for hole in holes), holes
        assert {mm_point((hole.x, hole.y), hole.unit) for hole in holes} == {(32, height) for height in rows}, holes


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Verify the dual-layer copper, mask, paste and via geometry of the network rules example.')
    parser.add_argument('archive', type=Path)
    verify(parser.parse_args().archive)
    print('CAM: four 0.36 mm traces, mirrored bottom SMD pads, two 0.8/0.35 mm plated vias, mask, paste and profile verified.')
