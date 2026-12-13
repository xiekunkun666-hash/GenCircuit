import argparse
from pathlib import Path
from zipfile import ZipFile

from gerbonara import GerberFile
from gerbonara.graphic_objects import Flash, Line

from tests.verify_library_gerber import flash_geometry, stroke_geometry


def verify(path):
    with ZipFile(path) as archive:
        def layer(filename):
            return GerberFile.from_string(archive.read(filename).decode('ascii'), filename=filename).objects

        pads = {(7, 10): 1.8, (17.2, 10): 0.95, (18.8, 10): 0.95, (29, 10): 1.8}
        copper = layer('F.Cu.gbr')
        flashes = [flash_geometry(item) for item in copper if isinstance(item, Flash)]
        assert len(flashes) == len(pads) and set(flashes) == {(at, 'circle', (diameter, diameter), 0) for at, diameter in pads.items()}, flashes
        tracks = [stroke_geometry(item) for item in copper if isinstance(item, Line)]
        assert len(tracks) == 2 and set(tracks) == {((7, 10), (17.2, 10), 0.28), ((18.8, 10), (29, 10), 0.28)}, tracks
        assert not layer('B.Cu.gbr')
        openings = [flash_geometry(item) for item in layer('F.Mask.gbr') if isinstance(item, Flash)]
        assert len(openings) == len(pads) and set(openings) == {
            (at, 'circle', (round(diameter + 0.1, 6),) * 2, 0) for at, diameter in pads.items()}, openings
        assert not any(name.endswith('.drl') for name in archive.namelist())


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('archive', type=Path)
    verify(parser.parse_args().archive)
    print('CAM verified: both probe pads and mask openings, two 0.28 mm traces, and no copper for the masked spare resistor.')
