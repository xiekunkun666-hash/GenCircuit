from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from gencircuit import board, cli, library, profile, project, storage
from tests.test_netgroups import example
from tests.test_route_edit import probe, track, via
from tests.test_routing import unrouted


EXAMPLE = Path(__file__).resolve().parents[1] / 'examples' / 'pcb-fanout.json'
TOP = {'op': 'route.fanout', 'refs': ['J1', 'J3'], 'type': 'right', 'distance_mode': 'gap', 'span': ['F.Cu', 'In1.Cu']}
CLEAR = {'op': 'route.clear', 'scope': 'all'}
SHORTCUT = {'op': 'route.single', 'net': 'SIG', 'layer': 'F.Cu', 'start': [8, 12], 'steps': [[34, 12]], 'remove_loop': True}


def four_layer():
    return project.apply(unrouted(), [{'op': 'pcb.stackup', 'count': 4}])


def pad(identity, at, net='SIG', **fields):
    return {'op': 'pad.add', 'id': identity, 'at': list(at), 'net': net, 'size': [0.75, 0.75], 'drill': 0, **fields}


def loop_board():
    return project.apply(project.blank('布线清理'), [
        {'op': 'pcb.net.add', 'name': 'SIG'}, pad('Start', (8, 12)), pad('End', (34, 12)),
        track('Left', [[8, 12], [14, 12], [14, 16]], 'SIG'), via('LeftVia', [14, 16], 'SIG'),
        track('Under', [[14, 16], [28, 16]], 'SIG', 'B.Cu'), via('RightVia', [28, 16], 'SIG'),
        track('Right', [[28, 16], [28, 12], [34, 12]], 'SIG'), via('FreeVia', [18, 24], 'SIG'),
    ])


def grid_footprint(columns, rows, pitch):
    positions = [(str(row * columns + column + 1), [(column - (columns - 1) / 2) * pitch, (row - (rows - 1) / 2) * pitch])
                 for row in range(rows) for column in range(columns)]
    return project.apply(project.blank('阵列封装扇出'), [
        {'op': 'library.footprint.add', 'id': 'Matrix', 'name': '阵列焊盘', 'pads': [
            {'number': pin, 'at': at, 'shape': 'circle', 'size': [.48, .48]} for pin, at in positions]},
        {'op': 'library.symbol.add', 'id': 'MatrixSymbol', 'name': '焊盘阵列', 'prefix': 'U',
         'pins': [{'number': pin, 'at': [int(pin) * 40, -20]} for pin, _ in positions]},
        {'op': 'library.device.add', 'id': 'MatrixDevice', 'name': '阵列器件', 'symbol': 'MatrixSymbol', 'footprint': 'Matrix'},
        {'op': 'part.add', 'ref': 'U1', 'symbol': 'MatrixDevice', 'at': [0, 0]},
        *({'op': 'label.add', 'name': 'SIG' + pin, 'anchor': {'pin': ['U1', pin]}} for pin, _ in positions),
        {'op': 'pcb.sync'}, {'op': 'pcb.place', 'ref': 'U1', 'at': [25, 18]},
    ])


class RouteBatchTests(unittest.TestCase):
    def test_fanout_uses_network_rules_and_survives_document_roundtrip(self):
        source = four_layer()
        before = deepcopy(source)
        operation = {**TOP, 'pads': [['J1', '1']]}
        plan = probe(source, operation)
        self.assertEqual(plan.details['selected'], 2)
        self.assertEqual([item['status'] for item in plan.details['pads']], ['added', 'added'])
        self.assertEqual([item['width'] for item in plan.tracks], [.36, .36])
        self.assertEqual(plan.vias[0], {'net': 'DATA_P', 'at': [9.300003, 10], 'span': ['F.Cu', 'In1.Cu'], 'diameter': .8, 'drill': .35})
        result = project.apply(source, [operation])
        shapes = list(board.copper_shapes(result['pcb'], library.Catalog(result['library'])))
        lands = {item.key: item for item in shapes if item.key[0] != 'track'}
        self.assertAlmostEqual(lands['via', 'V1'].distance_to(lands['pad', 'J1.1']), .2, places=5)
        self.assertEqual(source, before)
        self.assertTrue(all(item['reason'].startswith('已连') for item in probe(result, operation).details['pads']))
        removal = {'op': 'route.fanout', 'action': 'remove', 'refs': TOP['refs']}
        self.assertEqual(project.apply(result, [removal]), source)
        extended = project.apply(result, [track('Continue', [[9.300003, 10], [30, 10]], 'DATA_P', 'In1.Cu')])
        plan = probe(extended, removal)
        self.assertEqual(plan.removed_vias, ['V2'])
        self.assertEqual([item['status'] for item in plan.details['pads']], ['skipped', 'removed'])

    def test_via_in_pad_bottom_and_skip_rules(self):
        source = project.apply(four_layer(), [pad('Unassigned', (18, 22), None), pad('AlreadyDrilled', (30, 22), 'GND', drill=.3)])
        base = {'op': 'route.fanout', 'type': 'via-in-pad', 'refs': ['J2'], 'pads': [['Unassigned'], ['AlreadyDrilled']]}
        plan = probe(source, {**base, 'span': ['In2.Cu', 'B.Cu']})
        self.assertFalse(plan.tracks)
        self.assertEqual(plan.vias[0]['at'], [42, 10])
        self.assertEqual([item['status'] for item in plan.details['pads']], ['added', 'skipped', 'skipped'])
        self.assertIn('没有可用网络', plan.details['pads'][1]['reason'])
        self.assertIn('自带镀孔', plan.details['pads'][2]['reason'])
        wrong_span = probe(source, {**base, 'span': ['In1.Cu', 'F.Cu']})
        self.assertFalse(wrong_span.has_edits())
        self.assertIn('B.Cu', wrong_span.details['pads'][0]['reason'])
        result = project.apply(source, [{**base, 'span': ['In2.Cu', 'B.Cu']}])
        self.assertEqual(project.apply(result, [{'op': 'route.fanout', 'action': 'remove', 'refs': ['J2']}]), source)

    def test_bga_excludes_two_outer_rows_and_transforms_quadrants(self):
        source = grid_footprint(5, 5, 1.65)
        operation = {'op': 'route.fanout', 'type': 'bga', 'refs': ['U1'], 'outer_rows': False}
        plan = probe(source, operation)
        self.assertEqual((len(plan.vias), len(plan.tracks)), (1, 1))
        self.assertEqual(plan.tracks[0]['points'], [[25, 18], [25.825, 18.825]])
        added = [item['pad'] for item in plan.details['pads'] if item['status'] == 'added']
        self.assertEqual(added, [['U1', '13']])
        full = project.apply(source, [{**operation, 'outer_rows': True}])
        self.assertEqual(len(full['pcb']['vias']), 25)
        self.assertEqual(project.check(full, 'pcb'), {'pcb': []})
        flipped = project.apply(source, [{'op': 'pcb.place', 'ref': 'U1', 'rotation': 90, 'side': 'bottom'}])
        first = probe(flipped, {**operation, 'outer_rows': True}).tracks[0]
        self.assertEqual((first['layer'], first['points']), ('B.Cu', [[28.3, 21.3], [29.125, 22.125]]))

    def test_channel_minimum_and_keepout_even_with_ignore(self):
        source = grid_footprint(2, 4, 1.5)
        operation = {'op': 'route.fanout', 'refs': ['U1'], 'type': 'outward', 'channel': 1.15,
                     'gap': .15, 'via_diameter': .65, 'via_drill': .3}
        plan = probe(source, operation)
        self.assertEqual(len(plan.vias), 8)
        for index, first in enumerate(plan.vias):
            for other in plan.vias[index + 1:]:
                self.assertGreaterEqual(board.distance(first['at'], other['at']) - .65, 1.15 - 3e-6)
        self.assertGreater(len({item['at'][0] for item in plan.vias}), 2)
        locked = project.apply(four_layer(), [{'op': 'keepout.add', 'id': 'NoDrill', 'blocks': ['via'],
                                              'shape': profile.rectangle([8.5, 9, 11, 11])},
                                             track('Obstacle', [[9.55, 17], [9.55, 19]], 'GND')])
        result = probe(locked, TOP)
        self.assertFalse(result.has_edits())
        result = probe(locked, {**TOP, 'ignore_drc': True})
        self.assertEqual((len(result.vias), result.mode), (1, 'ignore'))
        self.assertIn('NoDrill', result.details['pads'][0]['reason'])
        changed = project.apply(locked, [{**TOP, 'ignore_drc': True}])
        self.assertIn('short', {issue['code'] for issue in project.check(changed, 'pcb')['pcb']})

    def test_remove_loop_keeps_branches_and_reclaims_vias(self):
        source = loop_board()
        plan = probe(source, SHORTCUT)
        self.assertEqual(plan.changes()['removed_tracks'], ['Left', 'Under', 'Right'])
        self.assertEqual(plan.removed_vias, ['LeftVia', 'RightVia'])
        result = project.apply(source, [SHORTCUT])
        self.assertEqual([via['id'] for via in result['pcb']['vias']], ['FreeVia'])
        self.assertEqual(project.check(result, 'all'), {'schematic': [], 'pcb': []})
        original = probe(source, {**SHORTCUT, 'remove_loop': False})
        self.assertFalse(original.cuts)
        branch = project.apply(source, [pad('BranchEnd', (20, 21), side='B.Cu'),
                                        track('Fork', [[20, 16], [20, 21]], 'SIG', 'B.Cu')])
        plan = probe(branch, SHORTCUT)
        self.assertFalse(plan.cuts)
        self.assertFalse(plan.removed_vias)
        self.assertEqual(project.check(project.apply(branch, [SHORTCUT]), 'all'), {'schematic': [], 'pcb': []})
        poured = project.apply(source, [{'op': 'pour.add', 'id': 'Plane', 'layer': 'B.Cu', 'net': 'SIG',
                                        'shape': profile.rectangle([10, 14, 31, 20])}])
        self.assertFalse(probe(poured, SHORTCUT).cuts)

    def test_loop_endpoints_inside_track_trim_only_redundant_copper(self):
        source = project.apply(loop_board(), [CLEAR, track('Long', [[8, 12], [22, 12], [34, 12]], 'SIG')])
        operation = {**SHORTCUT, 'start': [12, 12], 'steps': [[16, 8], [26, 8], [30, 12]]}
        plan = probe(source, operation)
        self.assertEqual(plan.cuts, {'Long': [[[8, 12], [12, 12]], [[30, 12], [34, 12]]]})
        result = project.apply(source, [operation])
        self.assertEqual(len(result['pcb']['tracks']), 3)
        self.assertEqual(result['pcb']['tracks'][0]['id'], 'Long')
        self.assertEqual(project.check(result, 'pcb'), {'pcb': []})

    def test_clear_connection_network_all_and_nonrouting_data(self):
        source = project.apply(loop_board(), [CLEAR, track('Trunk', [[8, 12], [34, 12]], 'SIG'),
                                                track('Branch', [[19, 12], [19, 20]], 'SIG'),
                                                via('EndVia', [19, 20], 'SIG'), pad('BranchEnd', (19, 20), side='B.Cu'),
                                                {'op': 'pcb.net.add', 'name': 'AUX'}, track('Aux', [[9, 20], [13, 20]], 'AUX')])
        operation = {'op': 'route.clear', 'scope': 'connection', 'objects': [['track', 'Trunk']], 'at': [26, 12]}
        result = project.apply(source, [operation])
        self.assertEqual([item['id'] for item in result['pcb']['tracks']], ['Trunk', 'Branch', 'Aux'])
        self.assertEqual(result['pcb']['tracks'][0]['points'], [[8, 12], [19, 12]])
        self.assertEqual(result['pcb']['tracks'][1:], source['pcb']['tracks'][1:])
        self.assertEqual(len(result['pcb']['vias']), 2)
        result = project.apply(result, [{'op': 'route.clear', 'scope': 'network', 'nets': ['SIG']}])
        self.assertEqual([item['id'] for item in result['pcb']['tracks']], ['Aux'])
        self.assertEqual([item['id'] for item in result['pcb']['vias']], ['FreeVia', 'EndVia'])
        result = project.apply(result, [CLEAR])
        self.assertEqual(result['pcb']['tracks'], [])
        self.assertEqual(result['pcb']['pads'], source['pcb']['pads'])

    def test_example_cli_preview_commit_and_invalid_inputs(self):
        result = project.apply(example(), json.loads(EXAMPLE.read_text(encoding='utf-8'))['ops'])
        self.assertEqual(project.check(result, 'all'), {'schematic': [], 'pcb': []})
        self.assertEqual(len(result['pcb']['vias']), 4)
        source = four_layer()
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'fanout.gcp'
            query = path.with_suffix('.json')
            storage.save(path, source)
            original = path.read_bytes()
            query.write_text(json.dumps(TOP), encoding='utf-8')
            parser = cli.parser()
            preview, code = cli.execute(parser.parse_args(('route-preview', str(path), '--query', str(query))))
            self.assertEqual((code, preview['revision'], len(preview['pads'])), (0, 1, 2))
            self.assertEqual(path.read_bytes(), original)
            query.write_text(json.dumps({'base_revision': 1, 'ops': [TOP]}), encoding='utf-8')
            applied, _ = cli.execute(parser.parse_args(('apply', str(path), '--ops', str(query))))
            self.assertEqual(applied['reports'][0]['pads'], preview['pads'])
            reopened, _ = storage.load(path)
            self.assertEqual(reopened['pcb'], project.apply(source, [TOP])['pcb'])
        for operation in ({**TOP, 'span': ['F.Cu', 'BadLayer']}, {**TOP, 'width': False}, {**TOP, 'refs': ['J8']},
                          {**TOP, 'action': 'remove'}, {**CLEAR, 'objects': [['via', 'V1']]}, {**SHORTCUT, 'remove_loop': 1}):
            with self.subTest(operation=operation), self.assertRaises(project.ProjectError):
                probe(source, operation)
