import csv
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from gencircuit import bom, exchange, export, fragments, jump, layout_transfer, placement, project, schematic, search, storage
from tests.test_sheets import pin


def example_ops():
    path = Path(__file__).resolve().parents[1] / 'examples' / 'schematic-shields.json'
    return json.loads(path.read_text(encoding='utf-8'))['ops']


def example():
    return project.apply(project.blank('接口探针与备选电路'), example_ops())


class SchematicShieldTests(unittest.TestCase):
    def test_probe_sync_and_manufacturing_outputs(self):
        document = example()
        self.assertEqual(project.check(document, 'all'), {'schematic': [], 'pcb': []})
        graph, layout = document['schematic'], document['pcb']
        self.assertEqual(layout['nets'], [{'name': 'INPUT', 'pins': [['R1', '1'], ['TP1', '1']]},
                                          {'name': 'OUTPUT', 'pins': [['R1', '2'], ['TP2', '1']]}])
        self.assertEqual({(row['ref'], row['footprint']) for row in layout['placements']},
                         {('TP1', 'TP_1.8'), ('TP2', 'TP_1.8'), ('R1', 'R_0603')})
        self.assertEqual({row['references'] for row in bom.grouped_rows(document)}, {'R1', 'TP1'})
        self.assertEqual({row['Designator'] for row in placement.rows(document)}, {'R1', 'TP1', 'TP2'})
        membership = {}
        schematic.analyze(graph, membership)
        self.assertEqual(membership['P1']['pin'], {'R1.1': 'INPUT', 'R1.2': 'OUTPUT', 'TP1.1': 'INPUT', 'TP2.1': 'OUTPUT'})
        self.assertEqual(set(membership['P1']['wire']), {'Input', 'Output'})
        self.assertEqual(jump.report(document, {'kind': 'object', 'field': 'net', 'text': 'SPARE'})['count'], 0)
        self.assertEqual(jump.report(document, {'kind': 'object', 'field': 'net', 'text': 'INPUT'})['count'], 1)
        with TemporaryDirectory() as folder:
            target = Path(folder) / 'tested.gcp'
            storage.save(target, document)
            command = subprocess.run([sys.executable, '-m', 'gencircuit', 'netlist', str(target), '--objects'],
                                     capture_output=True, encoding='utf-8', timeout=15)
            self.assertEqual(command.returncode, 0, command.stderr or command.stdout)
            result = json.loads(command.stdout)
            self.assertEqual({row['ref']: (row['net'], row['at']) for row in result['testpoints']},
                             {'TP1': ('INPUT', [-95, 0]), 'TP2': ('OUTPUT', [111, 0])})
            self.assertNotIn('R2', result['part_sheets'])
            self.assertEqual(result['objects'], membership)
            target_bom = Path(folder) / 'parts.csv'
            export.write_bom(document, target_bom)
            with target_bom.open(encoding='utf-8-sig', newline='') as stream:
                self.assertEqual([row['Reference'] for row in csv.DictReader(stream)], ['R1', 'TP1'])

    def test_mask_only_excludes_fully_covered_objects_and_partial_pins(self):
        document = project.apply(project.blank(), [
            {'op': 'part.add', 'symbol': 'resistor', 'at': [0, 0]},
            {'op': 'part.add', 'symbol': 'resistor', 'at': [180, 0]},
            {'op': 'wire.add', 'id': 'Bridge', 'points': [pin('R1', '2'), pin('R2')]},
            {'op': 'label.add', 'name': 'BRIDGE', 'anchor': [75, 0]},
            {'op': 'noconnect.set', 'ref': 'R1', 'pin': '1', 'enabled': True},
            {'op': 'noconnect.set', 'ref': 'R2', 'pin': '2', 'enabled': True},
            {'op': 'mask.add', 'id': 'PinOnly', 'points': [[163, 12], [134, -12]]},
        ])
        diagram = document['schematic']
        membership = {}
        nets, issues, _ = schematic.analyze(diagram, membership)
        self.assertEqual(nets, [{'name': 'BRIDGE', 'pins': [['R1', '2']]}])
        self.assertEqual(issues, [])
        self.assertEqual(membership['P1']['wire'], {'Bridge': 'BRIDGE'})
        self.assertNotIn('R2.1', membership['P1']['pin'])
        self.assertEqual(diagram['sheets'][0]['mask_regions'][0]['points'], [[134, -12], [163, 12]])
        self.assertEqual({row['references'] for row in bom.grouped_rows(document)}, {'R1', 'R2'})
        restored = project.apply(document, [{'op': 'mask.update', 'id': 'PinOnly', 'enabled': False}])
        self.assertEqual(schematic.analyze(restored['schematic'])[0], [{'name': 'BRIDGE', 'pins': [['R1', '2'], ['R2', '1']]}])
        self.assertEqual(restored['schematic']['sheets'][0]['wires'], diagram['sheets'][0]['wires'])

    def test_shield_flags_and_selective_pcb_changes(self):
        document = example()
        changed = project.apply(document, [
            {'op': 'part.shield', 'refs': ['TP1'], 'in_bom': True, 'to_pcb': False},
            {'op': 'mask.update', 'id': 'Spare', 'enabled': False},
        ])
        self.assertEqual({row['references'] for row in bom.grouped_rows(changed)}, {'R1', 'R2', 'TP1'})
        nets, _, _ = schematic.analyze(changed['schematic'])
        self.assertIn(['TP1', '1'], next(net['pins'] for net in nets if net['name'] == 'INPUT'))
        report = exchange.Transfer(changed, 'pcb').report()
        self.assertIn(('remove', 'TP1'), {(row['kind'], row['subject']) for row in report['rows']})
        self.assertIn(('add', 'R2'), {(row['kind'], row['subject']) for row in report['rows']})
        with self.assertRaisesRegex(project.ProjectError, '不转到 PCB'):
            layout_transfer.plan(changed, ['TP1'])
        remove = next(row['id'] for row in report['rows'] if row['kind'] == 'remove')
        applied = project.apply(changed, [{'op': 'sync.apply', 'target': 'pcb', 'preview': report['preview'], 'changes': [remove]}])
        self.assertEqual({row['ref'] for row in applied['pcb']['placements']}, {'R1', 'TP2'})
        self.assertEqual(applied['pcb']['nets'][0]['pins'], [['R1', '1']])

    def test_parent_region_masks_nested_sheets_and_reopening_restores_connectivity(self):
        document = project.apply(project.blank(), [
            {'op': 'sheet.add', 'id': 'Child', 'name': '子模块'},
            {'op': 'sheet.add', 'id': 'Leaf', 'name': '末端模块'},
            {'op': 'port.add', 'sheet': 'Child', 'id': 'InputPort', 'name': 'INPUT', 'anchor': [0, 0], 'direction': 'input'},
            {'op': 'part.add', 'sheet': 'Child', 'symbol': 'resistor', 'ref': 'R1', 'at': [100, 0]},
            {'op': 'wire.add', 'sheet': 'Child', 'points': [[0, 0], pin('R1')]},
            {'op': 'noconnect.set', 'sheet': 'Child', 'ref': 'R1', 'pin': '2', 'enabled': True},
            {'op': 'part.testpoint', 'sheet': 'Leaf', 'anchor': [0, 0]},
            {'op': 'label.add', 'sheet': 'Leaf', 'name': 'LEAF', 'anchor': pin('TP1')},
            {'op': 'block.add', 'sheet': 'Child', 'child': 'Leaf', 'at': [150, 70]},
            {'op': 'block.add', 'child': 'Child', 'at': [150, 70]},
            {'op': 'part.testpoint', 'anchor': [-50, 110]},
            {'op': 'wire.add', 'points': [pin('TP2'), {'block': ['Block1', 'InputPort']}]},
            {'op': 'label.add', 'name': 'NET', 'anchor': [0, 110]},
        ])
        nets = schematic.analyze(document['schematic'])[0]
        self.assertEqual(next(net['pins'] for net in nets if net['name'] == 'NET'), [['R1', '1'], ['TP2', '1']])
        masked = project.apply(document, [{'op': 'mask.add', 'points': [[120, 55], [380, 155]]}])
        report, membership = {}, {}
        active, _, junctions = schematic.analyze(masked['schematic'], membership, wire_data=report)
        self.assertEqual(active, [{'name': 'NET', 'pins': [['TP2', '1']]}])
        self.assertEqual(report['masked_sheets'], ['Child', 'Leaf'])
        self.assertEqual(junctions['Child'], [])
        self.assertFalse(membership['Leaf']['pin'])
        self.assertEqual([row['references'] for row in bom.grouped_rows(masked)], ['TP2'])
        expanded = project.apply(masked, [{'op': 'mask.remove', 'id': 'Mask1'}])
        self.assertEqual(expanded, document)

    def test_clipboard_validation_and_legacy_v18(self):
        document = project.apply(example(), [{'op': 'schematic.settings', 'shield_style': {'pattern': 'diagonal', 'color': '#346E9A'}}])
        fragment = fragments.capture(document, 'schematic', [['mask', 'Spare'], ['part', 'TP2']])
        duplicate = project.apply(document, [{'op': 'selection.paste', 'sheet': 'Notes', 'fragment': fragment, 'offset': [40, 80]}])
        new = duplicate['schematic']['sheets'][1]
        self.assertEqual(new['mask_regions'][0]['points'], [[195, 24], [344, 154]])
        self.assertFalse(new['parts'][0]['in_bom'])
        search_result = search.report(duplicate, {'view': 'schematic', 'type': 'text', 'scope': 'project', 'text': 'Mask1', 'kinds': ['mask']})
        self.assertEqual(search_result['rows'][0]['sheet'], 'Notes')
        self.assertEqual(duplicate['schematic']['shield_style']['color'], '#346e9a')
        with self.assertRaisesRegex(project.ProjectError, '屏蔽区域的宽度和高度'):
            project.apply(document, [{'op': 'mask.add', 'points': [[1, 2], [1, 30]]}])
        with self.assertRaisesRegex(project.ProjectError, 'in_bom 必须是布尔值'):
            project.apply(document, [{'op': 'part.update', 'ref': 'TP1', 'in_bom': 'false'}])
        old = project.apply(project.blank(), [{'op': 'diffmarker.add', 'anchor': [0, 0]}])
        legacy = deepcopy(old)
        legacy['format'] = 18
        del legacy['schematic']['sheets'][0]['mask_regions']
        self.assertEqual(project.validate(project.migrate(legacy)), old)
        classic = fragments.capture(old, 'schematic', [['diffmarker', 'Diff1']])
        del classic['root']['mask_regions']
        self.assertEqual(fragments.read(classic)[1]['P1']['mask_regions'], [])

    def test_probe_does_not_join_a_bare_crossing_without_confirmation(self):
        document = project.apply(project.blank(), [
            {'op': 'wire.add', 'points': [[-90, 0], [90, 0]]},
            {'op': 'wire.add', 'points': [[0, -90], [0, 90]]},
        ])
        with self.assertRaisesRegex(project.ProjectError, '未连接的导线交叉点'):
            project.apply(document, [{'op': 'part.testpoint', 'anchor': [0, 0]}])
        joined = project.apply(document, [{'op': 'junction.add', 'at': [0, 0]}, {'op': 'part.testpoint', 'anchor': [0, 0], 'rotation': 90}])
        self.assertEqual(joined['schematic']['sheets'][0]['parts'][0]['at'], [20, 0])
