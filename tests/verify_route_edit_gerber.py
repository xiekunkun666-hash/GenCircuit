import argparse
from math import dist
from pathlib import Path
from zipfile import ZipFile

from gerbonara import ExcellonFile, GerberFile
from gerbonara.graphic_objects import Flash, Line
from shapely import union_all
from shapely.geometry import LineString, box

from gencircuit import storage
from tests.verify_library_gerber import flash_geometry, loop_segments, mm_point, segment, stroke_geometry


def verify(project_path, archive_path):
    document, _ = storage.load(project_path)
    traces = document['pcb']['tracks']
    via_centers = {(32, 21.625), (32, 20.375)}
    totals = dict.fromkeys(('DATA_P', 'DATA_N', 'GND'), 0.0)
    pads = {face: {((pad_x, height), 'rect', (1.4, 1.1), 0) for height in (17, 25)}
            for face, pad_x in (('F', 8), ('B', 42))}
    pads['F'].update({((24, 8), 'circle', (1.8, 1.8), 0), ((42, 8), 'circle', (1.8, 1.8), 0)})
    via_copper = {(at, 'circle', (.8, .8), 0) for at in via_centers}

    def cam(at):
        return at[0], round(35 - at[1], 6)

    with ZipFile(archive_path) as archive:
        def objects(name, reader=GerberFile):
            return reader.from_string(archive.read(name).decode('ascii'), filename=name).objects

        for face, contacts in pads.items():
            layer = face + '.Cu'
            copper = objects(layer + '.gbr')
            assert {flash_geometry(obj) for obj in copper if isinstance(obj, Flash)} == contacts | via_copper
            wanted = {segment(cam(first), cam(last), track['width']): track['net'] for track in traces if track['layer'] == layer
                      for first, last in zip(track['points'], track['points'][1:])}
            actual = [stroke_geometry(obj) for obj in copper if isinstance(obj, Line)]
            assert set(actual) == wanted.keys() and len(actual) == len(wanted), layer
            lines = {net: [] for net in totals}
            for first, last, width in actual:
                net = wanted[first, last, width]
                assert width == (.45 if net == 'GND' else .38)
                totals[net] += dist(first, last)
                lines[net].append(LineString((first, last)))
            positive, negative = (union_all(lines[net]) for net in ('DATA_P', 'DATA_N'))
            assert abs(positive.distance(negative) - .83) <= .000004, layer
            if face == 'F':
                assert positive.distance(box(17, 20, 20, 22)) > .19
                assert negative.distance(box(17, 20, 20, 22)) > .19
                assert union_all(lines['GND']).distance(box(29, 7, 34, 9)) > .225
            assert {flash_geometry(obj) for obj in objects(face + '.Paste.gbr')} == contacts
        drills = objects('PTH.drl', ExcellonFile)
        assert len(drills) == 2 and all(item.plated and abs(item.tool.diameter - .35) < .000001 for item in drills)
        assert {mm_point((item.x, item.y), item.unit) for item in drills} == via_centers
        outline = set(loop_segments(((0, 0), (50, 0), (50, 35), (0, 35)), .05))
        assert {stroke_geometry(obj) for obj in objects('Edge.Cuts.gbr')} == outline
    assert abs(totals['DATA_P'] - totals['DATA_N']) < .00001 and abs(totals['DATA_P'] - 39.747122) < .00001
    assert totals['GND'] > 18
    return totals


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Verify route editing and obstacle clearance in generated copper and drill files.')
    parser.add_argument('project', type=Path)
    parser.add_argument('gerber', type=Path)
    args = parser.parse_args()
    lengths = verify(args.project, args.gerber)
    print(f'CAM: matched pair {lengths["DATA_P"]:.6f}/{lengths["DATA_N"]:.6f} mm; GND {lengths["GND"]:.6f} mm; gap, pads, paste, drills and outline verified.')
