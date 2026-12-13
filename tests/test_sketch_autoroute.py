import unittest

from shapely.geometry import LineString

from gencircuit import project, routing
from gencircuit.validation import ProjectError
from tests.test_autoroute import pads_board
from tests.test_route_edit import probe


SIG = [['SignalA'], ['SignalB']]
GUIDE = [[16, 16], [26, 16]]


class SketchAutoRouteTests(unittest.TestCase):
    def operation(self, pairs, guide=GUIDE, **options):
        return {'op': 'route.sketch', 'connections': pairs, 'guide': guide, **options}

    def test_route_follows_guide_and_keeps_drc_clear(self):
        source = pads_board()
        operation = self.operation([SIG])
        plan = probe(source, operation)
        self.assertEqual((len(plan.tracks), len(plan.vias)), (1, 0))
        self.assertIn([16.0, 16.0], plan.tracks[0]['points'])
        self.assertIn([26.0, 16.0], plan.tracks[0]['points'])
        result = project.apply(source, [operation])
        issues = project.check(result, 'pcb')['pcb']
        self.assertFalse(any(issue['code'] in ('short', 'clearance') for issue in issues), issues)
        self.assertFalse(any(issue['code'] == 'unrouted' and issue['message'].startswith('SIG 网络')
                             for issue in issues), issues)

    def test_parallel_batch_offsets_routes_and_rejects_added_clearance(self):
        source = pads_board()
        connections = [SIG, [['AuxA'], ['AuxB']]]
        operation = self.operation(connections)
        plan = probe(source, operation)
        self.assertEqual(len(plan.tracks), 2)
        self.assertEqual({track['net'] for track in plan.tracks}, {'SIG', 'AUX'})
        self.assertNotEqual(plan.tracks[0]['points'][1][1], plan.tracks[1]['points'][1][1])
        result = project.apply(source, [operation])
        self.assertEqual(project.check(result, 'all'), {'schematic': [], 'pcb': []})

    def test_route_around_existing_copper_and_check_design_rules(self):
        source = pads_board(obstacle=True)
        operation = self.operation([SIG], [[16, 12], [24, 12]])
        plan = probe(source, operation)
        centerline = LineString(plan.tracks[0]['points'])
        self.assertGreater(centerline.distance(LineString([(19.4, 12), (20.6, 12)])), 0)
        result = project.apply(source, [operation])
        codes = {issue['code'] for issue in project.check(result, 'pcb')['pcb']}
        self.assertNotIn('short', codes)
        self.assertNotIn('clearance', codes)

    def test_via_option_connects_different_surface_layers(self):
        source = pads_board(split_layers=True)
        operation = self.operation([SIG], allow_vias=True)
        plan = probe(source, operation)
        self.assertEqual((len(plan.tracks), len(plan.vias)), (1, 1))
        self.assertEqual(plan.vias[0]['at'], (34, 12))
        blocked = probe(source, self.operation([SIG]))
        self.assertFalse(blocked.tracks)
        self.assertIn('共同铜层', blocked.details['sketch_route']['rows'][0]['text'])

    def test_rejects_bad_guides_stale_airwires_and_invalid_options(self):
        source = pads_board()
        invalid = [self.operation([SIG], [[16, 16]]),
                   self.operation([SIG], [[16, 16], [16, 16]]),
                   self.operation([SIG], angle=0),
                   self.operation([SIG], allow_vias=1),
                   self.operation([[['unknown'], ['SignalB']]])]
        for operation in invalid:
            with self.subTest(operation=operation), self.assertRaises(ProjectError):
                probe(source, operation)
        routed = project.apply(source, [self.operation([SIG])])
        with self.assertRaisesRegex(ProjectError, '变化'):
            probe(routed, self.operation([SIG]))


if __name__ == '__main__':
    unittest.main()
