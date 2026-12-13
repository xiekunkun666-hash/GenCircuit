from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from shapely.geometry import LineString

from gencircuit import cli, library, network_marks, project, routing, storage
from tests.test_netgroups import example
from tests.test_routing import PAIR, routed, unrouted


SINGLE = {'op': 'route.single', 'net': 'DATA_P', 'layer': 'F.Cu', 'start': [8, 10],
          'steps': [{'at': [32, 10], 'layer': 'B.Cu'}, [42, 10]]}
STRETCH = {'op': 'route.stretch', 'track': 'TopP', 'segment': 0, 'offset': [0, 2]}
PAIR_KEEPOUT = {'op': 'keepout.add', 'id': 'PairFence', 'blocks': ['track'], 'layers': ['F.Cu'],
                'shape': {'type': 'rect', 'bounds': [17, 13, 20, 15]}}


def track(identity, points, net='GND', layer='F.Cu'):
    return {'op': 'track.add', 'id': identity, 'net': net, 'layer': layer, 'points': points}


def via(identity, at, net='GND'):
    return {'op': 'via.add', 'id': identity, 'net': net, 'at': at}


def probe(document, operation):
    return project.plan_routing(document['pcb'], operation, library.Catalog(document['library']))[0]


def finger_board():
    return project.apply(unrouted(), [track('GroundFinger', [[18, 10.75], [29, 10.75]])])


class RouteEditTests(unittest.TestCase):
    def test_single_block_walk_push_and_ignore_across_layers(self):
        source = finger_board()
        before = deepcopy(source)
        report = []
        with self.assertRaisesRegex(project.ProjectError, 'GroundFinger.*0.42 mm'):
            project.apply(source, [SINGLE], reports=report)
        self.assertEqual(source, before)
        self.assertEqual(report, [])
        fixed = source['pcb']['tracks'][0]
        straight = [[8, 10], [32, 10]]
        for mode in ('walk', 'push', 'ignore'):
            with self.subTest(mode=mode):
                operation = {**SINGLE, 'mode': mode}
                plan = probe(source, operation)
                result = project.apply(source, [operation], reports=report)
                self.assertEqual(result['pcb']['vias'][0], {'id': 'V1', **plan.vias[0]})
                self.assertEqual(plan.vias[0]['at'], [32, 10])
                self.assertEqual(plan.vias[0]['diameter'], .8)
                self.assertEqual(plan.tracks[1]['points'], [[32, 10], [42, 10]])
                old_track, new_track = result['pcb']['tracks'][:2]
                if mode == 'walk':
                    self.assertEqual(old_track, fixed)
                    self.assertGreater(len(new_track['points']), 2)
                else:
                    self.assertEqual(new_track['points'], straight)
                    self.assertEqual(old_track == fixed, mode == 'ignore')
                gap = LineString(old_track['points']).distance(LineString(new_track['points'])) - (old_track['width'] + new_track['width']) / 2
                self.assertEqual(gap < .42 - routing.TOLERANCE, mode == 'ignore')
                codes = [item['code'] for item in project.check(result, 'pcb')['pcb']]
                self.assertEqual(codes.count('unrouted'), 1)
                self.assertEqual('clearance' in codes, mode == 'ignore')
                self.assertEqual(report[-1]['changed_tracks'], ['GroundFinger'] if mode == 'push' else [])
        self.assertEqual(source, before)

    def test_push_preserves_existing_end_vias_and_track_branch(self):
        source = project.apply(unrouted(), [track('Fence', [[16, 5], [16, 16]]), via('FenceStart', [16, 5]),
                                           via('FenceEnd', [16, 16]), track('Branch', [[16, 14], [17, 14]])])
        result = project.apply(source, [{**SINGLE, 'mode': 'push'}])
        layout = result['pcb']
        pushed = layout['tracks'][0]
        self.assertEqual(pushed['id'], 'Fence')
        self.assertEqual([pushed['points'][0], pushed['points'][-1]], [[16, 5], [16, 16]])
        self.assertIn([16, 14], pushed['points'])
        self.assertEqual(layout['tracks'][1], source['pcb']['tracks'][1])
        self.assertEqual(layout['vias'][:2], source['pcb']['vias'])
        added = layout['tracks'][2]
        self.assertGreaterEqual(LineString(pushed['points']).distance(LineString(added['points']))
                                - (pushed['width'] + added['width']) / 2, .42 - routing.TOLERANCE)
        self.assertEqual([item['code'] for item in project.check(result, 'pcb')['pcb']], ['unrouted'])
        blocked = project.apply(source, [via('LockedAtCrossing', [16, 10])])
        with self.assertRaisesRegex(project.ProjectError, 'LockedAtCrossing'):
            probe(blocked, {**SINGLE, 'mode': 'push'})

    def test_single_walk_uses_only_correct_layer_and_preserves_manufacturing_limits(self):
        source = project.apply(unrouted(), [track('BackTrack', [[15, 10], [26, 10]], layer='B.Cu')])
        self.assertEqual(probe(source, SINGLE).tracks[0]['points'], [[8, 10], [32, 10]])
        keepout = {**PAIR_KEEPOUT, 'shape': {'type': 'circle', 'center': [18, 10], 'radius': 2}}
        slot = {'op': 'cutout.add', 'id': 'Slot', 'shape': {'type': 'rect', 'bounds': [24, 9.5, 26, 10.5]}}
        obstructed = project.apply(source, [keepout, slot])
        with self.assertRaisesRegex(project.ProjectError, '禁止区域 PairFence'):
            probe(project.apply(source, [keepout]), {**SINGLE, 'mode': 'ignore'})
        plan = probe(obstructed, {**SINGLE, 'mode': 'walk'})
        self.assertGreater(len(plan.tracks[0]['points']), 4)
        cutout = project.apply(source, [slot])
        with self.assertRaisesRegex(project.ProjectError, '挖槽 Slot'):
            probe(cutout, {**SINGLE, 'mode': 'ignore'})
        with self.assertRaisesRegex(project.ProjectError, '板边'):
            probe(source, {**SINGLE, 'mode': 'ignore', 'steps': [[32, 0]]})

    def test_pair_walk_around_keepout_keeps_vias_pitch_and_endpoints(self):
        source = project.apply(unrouted(), [PAIR_KEEPOUT])
        for angle in routing.ANGLES:
            with self.subTest(angle=angle):
                operation = {**PAIR, 'mode': 'walk', 'angle': angle}
                plan = probe(source, operation)
                changes = project.apply(source, [operation])
                self.assertEqual(project.check(changes, 'all'), {'schematic': [], 'pcb': []})
                self.assertEqual([item['at'] for item in plan.vias], [[32, 13.375], [32, 14.625]])
                for first, second in zip(plan.tracks[::2], plan.tracks[1::2]):
                    self.assertAlmostEqual(LineString(first['points']).distance(LineString(second['points'])) - .38, .45, places=5)
                self.assertEqual([item['points'][0] for item in plan.tracks[:2]], PAIR['start'])
                self.assertEqual([item['points'][-1] for item in plan.tracks[2:]], PAIR['end'])

    def test_stretch_keeps_same_net_branches_connected(self):
        source = project.apply(example(), [via('BranchVia', [20, 10], 'DATA_P'),
                                          track('FrontBranch', [[14, 8], [14, 10]], 'DATA_P'),
                                          track('BackBranch', [[20, 10], [20, 7]], 'DATA_P', 'B.Cu')])
        before = deepcopy(source)
        plan = probe(source, STRETCH)
        self.assertEqual(plan.attachments, {1: 'TopP', 2: 'TopP'})
        self.assertEqual(plan.tracks[0]['points'], [[8, 10], [10, 12], [30, 12], [32, 10]])
        self.assertEqual({tuple(item['points'][0]) for item in plan.tracks[1:]}, {(14, 10), (20, 10)})
        result = project.apply(source, [STRETCH])
        self.assertEqual(result['pcb']['tracks'][1:6], before['pcb']['tracks'][1:6])
        self.assertEqual(result['pcb']['vias'], before['pcb']['vias'])
        self.assertEqual([item['code'] for item in project.check(result, 'pcb')['pcb']], ['length-group-delta'])
        self.assertEqual(source, before)

    def test_stretch_corner_and_paired_section(self):
        corners = [[8, 10], [14, 10], [16, 12], [25, 12], [27, 10], [32, 10]]
        base = project.apply(example(), [{'op': 'track.update', 'id': 'TopP', 'points': corners}])
        vertex = {key: value for key, value in STRETCH.items() if key != 'segment'}
        changed = probe(base, {**vertex, 'vertex': 1, 'offset': [0, -1], 'angle': 0}).tracks[0]['points']
        self.assertEqual(changed, [[8, 10], [14, 9], *corners[2:]])
        base = routed()
        before = network_marks.lengths(base['pcb'])
        pair = {'op': 'route.stretch', 'track': 'T1', 'segment': 1, 'offset': [0, -1.8], 'mate': {'track': 'T2', 'segment': 1}}
        result = project.apply(base, [pair])
        after = network_marks.lengths(result['pcb'])
        self.assertAlmostEqual(after['DATA_P'] - before['DATA_P'], after['DATA_N'] - before['DATA_N'], places=5)
        self.assertGreater(after['DATA_P'], before['DATA_P'])
        first, second = result['pcb']['tracks'][:2]
        self.assertAlmostEqual(LineString(first['points']).distance(LineString(second['points'])) - .38, .45, places=5)
        self.assertEqual(result['pcb']['vias'], base['pcb']['vias'])
        self.assertEqual(project.check(result, 'all'), {'schematic': [], 'pcb': []})

    def test_stretch_can_detour_and_rejects_invalid_operations(self):
        source = project.apply(example(), [{**PAIR_KEEPOUT, 'shape': {'type': 'rect', 'bounds': [17, 11.5, 20, 12.5]}}])
        with self.assertRaisesRegex(project.ProjectError, '禁止区域'):
            probe(source, STRETCH)
        moved = probe(source, {**STRETCH, 'mode': 'walk'}).tracks[0]['points']
        self.assertGreater(len(moved), 4)
        invalid = ({**STRETCH, 'vertex': 0}, {**STRETCH, 'segment': -1}, {**STRETCH, 'offset': [3, 0]},
                   {**SINGLE, 'mode': 'manual'}, {**SINGLE, 'net': []}, {**SINGLE, 'layer': 'F.SilkS'},
                   {**SINGLE, 'steps': [{'at': [14, 10], 'span': ['F.Cu', 'B.Cu']}]}, {**SINGLE, 'width': True})
        for operation in invalid:
            with self.subTest(operation=operation), self.assertRaises(project.ProjectError):
                probe(source, operation)

    def test_cli_reads_plan_and_applies_the_same_batch(self):
        operation = {**SINGLE, 'mode': 'push'}
        source = finger_board()
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'test.gcp'
            query = path.with_suffix('.json')
            storage.save(path, source)
            original = path.read_bytes()
            query.write_text(json.dumps(SINGLE), encoding='utf-8')
            parser = cli.parser()
            with self.assertRaisesRegex(project.ProjectError, '铜间距不足'):
                cli.execute(parser.parse_args(('route-preview', str(path), '--query', str(query))))
            self.assertEqual(path.read_bytes(), original)
            query.write_text(json.dumps(operation), encoding='utf-8')
            preview, status = cli.execute(parser.parse_args(('route-preview', str(path), '--query', str(query))))
            self.assertEqual((status, preview['mode']), (0, 'push'))
            self.assertEqual(path.read_bytes(), original)
            query.write_text(json.dumps({'base_revision': 1, 'ops': [operation]}), encoding='utf-8')
            output, status = cli.execute(parser.parse_args(('apply', str(path), '--ops', str(query))))
            self.assertEqual((status, output['revision']), (0, 2))
            saved, _ = storage.load(path)
            self.assertEqual(saved['pcb'], project.apply(source, [operation])['pcb'])
            self.assertEqual(preview['tracks'][2:], saved['pcb']['tracks'][:1])

    def test_single_blind_via_respects_span_and_net_class(self):
        source = project.apply(unrouted(), [{'op': 'pcb.stackup', 'count': 4}])
        steps = [{'at': [19, 10], 'layer': 'In1.Cu', 'span': ['In1.Cu', 'F.Cu']},
                 {'at': [32, 10], 'layer': 'B.Cu', 'span': ['In1.Cu', 'B.Cu']}, [42, 10]]
        plan = probe(source, {**SINGLE, 'steps': steps})
        self.assertEqual([item['layer'] for item in plan.tracks], ['F.Cu', 'In1.Cu', 'B.Cu'])
        self.assertEqual([item['span'] for item in plan.vias], [['F.Cu', 'In1.Cu'], ['In1.Cu', 'B.Cu']])
        self.assertTrue(all(item['drill'] == .35 for item in plan.vias))
        wrong = [{**steps[0], 'span': ['In1.Cu', 'In2.Cu']}, *steps[1:]]
        with self.assertRaisesRegex(project.ProjectError, '起止层之间'):
            probe(source, {**SINGLE, 'steps': wrong})
