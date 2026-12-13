from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from shapely.affinity import rotate, scale, translate
from shapely.geometry import Point, Polygon

from gencircuit import board, fabrication, fragments, library, pad_outline, preview, profile, project, storage

EXAMPLE = Path(__file__).resolve().parents[1] / 'examples' / 'pcb-shaped-pads.json'
NOTCH = [[-3, -2], [3, -2], [3, 2], [1, 2], [1, 0.5], [-1, 0.5], [-1, 2], [-3, 2]]


def sample():
    return project.apply(project.blank(), json.loads(EXAMPLE.read_text(encoding='utf-8'))['ops'])


class ShapedPadTests(unittest.TestCase):
    def test_drill_containment_and_concave_center_validation(self):
        record = {'number': '1', 'at': [1, 1], 'shape': 'polygon', 'outline': NOTCH}
        self.assertEqual(library.validate_pad(record)['size'], [6, 4])
        self.assertEqual(library.validate_pad({**record, 'outline': [*NOTCH, NOTCH[0]], 'drill': 0.6, 'slot': 2.1})['outline'], NOTCH)
        for change in ({'drill': 1.2}, {'drill': 0.5, 'slot': 5.99}, {'corner': 10}, {'shape': 'rect'},
                       {'outline': [[-2, -2], [2, 2], [-2, 2], [2, -2]]}, {'outline': [[2, 2], [4, 2], [4, 4]]},
                       {'outline': [*NOTCH, NOTCH[1]]}, {'outline': [[-1, -1], [1, -1], [1, 0], [0, 0]]}):
            with self.subTest(change=change), self.assertRaises(project.ProjectError):
                library.validate_pad({**record, **change})
        open_center = [[0, 0], [6, 0], [6, 6], [4, 6], [4, 1], [2, 1], [2, 6], [0, 6]]
        placed = pad_outline.centered(open_center)
        self.assertTrue(Polygon(open_center).contains(Point(placed['at'])))
        pad = library.make_pad(library.validate_pad({**placed, 'number': '1'}))
        self.assertEqual(board.pad_shape(pad.at, pad).core.symmetric_difference(Polygon(open_center)).area, 0)

    def test_exact_concavity_is_used_for_hit_route_pour_clearance_and_keepout(self):
        document = sample()
        layout = document['pcb']
        catalog = library.Catalog(document['library'])
        raw = layout['pads'][0]
        pad = library.make_pad(raw)
        self.assertEqual(project.check(document, 'all'), {'schematic': [], 'pcb': []})
        self.assertAlmostEqual(board.pad_shape(pad.at, pad).core.area, 21)
        self.assertTrue(board.hit_pad((12, 10.1), pad.at, pad, 0))
        self.assertFalse(board.hit_pad((12, 11.55), pad.at, pad, 0.2))
        self.assertEqual(board.nets_at(layout, (12, 10.1), ('F.Cu',), catalog), {'DATA'})
        self.assertEqual(board.nets_at(layout, (12, 11.55), ('F.Cu',), catalog), set())
        updated = project.apply(document, [
            {'op': 'pcb.net.add', 'name': 'GND'},
            {'op': 'pad.add', 'id': 'InNotch', 'net': 'GND', 'at': [12, 11.55], 'size': [0.5, 0.5], 'drill': 0},
            {'op': 'pour.add', 'id': 'Ground', 'net': 'GND', 'shape': profile.rectangle([5, 4, 19, 17])},
            {'op': 'keepout.add', 'id': 'Notch', 'shape': profile.rectangle([11.5, 11.9, 12.5, 12.3]), 'blocks': ['pad']},
        ])
        self.assertEqual(project.check(updated, 'all')['pcb'], [])
        island = board.fill_pours(updated['pcb'], catalog=catalog)['Ground'][0]
        self.assertTrue(island.polygon.covers(Point(12, 11.55)))
        self.assertFalse(island.polygon.covers(Point(12, 10.1)))
        checked = project.apply(updated, [
            {'op': 'pad.update', 'id': 'InNotch', 'at': [12.86, 11.55]},
            {'op': 'keepout.add', 'id': 'Shoulder', 'shape': profile.rectangle([9.1, 11.2, 9.5, 11.8]), 'blocks': ['pad']},
        ])
        self.assertTrue({'short', 'keepout-pad'} <= {issue['code'] for issue in project.check(checked, 'pcb')['pcb']})

    def test_flip_and_array_preserve_world_geometry_and_layers(self):
        document = sample()
        layout = document['pcb']
        catalog = library.Catalog(document['library'])
        placed = board.pad_targets(layout, catalog)['TP1', '1']
        at, pad, net = placed
        template = catalog.footprints['KeyedLand'].pads[0]
        expected = translate(rotate(scale(Polygon(template.outline), xfact=-1, origin=(0, 0)), 65, (0, 0)), 37.5, 22)
        self.assertEqual((at, pad.layers, net), ((37.5, 22), ('B.Cu',), 'CHASSIS'))
        self.assertLess(board.pad_shape(at, pad).core.symmetric_difference(expected).area, 1e-9)
        flipped = project.apply(document, [{'op': 'pcb.flip', 'kind': 'pad', 'id': 'Slotted'}])
        before = library.make_pad(layout['pads'][2])
        after = library.make_pad(flipped['pcb']['pads'][2])
        self.assertEqual(after.rotation, 330)
        self.assertLess(board.pad_shape(after.at, after).core.symmetric_difference(
            scale(board.pad_shape(before.at, before).core, xfact=-1, origin=before.at)).area, 1e-9)
        replicated = project.apply(document, [{'op': 'selection.array', 'view': 'pcb', 'objects': [['pad', 'Slotted']],
                                              'pattern': {'type': 'rect', 'rows': 2, 'columns': 1, 'pitch_x': 11, 'pitch_y': 11, 'rotation': 90}}])
        replica = replicated['pcb']['pads'][-1]
        self.assertEqual((replica['at'], replica['rotation'], replica['outline'], replica['slot']), ([30, 24], 120, NOTCH, 2.1))

    def test_clipboard_and_locked_outline_update(self):
        source = sample()
        document = project.apply(source, [{'op': 'library.footprint.add', 'id': 'CopyTarget', 'name': '复制目标'},
                                          {'op': 'pad.update', 'id': 'TopKey', 'locked': True}])
        shape = deepcopy(NOTCH)
        shape[0] = [-4, -2]
        with self.assertRaisesRegex(project.ProjectError, '锁定'):
            project.apply(document, [{'op': 'pad.update', 'id': 'TopKey', 'outline': shape}])
        document = project.apply(document, [{'op': 'pad.update', 'id': 'TopKey', 'outline': shape, 'locked': False}])
        copied = fragments.capture(document, 'pcb', [('pad', 'TopKey')])
        document = project.apply(document, [{'op': 'selection.paste', 'view': 'footprint', 'entry': 'CopyTarget',
                                             'fragment': copied, 'offset': [-12, -10]}])
        item = document['library']['footprint'][-1]['pads'][0]
        self.assertEqual((item['at'], item['outline'], item['size'], item['paste']), ([0, 0], shape, [7, 4], -0.1))
        self.assertNotIn('net', item)
        copied = fragments.capture(document, 'footprint', [('pads', '1')], entry_id='CopyTarget')
        document = project.apply(document, [{'op': 'selection.paste', 'view': 'pcb', 'fragment': copied, 'offset': [22, 24]}])
        item = document['pcb']['pads'][-1]
        self.assertEqual((item['at'], item['outline'], item['net']), ([22, 24], shape, None))

    def test_openings_split_on_shrink_and_preview_sees_four_real_layers(self):
        document = sample()
        layout = document['pcb']
        catalog = library.Catalog(document['library'])
        model = preview.make_board(layout, catalog)
        self.assertEqual(len(model.inner_copper), 2)
        for area in model.inner_copper:
            self.assertFalse(area.covers(Point(30, 13)))
            self.assertTrue(area.covers(Point(30, 12)))
        top, bottom = model.surfaces
        self.assertFalse(top.copper.covers(Point(12, 11.55)))
        self.assertTrue(top.opening.covers(Point(12, 10.6)))
        self.assertFalse(top.pads.covers(Point(12, 10.6)))
        self.assertTrue(bottom.pads.covers(Point(37.5, 22)))
        narrow = library.make_pad(layout['pads'][-1])
        openings = list(fabrication.shaped_openings(narrow.at, narrow, 'paste'))
        self.assertEqual(len(openings), 2)
        self.assertFalse(any(opening.covers(Point(narrow.at)) for opening in openings))

    def test_format_13_reload_and_cli_case(self):
        legacy = project.apply(project.blank(), [{'op': 'pad.add', 'at': [10, 10], 'rotation': 20, 'locked': True},
                                                  {'op': 'testpoint.add', 'at': [17, 10]}])
        def run(*args):
            result = subprocess.run([sys.executable, '-m', 'gencircuit', *map(str, args)], capture_output=True, encoding='utf-8', timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            return json.loads(result.stdout)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'legacy.gcp'
            previous = deepcopy(legacy)
            del previous['schematic']['sheets'][0]['tables']
            del previous['schematic']['sheets'][0]['shorts']
            original = json.dumps({**previous, 'format': 13}).encode()
            path.write_bytes(original)
            self.assertEqual(storage.load(path)[0], legacy)
            self.assertEqual(path.read_bytes(), original)
            schema = run('schema')
            self.assertEqual((schema['format'], schema['shaped_pad']['shape']), (project.FORMAT, 'polygon'))
            path = Path(directory) / 'shaped.gcp'
            run('new', path)
            run('apply', path, '--ops', EXAMPLE)
            self.assertEqual(run('check', path, '--strict')['errors'], 0)
            self.assertEqual(run('copy', path, '--view', 'pcb', '--object', 'pad:TopKey')['objects']['pad'][0]['outline'], NOTCH)
            footprint = next(row for row in run('library', path)['footprints'] if row['id'] == 'KeyedLand')
            self.assertEqual((footprint['pads'][0]['shape'], len(footprint['pads'][0]['outline'])), ('polygon', 6))
            run('export', path, '--format', 'gerber', '--out', path.with_suffix('.zip'))


if __name__ == '__main__':
    unittest.main()
