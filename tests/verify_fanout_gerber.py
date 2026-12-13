import argparse
from pathlib import Path
from zipfile import ZipFile

from gerbonara import ExcellonFile, GerberFile
from gerbonara.graphic_objects import Flash, Line

from tests.verify_library_gerber import flash_geometry, loop_segments, mm_point, segment, stroke_geometry


def verify(path):
    rows = (17, 25)
    centers = {face: {(column, row) for row in rows} for face, column in (('F', 9.300003), ('B', 40.699997))}
    pads = {face: {((column, row), 'rect', (1.4, 1.1), 0) for row in rows} for face, column in (('F', 8), ('B', 42))}
    pads['F'].add(((24, 8), 'circle', (1.8, 1.8), 0))
    lands = {face: {(at, 'circle', (.8, .8), 0) for at in locations} for face, locations in centers.items()}
    tracks = {name: {segment((start, row), (end, row), .36) for row in rows}
              for name, start, end in (('F', 8, 9.300003), ('In1', 9.300003, 40.699997), ('B', 40.699997, 42))}

    with ZipFile(path) as archive:
        def items(name, reader=GerberFile):
            return reader.from_string(archive.read(name).decode('ascii'), filename=name).objects

        for layer, features in (('F', pads['F'] | lands['F']), ('In1', lands['F'] | lands['B']),
                                ('In2', lands['B']), ('B', pads['B'] | lands['B'])):
            copper = items(layer + '.Cu.gbr')
            assert {flash_geometry(obj) for obj in copper if isinstance(obj, Flash)} == features, layer
            widths = [stroke_geometry(obj) for obj in copper if isinstance(obj, Line)]
            expected = tracks.get(layer, set())
            assert set(widths) == expected and len(widths) == len(expected), layer

        for face, filename in (('F', 'PTH-L01-L02.drl'), ('B', 'PTH-L02-L04.drl')):
            holes = items(filename, ExcellonFile)
            assert len(holes) == 2 and all(isinstance(obj, Flash) and obj.plated and obj.tool.diameter == .35 for obj in holes)
            assert {mm_point((obj.x, obj.y), obj.unit) for obj in holes} == centers[face]
            assert {flash_geometry(obj) for obj in items(face + '.Paste.gbr')} == pads[face]
        drill_files = {name for name in archive.namelist() if name.endswith('.drl')}
        assert drill_files == {'PTH-L01-L02.drl', 'PTH-L02-L04.drl'}
        outline = set(loop_segments(((0, 0), (50, 0), (50, 35), (0, 35)), .05))
        assert {stroke_geometry(obj) for obj in items('Edge.Cuts.gbr')} == outline


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Verify fanout Gerber copper, mask openings for paste, blind drill spans and outline.')
    parser.add_argument('gerber', type=Path)
    verify(parser.parse_args().gerber)
    print('CAM: four 0.35 mm plated blind holes, correct drill spans, four copper layers, paste and outline verified.')
