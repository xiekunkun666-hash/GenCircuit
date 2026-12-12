import json
from pathlib import Path
import subprocess
import sys
import zipfile

from gerbonara import ExcellonFile, GerberFile
from gerbonara.graphic_objects import Arc, Flash, Region
from shapely import set_precision, union_all
from shapely.geometry import Point, Polygon

from gencircuit import profile, storage
from gencircuit.pours import GRID


def verify(project_path, archive_path):
    project = storage.load(project_path)[0]
    layout = project['pcb']
    left, _, _, bottom = profile.bounds(layout['outline'])
    reports = json.loads(subprocess.check_output([sys.executable, '-m', 'gencircuit', 'pours', str(project_path), '--geometry']))['pours']
    parsed = {}
    with zipfile.ZipFile(archive_path) as manufacturing:
        for filename in ('F.Cu.gbr', 'In1.Cu.gbr', 'In2.Cu.gbr', 'B.Cu.gbr'):
            shapes = GerberFile.from_string(manufacturing.read(filename).decode('ascii'), filename=filename).objects
            regions = [shape for shape in shapes if isinstance(shape, Region)]
            pieces = [Polygon([(round(left + pos_x, 6), round(bottom - pos_y, 6)) for pos_x, pos_y in region.outline])
                      for region in regions]
            assert all(region.polarity_dark and region.outline[0] == region.outline[-1] for region in regions)
            assert all(piece.is_valid and piece.area > 0 for piece in pieces)
            actual = union_all(pieces, grid_size=GRID)
            expected = union_all([set_precision(Polygon(polygon['outer'], polygon['holes']), GRID)
                                  for item in reports if item['layer'] + '.gbr' == filename for polygon in item['polygons']])
            discrepancy = actual.symmetric_difference(expected).area
            assert discrepancy < 1e-8, (filename, discrepancy)
            parsed[filename] = actual
            print(f'{filename}: {len(regions)} positive regions, {actual.area:.6f} mm^2, {sum(isinstance(shape, Flash) for shape in shapes)} flashes')
        cuts = GerberFile.from_string(manufacturing.read('Edge.Cuts.gbr').decode('ascii'), filename='Edge.Cuts.gbr')
        assert sum(isinstance(shape, Arc) for shape in cuts.objects) == 4
        drill_name = 'PTH-L01-L02.drl'
        drills = ExcellonFile.from_string(manufacturing.read(drill_name).decode('ascii'), filename=drill_name)
        assert [(hole.x, hole.y) for hole in drills.objects] == [(6.0, 8.0), (30.0, 8.0)]
    top, inner = parsed['F.Cu.gbr'], parsed['In1.Cu.gbr']
    assert not top.covers(Point(26, 17)) and inner.covers(Point(26, 17))
    assert top.distance(Point(19, 8)) >= 1.75
    assert top.covers(Point(11.05, 5)) and not top.covers(Point(10.74, 5.74))
    styles = {zone['id']: zone['fill_style'] for zone in reports}
    if styles['TopGround'] == 'grid45':
        assert top.covers(Point(16, 16)) and not top.covers(Point(16, 17))
    if styles['InnerGround'] == 'grid90':
        assert inner.covers(Point(26, 17)) and not inner.covers(Point(25, 17))
    print('CAM: fill geometry, thermal gap and spoke, keepout, cutout arcs, via drill positions verified.')


if __name__ == '__main__':
    verify(*(Path(argument) for argument in sys.argv[1:]))
