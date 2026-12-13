from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from shapely import union_all
from shapely.geometry import Point, Polygon, box

from gencircuit import board, pours, project, storage
from gencircuit.export import manufacturing_layers


def sample():
    path = Path(__file__).resolve().parents[1] / 'examples' / 'copper-pours.json'
    return project.apply(project.blank('铺铜演示板'), json.loads(path.read_text(encoding='utf-8'))['ops'])


def filled(layout):
    return {name: union_all([island.polygon for island in islands]) for name, islands in board.fill_pours(layout).items()}


def codes(document):
    return {issue['code'] for issue in project.check(document, 'pcb')['pcb']}


class CopperPoursTests(unittest.TestCase):
    def setUp(self):
        self.doc = sample()
        self.layout = self.doc['pcb']

    def test_solid_and_thermal_polygons_follow_board_and_net_clearances(self):
        geometry = filled(self.layout)
        top, power, inner = (geometry[identity] for identity in ('TopGround', 'TopSupply', 'InnerGround'))
        self.assertEqual(project.check(self.doc, 'all'), {'schematic': [], 'pcb': []})
        self.assertAlmostEqual(top.bounds[0], 0.25, delta=0.002)
        self.assertFalse(top.intersects(Point(18, 1)))
        self.assertGreaterEqual(top.distance(Point(19, 8)), 1.75)
        self.assertGreaterEqual(power.distance(Point(19, 8)), 1.75)
        self.assertFalse(top.intersects(box(24, 15, 28, 20)))
        self.assertTrue(inner.covers(box(24, 15, 28, 20)))
        self.assertGreaterEqual(top.distance(power), 0.55)
        self.assertGreaterEqual(top.distance(Point(10, 5)), 0.9 + 0.55)
        self.assertTrue(power.covers(Point(11.05, 5)))
        self.assertFalse(power.covers(Point(10.74, 5.74)))
        self.assertFalse(inner.covers(Point(6, 14)))
        self.assertTrue(inner.covers(Point(6.24, 14)))

    def test_priorities_and_discarded_islands_affect_fabricated_area(self):
        original = filled(self.layout)
        priorities = {zone['id']: zone['priority'] for zone in self.layout['pours']}
        self.assertGreater(priorities['TopSupply'], priorities['TopGround'])
        result = project.apply(self.doc, [{'op': 'pour.update', 'id': 'TopGround', 'priority': 10}])
        reordered = filled(result['pcb'])
        self.assertGreater(reordered['TopGround'].area, original['TopGround'].area)
        self.assertLess(reordered['TopSupply'].area, original['TopSupply'].area)
        self.assertIn('unrouted', codes(result))
        shape = {'type': 'circle', 'center': [20, 19], 'radius': 1}
        floating = project.apply(self.doc, [{'op': 'pour.add', 'id': 'Floating', 'shape': shape, 'priority': 5}])
        geometry = filled(floating['pcb'])
        self.assertTrue(geometry['Floating'].is_empty)
        self.assertTrue(geometry['TopGround'].equals(original['TopGround']))
        kept = project.apply(floating, [{'op': 'pour.update', 'id': 'Floating', 'keep_islands': True}])
        geometry = filled(kept['pcb'])
        self.assertGreater(geometry['Floating'].area, 3.1)
        self.assertGreaterEqual(geometry['TopGround'].distance(geometry['Floating']), 0.2)
        self.assertIn('pour-island', codes(kept))

    def test_cut_copper_reconnects_only_through_correct_via_spans(self):
        result = project.apply(self.doc, [{'op': 'keepout.add', 'id': 'SplitTop', 'layers': ['F.Cu'], 'blocks': ['pour'],
                                           'shape': {'type': 'rect', 'bounds': [20.7, -1, 21, 23]}}])
        fills = board.fill_pours(result['pcb'])
        self.assertEqual(len(fills['TopGround']), 2)
        issues, airwires = board.analyze(result['pcb'], fills=fills)
        self.assertFalse(any(set(members) == {('TP1', '1'), ('TP2', '1')} for members in airwires))
        self.assertEqual({issue['code'] for issue in issues}, {'unrouted'})
        removed = project.apply(result, [{'op': 'pour.remove', 'id': 'InnerGround'}])
        self.assertIn((('TP1', '1'), ('TP2', '1')), board.analyze(removed['pcb'])[1])

    def test_positive_region_decomposition_preserves_holes_and_area(self):
        fills = board.fill_pours(self.layout)
        inner = fills['InnerGround'][0]
        self.assertGreaterEqual(len(inner.polygon.interiors), 3)
        pieces = [Polygon(ring) for ring in pours.filled_rings(inner)]
        self.assertTrue(all(piece.is_valid and len(piece.interiors) == 0 for piece in pieces))
        self.assertLess(inner.polygon.symmetric_difference(union_all(pieces)).area, 1e-8)
        outputs = manufacturing_layers(self.layout, fills)
        self.assertEqual(outputs['In1.Cu.gbr'].count('G36*'), len(pieces))
        self.assertNotIn('%LPC*%', outputs['In1.Cu.gbr'])
        self.assertNotIn('G36*', outputs['B.Cu.gbr'])

    def test_mesh_orientation_and_connectivity(self):
        geometries = {}
        for style in ('grid90', 'grid45'):
            updated = project.apply(self.doc, [{'op': 'pour.update', 'id': 'TopGround', 'fill_style': style,
                                                'grid_pitch': 2, 'grid_width': 0.28}])
            mesh = filled(updated['pcb'])['TopGround']
            geometries[style] = mesh
            self.assertTrue(mesh.covers(Point(16, 16)))
            self.assertFalse(mesh.intersects(box(24, 15, 28, 20)))
            self.assertFalse(mesh.covers(Point(19, 8)))
            self.assertLess(mesh.area, filled(self.layout)['TopGround'].area * 0.7)
            self.assertEqual(project.check(updated, 'all'), {'schematic': [], 'pcb': []})
        self.assertTrue(geometries['grid90'].covers(Point(16, 17)))
        self.assertFalse(geometries['grid45'].covers(Point(16, 17)))

    def test_mesh_density_and_locked_shape_validation(self):
        with self.assertRaisesRegex(project.ProjectError, '网格太密'):
            project.apply(self.doc, [{'op': 'pour.update', 'id': 'TopGround', 'fill_style': 'grid45', 'grid_pitch': 0.15, 'grid_width': 0.08}])
        with self.assertRaisesRegex(project.ProjectError, '线宽必须小于'):
            project.apply(self.doc, [{'op': 'pour.update', 'id': 'TopGround', 'fill_style': 'grid90', 'grid_pitch': 0.3}])
        locked = project.apply(self.doc, [{'op': 'pour.update', 'id': 'TopGround', 'locked': True}])
        edit_shape = {'op': 'pour.update', 'id': 'TopGround', 'shape': {'type': 'rect', 'bounds': [2, 2, 35, 21]}}
        with self.assertRaisesRegex(project.ProjectError, '轮廓已锁定'):
            project.apply(locked, [edit_shape])
        edited = project.apply(locked, [{'op': 'pour.update', 'id': 'TopGround', 'locked': False}, edit_shape])
        self.assertEqual(edited['pcb']['pours'][0]['shape'], edit_shape['shape'])


class DesignRulesTests(unittest.TestCase):
    def setUp(self):
        self.doc = sample()

    def test_net_classes_provide_defaults_and_check_both_sides(self):
        operations = [
            {'op': 'track.add', 'id': 'PowerLine', 'net': 'VCC', 'layer': 'In2.Cu', 'points': [[5, 17], [12, 17]]},
            {'op': 'track.add', 'id': 'GroundLine', 'net': 'GND', 'layer': 'In2.Cu', 'points': [[5, 17.8], [12, 17.8]]},
            {'op': 'via.add', 'id': 'PowerVia', 'net': 'VCC', 'at': [10, 6]},
        ]
        result = project.apply(self.doc, operations)
        self.assertEqual(result['pcb']['tracks'][0]['width'], 0.45)
        self.assertEqual(result['pcb']['vias'][-1]['diameter'], 0.85)
        self.assertEqual(result['pcb']['vias'][-1]['drill'], 0.4)
        self.assertIn('clearance', codes(result))
        result = project.apply(result, [{'op': 'track.update', 'id': 'PowerLine', 'width': 0.2}])
        self.assertIn('track-width', codes(result))

    def test_keepout_checks_extent_span_and_layer(self):
        ops = [
            {'op': 'track.add', 'id': 'Top', 'net': 'GND', 'layer': 'F.Cu', 'points': [[20, 16], [32, 16]]},
            {'op': 'track.add', 'id': 'Bottom', 'net': 'GND', 'layer': 'B.Cu', 'points': [[20, 16], [32, 16]]},
            {'op': 'via.add', 'id': 'BlindIn', 'net': 'GND', 'at': [26, 18], 'span': ['F.Cu', 'In1.Cu']},
            {'op': 'via.add', 'id': 'BuriedIn', 'net': 'GND', 'at': [26, 19], 'span': ['In1.Cu', 'In2.Cu']},
            {'op': 'pcb.place', 'ref': 'TP2', 'at': [28.75, 18]},
        ]
        result = project.apply(self.doc, ops)
        issues = {tuple(issue['object']): issue['code'] for issue in project.check(result, 'pcb')['pcb'] if issue['code'].startswith('keepout-')}
        self.assertEqual(issues, {('track', 'Top'): 'keepout-track', ('via', 'BlindIn'): 'keepout-via', ('placement', 'TP2'): 'keepout-placement'})

    def test_region_validation_is_atomic(self):
        original = deepcopy(self.doc)
        with self.assertRaisesRegex(project.ProjectError, r'第 2 条操作.*只能加入一个'):
            project.apply(self.doc, [{'op': 'keepout.remove', 'id': 'RadioGap'}, {'op': 'netclass.add', 'name': 'Conflict', 'nets': ['VCC']}])
        self.assertEqual(self.doc, original)
        with self.assertRaisesRegex(project.ProjectError, '找不到网络'):
            project.apply(self.doc, [{'op': 'pour.update', 'id': 'TopSupply', 'net': 'MISSING'}])
        with self.assertRaisesRegex(project.ProjectError, '铺铜 .* 不在当前叠层'):
            project.apply(self.doc, [{'op': 'pcb.stackup', 'count': 2}])
        with self.assertRaisesRegex(project.ProjectError, '至少一项'):
            project.apply(self.doc, [{'op': 'keepout.update', 'id': 'RadioGap', 'blocks': []}])

    def test_sync_follows_renamed_nets_and_flags_removed_pour_net(self):
        updated = project.apply(self.doc, [{'op': 'label.update', 'id': 'L2', 'name': 'VDD'}, {'op': 'pcb.sync'}])
        self.assertEqual(updated['pcb']['net_classes'][0]['nets'], ['VDD'])
        self.assertEqual(updated['pcb']['pours'][1]['net'], 'VDD')
        self.assertFalse(codes(updated))
        updated = project.apply(updated, [{'op': 'wire.remove', 'id': 'W2'}, {'op': 'label.remove', 'id': 'L2'}, {'op': 'pcb.sync'}])
        self.assertFalse(updated['pcb']['net_classes'][0]['nets'])
        self.assertFalse(board.fill_pours(updated['pcb'])['TopSupply'])
        self.assertIn('unknown-net', codes(updated))

    def test_v2_migration_preserves_layer_data_and_revision(self):
        legacy = deepcopy(self.doc)
        legacy['format'], legacy['revision'] = 2, 13
        del legacy['library']
        legacy['schematic'] = {field: legacy['schematic']['sheets'][0][field] for field in ('parts', 'wires', 'labels')}
        for field in (*project.PCB_REGION_FIELDS, *project.PCB_SILK_FIELDS, *project.PCB_PAD_FIELDS):
            del legacy['pcb'][field]
        for place in legacy['pcb']['placements']:
            del place['side']
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'old.gcp'
            data = json.dumps(legacy).encode('utf-8')
            path.write_bytes(data)
            migrated, stamp = storage.load(path)
            self.assertEqual(path.read_bytes(), data)
            self.assertEqual(migrated['format'], project.FORMAT)
            self.assertEqual(migrated['revision'], 13)
            self.assertEqual(migrated['pcb']['vias'], legacy['pcb']['vias'])
            for field in project.PCB_REGION_FIELDS:
                self.assertEqual(migrated['pcb'][field], [])
            committed, _ = storage.save(path, migrated, stamp)
            self.assertEqual(committed['revision'], 14)
            self.assertEqual(storage.load(path)[0], committed)
