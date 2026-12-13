import argparse
from math import dist
from pathlib import Path
from zipfile import ZipFile

from gerbonara import ExcellonFile, GerberFile
from gerbonara.graphic_objects import Flash, Line
from shapely import union_all
from shapely.geometry import LineString

from gencircuit import storage
from tests.verify_library_gerber import flash_geometry, loop_segments, mm_point, segment, stroke_geometry


def verify(project_path, archive_path):
    document, _ = storage.load(project_path)
    copper = document['pcb']['tracks']
    lengths = {'DATA_P': 0.0, 'DATA_N': 0.0}
    pads = {'F': [((8, height), 'rect', (1.4, 1.1), 0) for height in (17, 25)],
            'B': [((42, height), 'rect', (1.4, 1.1), 0) for height in (17, 25)]}
    pads['F'].append(((24, 8), 'circle', (1.8, 1.8), 0))
    via_centers = {(32, 21.625), (32, 20.375)}
    via_flashes = [(position, 'circle', (.8, .8), 0) for position in via_centers]

    def to_cam(position):
        return position[0], round(35 - position[1], 6)

    with ZipFile(archive_path) as archive:
        def objects(filename, reader=GerberFile):
            return reader.from_string(archive.read(filename).decode('ascii'), filename=filename).objects

        for face, expected_pads in pads.items():
            layer = face + '.Cu'
            physical = objects(layer + '.gbr')
            assert {flash_geometry(item) for item in physical if isinstance(item, Flash)} == set(expected_pads + via_flashes), layer
            expected = {segment(to_cam(start), to_cam(end), .38): track['net'] for track in copper if track['layer'] == layer
                        for start, end in zip(track['points'], track['points'][1:])}
            actual = [stroke_geometry(item) for item in physical if isinstance(item, Line)]
            assert len(actual) == len(expected) and set(actual) == expected.keys(), layer
            by_net = {net: [] for net in lengths}
            for start, end, width in actual:
                net = expected[start, end, width]
                lengths[net] += dist(start, end)
                by_net[net].append(LineString((start, end)))
            first, second = map(union_all, by_net.values())
            assert abs(first.distance(second) - .38 - .45) < .000003, layer
            assert len(actual) > 50 if face == 'F' else len(actual) == 6
            assert {flash_geometry(item) for item in objects(f'{face}.Paste.gbr')} == set(expected_pads), face
            masks = {(at, shape, tuple(round(value + .1, 6) for value in size), hole) for at, shape, size, hole in expected_pads}
            assert {flash_geometry(item) for item in objects(f'{face}.Mask.gbr')} == masks, face
        holes = objects('PTH.drl', ExcellonFile)
        assert len(holes) == 2 and all(hole.plated and abs(hole.tool.diameter - .35) < 1e-9 for hole in holes), holes
        assert {mm_point((hole.x, hole.y), hole.unit) for hole in holes} == via_centers, holes
        outline = loop_segments(((0, 0), (50, 0), (50, 35), (0, 35)), .05)
        assert {stroke_geometry(item) for item in objects('Edge.Cuts.gbr')} == set(outline)
    assert abs(lengths['DATA_P'] - lengths['DATA_N']) < .0001, lengths
    assert all(abs(value - 41.144) < .001 for value in lengths.values()), lengths
    return lengths


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Verify generated paired fanouts, tuned copper centerlines, mask, paste and via drills.')
    parser.add_argument('project', type=Path)
    parser.add_argument('archive', type=Path)
    args = parser.parse_args()
    lengths = verify(args.project, args.archive)
    print(f'CAM: {lengths["DATA_P"]:.6f}/{lengths["DATA_N"]:.6f} mm, 0.38 mm tracks, 0.45 mm pair gap, two plated vias, mask, paste and outline verified.')
