from copy import deepcopy
from itertools import combinations
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from gencircuit import arraying, board, library, profile, project, region_layout, schematic, storage
from gencircuit.demo import led_demo


def array_op(objects, **pattern):
    return {'op': 'selection.array', 'objects': objects, 'pattern': pattern}


def region_op(**fields):
    return {'op': 'pcb.place_region', 'refs': ['R1', 'D1'], 'bounds': [0, 0, 43, 24], 'spacing': 1.25, 'grid': 0.25, **fields}


def placements(document):
    return {place['ref']: place for place in document['pcb']['placements']}


def crowded_board():
    return project.apply(led_demo(), [
        {'op': 'pcb.place', 'ref': 'J1', 'at': [14, 3.5]},
        {'op': 'pcb.place', 'ref': 'D1', 'rotation': 90, 'side': 'bottom'},
        {'op': 'cutout.add', 'shape': {'type': 'circle', 'center': [21, 3.5], 'radius': 2.5}},
        {'op': 'keepout.add', 'layers': ['F.Cu'], 'blocks': ['placement'], 'shape': profile.rectangle([1, 0.5, 10, 7])},
    ])


class ArrayAndRegionTests(unittest.TestCase):
    def test_array_numbering_and_rotated_schematic_connections(self):
        document = project.apply(project.blank(), [
            {'op': 'part.add', 'symbol': 'resistor', 'at': [0, 0]},
            {'op': 'part.add', 'symbol': 'resistor', 'at': [200, 0]},
            {'op': 'wire.add', 'points': [{'pin': ['R1', '2']}, {'pin': ['R2', '1']}]},
        ])
        for order, sites in (('rows', [[500, 0], [0, 300], [500, 300]]), ('columns', [[0, 300], [500, 0], [500, 300]])):
            with self.subTest(order=order):
                operation = array_op([['part', 'R1'], ['part', 'R2'], ['wire', 'W1']], type='rect',
                                     rows=2, columns=2, pitch_x=500, pitch_y=300, rotation=90, order=order)
                after = project.apply(document, [operation])
                original, sheet = (item['schematic']['sheets'][0] for item in (document, after))
                self.assertEqual(sheet['parts'][:2], original['parts'])
                self.assertEqual(sheet['wires'][0], original['wires'][0])
                self.assertEqual([part['at'] for part in sheet['parts'][2::2]], sites)
                self.assertEqual([part['at'] for part in sheet['parts'][3::2]], [[at_x, at_y + 200] for at_x, at_y in sites])
                self.assertTrue(all(part['rotation'] == 90 for part in sheet['parts'][2:]))
                self.assertEqual([wire['points'] for wire in sheet['wires'][1:]],
                                 [[{'pin': [f'R{pin}', '2']}, {'pin': [f'R{pin + 1}', '1']}] for pin in (3, 5, 7)])
                self.assertEqual(len(schematic.analyze(after['schematic'])[0]), 4)

    def test_pcb_circle_links_new_references_and_preserves_original_netlist(self):
        document = project.apply(led_demo(), [{'op': 'pcb.place', 'ref': 'D1', 'side': 'bottom'}])
        operation = dict(array_op([['placement', 'D1']], type='circle', count=4, center=[35, 17.73],
                                  direction='counterclockwise', follow=True, rotation=90), view='pcb')
        after = project.apply(document, [operation])
        copies = {key: row for key, row in placements(after).items() if key not in placements(document)}
        self.assertEqual(list(copies), ['D2', 'D3', 'D4'])
        self.assertEqual([row['at'] for row in copies.values()], [[29, 17.73], [35, 23.73], [41, 17.73]])
        self.assertEqual([row['rotation'] for row in copies.values()], [180, 90, 0])
        self.assertEqual({row['side'] for row in copies.values()}, {'bottom'})
        page = after['schematic']['sheets'][-1]
        self.assertEqual([part['ref'] for part in page['parts']], list(copies))
        self.assertEqual(page['wires'], [])
        self.assertEqual(after['pcb']['nets'], document['pcb']['nets'])
        self.assertEqual(project.apply(after, [{'op': 'pcb.sync'}])['pcb'], after['pcb'])

    def test_array_rejects_invalid_patterns_and_blocked_copies(self):
        original = led_demo()
        before = deepcopy(original)
        rect = dict(type='rect', rows=2, columns=2, pitch_x=200, pitch_y=100)
        circle = dict(type='circle', count=4, center=[0, 0])
        for pattern in ({**rect, 'rows': 0}, {**rect, 'pitch_y': 0}, {**rect, 'rows': 144}, {**rect, 'rotation': 45},
                        {**circle, 'center': [-30, -50]}, {**circle, 'angle_step': 180}, {**circle, 'count': 5, 'follow': True}):
            with self.subTest(pattern=pattern), self.assertRaises(project.ProjectError):
                project.apply(original, [array_op([['part', 'R1']], **pattern)])
        with self.assertRaisesRegex(project.ProjectError, '带网铜对象'):
            project.apply(original, [dict(array_op([['placement', 'D1'], ['track', 'T1']], **rect), view='pcb')])
        blocked = project.apply(original, [
            {'op': 'keepout.add', 'shape': profile.rectangle([32, 18, 38, 23]), 'blocks': ['placement']},
        ])
        with self.assertRaisesRegex(project.ProjectError, '禁止放置元件'):
            project.apply(blocked, [dict(array_op([['placement', 'D1']], **{**rect, 'columns': 1, 'pitch_y': 9}), view='pcb')])
        self.assertEqual(original, before)

    def test_region_honors_board_geometry_obstacles_spacing_and_fixed_properties(self):
        original = crowded_board()
        for limits, outline in (([0, 0, 43, 9], None), ([-5, -7, 45, 25], {'type': 'circle', 'center': [22, 14], 'radius': 22})):
            with self.subTest(outline=outline):
                source = project.apply(original, [{'op': 'pcb.outline', 'outline': outline}]) if outline else original
                operation = region_op(bounds=limits)
                result = project.apply(source, [operation])
                self.assertEqual(result, project.apply(source, [{**operation, 'refs': ['D1', 'R1']}]))
                self.assertEqual(result['schematic'], source['schematic'])
                self.assertEqual({key: value for key, value in result['pcb'].items() if key != 'placements'},
                                 {key: value for key, value in source['pcb'].items() if key != 'placements'})
                outer = profile.Boundary(result['pcb']['outline'])
                holes = [profile.Boundary(hole['shape']) for hole in result['pcb']['cutouts']]
                zones = board.Keepouts(result['pcb'])
                after, before = placements(result), placements(source)
                self.assertEqual(after['J1'], before['J1'])
                for ref in operation['refs']:
                    place = after[ref]
                    self.assertEqual({**place, 'at': before[ref]['at']}, before[ref])
                    self.assertNotEqual(place['at'], before[ref]['at'])
                    self.assertTrue(all(round(axis / 0.25) == axis / 0.25 for axis in place['at']))
                    left, top, right, bottom = board.footprint_bounds(place)
                    self.assertTrue(limits[0] <= left < right <= limits[2] and limits[1] <= top < bottom <= limits[3])
                    padded = profile.Boundary(profile.rectangle(region_layout.grow((left, top, right, bottom), 0.24999)))
                    self.assertTrue(outer.encloses(padded))
                    self.assertFalse(any(hole.overlaps(padded) for hole in holes))
                    self.assertFalse(zones.placement(place, board.copper_layers(result['pcb'])))
                for first, second in combinations(map(board.footprint_bounds, after.values()), 2):
                    self.assertGreaterEqual(max(second[0] - first[2], first[0] - second[2], second[1] - first[3], first[1] - second[3]), 1.25 - 1e-6)
                self.assertEqual(region_layout.plan(source['pcb'], operation, library.BUILTIN), {ref: after[ref]['at'] for ref in operation['refs']})

    def test_invalid_region_is_atomic(self):
        original = crowded_board()
        before = deepcopy(original)
        for fields in ({'refs': ['R1', 'R1']}, {'refs': ['R1', 'missing']}, {'refs': ['D1']},
                       {'bounds': [14, 3, 15, 4]}, {'bounds': [4, 3, 3, 4]}, {'bounds': [100, 100, 101, 110]},
                       {'spacing': 0.1}, {'spacing': float('nan')}, {'grid': 0}):
            with self.subTest(fields=fields), self.assertRaises(project.ProjectError):
                project.apply(original, [{'op': 'project.rename', 'name': 'Should not be saved'}, region_op(**fields)])
        self.assertEqual(original, before)

    def test_cli_schema_and_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'layout.gcp'
            original, _ = storage.save(path, led_demo())
            cli = [sys.executable, '-m', 'gencircuit']
            schema = json.loads(subprocess.check_output([*cli, 'schema'], encoding='utf-8'))
            self.assertEqual(schema['array']['max_cells'], arraying.MAX_CELLS)
            self.assertIn('pcb.place_region', schema['operations'])
            operation = array_op([['part', 'R1']], type='rect', rows=1, columns=3, pitch_x=180, pitch_y=0)
            payload = {'base_revision': original['revision'], 'ops': [operation, region_op()]}
            saved = subprocess.run([*cli, 'apply', str(path), '--ops', '-'], input=json.dumps(payload), check=True,
                                   capture_output=True, encoding='utf-8')
            self.assertTrue(json.loads(saved.stdout)['changed'])
            reopened, _ = storage.load(path)
            expected = project.apply(original, payload['ops'])
            self.assertEqual(reopened, {**expected, 'revision': original['revision'] + 1})
