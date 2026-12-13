from copy import deepcopy
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile

from gencircuit import bus, project, schematic, storage
from tests.test_assembly import sample_project
from tests.test_sheets import pin


def bus_board():
    return project.apply(project.blank(), [
        {'op': 'bus.add', 'id': 'Data', 'name': 'D.[2:0]', 'points': [[0, 0], [180, 0], [180, 140]]},
        {'op': 'busentry.add', 'bus': 'Data', 'member': 2, 'at': [20, 0], 'anchor': [30, 10]},
        {'op': 'part.add', 'symbol': 'testpoint', 'at': [30, 40]},
        {'op': 'wire.add', 'points': [[30, 10], pin('TP1')]},
    ])


def module_board():
    return project.apply(project.blank(), [
        {'op': 'sheet.add', 'id': 'Module', 'name': '输入模块'},
        {'op': 'part.add', 'symbol': 'resistor', 'sheet': 'Module', 'at': [0, 0]},
        {'op': 'port.add', 'sheet': 'Module', 'name': 'INPUT', 'anchor': pin('R1'), 'direction': 'input'},
        {'op': 'label.add', 'sheet': 'Module', 'name': 'INTERNAL', 'anchor': pin('R1')},
        {'op': 'label.add', 'sheet': 'Module', 'name': 'BIAS', 'anchor': pin('R1', '2')},
        {'op': 'block.add', 'child': 'Module', 'at': [0, 0]},
        {'op': 'block.add', 'child': 'Module', 'at': [0, 160], 'copy': True},
        {'op': 'part.add', 'symbol': 'testpoint', 'at': [-100, 20]},
        {'op': 'part.add', 'symbol': 'testpoint', 'at': [-100, 180]},
        {'op': 'wire.add', 'points': [pin('TP1'), {'block': ['Block1', 'Port1']}]},
        {'op': 'wire.add', 'points': [pin('TP2'), {'block': ['Block2', 'Port1']}]},
        {'op': 'label.add', 'name': 'A', 'anchor': pin('TP1')},
        {'op': 'label.add', 'name': 'B', 'anchor': pin('TP2')},
        {'op': 'pcb.sync'},
    ])


class BusAndHierarchyTests(unittest.TestCase):
    def test_bus_sequence_fanout_and_pcb_nets(self):
        source = bus_board()
        document = project.apply(source, [
            {'op': 'bus.fanout', 'id': 'Data', 'segment': 0, 'at': [142, 0], 'side': -1, 'reverse': True},
        ])
        sheet = document['schematic']['sheets'][0]
        self.assertEqual(bus.members('P0.[03:01]'), {3: 'P0.03', 2: 'P0.02', 1: 'P0.01'})
        self.assertEqual([(entry['member'], entry['at']) for entry in sheet['bus_entries']],
                         [(2, [20, 0]), (1, [142, 0]), (0, [112, 0])])
        self.assertEqual(bus.next_member(sheet['buses'][0], sheet['bus_entries']), 2)
        self.assertEqual(project.apply(document, [{'op': 'bus.fanout', 'id': 'Data', 'segment': 0}]), document)
        operations = []
        for ref, wire in enumerate(sheet['wires'][1:], 2):
            end_x, end_y = wire['points'][-1]
            operations.append({'op': 'part.add', 'symbol': 'testpoint', 'at': [end_x, end_y - 20], 'ref': f'TP{ref}'})
        document = project.apply(document, [*operations, {'op': 'pcb.sync'}])
        self.assertEqual({net['name']: net['pins'] for net in document['pcb']['nets']},
                         {'N$P1/D.2': [['TP1', '1']], 'N$P1/D.1': [['TP2', '1']], 'N$P1/D.0': [['TP3', '1']]})
        self.assertEqual(project.check(document, 'schematic'), {'schematic': []})
        self.assertEqual(len(source['schematic']['sheets'][0]['bus_entries']), 1)

    def test_bus_crossings_are_non_conductive_and_shorts_fail_sync(self):
        document = project.apply(bus_board(), [
            {'op': 'busentry.add', 'bus': 'Data', 'member': 0, 'at': [90, 0], 'anchor': [100, 10]},
            {'op': 'part.add', 'symbol': 'testpoint', 'at': [100, -70]},
            {'op': 'wire.add', 'points': [pin('TP2'), [100, 10]]},
            {'op': 'part.add', 'symbol': 'testpoint', 'at': [180, 80]},
            {'op': 'pcb.sync'},
        ])
        self.assertEqual([net['pins'] for net in document['pcb']['nets']], [[['TP2', '1']], [['TP1', '1']]])
        short = project.apply(document, [{'op': 'wire.add', 'points': [[30, 10], [100, 10]]}])
        self.assertIn('label-conflict', {issue['code'] for issue in project.check(short, 'schematic')['schematic']})
        with self.assertRaisesRegex(project.ProjectError, 'D.0.*D.2'):
            project.apply(short, [{'op': 'pcb.sync'}])

    def test_fanout_invalid_change_is_atomic(self):
        document = bus_board()
        untouched = deepcopy(document)
        for operation in (
            {'op': 'bus.update', 'id': 'Data', 'name': 'D[0:1]'},
            {'op': 'busentry.add', 'bus': 'Data', 'member': 1, 'at': [45, 50], 'anchor': [60, 70]},
            {'op': 'bus.fanout', 'id': 'Data', 'segment': 1, 'spacing': 200},
            {'op': 'bus.fanout', 'id': 'Data', 'segment': True},
            {'op': 'bus.fanout', 'id': 'Data', 'segment': 0, 'members': [0, 0]},
            {'op': 'bus.add', 'name': 'D[0:999999]', 'points': [[0, 40], [12, 40]]},
        ):
            with self.subTest(operation=operation), self.assertRaises(project.ProjectError):
                project.apply(document, [operation])
            self.assertEqual(document, untouched)
        removed = project.apply(document, [{'op': 'bus.remove', 'id': 'Data'}])
        self.assertFalse(removed['schematic']['sheets'][0]['bus_entries'])
        self.assertTrue(removed['schematic']['sheets'][0]['wires'])

    def test_ports_are_local_and_can_alias_the_wire_label(self):
        document = project.apply(project.blank(), [
            {'op': 'sheet.add', 'id': 'P2'},
            {'op': 'part.add', 'symbol': 'testpoint', 'at': [0, 0]},
            {'op': 'part.add', 'symbol': 'testpoint', 'at': [100, 0]},
            {'op': 'part.add', 'symbol': 'testpoint', 'at': [0, 0], 'sheet': 'P2'},
            {'op': 'port.add', 'name': 'OUT', 'anchor': pin('TP1')},
            {'op': 'port.add', 'name': 'OUT', 'anchor': pin('TP2')},
            {'op': 'port.add', 'name': 'OUT', 'anchor': pin('TP3'), 'sheet': 'P2'},
            {'op': 'wire.add', 'points': [pin('TP1'), [0, 80]]},
            {'op': 'label.add', 'name': 'EXPLICIT', 'anchor': [0, 80]},
            {'op': 'pcb.sync'},
        ])
        self.assertEqual(document['pcb']['nets'], [{'name': 'EXPLICIT', 'pins': [['TP1', '1'], ['TP2', '1']]},
                                                   {'name': 'N$P2/OUT', 'pins': [['TP3', '1']]}])
        self.assertEqual(project.check(document, 'schematic'), {'schematic': []})

    def test_module_ports_remain_bound_and_clone_nets_do_not_mix(self):
        document = module_board()
        schematic_doc = document['schematic']
        nets = {'A': [['R1', '1'], ['TP1', '1']], 'B': [['R2', '1'], ['TP2', '1']],
                'N$Module/BIAS': [['R1', '2']], 'N$P2/BIAS': [['R2', '2']]}
        self.assertEqual({net['name']: net['pins'] for net in document['pcb']['nets']}, nets)
        self.assertEqual(project.check(document, 'schematic'), {'schematic': []})
        self.assertEqual([row['parent'] for row in schematic.sheet_index(schematic_doc)], ['', 'P1', 'P1'])
        changed = project.apply(document, [
            {'op': 'port.update', 'sheet': 'Module', 'id': 'Port1', 'name': 'RENAMED', 'direction': 'output'},
            {'op': 'block.update', 'id': 'Block1', 'at': [20, -50]},
            {'op': 'pcb.sync'},
        ])
        self.assertEqual(changed['pcb']['nets'], document['pcb']['nets'])
        self.assertEqual(changed['schematic']['sheets'][2]['ports'][0]['name'], 'INPUT')
        pages = {sheet['id']: sheet for sheet in changed['schematic']['sheets']}
        outside = schematic.pin_positions(pages['P1'], pages=pages)['block', 'Block1', 'Port1']
        removed = project.apply(changed, [{'op': 'port.remove', 'sheet': 'Module', 'id': 'Port1'}])
        self.assertEqual(removed['schematic']['sheets'][0]['wires'][0]['points'][-1], list(outside))
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'hierarchy.gcp'
            saved, _ = storage.save(target, changed)
            self.assertEqual(storage.load(target)[0], saved)

    def test_nested_clones_and_cycles(self):
        initial = project.apply(module_board(), [
            {'op': 'sheet.add', 'id': 'Leaf'},
            {'op': 'part.add', 'sheet': 'Leaf', 'symbol': 'testpoint', 'at': [0, 0]},
            {'op': 'port.add', 'sheet': 'Leaf', 'name': 'LEAF', 'anchor': pin('TP3')},
            {'op': 'block.add', 'sheet': 'Module', 'child': 'Leaf', 'at': [500, 500]},
            {'op': 'wire.add', 'sheet': 'Module', 'points': [pin('R1', '2'), {'block': ['Block1', 'Port1']}]},
        ])
        self.assertRaisesRegex(project.ProjectError, '循环', project.apply, initial,
                               [{'op': 'block.add', 'sheet': 'Leaf', 'child': 'P1', 'at': [0, 0]}])
        self.assertRaisesRegex(project.ProjectError, '复制', project.apply, initial,
                               [{'op': 'block.add', 'child': 'Leaf', 'at': [0, 400]}])
        self.assertRaisesRegex(project.ProjectError, '父页', project.apply, initial,
                               [{'op': 'sheet.remove', 'id': 'Module'}])
        cloned = project.apply(initial, [{'op': 'block.add', 'child': 'Module', 'at': [0, 400], 'copy': True}, {'op': 'pcb.sync'}])
        pages = {sheet['id']: sheet for sheet in cloned['schematic']['sheets']}
        clone = pages[pages['P1']['blocks'][-1]['child']]
        leaf = pages[clone['blocks'][0]['child']]
        self.assertNotEqual(leaf['id'], 'Leaf')
        self.assertEqual(leaf['ports'][0]['anchor'], pin('TP4'))
        self.assertEqual({net['name']: net['pins'] for net in cloned['pcb']['nets']}[f'N${clone["id"]}/BIAS'], [['R3', '2'], ['TP4', '1']])

    def test_deleted_port_leaves_other_module_pins_in_place(self):
        document = project.apply(module_board(), [
            {'op': 'port.add', 'sheet': 'Module', 'name': 'SECOND', 'anchor': pin('R1', '2')},
            {'op': 'wire.add', 'points': [[-70, 70], {'block': ['Block1', 'Port2']}]},
        ])
        pages = {sheet['id']: sheet for sheet in document['schematic']['sheets']}
        old_positions = schematic.pin_positions(pages['P1'], pages=pages)
        updated = project.apply(document, [{'op': 'port.remove', 'sheet': 'Module', 'id': 'Port1'},
                                           {'op': 'port.add', 'sheet': 'Module', 'name': 'FRESH', 'anchor': [420, 300]},
                                           {'op': 'pcb.sync'}])
        pages = {sheet['id']: sheet for sheet in updated['schematic']['sheets']}
        new_positions = schematic.pin_positions(pages['P1'], pages=pages)
        self.assertEqual(new_positions['block', 'Block1', 'Port2'], old_positions['block', 'Block1', 'Port2'])
        self.assertNotEqual(new_positions['block', 'Block1', 'Port1'], old_positions['block', 'Block1', 'Port1'])
        self.assertEqual(next(net['pins'] for net in updated['pcb']['nets'] if net['name'] == 'A'), [['TP1', '1']])

    def test_v6_migration_preserves_sides_and_silk(self):
        current = sample_project()
        legacy = deepcopy(current)
        legacy['format'] = 6
        for field in ('silk_shapes', *project.PCB_PAD_FIELDS):
            del legacy['pcb'][field]
        for sheet in legacy['schematic']['sheets']:
            del sheet['next_port_slot']
            for field in set(schematic.SHEET_CONTENTS) - set(schematic.LEGACY_CONTENTS):
                del sheet[field]
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'legacy.gcp'
            payload = json.dumps(legacy, ensure_ascii=False).encode('utf-8')
            target.write_bytes(payload)
            self.assertEqual(storage.load(target)[0], current)
            self.assertEqual(target.read_bytes(), payload)

    def test_cli_example_object_membership_and_manufacturing(self):
        def cli(*args):
            result = subprocess.run([sys.executable, '-m', 'gencircuit', *map(str, args)], encoding='utf-8',
                                    capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            return json.loads(result.stdout)

        batch = Path(__file__).resolve().parents[1] / 'examples' / 'bus-hierarchy.json'
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'bus.gcp'
            schema = cli('schema')
            self.assertEqual(schema['schematic']['anchors']['block'], {'block': ['block_id', 'child_port_id']})
            self.assertIn('bus.fanout', schema['operations'])
            cli('new', target)
            self.assertEqual(cli('apply', target, '--ops', batch)['revision'], 2)
            netlist = cli('netlist', target, '--objects')
            self.assertEqual(netlist['objects']['P1']['busentry'], {'Entry1': 'N$P1/D0', 'Entry2': 'N$P1/D1'})
            self.assertEqual(netlist['objects']['P1']['block_pin']['Block2.Port1'], 'N$P1/D1')
            self.assertEqual(netlist['objects']['Module']['port']['Port1'], 'N$P1/D0')
            self.assertEqual(cli('check', target, '--strict')['issues'], {'schematic': [], 'pcb': []})
            pdf, gerber = target.with_suffix('.pdf'), target.with_suffix('.zip')
            cli('export', target, '--format', 'pdf', '--out', pdf)
            self.assertEqual(len(re.findall(rb'/Type /Page\b', pdf.read_bytes())), 3)
            cli('export', target, '--format', 'gerber', '--out', gerber)
            with zipfile.ZipFile(gerber) as archive:
                top = archive.read('F.Cu.gbr')
                self.assertIn(b'X15200000Y23000000D01*', top)
                self.assertIn(b'X33200000Y11000000D01*', top)


if __name__ == '__main__':
    unittest.main()
