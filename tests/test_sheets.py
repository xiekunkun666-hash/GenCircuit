import csv
from copy import deepcopy
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile

from gencircuit import project, schematic, storage
from gencircuit.demo import led_demo


def pin(ref, number='1'):
    return {'pin': [ref, number]}


def two_pages():
    return project.apply(project.blank(), [
        {'op': 'sheet.add', 'id': 'IO', 'name': '接口'},
        {'op': 'part.add', 'symbol': 'testpoint', 'at': [0, 0]},
        {'op': 'part.add', 'sheet': 'IO', 'symbol': 'testpoint', 'at': [0, 0]},
    ])


class SheetsTests(unittest.TestCase):
    def test_pages_isolate_equal_positions_and_require_local_anchors(self):
        document = two_pages()
        self.assertEqual(schematic.analyze(document['schematic'])[0], [])
        issues = project.check(document, 'schematic')['schematic']
        self.assertEqual({(issue['sheet'], issue['object'][1]) for issue in issues}, {('P1', 'TP1'), ('IO', 'TP2')})
        original = deepcopy(document)
        with self.assertRaisesRegex(project.ProjectError, '找不到原理图引脚 TP1'):
            project.apply(document, [{'op': 'wire.add', 'sheet': 'IO', 'points': [pin('TP1'), pin('TP2')]}])
        with self.assertRaisesRegex(project.ProjectError, '位号不能重复'):
            project.apply(document, [{'op': 'part.add', 'sheet': 'IO', 'symbol': 'testpoint', 'ref': 'TP1', 'at': [10, 10]}])
        self.assertEqual(document, original)

    def test_global_labels_and_off_page_connectors_have_distinct_scopes(self):
        document = project.apply(two_pages(), [
            {'op': 'label.add', 'name': 'S', 'anchor': pin('TP1')},
            {'op': 'label.add', 'sheet': 'IO', 'name': 'S', 'anchor': pin('TP2')},
        ])
        self.assertEqual(schematic.analyze(document['schematic'])[0], [{'name': 'S', 'pins': [['TP1', '1'], ['TP2', '1']]}])
        local = project.apply(document, [{'op': 'schematic.settings', 'global_labels': False}, {'op': 'pcb.sync'}])
        self.assertEqual({net['name'] for net in local['pcb']['nets']}, {'N$P1/S', 'N$IO/S'})
        linked = project.apply(local, [
            {'op': 'connector.add', 'name': 'S', 'anchor': [40, 130], 'direction': 'output'},
            {'op': 'connector.add', 'sheet': 'IO', 'name': 'S', 'anchor': [60, 130], 'direction': 'input', 'rotation': 180},
            {'op': 'pcb.sync'},
        ])
        expected_nets = [{'name': 'S', 'pins': [['TP1', '1'], ['TP2', '1']]}]
        self.assertEqual(linked['pcb']['nets'], expected_nets)
        membership = {}
        nets, issues, _ = schematic.analyze(linked['schematic'], membership)
        self.assertEqual(nets, expected_nets)
        self.assertFalse(issues)
        self.assertEqual(membership['P1']['connector']['Link1'], membership['IO']['label']['L1'])
        unpaired = project.apply(linked, [{'op': 'connector.remove', 'sheet': 'IO', 'id': 'Link1'}])
        self.assertEqual(schematic.analyze(unpaired['schematic'])[1][0]['code'], 'connector-unpaired')

    def test_no_connect_is_pin_bound_and_does_not_hide_an_illegal_wire(self):
        marked = project.apply(two_pages(), [
            {'op': 'noconnect.set', 'sheet': 'IO', 'ref': 'TP2', 'pin': '1', 'enabled': True},
            {'op': 'part.update', 'sheet': 'IO', 'ref': 'TP2', 'at': [20, 30], 'rotation': 90},
        ])
        self.assertEqual([issue['object'] for issue in project.check(marked, 'schematic')['schematic']], [['part', 'TP1']])
        wired = project.apply(marked, [{'op': 'wire.add', 'sheet': 'IO', 'points': [pin('TP2'), [0, 90]]}])
        issues = project.check(wired, 'all')
        self.assertIn('schematic-errors', [issue['code'] for issue in issues['pcb']])
        error = next(issue for issue in issues['schematic'] if issue['code'] == 'no-connect-wired')
        self.assertEqual((error['sheet'], error['at'], error['object']), ('IO', [0, 30], ['noconnect', 'TP2.1']))
        with self.assertRaisesRegex(project.ProjectError, '标为非连接'):
            project.apply(wired, [{'op': 'pcb.sync'}])
        detached = project.apply(wired, [{'op': 'part.remove', 'sheet': 'IO', 'ref': 'TP2'}])
        self.assertEqual(detached['schematic']['sheets'][1]['no_connects'], [])
        self.assertEqual(detached['schematic']['sheets'][1]['wires'][0]['points'][0], [0, 30])

    def test_reorder_rename_and_remove_keep_sheet_ids_and_show_stale_pcb(self):
        document = project.apply(two_pages(), [{'op': 'pcb.sync'},
                                               {'op': 'sheet.update', 'id': 'IO', 'name': '信号接口', 'index': 0},
                                               {'op': 'text.add', 'text': '说明', 'at': [20, -30]}])
        self.assertEqual([(sheet['id'], sheet['name']) for sheet in document['schematic']['sheets']], [('IO', '信号接口'), ('P1', '原理图')])
        self.assertEqual(document['schematic']['sheets'][0]['texts'][0]['text'], '说明')
        removed = project.apply(document, [{'op': 'sheet.remove', 'id': 'IO'}])
        self.assertIn('placements-outdated', {issue['code'] for issue in project.check(removed, 'pcb')['pcb']})
        with self.assertRaisesRegex(project.ProjectError, '最后一个'):
            project.apply(removed, [{'op': 'sheet.remove', 'id': 'P1'}])

    def test_v3_migration_preserves_pours_nets_and_original_bytes_until_save(self):
        original = project.apply(led_demo(), [{'op': 'pour.add', 'net': 'GND', 'shape': {'type': 'rect', 'bounds': [2, 16, 12, 24]}}])
        legacy = {**original, 'format': 3, 'revision': 17,
                  'pcb': {field: data for field, data in original['pcb'].items() if field not in (*project.PCB_SILK_FIELDS, *project.PCB_PAD_FIELDS)},
                  'schematic': {field: original['schematic']['sheets'][0][field] for field in ('parts', 'wires', 'labels')}}
        del legacy['library']
        legacy['pcb']['placements'] = [{key: value for key, value in place.items() if key != 'side'} for place in original['pcb']['placements']]
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'legacy.gcp'
            payload = json.dumps(legacy, ensure_ascii=False).encode('utf-8')
            target.write_bytes(payload)
            document, stamp = storage.load(target)
            self.assertEqual(target.read_bytes(), payload)
            self.assertEqual(document, {**original, 'revision': 17})
            self.assertEqual(storage.save(target, document, stamp)[0]['revision'], 18)
            self.assertEqual(json.loads(target.read_bytes())['format'], project.FORMAT)

    def test_cli_cross_page_workflow_and_manufacturing(self):
        def cli(*args):
            result = subprocess.run([sys.executable, '-m', 'gencircuit', *map(str, args)], encoding='utf-8',
                                    capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)

        batch = Path(__file__).resolve().parents[1] / 'examples' / 'cross-page.json'
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'cross.gcp'
            self.assertEqual(cli('new', target)['revision'], 1)
            self.assertEqual(cli('apply', target, '--ops', batch)['revision'], 2)
            info = cli('sheets', target)
            self.assertFalse(info['global_labels'])
            self.assertEqual([sheet['id'] for sheet in info['sheets']], ['P1', 'P2'])
            self.assertEqual(cli('netlist', target)['part_sheets'], {'TP1': 'P1', 'TP2': 'P2', 'TP3': 'P2'})
            self.assertEqual(cli('check', target, '--strict')['issues'], {'schematic': [], 'pcb': []})
            gerber, bom = Path(folder) / 'cross.zip', Path(folder) / 'cross.csv'
            cli('export', target, '--format', 'gerber', '--out', gerber)
            cli('export', target, '--format', 'bom', '--out', bom)
            with zipfile.ZipFile(gerber) as workbook:
                top = workbook.read('F.Cu.gbr')
                self.assertIn(b'X28000000Y23000000D01*', top)
                self.assertEqual(top.count(b'D03*'), 3)
            with bom.open(encoding='utf-8-sig', newline='') as stream:
                self.assertEqual([row['Reference'] for row in csv.DictReader(stream)], ['TP1', 'TP2', 'TP3'])
            for page_count, options in ((2, ()), (1, ('--sheet', 'P2'))):
                pdf = Path(folder) / f'{page_count}.pdf'
                cli('export', target, '--format', 'pdf', '--out', pdf, *options)
                payload = pdf.read_bytes()
                self.assertTrue(payload.startswith(b'%PDF-'))
                self.assertEqual(len(re.findall(rb'/Type /Page\b', payload)), page_count)
                self.assertRegex(payload, rb'/FontFile[23]?\b')
            missing = Path(folder) / 'missing.pdf'
            rejected = subprocess.run([sys.executable, '-m', 'gencircuit', 'export', str(target), '--format', 'pdf',
                                       '--sheet', 'Missing', '--out', str(missing)], encoding='utf-8', capture_output=True, timeout=15)
            self.assertEqual(rejected.returncode, 2)
            self.assertFalse(missing.exists())


if __name__ == '__main__':
    unittest.main()
