import argparse
from pathlib import Path
from zipfile import ZipFile

from gerbonara import GerberFile
from gerbonara.graphic_objects import Flash, Line

from tests.verify_library_gerber import flash_geometry, loop_segments, segment, stroke_geometry


def verify(target):
    with ZipFile(target) as archive:
        def layer(name):
            return GerberFile.from_string(archive.read(name).decode('ascii'), filename=name)

        copper = layer('F.Cu.gbr')
        assert copper.file_attrs['.FileFunction'] == ('Copper', 'L1', 'Top')
        assert sorted(stroke_geometry(obj) for obj in copper.objects if isinstance(obj, Line)) == [
            segment((7, 23), (15.2, 23), 0.3), segment((25, 11), (33.2, 11), 0.3)]
        expected_pads = {((pos_x, pos_y), 'circle', (size, size), 0) for pos_x, pos_y, size in
                         ((7, 23, 1.8), (25, 11, 1.8), (15.2, 23, 0.95), (16.8, 23, 0.95),
                          (33.2, 11, 0.95), (34.8, 11, 0.95))}
        assert {flash_geometry(obj) for obj in copper.objects if isinstance(obj, Flash)} == expected_pads
        assert not layer('B.Cu.gbr').objects
        outline = layer('Edge.Cuts.gbr')
        assert sorted(stroke_geometry(obj) for obj in outline.objects) == sorted(loop_segments(((0, 0), (50, 0), (50, 35), (0, 35)), 0.05))
        assert {flash_geometry(obj) for obj in layer('F.Paste.gbr').objects} == expected_pads


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Independently verify Gerber from examples/bus-hierarchy.json')
    parser.add_argument('archive', type=Path)
    verify(parser.parse_args().archive)
    print('CAM verified: separate bus-member copper strokes, six top pads and paste openings, empty bottom and 50 x 35 mm outline.')
