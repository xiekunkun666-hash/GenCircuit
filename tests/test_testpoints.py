import csv
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree
from zipfile import ZipFile

from gencircuit import board, fabrication, fragments, library, profile, project, storage, testpoints


EXAMPLE = Path(__file__).resolve().parents[1] / 'examples' / 'pcb-testpoints.json'


def trace(net, start, end, layer='F.Cu', width=0.3):
    return {'op': 'track.add', 'net': net, 'layer': layer, 'points': [start, end], 'width': width}


class TestpointTests(unittest.TestCase):
    def setUp(self):
        self.project = project.apply(project.blank(), [
            {'op': 'pcb.net.add', 'name': 'DATA'}, {'op': 'pcb.net.add', 'name': 'GND'},
            {'op': 'pcb.net.add', 'name': 'PWR'}, {'op': 'pcb.net.add', 'name': 'EMPTY'},
            {'op': 'pcb.stackup', 'count': 4},
            trace('DATA', [4, 10], [42, 10]), trace('PWR', [5, 24], [42, 24], 'B.Cu'),
        ])

    def test_manual_edit_clipboard_local_net_and_legacy_migration(self):
        document = project.apply(self.project, [
            {'op': 'pad.add', 'at': [15, 14]},
            {'op': 'testpoint.add', 'at': [15, 10]},
            {'op': 'testpoint.add', 'at': [25, 24], 'side': 'B.Cu', 'shape': 'rect', 'size': [1.1, 0.8], 'corner': 10},
        ])
        layout = document['pcb']
        top, bottom = testpoints.entries(layout)
        self.assertEqual((top['number'], top['net'], bottom['number'], bottom['net']), ('TP1', 'DATA', 'TP2', 'PWR'))
        self.assertIsNone(fabrication.pad_opening(library.make_pad(top), 'paste'))
        self.assertIsNotNone(fabrication.pad_opening(library.make_pad(bottom), 'mask'))
        edge = fragments.capture(document, 'pcb', [('pad', top['id'])])
        copied = project.apply(document, [
            {'op': 'selection.paste', 'fragment': edge, 'offset': [5, 0]},
            {'op': 'pcb.net.rename', 'name': 'DATA', 'new_name': 'SIG'},
        ])
        self.assertEqual([(item['number'], item['net'], item['at']) for item in testpoints.entries(copied['pcb'])],
                         [('TP1', 'SIG', [15, 10]), ('TP2', 'PWR', [25, 24]), ('TP3', 'SIG', [20, 10])])
        with self.assertRaisesRegex(project.ProjectError, '测试点编号.*重复'):
            project.apply(document, [{'op': 'testpoint.update', 'id': bottom['id'], 'number': 'tp1'}])
        with self.assertRaisesRegex(project.ProjectError, '不是测试点'):
            project.apply(document, [{'op': 'testpoint.remove', 'id': 'Pad1'}])
        without = project.apply(copied, [{'op': 'testpoint.remove', 'id': top['id']}])
        self.assertEqual([item['number'] for item in testpoints.entries(without['pcb'])], ['TP2', 'TP3'])
        legacy = deepcopy(document)
        legacy['format'] = 12
        del legacy['schematic']['sheets'][0]['tables']
        del legacy['schematic']['sheets'][0]['shorts']
        legacy['pcb']['pads'] = [layout['pads'][0]]
        self.assertEqual(project.validate(project.migrate(legacy))['pcb'], legacy['pcb'])

    def test_generation_counts_persists_and_removes_only_probes_in_scope(self):
        original = project.apply(self.project, [
            {'op': 'testpoint.add', 'at': [11, 10]},
            {'op': 'pad.add', 'at': [13, 10], 'net': 'DATA', 'drill': 0, 'size': [1, 1]},
        ])
        query = {'nets': {'DATA': 2, 'PWR': 2, 'EMPTY': 1}, 'prefix': 'PROBE'}
        preview = testpoints.plan(original['pcb'], query)
        reports = []
        updated = project.apply(original, [{'op': 'testpoint.generate', **query}], reports=reports)
        self.assertEqual(reports, [{'op': 'testpoint.generate', **preview}])
        self.assertEqual([item['side'] for item in preview['added']], ['F.Cu', 'B.Cu', 'B.Cu'])
        self.assertEqual([item['number'] for item in preview['added']], ['PROBE1', 'PROBE2', 'PROBE3'])
        self.assertEqual(preview['missing'], [{'net': 'EMPTY', 'requested': 1, 'placed': 0, 'missing': 1}])
        self.assertFalse(project.check(updated, 'pcb')['pcb'])
        self.assertEqual(project.apply(updated, [{'op': 'testpoint.generate', **query}]), updated)
        replace = {'nets': {'PWR': 1}, 'replace': True, 'layers': 'bottom', 'size': [1.2, 1.2], 'drill': 0.4}
        replacement = testpoints.plan(updated['pcb'], replace)
        self.assertEqual(len(replacement['removed']), 2)
        through, = replacement['added']
        replaced = project.apply(updated, [{'op': 'testpoint.generate', **replace}])
        shape = next(item for item in board.copper_shapes(replaced['pcb']) if item.key == ('pad', through['id']))
        self.assertEqual((shape.layers, shape.drill), (board.copper_layers(replaced['pcb']), 0.4))
        removed = project.apply(replaced, [{'op': 'testpoint.generate', 'action': 'remove', 'layers': 'bottom',
                                           'nets': {'DATA': 1, 'PWR': 1}}])
        self.assertEqual([item['net'] for item in testpoints.entries(removed['pcb'])], ['DATA', 'DATA'])
        self.assertTrue(any(item['id'] == 'Pad1' for item in removed['pcb']['pads']))

    def test_clearance_keepouts_bores_and_drc_override(self):
        source = project.apply(project.blank(), [
            {'op': 'pcb.net.add', 'name': 'DATA'}, {'op': 'pcb.net.add', 'name': 'GND'},
            trace('DATA', [10, 10], [11, 10]), trace('GND', [9, 10.48], [12, 10.48], width=0.4),
            {'op': 'keepout.add', 'id': 'NoProbe', 'shape': profile.rectangle([9, 9, 12, 10.3]), 'blocks': ['pad']},
        ])
        query = {'nets': {'DATA': 1}, 'size': [0.7, 0.7]}
        blocked = testpoints.plan(source['pcb'], query)
        self.assertFalse(blocked['added'])
        self.assertEqual(blocked['missing'][0]['missing'], 1)
        unsafe = project.apply(source, [{'op': 'testpoint.generate', **query, 'ignore_drc': True}])
        codes = {entry['code'] for entry in project.check(unsafe, 'pcb')['pcb']}
        self.assertTrue({'keepout-pad', 'short'} <= codes, codes)
        drilled = project.apply(self.project, [{'op': 'via.add', 'net': 'GND', 'at': [18, 14], 'diameter': 1.8, 'drill': 1.4}])
        ignored = testpoints.plan(drilled['pcb'], {'nets': {'GND': 1}, 'size': [3, 3], 'ignore_drc': True, 'drill': 0.7})
        self.assertFalse(ignored['added'])
        with self.assertRaisesRegex(project.ProjectError, '环宽'):
            testpoints.plan(drilled['pcb'], {'nets': {'DATA': 1}, 'size': [0.61, 0.61], 'drill': 0.5})

    def test_component_scope_and_pour_candidates(self):
        source = project.apply(project.blank(), [
            {'op': 'part.add', 'symbol': 'resistor', 'footprint': 'R_0603', 'at': [0, 0]}, {'op': 'pcb.sync'},
            {'op': 'pcb.place', 'ref': 'R1', 'at': [10, 10]},
            {'op': 'pcb.net.add', 'name': 'CLOCK'}, {'op': 'pcb.net.add', 'name': 'GROUND'},
            trace('CLOCK', [9.98, 10], [10.02, 10], width=0.2),
            trace('GROUND', [39.8, 26], [40.2, 26], 'B.Cu'),
            {'op': 'pour.add', 'shape': profile.rectangle([30, 20, 47, 32]), 'layer': 'B.Cu', 'net': 'GROUND'},
            {'op': 'keepout.add', 'shape': profile.rectangle([38, 24, 42, 28]), 'layers': ['B.Cu'], 'blocks': ['pad']},
        ])
        opt = {'nets': {'CLOCK': 1}, 'size': [0.2, 0.2]}
        self.assertFalse(testpoints.plan(source['pcb'], opt)['added'])
        self.assertEqual(testpoints.plan(source['pcb'], {**opt, 'allow_component': True})['added'][0]['at'], [10, 10])
        ground = project.apply(source, [{'op': 'testpoint.generate', 'nets': {'GROUND': 3}, 'layers': 'bottom'}])
        probes = testpoints.entries(ground['pcb'])
        self.assertEqual(len(probes), 3)
        self.assertTrue(all(abs(item['at'][0] - 40) >= 2 or abs(item['at'][1] - 26) >= 2 for item in probes))
        self.assertFalse(project.check(ground, 'pcb')['pcb'])

    def test_invalid_options_leave_project_and_report_list_unchanged(self):
        before = deepcopy(self.project)
        for bad in ({'nets': []}, {'nets': {'NO_NET': 1}}, {'nets': {'DATA': 1.0}}, {'nets': {'DATA': 0}},
                    {'nets': {'DATA': 1}, 'layers': 'In1.Cu'}, {'nets': {'DATA': 1}, 'ignore_drc': 'yes'},
                    {'nets': {'DATA': 1}, 'shape': 'circle', 'size': [1, 2]}, {'nets': {'DATA': 1}, 'prefix': '123'}):
            with self.subTest(bad=bad), self.assertRaises(project.ProjectError):
                project.apply(self.project, [{'op': 'testpoint.generate', **bad}])
        reports = []
        with self.assertRaises(project.ProjectError):
            project.apply(self.project, [{'op': 'testpoint.generate', 'nets': {'DATA': 2}}, {'op': 'testpoint.remove', 'id': 'Missing'}], reports=reports)
        self.assertEqual((self.project, reports), (before, []))

    def test_locked_pads_survive_manual_edits_and_batch_removal(self):
        original = project.apply(self.project, [
            {'op': 'testpoint.add', 'id': 'FixedProbe', 'at': [11, 10], 'locked': True},
            {'op': 'testpoint.add', 'at': [14, 10]},
            {'op': 'pad.add', 'id': 'FixedPad', 'at': [18, 10], 'locked': True, 'drill': 0},
        ])
        probes = [['pad', 'FixedProbe']]
        commands = [
            {'op': 'selection.remove', 'view': 'pcb', 'objects': probes},
            {'op': 'selection.move', 'view': 'pcb', 'objects': probes, 'offset': [2, 0]},
            {'op': 'selection.align', 'view': 'pcb', 'objects': probes, 'mode': 'grid', 'grid': 2},
            {'op': 'testpoint.update', 'id': 'FixedProbe', 'at': [20, 10]},
            {'op': 'testpoint.remove', 'id': 'FixedProbe'},
            {'op': 'pad.remove', 'id': 'FixedPad'},
            {'op': 'pcb.flip', 'kind': 'pad', 'id': 'FixedProbe'},
        ]
        for command in commands:
            with self.subTest(command=command), self.assertRaisesRegex(project.ProjectError, '锁定'):
                project.apply(original, [command])
        replacement = testpoints.plan(original['pcb'], {'nets': {'DATA': 2}, 'replace': True})
        self.assertEqual([len(replacement[key]) for key in ('locked', 'removed', 'added')], [1, 1, 1])
        clear = {'op': 'testpoint.generate', 'action': 'remove', 'nets': {'DATA': 1}}
        reports = []
        removed = project.apply(original, [clear], reports=reports)
        self.assertEqual([item['id'] for item in reports[0]['locked']], ['FixedProbe'])
        self.assertEqual([item['id'] for item in removed['pcb']['pads']], ['FixedProbe', 'FixedPad'])
        moved = project.apply(removed, [{'op': 'testpoint.update', 'id': 'FixedProbe', 'locked': False, 'at': [12, 10]}])
        self.assertEqual(moved['pcb']['pads'][0]['at'], [12, 10])
        self.assertNotIn('locked', moved['pcb']['pads'][0])

    def test_cli_apply_preview_exports_and_revision(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            target = root / 'tests.gcp'
            storage.save(target, project.blank())

            def command(*args, input=None):
                return json.loads(subprocess.check_output([sys.executable, '-m', 'gencircuit', args[0], str(target),
                                                           *map(str, args[1:])], input=input))

            changes = command('apply', '--ops', EXAMPLE)
            self.assertEqual((changes['revision'], len(changes['reports'])), (2, 3))
            self.assertEqual([len(report['added']) for report in changes['reports']], [1, 2, 1])
            self.assertEqual(command('check', '--strict')['errors'], 0)
            snapshot = target.read_bytes()
            probes = command('testpoints')
            self.assertEqual(len(probes['testpoints']), 5)
            result = command('testpoints', '--query', '-', input=b'{"nets":{"RETURN":3},"layers":"bottom"}')
            self.assertEqual(len(result['added']), 1)
            self.assertEqual(target.read_bytes(), snapshot)
            csv_file, xlsx_file = root / 'probe.csv', root / 'probe.xlsx'
            self.assertEqual(command('export', '--format', 'testpoints', '--out', csv_file, '--unit', 'mm')['rows'], 5)
            command('export', '--format', 'testpoints', '--out', xlsx_file)
            with csv_file.open(encoding='utf-8-sig', newline='') as stream:
                rows = list(csv.reader(stream))
            self.assertEqual(rows[0], list(testpoints.COLUMNS))
            self.assertEqual(rows[1], ['BOT1', 'RETURN', '24 mm', '15 mm', 'Bottom Layer'])
            self.assertEqual(rows[-1], ['TP1', 'DATA', '6 mm', '31 mm', 'Top Layer'])
            with ZipFile(xlsx_file) as archive:
                xml = ElementTree.fromstring(archive.read('xl/worksheets/sheet1.xml'))
            first = xml.find('.//{*}row[@r="2"]')
            self.assertEqual(len(first), 5)
            self.assertTrue(first[2].find('.//{*}t').text.endswith(' mil'))
            self.assertEqual(target.read_bytes(), snapshot)
