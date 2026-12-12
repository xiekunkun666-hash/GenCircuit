from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from gencircuit import board, layout_transfer, library, project, storage
from gencircuit.demo import led_demo
from gencircuit.references import UID


def placements_by_uid(document):
    return {place[UID]: place for place in document['pcb']['placements']}


class LayoutTransferTests(unittest.TestCase):
    def setUp(self):
        self.document = led_demo()
        self.catalog = library.Catalog(self.document['library'])

    def test_plan_scales_origins_from_both_minima_in_selection_order(self):
        before = deepcopy(self.document)
        refs = ['D1', 'J1', 'R1']
        identities = {place['ref']: place[UID] for place in self.document['pcb']['placements']}
        expected = [{'source_ref': ref, 'ref': ref, UID: identities[ref], 'offset': offset}
                    for ref, offset in zip(refs, ([30, 0], [0, 5], [14, 0]))]
        self.assertEqual(layout_transfer.plan(self.document, refs), expected)
        self.assertEqual(layout_transfer.plan(self.document, refs[::-1]), expected[::-1])
        scaled = layout_transfer.plan(self.document, refs, scale=0.25)
        self.assertEqual([row['offset'] for row in scaled], [[75, 0], [0, 12.5], [35, 0]])
        self.assertEqual(self.document, before)

    def test_preview_and_apply_preserve_pcb_properties_and_routes_outside_outline(self):
        document = project.apply(self.document, [
            {'op': 'part.update', 'ref': 'R1', 'rotation': 180},
            {'op': 'pcb.place', 'ref': 'R1', 'side': 'bottom', 'rotation': 90},
            {'op': 'pcb.component.update', 'ref': 'R1', 'value': 'PCB value'},
            {'op': 'via.add', 'net': 'GND', 'at': [14, 20]},
        ])
        before = deepcopy(document)
        data = {'refs': ['R1', 'J1'], 'at': [-40, -20], 'scale': 0.25}
        rows = layout_transfer.plan(document, data['refs'], scale=data['scale'])
        index = placements_by_uid(document)
        destinations = {'R1': [-5, -20], 'J1': [-40, -7.5]}
        preview = layout_transfer.positioned(rows, data['at'], index)
        self.assertEqual(preview, [{**index[row[UID]], 'at': destinations[row['ref']]} for row in rows])
        self.assertIsNot(preview[0], index[rows[0][UID]])
        self.assertEqual(document, before)

        layout_transfer.apply(document, data, self.catalog)
        for place in before['pcb']['placements']:
            if place['ref'] in destinations:
                place['at'] = destinations[place['ref']]
        self.assertEqual(document, before)
        project.validate(document, self.catalog)

    def test_matches_uid_when_both_sides_are_independently_renamed(self):
        document = project.apply(self.document, [
            {'op': 'designator.rename', 'view': 'schematic', 'ref': 'R1', 'new_ref': 'R7'},
            {'op': 'designator.rename', 'view': 'pcb', 'ref': 'R1', 'new_ref': 'R8'},
            {'op': 'designator.rename', 'view': 'pcb', 'ref': 'D1', 'new_ref': 'R7'},
        ])
        identity = next(part[UID] for part in document['schematic']['sheets'][0]['parts'] if part['ref'] == 'R7')
        rows = layout_transfer.plan(document, ['R7'])
        self.assertEqual(rows, [{'source_ref': 'R7', 'ref': 'R8', UID: identity, 'offset': [0, 0]}])
        renamed = project.apply(document, [{'op': 'designator.rename', 'view': 'pcb', 'ref': 'R8', 'new_ref': 'R9'}])
        at = [8, 12]
        preview = layout_transfer.positioned(rows, at, placements_by_uid(renamed))
        self.assertEqual(preview, [{**placements_by_uid(renamed)[identity], 'at': at}])
        self.assertEqual(preview[0]['ref'], 'R9')

        expected = deepcopy(renamed)
        placements_by_uid(expected)[identity]['at'] = at
        layout_transfer.apply(renamed, {'refs': ['R7'], 'at': at}, self.catalog)
        self.assertEqual(renamed, expected)

    def test_missing_pcb_uid_does_not_fall_back_to_the_same_ref(self):
        refs = ['J1', 'R1']
        rows = layout_transfer.plan(self.document, refs)
        document = project.apply(self.document, [
            {'op': 'designator.rename', 'view': 'pcb', 'ref': 'R1', 'new_ref': 'R8'},
            {'op': 'designator.rename', 'view': 'pcb', 'ref': 'D1', 'new_ref': 'R1'},
            {'op': 'pcb.remove', 'ref': 'R8'},
        ])
        before = deepcopy(document)
        index = placements_by_uid(document)
        with self.assertRaisesRegex(project.ProjectError, 'R1.*PCB.*UID'):
            layout_transfer.positioned(rows, [3, 5], index)
        with self.assertRaisesRegex(project.ProjectError, 'R1.*PCB.*UID'):
            layout_transfer.apply(document, {'refs': refs, 'at': [3, 5]}, self.catalog)
        self.assertEqual(document, before)

    def test_only_refs_from_the_explicit_or_default_sheet_are_accepted(self):
        document = project.apply(self.document, [
            {'op': 'sheet.add', 'id': 'Aux'},
            {'op': 'part.add', 'sheet': 'Aux', 'symbol': 'resistor', 'ref': 'R2', 'at': [-5, 15]},
            {'op': 'pcb.sync'},
        ])
        before = deepcopy(document)
        rows = layout_transfer.plan(document, ['R2'], sheet='Aux')
        self.assertEqual([(row['source_ref'], row['offset']) for row in rows], [('R2', [0, 0])])
        for options, message in (
            ({'refs': ['J1', 'R2']}, '图页 P1.*R2'),
            ({'refs': ['R2', 'J1'], 'sheet': 'Aux'}, '图页 Aux.*J1'),
            ({'refs': ['J1', 'R99'], 'sheet': 'P1'}, '图页 P1.*R99'),
            ({'refs': ['J1'], 'sheet': 'Unknown'}, '图页.*Unknown'),
        ):
            with self.subTest(options=options), self.assertRaisesRegex(project.ProjectError, message):
                layout_transfer.apply(document, {**options, 'at': [6, 8]}, self.catalog)
            self.assertEqual(document, before)
        layout_transfer.apply(document, {'refs': ['R2'], 'sheet': 'Aux', 'at': [6, 8]}, self.catalog)
        placements_by_uid(before)[rows[0][UID]]['at'] = [6, 8]
        self.assertEqual(document, before)

    def test_invalid_selection_scale_and_coordinates_are_atomic(self):
        before = deepcopy(self.document)
        data = {'refs': ['J1', 'R1'], 'at': [10, 10]}
        cases = [
            ('empty', {'refs': []}, '请选择'),
            ('duplicate', {'refs': ['J1', 'J1']}, '不能重复'),
            ('too many', {'refs': ['J1'] * (layout_transfer.MAX_PARTS + 1)}, '请选择'),
            ('invalid ref', {'refs': ['J1', []]}, '位号'),
            ('invalid anchor', {'at': [100001, 0]}, '布局锚点'),
            ('invalid anchor shape', {'at': [0]}, '布局锚点'),
            ('invalid offset', {'scale': 1000}, '布局偏移'),
            ('invalid last destination', {'at': [99999, 0]}, 'R1.*坐标'),
        ]
        cases.extend((f'scale {scale}', {'scale': scale}, '布局传递比例')
                     for scale in (0, -1, float('inf'), float('nan'), True, '0.1', 100001))
        for case, override, message in cases:
            with self.subTest(case=case), self.assertRaisesRegex(project.ProjectError, message):
                layout_transfer.apply(self.document, {**data, **override}, self.catalog)
            self.assertEqual(self.document, before)

    def test_keepouts_check_rotated_body_on_correct_side_before_moving_any(self):
        keepout = {'op': 'keepout.add', 'shape': {'type': 'rect', 'bounds': [23.75, 10.9, 24.25, 11.3]}}
        allowed = project.apply(self.document, [
            {'op': 'pcb.component.update', 'ref': 'R1', 'footprint': 'R_0603'},
            {'op': 'pcb.place', 'ref': 'R1', 'side': 'bottom', 'rotation': 90},
            {**keepout, 'id': 'TopOnly', 'layers': ['F.Cu'], 'blocks': ['placement']},
            {**keepout, 'id': 'TrackOnly', 'layers': ['B.Cu'], 'blocks': ['track']},
        ])
        data = {'refs': ['J1', 'R1'], 'at': [10, 10]}
        rows = layout_transfer.plan(allowed, data['refs'])
        preview = layout_transfer.positioned(rows, data['at'], placements_by_uid(allowed))
        layers = board.copper_layers(allowed['pcb'])
        layout_transfer.check(preview, board.Keepouts(allowed['pcb'], self.catalog), layers)

        blocked = project.apply(allowed, [{**keepout, 'id': 'BottomOnly', 'layers': ['B.Cu'], 'blocks': ['placement']}])
        before = deepcopy(blocked)
        with self.assertRaisesRegex(project.ProjectError, 'R1.*禁止放置元件.*BottomOnly'):
            layout_transfer.check(preview, board.Keepouts(blocked['pcb'], self.catalog), layers)
        with self.assertRaisesRegex(project.ProjectError, 'R1.*禁止放置元件.*BottomOnly'):
            layout_transfer.apply(blocked, data, self.catalog)
        self.assertEqual(blocked, before)

    def test_cli_preview_and_revision_checked_apply_agree(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'transfer.gcp'
            original, _ = storage.save(target, self.document)
            command = [sys.executable, '-m', 'gencircuit']
            preview = json.loads(subprocess.check_output([*command, 'layout-transfer', str(target), '--sheet', 'P1',
                                                          '--ref', 'R1', '--ref', 'J1', '--at', '8', '12', '--scale', '0.2']))
            self.assertEqual(storage.load(target)[0], original)
            self.assertEqual([row['at'] for row in preview['rows']], [[36, 12], [8, 22]])
            batch = {'base_revision': preview['revision'], 'ops': [
                {'op': 'pcb.transfer_layout', 'refs': ['R1', 'J1'], 'sheet': 'P1', 'at': [8, 12], 'scale': preview['scale']},
            ]}
            input_data = json.dumps(batch).encode('utf-8')
            applied = json.loads(subprocess.check_output([*command, 'apply', str(target), '--ops', '-'], input=input_data))
            updated, _ = storage.load(target)
            self.assertTrue(applied['changed'])
            self.assertEqual(updated['revision'], original['revision'] + 1)
            placed = placements_by_uid(updated)
            for row in preview['rows']:
                self.assertEqual({key: placed[row[UID]][key] for key in ('at', 'rotation', 'side')},
                                 {key: row[key] for key in ('at', 'rotation', 'side')})
            self.assertEqual(updated['pcb']['tracks'], original['pcb']['tracks'])
            result = subprocess.run([*command, 'apply', str(target), '--ops', '-'], input=input_data, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(storage.load(target)[0], updated)
