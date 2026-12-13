import csv
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from gencircuit import board, exchange, library, project, references, schematic, storage
from gencircuit.demo import led_demo
from gencircuit.export import write_gerber
from tests.test_assembly import sample_project


def preview(document, target):
    return exchange.Transfer(document, target).report()


def operation(report, rows=None, **options):
    return {'op': 'sync.apply', 'target': report['target'], 'preview': report['preview'],
            'changes': [row['id'] for row in (report['rows'] if rows is None else rows) if row['allowed']], **options}


def rename(view, old, new):
    return {'op': 'designator.rename', 'ref': old, 'new_ref': new, 'view': view}


class ExchangeTests(unittest.TestCase):
    def test_forward_independent_changes_and_optional_copper_rename(self):
        original = project.apply(sample_project(), [{'op': 'netclass.add', 'name': 'Ground', 'nets': ['GND']}])
        staged = project.apply(original, [rename('schematic', 'R2', 'R22'),
                                          {'op': 'part.update', 'ref': 'R22', 'value': '10k'},
                                          {'op': 'label.update', 'id': 'L1', 'name': 'PGND'},
                                          {'op': 'label.update', 'id': 'L2', 'name': 'PGND'}])
        self.assertEqual(staged['pcb'], original['pcb'])
        report = preview(staged, 'pcb')
        self.assertEqual(report['count'], 4)
        self.assertEqual(report['warnings'], 0)
        rows = [row for row in report['rows'] if row['kind'] != 'value']
        preserved = project.apply(staged, [operation(report, rows, update_track_nets=False)])
        updated = project.apply(staged, [operation(report, rows)])
        self.assertEqual(updated['pcb']['nets'], [{'name': 'PGND', 'pins': [['R1', '1'], ['R22', '1']]}])
        for field in ('tracks', 'vias', 'pours'):
            self.assertEqual(preserved['pcb'][field], original['pcb'][field])
            self.assertEqual(updated['pcb'][field], [{**item, 'net': 'PGND'} for item in original['pcb'][field]])
        self.assertEqual(updated['pcb']['net_classes'][0]['nets'], ['PGND'])
        old_place = next(place for place in original['pcb']['placements'] if place['ref'] == 'R2')
        new_place = next(place for place in updated['pcb']['placements'] if place['ref'] == 'R22')
        self.assertEqual(new_place, {**old_place, 'ref': 'R22'})
        remaining = preview(updated, 'pcb')
        self.assertEqual([(row['kind'], row['subject'], row['after']) for row in remaining['rows']], [('value', 'R22', '10k')])
        updated = project.apply(updated, [operation(remaining)])
        self.assertEqual(project.check(updated, 'all'), {'schematic': [], 'pcb': []})
        self.assertEqual(preview(updated, 'pcb')['count'], 0)
        self.assertEqual(preview(updated, 'schematic')['count'], 0)

    def test_reverse_swap_and_replace_are_atomic_and_preserve_routing(self):
        original = sample_project()
        staged = project.apply(original, [
            {'op': 'library.device.add', 'id': 'AlternateSmd', 'name': '替代件', 'symbol': 'AsymmetricSymbol',
             'footprint': 'AsymPad', 'value': 'ALT'},
            rename('pcb', 'R1', 'Temporary'), rename('pcb', 'R2', 'R1'), rename('pcb', 'Temporary', 'R2'),
            {'op': 'pcb.component.update', 'ref': 'R2', 'symbol': 'AlternateSmd'},
        ])
        self.assertEqual(staged['schematic'], original['schematic'])
        report = preview(staged, 'schematic')
        names = [row for row in report['rows'] if row['kind'] == 'ref']
        self.assertEqual({(row['before'], row['after']) for row in names}, {('R1', 'R2'), ('R2', 'R1')})
        with self.assertRaisesRegex(project.ProjectError, '位号不能重复'):
            project.apply(staged, [operation(report, names[:1])])
        with self.assertRaisesRegex(project.ProjectError, '引脚.*不同'):
            project.apply(staged, [{'op': 'pcb.component.update', 'ref': 'R2', 'symbol': 'header3'}])

        revised = project.apply(staged, [operation(report)])
        sheet = revised['schematic']['sheets'][0]
        self.assertEqual(sheet['labels'][0]['anchor'], {'pin': ['R2', '1']})
        self.assertEqual(sheet['no_connects'][0], {'ref': 'R2', 'pin': '2'})
        self.assertEqual((sheet['parts'][0]['ref'], sheet['parts'][0]['symbol'], sheet['parts'][0]['value']), ('R2', 'AlternateSmd', 'ALT'))
        self.assertEqual(revised['pcb'], staged['pcb'])
        self.assertEqual(project.check(revised, 'all'), {'schematic': [], 'pcb': []})
        self.assertEqual(preview(revised, 'schematic')['rows'], [])
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            first, second = folder / 'before.zip', folder / 'after.zip'
            write_gerber(original, first)
            write_gerber(revised, second)
            from zipfile import ZipFile

            with ZipFile(first) as old, ZipFile(second) as new:
                self.assertEqual({name: old.read(name) for name in old.namelist()}, {name: new.read(name) for name in new.namelist()})

    def test_reverse_hierarchy_and_anonymous_names_stay_linked(self):
        folder = Path(__file__).resolve().parents[1] / 'examples'
        source = project.apply(project.blank(), json.loads((folder / 'bus-hierarchy.json').read_bytes())['ops'])
        part = next(item for item in schematic.all_parts(source['schematic']) if item['ref'] == 'R2')
        staged = project.apply(source, [rename('pcb', 'R2', 'R91')])
        report = preview(staged, 'schematic')
        row, = report['rows']
        self.assertEqual(row['focus']['uid'], part[references.UID])
        self.assertNotEqual(row['focus']['sheet'], 'P1')
        merged = project.apply(staged, [operation(report)])
        self.assertEqual(merged['pcb'], staged['pcb'])
        self.assertEqual(merged['pcb']['nets'], schematic.analyze(merged['schematic'])[0])
        sheet = project.find(merged['schematic']['sheets'], 'id', row['focus']['sheet'])
        self.assertTrue(any(anchor.get('pin', [''])[0] == 'R91' for wire in sheet['wires']
                            for anchor in wire['points'] if isinstance(anchor, dict)))

        anonymous = project.apply(led_demo(), [{'op': 'label.remove', 'id': 'L2'}, {'op': 'pcb.sync'}])
        staged = project.apply(anonymous, [rename('pcb', 'D1', 'D17')])
        self.assertEqual(staged['pcb']['tracks'][1], {**anonymous['pcb']['tracks'][1], 'net': 'N$D17.2'})
        report = preview(staged, 'schematic')
        self.assertEqual([row['kind'] for row in report['rows']], ['ref'])
        merged = project.apply(staged, [operation(report)])
        self.assertEqual(project.check(merged, 'all'), {'schematic': [], 'pcb': []})

    def test_legacy_identity_and_reused_ref_never_match_the_old_placement(self):
        original = sample_project()
        legacy = deepcopy(original)
        legacy['format'] = 9
        for page in legacy['schematic']['sheets']:
            del page['tables']
            del page['shorts']
        for field in ('silk_shapes', *project.PCB_PAD_FIELDS):
            del legacy['pcb'][field]
        del legacy['schematic'][references.COUNTER]
        for item in schematic.all_parts(legacy['schematic']):
            del item[references.UID]
        for item in legacy['pcb']['placements']:
            for key in (references.UID, 'symbol', 'value'):
                del item[key]
        legacy_bytes = json.dumps(legacy, ensure_ascii=False).encode('utf-8')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'legacy.gcp'
            path.write_bytes(legacy_bytes)
            migrated, _ = storage.load(path)
            self.assertEqual(path.read_bytes(), legacy_bytes)
            self.assertEqual(migrated, storage.load(path)[0])
        self.assertEqual(preview(migrated, 'pcb')['rows'], [])
        old_id = next(place[references.UID] for place in migrated['pcb']['placements'] if place['ref'] == 'R2')
        staged = project.apply(migrated, [{'op': 'part.remove', 'ref': 'R2'},
                                          {'op': 'part.add', 'symbol': 'AsymmetricSmd', 'ref': 'R2', 'at': [300, 200]}])
        revised = project.find(staged['schematic']['sheets'][0]['parts'], 'ref', 'R2')
        self.assertNotEqual(revised[references.UID], old_id)
        back = preview(staged, 'schematic')
        self.assertEqual(back['count'], 0)
        self.assertEqual({row['kind'] for row in back['rows']}, {'add', 'remove', 'net'})
        self.assertEqual(project.apply(staged, [operation(back)]), staged)
        report = preview(staged, 'pcb')
        self.assertEqual({row['kind'] for row in report['rows']}, {'add', 'remove'})
        with self.assertRaisesRegex(project.ProjectError, '导入后的 PCB 位号'):
            project.apply(staged, [operation(report, [row for row in report['rows'] if row['kind'] == 'add'])])
        replaced = project.apply(staged, [operation(report)])
        self.assertEqual(project.find(replaced['pcb']['placements'], 'ref', 'R2')[references.UID], revised[references.UID])
        self.assertEqual(replaced['pcb']['tracks'], original['pcb']['tracks'])

    def test_dependencies_conflicts_and_stale_snapshot(self):
        source = project.apply(project.blank(), [
            {'op': 'part.add', 'symbol': 'testpoint', 'ref': 'TP1', 'at': [0, 0]},
            {'op': 'label.add', 'name': 'TP', 'anchor': {'pin': ['TP1', '1']}},
        ])
        report = preview(source, 'pcb')
        net, = [row for row in report['rows'] if row['kind'] == 'net']
        self.assertEqual(net['requires'], next(row['id'] for row in report['rows'] if row['kind'] == 'add'))
        with self.assertRaisesRegex(project.ProjectError, '同时勾选'):
            project.apply(source, [operation(report, [net])])
        with self.assertRaisesRegex(project.ProjectError, '不能重复'):
            project.apply(source, [operation(report, report['rows'] * 2)])
        with self.assertRaisesRegex(project.ProjectError, '重新预览'):
            project.apply(source, [{'op': 'project.rename', 'name': '新版本'}, operation(report)])
        broken = project.apply(source, [{'op': 'label.add', 'name': 'OTHER', 'anchor': {'pin': ['TP1', '1']}}])
        rejected = preview(broken, 'pcb')
        self.assertTrue(rejected['blocked'])
        self.assertEqual(rejected['rows'][0]['focus']['kind'], 'label')
        with self.assertRaisesRegex(project.ProjectError, '多个不同标签'):
            project.apply(broken, [operation(rejected)])

    def test_cli_report_and_revision_check(self):
        def cli(*args, payload=None, status=0):
            result = subprocess.run([sys.executable, '-m', 'gencircuit', *map(str, args)], input=payload,
                                    capture_output=True, encoding='utf-8', timeout=25)
            self.assertEqual(result.returncode, status, result.stderr or result.stdout)
            return json.loads(result.stdout if status == 0 else result.stderr)

        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'board.gcp'
            csv_target = Path(folder) / 'report.csv'
            source = project.apply(led_demo(), [rename('pcb', 'R1', 'R45')])
            saved, _ = storage.save(target, source)
            report = cli('sync-preview', target, '--to', 'schematic', '--csv', csv_target)
            with csv_target.open(encoding='utf-8-sig', newline='') as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual([(row['导入前'], row['导入后']) for row in rows], [('R1', 'R45')])
            self.assertEqual(storage.load(target)[0], saved)
            payload = json.dumps({'base_revision': report['revision'], 'ops': [operation(report)]})
            self.assertEqual(cli('apply', target, '--ops', '-', payload=payload)['revision'], saved['revision'] + 1)
            stale = cli('apply', target, '--ops', '-', payload=payload, status=2)
            self.assertEqual(stale['error'], 'revision_conflict')
            document, _ = storage.load(target)
            self.assertEqual(board.pin_nets(document['pcb'])[('R45', '1')], 'VCC')
            self.assertEqual(project.check(document, 'all'), {'schematic': [], 'pcb': []})


if __name__ == '__main__':
    unittest.main()
