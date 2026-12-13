import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from gencircuit import cli, project, storage
from tests.test_route_edit import probe


def pads_board(*, obstacle=False, split_layers=False):
    operations = [
        {'op': 'pcb.net.add', 'name': 'SIG'},
        {'op': 'pad.add', 'id': 'SignalA', 'at': [8, 12], 'net': 'SIG', 'size': [0.8, 0.8], 'drill': 0},
        {'op': 'pad.add', 'id': 'SignalB', 'at': [34, 12], 'net': 'SIG', 'size': [0.8, 0.8], 'drill': 0,
         **({'side': 'B.Cu'} if split_layers else {})},
        {'op': 'pcb.net.add', 'name': 'AUX'},
        {'op': 'pad.add', 'id': 'AuxA', 'at': [8, 22], 'net': 'AUX', 'size': [0.8, 0.8], 'drill': 0},
        {'op': 'pad.add', 'id': 'AuxB', 'at': [34, 22], 'net': 'AUX', 'size': [0.8, 0.8], 'drill': 0},
    ]
    if obstacle:
        operations.append({'op': 'pad.add', 'id': 'Obstacle', 'at': [20, 12], 'net': None,
                           'size': [1.2, 1.2], 'drill': 0})
    return project.apply(project.blank('自动布线'), operations)


class AutoRouteTests(unittest.TestCase):
    def test_route_all_networks_and_check_clearance(self):
        source = pads_board()
        operation = {'op': 'route.auto', 'angle': 45}
        result = project.apply(source, [operation])
        self.assertEqual(len(result['pcb']['tracks']), 2)
        self.assertEqual({track['net'] for track in result['pcb']['tracks']}, {'SIG', 'AUX'})
        self.assertEqual(project.check(result, 'all'), {'schematic': [], 'pcb': []})
        reports = []
        project.apply(source, [operation], reports=reports)
        self.assertEqual(reports[0]['auto_route']['routed'], 2)
        self.assertEqual(reports[0]['auto_route']['remaining'], 0)

    def test_route_selected_net_and_avoid_copper_obstacles(self):
        source = pads_board(obstacle=True)
        plan = probe(source, {'op': 'route.auto', 'nets': ['SIG'], 'angle': 90})
        self.assertEqual(len(plan.tracks), 1)
        self.assertEqual(plan.tracks[0]['net'], 'SIG')
        self.assertTrue(any(at[1] != 12 for at in plan.tracks[0]['points']))
        result = project.apply(source, [{'op': 'route.auto', 'nets': ['SIG'], 'angle': 90}])
        self.assertEqual({track['net'] for track in result['pcb']['tracks']}, {'SIG'})
        self.assertNotIn('short', {issue['code'] for issue in project.check(result, 'pcb')['pcb']})
        self.assertNotIn('clearance', {issue['code'] for issue in project.check(result, 'pcb')['pcb']})

    def test_skip_airwire_without_a_shared_copper_layer(self):
        source = pads_board(split_layers=True)
        plan = probe(source, {'op': 'route.auto', 'nets': ['SIG']})
        self.assertFalse(plan.tracks)
        self.assertEqual(plan.details['auto_route']['remaining'], 1)
        self.assertIn('共同铜层', plan.details['auto_route']['rows'][0]['text'])
        via_plan = probe(source, {'op': 'route.auto', 'nets': ['SIG'], 'allow_vias': True})
        self.assertEqual((len(via_plan.tracks), len(via_plan.vias)), (1, 1))
        self.assertEqual(via_plan.vias[0]['at'], (34, 12))
        routed = project.apply(source, [{'op': 'route.auto', 'nets': ['SIG'], 'allow_vias': True}])
        issues = project.check(routed, 'pcb')['pcb']
        self.assertNotIn('short', {issue['code'] for issue in issues})
        self.assertFalse(any(issue['code'] == 'unrouted' and issue['message'].startswith('SIG 网络还有')
                             for issue in issues))
        forced = probe(pads_board(), {'op': 'route.auto', 'nets': ['SIG'], 'layer': 'B.Cu', 'allow_vias': True})
        self.assertEqual((forced.tracks[0]['layer'], len(forced.vias)), ('B.Cu', 2))

    def test_route_through_a_filled_ground_pour_and_recheck_clearance(self):
        source = project.apply(pads_board(), [
            {'op': 'pcb.net.add', 'name': 'GND'},
            {'op': 'pad.add', 'id': 'Ground', 'at': [25, 30], 'net': 'GND', 'size': [1, 1], 'drill': 0},
            {'op': 'pour.add', 'id': 'GroundPlane', 'layer': 'F.Cu', 'net': 'GND',
             'shape': {'type': 'rect', 'bounds': [5, 5, 40, 32]}},
        ])
        result = project.apply(source, [{'op': 'route.auto', 'nets': ['SIG']}])
        issues = project.check(result, 'pcb')['pcb']
        self.assertNotIn('short', {issue['code'] for issue in issues})
        self.assertNotIn('clearance', {issue['code'] for issue in issues})
        self.assertFalse(any(issue['code'] == 'unrouted' and issue['message'].startswith('SIG 网络还有')
                             for issue in issues))

    def test_preview_cli_does_not_change_project_and_apply_can_reopen(self):
        source = pads_board()
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'autoroute.gcp'
            saved, _ = storage.save(path, source)
            before = path.read_bytes()
            query = Path(directory) / 'query.json'
            query.write_text(json.dumps({'op': 'route.auto', 'nets': ['SIG']}), encoding='utf-8')
            parser = cli.parser()
            report, code = cli.execute(parser.parse_args(('route-preview', str(path), '--query', str(query))))
            self.assertEqual((code, len(report['tracks']), report['auto_route']['remaining']), (0, 1, 0))
            self.assertEqual(path.read_bytes(), before)
            query.write_text((Path(__file__).resolve().parents[1] / 'examples' / 'autoroute.json').read_text(encoding='utf-8'), encoding='utf-8')
            all_nets, code = cli.execute(parser.parse_args(('route-preview', str(path), '--query', str(query))))
            self.assertEqual((code, len(all_nets['tracks']), all_nets['auto_route']['remaining']), (0, 2, 0))
            ops = Path(directory) / 'ops.json'
            ops.write_text(json.dumps({'base_revision': saved['revision'], 'ops': [{'op': 'route.auto', 'nets': ['SIG']}]}), encoding='utf-8')
            applied, code = cli.execute(parser.parse_args(('apply', str(path), '--ops', str(ops))))
            self.assertEqual(code, 0)
            self.assertEqual(applied['reports'][0]['auto_route']['routed'], 1)
            reopened, _ = storage.load(path)
            self.assertEqual(len(reopened['pcb']['tracks']), 1)
            self.assertEqual(project.check(reopened, 'pcb')['pcb'], [
                {'severity': 'error', 'code': 'unrouted', 'message': 'AUX 网络还有 1 处未布线',
                 'at': [8, 22], 'object': ['pad', 'AuxA']}])

    def test_reject_unknown_network_and_invalid_angle(self):
        source = pads_board()
        for operation in ({'op': 'route.auto', 'nets': ['MISSING']},
                          {'op': 'route.auto', 'angle': 0},
                          {'op': 'route.auto', 'allow_vias': 1}):
            with self.subTest(operation=operation), self.assertRaises(project.ProjectError):
                probe(source, operation)


if __name__ == '__main__':
    unittest.main()
