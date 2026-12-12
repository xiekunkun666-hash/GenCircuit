import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from gencircuit import bom, library, project, references, schematic, storage
from gencircuit.demo import led_demo
from gencircuit.export import write_bom
from gencircuit.placement import write_placement
from tests.test_assembly import sample_project


def plan_names(document, **options):
    return {row['ref']: row['to'] for row in project.designator_plan(document, options)['rows']}


class DesignatorTests(unittest.TestCase):
    def test_hierarchy_page_prefix_and_contiguous_bom_groups(self):
        source = project.apply(project.blank(), [
            {'op': 'part.add', 'symbol': 'resistor', 'ref': 'R20', 'value': '1k', 'at': [0, 0]},
            {'op': 'part.add', 'symbol': 'resistor', 'ref': 'R21', 'value': '2k', 'at': [100, 20]},
            {'op': 'part.add', 'symbol': 'resistor', 'ref': 'R22', 'value': '1k', 'at': [200, 0]},
            {'op': 'sheet.add', 'id': 'Child'},
            {'op': 'part.add', 'sheet': 'Child', 'symbol': 'resistor', 'ref': 'R2', 'value': '1k', 'at': [0, 0]},
            {'op': 'port.add', 'sheet': 'Child', 'name': 'SIG', 'anchor': {'pin': ['R2', '1']}},
            {'op': 'block.add', 'child': 'Child', 'at': [100, 140]},
            {'op': 'sheet.add', 'id': 'Aux'},
            {'op': 'part.add', 'sheet': 'Aux', 'symbol': 'resistor', 'ref': 'R4', 'value': '1k', 'at': [0, 0]},
            {'op': 'pcb.sync'},
        ])
        options = {'action': 'renumber', 'scope': 'sheet', 'include_hierarchy': False, 'group_by': ['value']}
        self.assertEqual(plan_names(source, **options), {'R20': 'R5', 'R22': 'R6', 'R21': 'R7'})
        self.assertEqual(set(plan_names(source, **{**options, 'scope': 'project'})), {'R20', 'R21', 'R22', 'R4'})
        nested = dict(action='renumber', scope='sheet', include_hierarchy=True, page_prefix=True, start=10, order='rows-up')
        self.assertEqual(plan_names(source, **nested), {'R21': 'P1_R10', 'R20': 'P1_R11', 'R22': 'P1_R12', 'R2': 'P2_R10'})
        changed = project.apply(source, [{'op': 'designator.assign', **nested}])
        self.assertEqual(changed['schematic']['sheets'][1]['ports'][0]['anchor'], {'pin': ['P2_R10', '1']})
        self.assertEqual(changed['schematic']['sheets'][2]['parts'][0]['ref'], 'R4')
        report = bom.grouped_rows(changed, ('symbol', 'value'))
        self.assertEqual({row['value']: row['quantity'] for row in report}, {'1k': 4, '2k': 1})
        with self.assertRaisesRegex(project.ProjectError, '分配范围内找不到'):
            plan_names(source, action='clear', scope='selection', refs=['R4'])
        with self.assertRaisesRegex(project.ProjectError, 'BOM 分组'):
            project.apply(source, [{'op': 'designator.assign', 'action': 'renumber', 'group_by': []}])

    def test_pcb_side_clear_persists_and_keep_only_assigns_pending(self):
        source = sample_project()
        clear = {'op': 'designator.assign', 'view': 'pcb', 'scope': 'bottom', 'action': 'clear'}
        changed = project.apply(source, [clear])
        self.assertEqual({row['ref']: references.display(row) for row in changed['pcb']['placements']},
                         {'R1': 'R1', 'R2': 'R?', 'C1': 'C?'})
        self.assertEqual(changed['pcb']['tracks'], source['pcb']['tracks'])
        self.assertEqual(changed['pcb']['nets'], source['pcb']['nets'])
        self.assertEqual(schematic.analyze(changed['schematic'], catalog=library.Catalog(changed['library']))[0], source['pcb']['nets'])
        for issues in project.check(changed, 'all').values():
            self.assertEqual([issue['code'] for issue in issues], ['reference-unassigned'] * 2)
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            target = folder / 'pending.gcp'
            saved, _ = storage.save(target, changed)
            reopened, snapshot = storage.load(target)
            self.assertEqual(reopened, saved)
            for export in (write_bom, write_placement):
                with self.assertRaisesRegex(project.ProjectError, '未分配位号'):
                    export(reopened, folder / 'pending.csv')
            keep = {**clear, 'scope': 'board', 'action': 'keep', 'start': 21}
            assigned = project.apply(reopened, [keep])
            self.assertEqual({item['ref'] for item in assigned['pcb']['placements']}, {'R1', 'R21', 'C21'})
            self.assertEqual(assigned['pcb']['tracks'], source['pcb']['tracks'])
            self.assertEqual(project.check(assigned, 'all'), {'schematic': [], 'pcb': []})
            persisted, _ = storage.save(target, assigned, snapshot)
            self.assertEqual(storage.load(target)[0], persisted)

    def test_board_numbering_updates_anonymous_net_and_copper_references(self):
        source = project.apply(led_demo(), [
            {'op': 'label.remove', 'id': 'L2'}, {'op': 'pcb.sync'},
            {'op': 'via.add', 'net': 'N$D1.2', 'at': [27, 11.73]},
            {'op': 'pour.add', 'net': 'N$D1.2', 'layer': 'B.Cu', 'shape': {'type': 'rect', 'bounds': [25, 10, 31, 16]}},
            {'op': 'netclass.add', 'name': 'LED drive', 'nets': ['N$D1.2']},
        ])
        action = {'view': 'pcb', 'scope': 'selection', 'refs': ['D1'], 'action': 'renumber', 'start': 17}
        self.assertEqual(plan_names(source, **action), {'D1': 'D17'})
        revised = project.apply(source, [{'op': 'designator.assign', **action}])
        self.assertEqual(revised['pcb']['nets'], schematic.analyze(revised['schematic'])[0])
        self.assertEqual(revised['schematic']['sheets'][0]['wires'][1]['points'][-1], {'pin': ['D17', '2']})
        for field, index in (('tracks', 1), ('vias', 0), ('pours', 0)):
            self.assertEqual(revised['pcb'][field][index], {**source['pcb'][field][index], 'net': 'N$D17.2'})
        self.assertEqual(revised['pcb']['net_classes'][0]['nets'], ['N$D17.2'])
        self.assertEqual(project.check(revised, 'all'), {'schematic': [], 'pcb': []})

    def test_cli_plan_commit_grouped_bom_and_placement(self):
        def cli(*args, payload=None):
            result = subprocess.run([sys.executable, '-m', 'gencircuit', *map(str, args)], input=payload,
                                    capture_output=True, encoding='utf-8', timeout=25)
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)

        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            target = folder / 'board.gcp'
            initial, _ = storage.save(target, sample_project())
            query = {'view': 'pcb', 'scope': 'board', 'action': 'renumber', 'start': 11}
            preview = cli('designators', target, '--query', '-', payload=json.dumps(query))
            self.assertEqual(preview['changed'], 3)
            self.assertEqual(storage.load(target)[0], initial)
            expected = {row['new_ref'] for row in preview['rows']}
            result = cli('apply', target, '--ops', '-', payload=json.dumps({'base_revision': preview['revision'],
                         'ops': [{'op': 'designator.assign', **query}]}))
            self.assertEqual(result['revision'], initial['revision'] + 1)
            bom_csv, positions_csv = folder / 'bom.csv', folder / 'placement.csv'
            cli('export', target, '--format', 'bom', '--group-by', 'symbol', '--group-by', 'value', '--out', bom_csv)
            cli('export', target, '--format', 'cpl', '--out', positions_csv)
            with bom_csv.open(encoding='utf-8-sig', newline='') as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(sum(int(row['Quantity']) for row in rows), 3)
            self.assertEqual({ref for row in rows for ref in row['References'].split(', ')}, expected)
            with positions_csv.open(encoding='utf-8-sig', newline='') as stream:
                self.assertEqual({row['Designator'] for row in csv.DictReader(stream)}, expected)
