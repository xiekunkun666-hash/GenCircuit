import argparse
from pathlib import Path
from zipfile import ZipFile

from gerbonara import GerberFile
from gerbonara.graphic_objects import Flash, Line

from tests.verify_library_gerber import flash_geometry, stroke_geometry


def verify(path):
    with ZipFile(path) as archive:
        expected = {
            'F.Cu.gbr': ({(8, 25), (42, 25), (8, 21), (42, 21), (16, 5), (22, 5), (28, 5), (34, 5)},
                         {((8, 25), (42, 25), 0.26), ((8, 21), (42, 21), 0.26)}),
            'B.Cu.gbr': ({(8, 11), (42, 11)}, {((8, 11), (42, 11), 0.26)}),
        }
        for filename, (centers, traces) in expected.items():
            layer = GerberFile.from_string(archive.read(filename).decode('ascii'), filename=filename)
            pads = [flash_geometry(item) for item in layer.objects if isinstance(item, Flash)]
            assert len(pads) == len(centers) and {pad[0] for pad in pads} == centers, (filename, pads)
            assert all(pad[1:] == ('circle', (1.8, 1.8), 0) for pad in pads), (filename, pads)
            tracks = [stroke_geometry(item) for item in layer.objects if isinstance(item, Line)]
            assert len(tracks) == len(traces) and set(tracks) == traces, (filename, tracks)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('archive', type=Path)
    verify(parser.parse_args().archive)
    print('CAM verified: 10 copper pads, 2 top-side differential traces and 1 bottom-side supply trace, each 0.26 mm wide.')
