import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from gencircuit import arrange, library, project, schematic, storage
from gencircuit.demo import led_demo


def boxes(document, view, key):
    section = document['pcb'] if view == 'pcb' else document['schematic']['sheets'][0]
    fields = {'graphic': ('graphics', 'id'), 'part': ('parts', 'ref'), 'placement': ('placements', 'ref')}
    collection, identity = fields[key]
    return {item[identity]: arrange.bounds(view, key, item, library.BUILTIN, {}) for item in section[collection]}


def rectangles():
    return project.apply(project.blank(), [
        {'op': 'graphic.add', 'type': 'rect', 'id': f'Box{index}', 'points': points, 'width': 2}
        for index, points in enumerate(([[0, 0], [10, 16]], [[19, 14], [39, 20]], [[80, 30], [110, 42]], [[130, -30], [139, -8]]), 1)
    ])


def arrange_op(action, mode, objects=None, **fields):
    return {'op': f'selection.{action}', 'mode': mode, 'objects': objects or [['graphic', f'Box{index}'] for index in range(1, 4)], **fields}


class ArrangeTests(unittest.TestCase):
    def test_schematic_alignment_positions_and_fixed_reference(self):
        original = rectangles()
        before = boxes(original, 'schematic', 'graphic')
        reference = ['graphic', 'Box4']
        axes = {'left': 0, 'top': 1, 'right': 2, 'bottom': 3}
        for mode, axis in axes.items():
            with self.subTest(mode=mode):
                result = project.apply(original, [arrange_op('align', mode, reference=reference)])
                after = boxes(result, 'schematic', 'graphic')
                self.assertEqual({limits[axis] for limits in after.values()}, {before['Box4'][axis]})
                self.assertEqual(before['Box4'], after['Box4'])
        for mode, axis in (('center-x', 0), ('center-y', 1)):
            result = project.apply(original, [arrange_op('align', mode)])
            after = boxes(result, 'schematic', 'graphic')
            centers = {arrange.feature(after[key], axis, 'center') for key in ('Box1', 'Box2', 'Box3')}
            self.assertEqual(len(centers), 1)
        self.assertEqual(boxes(original, 'schematic', 'graphic'), before)

    def test_equal_gaps_edge_steps_and_fixed_center_steps(self):
        original = rectangles()
        before = boxes(original, 'schematic', 'graphic')
        result = project.apply(original, [arrange_op('distribute', 'horizontal-gap')])
        after = boxes(result, 'schematic', 'graphic')
        self.assertEqual((after['Box1'], after['Box3']), (before['Box1'], before['Box3']))
        self.assertEqual(after['Box2'][0] - after['Box1'][2], after['Box3'][0] - after['Box2'][2])
        result = project.apply(original, [arrange_op('distribute', 'left')])
        after = boxes(result, 'schematic', 'graphic')
        self.assertEqual([after[f'Box{index}'][0] for index in range(1, 4)], [-1, 39, 79])
        result = project.apply(original, [arrange_op('distribute', 'vertical-edge-step', spacing=7)])
        after = boxes(result, 'schematic', 'graphic')
        self.assertEqual(after['Box2'][1] - after['Box1'][3], 7)
        self.assertEqual(after['Box3'][1] - after['Box2'][3], 7)
        result = project.apply(original, [arrange_op('distribute', 'vertical-center-step', spacing=25)])
        after = boxes(result, 'schematic', 'graphic')
        self.assertEqual([arrange.feature(after[f'Box{index}'], 1, 'center') for index in range(1, 4)], [8, 33, 58])

    def test_grid_moves_symbol_without_detaching_wire(self):
        original = project.apply(project.blank(), [
            {'op': 'part.add', 'symbol': 'resistor', 'at': [3, 7]},
            {'op': 'part.add', 'symbol': 'resistor', 'at': [213, 7]},
            {'op': 'wire.add', 'points': [{'pin': ['R1', '2']}, {'pin': ['R2', '1']}]},
        ])
        result = project.apply(original, [arrange_op('align', 'grid', [['part', 'R1']], grid=10)])
        original_sheet, sheet = (document['schematic']['sheets'][0] for document in (original, result))
        self.assertEqual(sheet['parts'][0]['at'], [0, 10])
        self.assertEqual(sheet['wires'], original_sheet['wires'])
        self.assertEqual(schematic.analyze(result['schematic'])[0], schematic.analyze(original['schematic'])[0])

    def test_pcb_footprints_and_keepout_are_applied_atomically(self):
        original = led_demo()
        objects = [['placement', ref] for ref in ('J1', 'R1', 'D1')]
        aligned = project.apply(original, [arrange_op('align', 'top', objects, view='pcb')])
        after = boxes(aligned, 'pcb', 'placement')
        self.assertAlmostEqual(after['J1'][1], after['D1'][1], places=6)
        self.assertAlmostEqual(after['R1'][1], after['D1'][1], places=6)
        blocked = project.apply(original, [
            {'op': 'keepout.add', 'shape': {'type': 'rect', 'bounds': [15, 15, 25, 20]}, 'blocks': ['placement']},
            {'op': 'pcb.place', 'ref': 'J1', 'at': [7, 19]},
        ])
        with self.assertRaisesRegex(project.ProjectError, '禁止放置元件'):
            project.apply(blocked, [arrange_op('align', 'top', objects, view='pcb', reference=['placement', 'J1'])])
        self.assertEqual(next(row for row in blocked['pcb']['placements'] if row['ref'] == 'R1')['at'], [19, 11.73])
        for command in (arrange_op('align', 'grid'), arrange_op('align', 'bottom', [['wire', 'W1']]),
                        arrange_op('distribute', 'horizontal-gap', spacing=1), arrange_op('distribute', 'vertical-center-step', spacing=-1)):
            with self.subTest(command=command), self.assertRaises(project.ProjectError):
                project.apply(rectangles(), [command])

    def test_cli_reads_schema_and_writes_arrangement(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'layout.gcp'
            saved, _ = storage.save(target, rectangles())
            cli = [sys.executable, '-m', 'gencircuit']
            schema = subprocess.run([*cli, 'schema'], check=True, capture_output=True, encoding='utf-8')
            self.assertIn('horizontal-edge-step', json.loads(schema.stdout)['selection']['distribute_modes'])
            batch = {'base_revision': saved['revision'], 'ops': [arrange_op('align', 'bottom', sheet='P1')]}
            output = subprocess.run([*cli, 'apply', str(target), '--ops', '-'], input=json.dumps(batch), check=True,
                                    capture_output=True, encoding='utf-8')
            self.assertTrue(json.loads(output.stdout)['changed'])
            after, _ = storage.load(target)
            bounds = boxes(after, 'schematic', 'graphic')
            self.assertEqual({bounds[f'Box{index}'][3] for index in range(1, 4)}, {43})
