"""Verify the ZIP exported from examples/project-library.json with Gerbonara."""

import argparse
from math import degrees
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from gerbonara import ExcellonFile, GerberFile
from gerbonara.apertures import CircleAperture, ObroundAperture, RectangleAperture
from gerbonara.graphic_objects import Arc, Flash, Line, Region
from gerbonara.utils import MM
from shapely import union_all
from shapely.geometry import Point, Polygon, box


FILE_FUNCTIONS = {
    'F.Cu.gbr': ('Copper', 'L1', 'Top'),
    'B.Cu.gbr': ('Copper', 'L2', 'Bot'),
    'F.Mask.gbr': ('Soldermask', 'Top'),
    'B.Mask.gbr': ('Soldermask', 'Bot'),
    'F.Paste.gbr': ('Paste', 'Top'),
    'F.SilkS.gbr': ('Legend', 'Top'),
    'Edge.Cuts.gbr': ('Profile', 'NP'),
}
APERTURE_SHAPES = {CircleAperture: 'circle', ObroundAperture: 'oval', RectangleAperture: 'rect'}


def mm_point(point, unit):
    return tuple(round(MM(value, unit), 6) for value in point)


def flash_geometry(flash):
    aperture = flash.aperture
    shape = APERTURE_SHAPES.get(type(aperture), type(aperture).__name__)
    lower, upper = flash.bounding_box(MM)
    size = tuple(round(high - low, 6) for low, high in zip(lower, upper))
    aperture_hole = round(MM(getattr(aperture, 'hole_dia', None) or 0, aperture.unit), 6)
    return mm_point((flash.x, flash.y), flash.unit), shape, size, aperture_hole


def segment(start, end, width):
    return *sorted((start, end)), width


def stroke_geometry(stroke):
    aperture = stroke.aperture
    if not isinstance(aperture, CircleAperture) or aperture.hole_dia:
        raise ValueError(f'Expected a solid circular stroke, got {aperture!r}')
    return segment(mm_point(stroke.p1, stroke.unit), mm_point(stroke.p2, stroke.unit),
                   round(aperture.equivalent_width(MM), 6))


def loop_segments(vertices, width):
    return [segment(start, end, width) for start, end in zip(vertices, (*vertices[1:], vertices[0]))]


def verify(archive_path):
    signal_pad = ((8, 12.5), 'rect', (1.4, 2.8), 0)
    ground_pad = ((7.5, 7.5), 'oval', (2.0, 3.4), 0)
    test_pads = [((23, height), 'circle', (1.8, 1.8), 0) for height in (12.5, 6.5)]
    top_paste = [signal_pad, *test_pads]
    top_copper = [*top_paste, ground_pad]
    top_mask = [(at, shape, tuple(round(value + 0.1, 6) for value in size), hole)
                for at, shape, size, hole in top_copper]
    flashes = {'F.Cu.gbr': top_copper, 'B.Cu.gbr': [ground_pad],
               'F.Mask.gbr': top_mask, 'B.Mask.gbr': [((7.5, 7.5), 'oval', (2.1, 3.5), 0)],
               'F.Paste.gbr': top_paste}
    lines = {
        'F.Cu.gbr': [segment((8, 12.5), (23, 12.5), 0.35)],
        'F.SilkS.gbr': loop_segments(((9.5, 14.4), (9.5, 5.3), (6, 5.3), (6, 14.4)), 0.15),
        'Edge.Cuts.gbr': loop_segments(((0, 0), (32, 0), (32, 18), (0, 18)), 0.05),
    }
    silk_quadrants = ((10.65, 13.4), (10.3, 13.75), (9.95, 13.4), (10.3, 13.05))
    silk_arcs = [(stroke, (10.3, 13.4), 90) for stroke in loop_segments(silk_quadrants, 0.15)]

    failures = []

    def check(label, actual, expected):
        if actual != expected:
            failures.append(f'{label}: expected {expected!r}, got {actual!r}')

    with ZipFile(archive_path) as archive:
        check('Archive members', sorted(archive.namelist()), sorted([*FILE_FUNCTIONS, 'PTH.drl']))
        for name, file_function in FILE_FUNCTIONS.items():
            gerber = GerberFile.from_string(archive.read(name).decode('ascii'), filename=name)
            check(f'{name} function', gerber.file_attrs.get('.FileFunction'), file_function)
            check(f'{name} dark polarity', all(obj.polarity_dark for obj in gerber.objects), True)
            unexpected_types = sorted({type(obj).__name__ for obj in gerber.objects if not isinstance(obj, (Flash, Line, Arc, Region))})
            check(f'{name} unexpected feature types', unexpected_types, [])
            check(f'{name} pad flashes (center, shape, size, aperture hole, in mm)',
                  sorted(flash_geometry(obj) for obj in gerber.objects if isinstance(obj, Flash)), sorted(flashes.get(name, [])))
            check(f'{name} straight strokes (endpoints and width, in mm)',
                  sorted(stroke_geometry(obj) for obj in gerber.objects if isinstance(obj, Line)), sorted(lines.get(name, [])))
            check(f'{name} arcs (endpoints, width, center and sweep)',
                  sorted((stroke_geometry(obj), mm_point(obj.center, obj.unit), round(degrees(obj.sweep_angle()), 6))
                         for obj in gerber.objects if isinstance(obj, Arc)), sorted(silk_arcs if name == 'F.SilkS.gbr' else []))

            regions = [obj for obj in gerber.objects if isinstance(obj, Region)]
            if name != 'F.Cu.gbr':
                check(f'{name} filled regions', len(regions), 0)
                continue
            polygons = [Polygon([mm_point(point, region.unit) for point in region.outline]) for region in regions]
            if not regions or not all(polygon.is_valid and polygon.area > 0 for polygon in polygons):
                failures.append('F.Cu.gbr: expected valid positive polygons for the ground pour')
            else:
                expected_pour = box(5, 4, 25, 9.5).difference(Point(7.5, 7.5).buffer(0.5, quad_segs=64))
                discrepancy = union_all(polygons).symmetric_difference(expected_pour).area
                if discrepancy > 0.005:
                    failures.append(f'F.Cu.gbr ground pour: symmetric difference {discrepancy:.6f} mm² exceeds 0.005 mm²')

        drill = ExcellonFile.from_string(archive.read('PTH.drl').decode('ascii'), filename='PTH.drl')
        check('PTH.drl round holes, no slots', [type(obj).__name__ for obj in drill.objects], ['Flash'])
        check('PTH.drl holes (center in mm, diameter in mm, plated)',
              sorted((mm_point((hole.x, hole.y), hole.unit), round(hole.tool.equivalent_width(MM), 6), hole.plated)
                     for hole in drill.objects if isinstance(hole, Flash)), [((7.5, 7.5), 1.0, True)])

    if failures:
        raise ValueError('\n'.join(failures))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path, help='Gerber ZIP exported from the applied example batch')
    args = parser.parse_args()
    try:
        verify(args.archive)
    except (BadZipFile, KeyError, OSError, SyntaxError, ValueError) as error:
        parser.exit(1, f'CAM verification failed:\n{error}\n')
    print('CAM verified: copper, ground pour, mask, paste, silk, profile and plated drill.')


if __name__ == '__main__':
    main()
