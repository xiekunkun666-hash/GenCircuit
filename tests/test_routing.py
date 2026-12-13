from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from shapely.geometry import LineString

from gencircuit import board, cli, library, network_marks, project, routing, storage
from tests.test_netgroups import EXAMPLE, example


BATCH = EXAMPLE.with_name('differential-routing.json')
RULES, PAIR, TUNE = json.loads(BATCH.read_bytes())['ops'][-3:]


def unrouted():
    initial = [item for item in json.loads(EXAMPLE.read_bytes())['ops'] if item['op'] not in ('track.add', 'via.add')]
    return project.apply(project.blank(), [*initial, RULES])


def routed():
    return project.apply(unrouted(), [PAIR])


class RoutingTests(unittest.TestCase):
    def test_pair_fanout_and_vias_connect_both_faces(self):
        base = unrouted()
        reports = []
        result = project.apply(base, [PAIR], reports=reports)
        layout = result['pcb']
        self.assertEqual(base['pcb']['tracks'], [])
        self.assertEqual([item['layer'] for item in layout['tracks']], ['F.Cu', 'F.Cu', 'B.Cu', 'B.Cu'])
        self.assertEqual({item['width'] for item in layout['tracks']}, {0.38})
        self.assertEqual([via['at'] for via in layout['vias']], [[32, 13.375], [32, 14.625]])
        self.assertTrue(all(via['diameter'] == .8 and via['drill'] == .35 and via['span'] == ['F.Cu', 'B.Cu'] for via in layout['vias']))
        for top, bottom, via, start, end in zip(layout['tracks'][:2], layout['tracks'][2:], layout['vias'], PAIR['start'], PAIR['end']):
            self.assertEqual(top['points'][0], start)
            self.assertEqual(top['points'][-1], via['at'])
            self.assertEqual(bottom['points'][0], via['at'])
            self.assertEqual(bottom['points'][-1], end)
        self.assertEqual(project.check(result, 'all'), {'schematic': [], 'pcb': []})
        self.assertEqual(reports[0]['tracks'], 4)
        self.assertEqual(reports[0]['vias'], 2)
        totals = reports[0]['added_lengths']
        self.assertAlmostEqual(totals['DATA_P'], totals['DATA_N'], places=6)
        for first, second in zip(layout['tracks'][::2], layout['tracks'][1::2]):
            self.assertAlmostEqual(LineString(first['points']).distance(LineString(second['points'])) - .38, .45, places=6)

    def test_route_rejects_obstacles_rule_violations_and_bad_terminals_atomically(self):
        base = unrouted()
        obstacle = {'type': 'rect', 'bounds': [18, 13, 20, 15]}
        off_board = {key: value for key, value in PAIR.items() if key != 'end'}
        off_board['steps'] = [[22, 14], [37, .2]]
        cases = [({**PAIR, 'width': 0.25}, '差分线宽', []), ({**PAIR, 'gap': 0.34}, '差分铜间距', []),
                 ({**PAIR, 'start': [[8, 11.6], [8, 18]]}, '端点必须落在', []),
                 (off_board, '板边', []),
                 (PAIR, '禁止区域', [{'op': 'keepout.add', 'shape': obstacle, 'blocks': ['track'], 'layers': ['F.Cu']}]),
                 (PAIR, '挖槽', [{'op': 'cutout.add', 'shape': obstacle}]),
                 ({**PAIR, 'end': PAIR['end'][::-1]}, '正负端顺序相反',
                  [{'op': 'pcb.place', 'ref': 'J2', 'at': [43, 18]}, {'op': 'pcb.place', 'ref': 'J4', 'at': [43, 10]}])]
        for operation, message, previous in cases:
            with self.subTest(message=message):
                source = project.apply(base, previous)
                before = deepcopy(source)
                with self.assertRaisesRegex(project.ProjectError, message):
                    project.apply(source, [operation])
                self.assertEqual(before, source)

    def test_via_span_and_rule_gap_are_checked_on_correct_layers(self):
        base = project.apply(unrouted(), [{'op': 'pcb.stackup', 'count': 4}])
        bad = {**PAIR, 'steps': [{'at': [32, 14], 'layer': 'B.Cu', 'span': ['F.Cu', 'In1.Cu']}]}
        with self.assertRaisesRegex(project.ProjectError, '起止层之间'):
            project.apply(base, [bad])
        inner = {**PAIR, 'steps': [{'at': [24, 14], 'layer': 'In1.Cu', 'span': ['F.Cu', 'In1.Cu']},
                                   {'at': [32, 14], 'layer': 'B.Cu', 'span': ['In1.Cu', 'B.Cu']}]}
        result = project.apply(base, [inner])
        self.assertEqual([via['span'] for via in result['pcb']['vias']], [['F.Cu', 'In1.Cu']] * 2 + [['In1.Cu', 'B.Cu']] * 2)
        self.assertEqual(project.check(result, 'pcb')['pcb'], [])
        too_close = project.apply(result, [{'op': 'pcb.rules', 'rules': {'diff_gap': .48}}])
        self.assertTrue(any(item['code'] == 'clearance' and '0.48 mm' in item['message'] for item in project.check(too_close, 'pcb')['pcb']))

    def test_pair_tuning_preserves_existing_delta_in_each_corner_style(self):
        base = project.apply(routed(), [{'op': 'track.update', 'id': 'T3', 'points': [[32, 13.375], [33, 10], [42, 10]]}])
        original = network_marks.lengths(base['pcb'])
        for corner in routing.CORNERS:
            with self.subTest(corner=corner):
                modified = project.apply(base, [{**TUNE, 'corner': corner}])
                totals = network_marks.lengths(modified['pcb'])
                for net in ('DATA_P', 'DATA_N'):
                    self.assertAlmostEqual(totals[net] - original[net], 4, places=4)
                self.assertAlmostEqual(totals['DATA_P'] - totals['DATA_N'], original['DATA_P'] - original['DATA_N'], places=4)
                self.assertEqual([item['code'] for item in project.check(modified, 'pcb')['pcb']], ['length-group-delta'])
                first, second = modified['pcb']['tracks'][:2]
                self.assertGreaterEqual(LineString(first['points']).distance(LineString(second['points'])) - .38, .45 - routing.TOLERANCE)
                for old, new in zip(base['pcb']['tracks'], modified['pcb']['tracks']):
                    self.assertEqual(old['id'], new['id'])
                    self.assertEqual([old['points'][0], old['points'][-1]], [new['points'][0], new['points'][-1]])

    def test_single_automatic_length_compensation_and_alternating_lobes(self):
        base = routed()
        single = {key: value for key, value in TUNE.items() if key != 'mate'}
        longer = project.apply(base, [{**single, 'add': 1.2, 'corner': 'square'}])
        self.assertIn('length-group-delta', [item['code'] for item in project.check(longer, 'pcb')['pcb']])
        auto = {key: value for key, value in single.items() if key != 'add'}
        match = project.apply(longer, [{**auto, 'track': 'T2', 'side': 1, 'corner': 'square'}])
        self.assertEqual(project.check(match, 'pcb')['pcb'], [])
        snake = project.apply(example(), [{**single, 'track': 'TopP', 'segment': 0, 'add': 6, 'both_sides': True}])
        tuned = project.find(snake['pcb']['tracks'], 'id', 'TopP')
        self.assertLess(min(point[1] for point in tuned['points']), 10)
        self.assertGreater(max(point[1] for point in tuned['points']), 10)
        self.assertAlmostEqual(routing.length(tuned['points']) - 24, 6, places=4)

    def test_tuning_will_not_disconnect_a_mid_segment_via(self):
        base = project.apply(example(), [{'op': 'via.add', 'id': 'BranchVia', 'at': [20, 10], 'net': 'DATA_P'}])
        operation = {'op': 'route.tune', 'track': 'TopP', 'segment': 0, 'range': [.1, .9],
                     'side': -1, 'add': 1.8, 'corner': 'square', 'spacing': 1.2, 'amplitude': .75}
        with self.assertRaisesRegex(project.ProjectError, '断开 BranchVia'):
            project.apply(base, [operation])
        self.assertEqual(project.find(base['pcb']['tracks'], 'id', 'TopP')['points'], [[8, 10], [32, 10]])

    def test_preview_cli_batch_roundtrip_and_old_format(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'sample.gcp'
            query = path.with_suffix('.json')
            storage.save(path, unrouted())
            before = path.read_bytes()
            query.write_text(json.dumps(PAIR), encoding='utf-8')
            parser = cli.parser()
            output, status = cli.execute(parser.parse_args(('route-preview', str(path), '--query', str(query))))
            self.assertEqual(status, 0)
            self.assertEqual(path.read_bytes(), before)
            candidate = unrouted()
            catalog = library.Catalog(candidate['library'])
            plan, _ = project.plan_routing(candidate['pcb'], PAIR, catalog)
            self.assertEqual(output['tracks'], plan.tracks)
            self.assertAlmostEqual(output['lengths']['DATA_N']['after'], routing.length(plan.tracks[1]['points']) + routing.length(plan.tracks[3]['points']))
            query.write_text(json.dumps({'base_revision': 1, 'ops': [PAIR, TUNE]}), encoding='utf-8')
            report, status = cli.execute(parser.parse_args(('apply', str(path), '--ops', str(query))))
            self.assertEqual(status, 0)
            self.assertEqual(report['revision'], 2)
            saved, _ = storage.load(path)
            self.assertEqual(saved['format'], project.FORMAT)
            self.assertEqual(project.check(saved, 'all'), {'schematic': [], 'pcb': []})
            original = example()
            path.write_text(json.dumps({**original, 'format': 21}), encoding='utf-8')
            migrated, _ = storage.load(path)
            self.assertEqual(migrated, original)
            self.assertFalse(board.CopperRules(migrated['pcb']).diff_gap)

    def test_expression_and_tune_parameters_are_bounded(self):
        self.assertEqual(routing.expression('(5+2)*2-8/2'), 10)
        for text in ('5/0', 'True', '2**8', 'other', '1e999', '[]', '2+' * 40):
            with self.subTest(text=text), self.assertRaises(project.ProjectError):
                routing.expression(text)
        bad_tune = ({'segment': 8}, {'range': [0.3, .31]}, {'both_sides': 'true'}, {'add': -2}, {'side': 0},
                    {'mate': {'track': 'T4', 'segment': 1}})
        base = routed()
        for overrides in bad_tune:
            with self.subTest(overrides=overrides), self.assertRaises(project.ProjectError):
                project.apply(base, [{**TUNE, **overrides}])
