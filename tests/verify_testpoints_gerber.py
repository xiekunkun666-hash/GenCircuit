import argparse
from pathlib import Path
from zipfile import ZipFile

from gerbonara import ExcellonFile, GerberFile
from gerbonara.graphic_objects import Flash

from tests.verify_library_gerber import flash_geometry, mm_point


def flash(at, diameter):
    return at, 'circle', (diameter, diameter), 0


def verify(path):
    with ZipFile(path) as archive:
        def flashes(name):
            gerber = GerberFile.from_string(archive.read(name).decode('ascii'), filename=name)
            return {flash_geometry(item) for item in gerber.objects if isinstance(item, Flash)}

        through = (24, 7)
        front = {(6, 31): 0.8, (24, 31): 0.61, through: 1.2}
        back = {(6, 15): 0.85, (24, 15): 0.85, through: 1.2}
        assert flashes('F.Cu.gbr') == {flash(at, diameter) for at, diameter in front.items()}
        assert flashes('B.Cu.gbr') == {flash(at, diameter) for at, diameter in back.items()}
        for inside_layer in ('In1.Cu.gbr', 'In2.Cu.gbr'):
            assert flashes(inside_layer) == {flash(through, 1.2)}
        assert flashes('F.Mask.gbr') == {flash(at, round(diameter + 0.1, 6)) for at, diameter in front.items()}
        assert flashes('B.Mask.gbr') == {flash((6, 15), 1.07), flash((24, 15), 1.07), flash(through, 1.3)}
        assert 'F.Paste.gbr' not in archive.namelist()
        assert flashes('B.Paste.gbr') == {flash((6, 15), 0.65), flash((24, 15), 0.65)}
        drill = ExcellonFile.from_string(archive.read('PTH.drl').decode('ascii'), filename='PTH.drl')
        hole, = drill.objects
        assert isinstance(hole, Flash) and hole.plated and mm_point((hole.x, hole.y), hole.unit) == through
        assert abs(hole.tool.diameter - 0.4) < 1e-6


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('archive', type=Path)
    verify(parser.parse_args().archive)
    print('CAM verified: four copper layers, per-face test pad and mask openings, only explicit paste, plated round hole.')
