import argparse
import csv
from math import degrees
from pathlib import Path
from zipfile import ZipFile

from gerbonara import ExcellonFile, GerberFile
from gerbonara.graphic_objects import Arc, Flash, Line
from gerbonara.utils import MM

from tests.verify_library_gerber import flash_geometry, loop_segments, mm_point, stroke_geometry


FOOTPRINTS = {
    'D1': ((36, 25.75), (37.27, 25.75), (34.73, 25.75), 'Bottom', 0),
    'D2': ((2.5, 22.25), (1.23, 22.25), (3.77, 22.25), 'Top', 0),
    'D3': ((35.75, 20.25), (35.75, 18.98), (35.75, 21.52), 'Bottom', 270),
    'D4': ((24, 18.75), (22.73, 18.75), (25.27, 18.75), 'Top', 0),
    'R1': ((5, 26.5), (1.19, 26.5), (8.81, 26.5), 'Top', 0),
    'R2': ((27.75, 26.5), (23.94, 26.5), (31.56, 26.5), 'Top', 0),
    'R3': ((27.75, 23), (23.94, 23), (31.56, 23), 'Top', 0),
    'R4': ((15.75, 20.75), (11.94, 20.75), (19.56, 20.75), 'Top', 0),
}


def verify(archive, coordinates):
    pads = sorted(at for _, first, second, _, _ in FOOTPRINTS.values() for at in (first, second))
    assert len(set(pads)) == 16
    with ZipFile(archive) as bundle:
        for face in ('F', 'B'):
            for layer, diameter in (('Cu', 1.8), ('Mask', 1.9)):
                name = f'{face}.{layer}.gbr'
                parsed = GerberFile.from_string(bundle.read(name).decode('ascii'), filename=name)
                assert all(isinstance(item, Flash) and item.polarity_dark for item in parsed.objects), name
                assert sorted(flash_geometry(item) for item in parsed.objects) == [(at, 'circle', (diameter, diameter), 0) for at in pads], name
        drills = ExcellonFile.from_string(bundle.read('PTH.drl').decode('ascii'), filename='PTH.drl')
        assert len(drills.objects) == 16
        assert sorted((mm_point((hole.x, hole.y), hole.unit), round(hole.tool.equivalent_width(MM), 6), hole.plated)
                      for hole in drills.objects) == [(at, 0.8, True) for at in pads]
        edge = GerberFile.from_string(bundle.read('Edge.Cuts.gbr').decode('ascii'), filename='Edge.Cuts.gbr')
        lines = [item for item in edge.objects if isinstance(item, Line)]
        arcs = [item for item in edge.objects if isinstance(item, Arc)]
        assert sorted(stroke_geometry(item) for item in lines) == sorted(loop_segments(((0, 0), (45, 0), (45, 28), (0, 28)), 0.05))
        assert len(arcs) == 4 and all(mm_point(item.center, item.unit) == (9, 23) and round(degrees(item.sweep_angle()), 6) == 90 for item in arcs)
        assert {point for item in arcs for point in (mm_point(item.p1, item.unit), mm_point(item.p2, item.unit))} == {(7, 23), (11, 23), (9, 21), (9, 25)}

    with coordinates.open(newline='', encoding='utf-8-sig') as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 8
    assert {row['Designator'] for row in rows} == FOOTPRINTS.keys()
    for row in rows:
        center, pad, _, side, rotation = FOOTPRINTS[row['Designator']]
        assert (float(row['Mid X']), float(row['Mid Y'])) == center
        assert (float(row['Pad X']), float(row['Pad Y'])) == pad
        assert (row['Layer'], int(row['Rotation'])) == (side, rotation)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Verify the array-and-layout sample exported to Gerber and CPL.')
    parser.add_argument('archive', type=Path)
    parser.add_argument('coordinates', type=Path)
    args = parser.parse_args()
    verify(args.archive, args.coordinates)
    print('CAM verified: all 16 copper/mask flashes and plated holes, circular cutout, board outline, and eight CPL placements.')
