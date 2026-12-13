import csv
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

from gencircuit import board, library, placement, project, schematic, storage

BATCH = Path(__file__).resolve().parents[1] / 'examples' / 'double-sided-assembly.json'


def sample_project():
    return project.apply(project.blank(), json.loads(BATCH.read_text(encoding='utf-8'))['ops'])


class AssemblyTests(unittest.TestCase):
    def setUp(self):
        self.document = sample_project()
        self.layout = self.document['pcb']
        self.catalog = library.Catalog(self.document['library'])

    def test_mirror_rotation_drill_layers_and_sync(self):
        pads = board.pad_positions(self.layout, catalog=self.catalog)
        self.assertEqual(pads['R1', '1'][0], (21, 31))
        self.assertEqual(pads['R1', '1'][1].layers, ('F.Cu',))
        self.assertEqual(pads['R2', '1'][0], (43, 36))
        self.assertEqual(pads['R2', '2'][0], (41.5, 31))
        self.assertEqual(pads['R2', '1'][1].size, (1, 2))
        self.assertEqual(pads['R2', '1'][1].layers, ('B.Cu',))
        hole_at, hole = pads['C1', '1']
        self.assertEqual(hole_at, (54.25, 39))
        self.assertEqual(hole.drill, 0.8)
        self.assertEqual(board.pad_layers(hole, board.copper_layers(self.layout)), ('F.Cu', 'In1.Cu', 'In2.Cu', 'B.Cu'))
        self.assertEqual(project.apply(self.document, [{'op': 'pcb.sync'}]), self.document)
        flip = {'op': 'pcb.flip', 'kind': 'placement', 'id': 'R2'}
        restored = project.apply(self.document, [flip, flip])
        self.assertEqual(restored, self.document)

    def test_disconnection_from_unchanged_routing_and_placement_keepout(self):
        self.assertEqual(project.check(self.document, 'all'), {'schematic': [], 'pcb': []})
        fill = board.fill_pours(self.layout, catalog=self.catalog)
        self.assertIn(('pad', 'R2.1'), {contact for island in fill['BottomGround'] for contact in island.contacts})
        forbidden = {'op': 'keepout.add', 'id': 'Body', 'layers': ['F.Cu'], 'blocks': ['placement'],
                     'shape': {'type': 'rect', 'bounds': [40, 28, 45, 40]}}
        separated = project.apply(self.document, [forbidden])
        self.assertEqual(project.check(separated, 'pcb')['pcb'], [])
        updated = project.apply(separated, [{'op': 'pcb.flip', 'kind': 'placement', 'id': 'R2'}])
        self.assertEqual(updated['pcb']['tracks'], self.layout['tracks'])
        self.assertEqual({issue['code'] for issue in project.check(updated, 'pcb')['pcb']}, {'unrouted', 'keepout-placement'})

    def test_silk_edit_mirror_and_transaction_validation(self):
        revised = project.apply(self.document, [
            {'op': 'pcb.flip', 'kind': 'silkline', 'id': 'BottomGuide'},
            {'op': 'silkline.update', 'id': 'BottomGuide', 'width': 0.3},
            {'op': 'pcb.flip', 'kind': 'silktext', 'id': 'BottomLegend'},
            {'op': 'silktext.update', 'id': 'BottomLegend', 'size': 2, 'rotation': 90, 'text': '底部标识'},
            {'op': 'silktext.remove', 'id': 'TopLegend'},
        ])
        line = revised['pcb']['silk_lines'][1]
        self.assertEqual(line, {'id': 'BottomGuide', 'layer': 'F.SilkS', 'width': 0.3, 'points': [[48, 46], [55, 46], [55, 44]]})
        self.assertEqual(revised['pcb']['silk_texts'], [{'id': 'BottomLegend', 'layer': 'F.SilkS', 'at': [48, 43],
                                                        'size': 2, 'rotation': 90, 'text': '底部标识'}])
        for invalid in ({'op': 'silkline.add', 'layer': 'B.Cu', 'points': [[2, 3], [4, 6]]},
                        {'op': 'silkline.add', 'points': [[2, 3], [2, 3]]},
                        {'op': 'silktext.add', 'at': [2, 3], 'text': 'A\nB'},
                        {'op': 'pcb.place', 'ref': 'R1', 'side': 'middle'}):
            with self.subTest(invalid=invalid), self.assertRaises(project.ProjectError):
                project.apply(self.document, [{'op': 'silkline.remove', 'id': 'TopGuide'}, invalid])
            self.assertEqual(self.layout['silk_lines'][0]['id'], 'TopGuide')

    def test_legacy_v5_migration_preserves_project_library_and_revision(self):
        old = deepcopy(self.document)
        old.update(format=5, revision=11)
        for sheet in old['schematic']['sheets']:
            del sheet['next_port_slot']
            for field in set(schematic.SHEET_CONTENTS) - set(schematic.LEGACY_CONTENTS):
                del sheet[field]
        for field in (*project.PCB_SILK_FIELDS, *project.PCB_PAD_FIELDS):
            del old['pcb'][field]
        for place in old['pcb']['placements']:
            del place['side']
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'legacy.gcp'
            payload = json.dumps(old, ensure_ascii=False).encode('utf-8')
            target.write_bytes(payload)
            loaded, stamp = storage.load(target)
            self.assertEqual(target.read_bytes(), payload)
            self.assertEqual((loaded['format'], loaded['revision']), (project.FORMAT, 11))
            self.assertEqual(loaded['library'], self.document['library'])
            self.assertEqual(loaded['schematic'], self.document['schematic'])
            self.assertEqual(loaded['pcb']['tracks'], self.layout['tracks'])
            self.assertTrue(all(place['side'] == 'top' for place in loaded['pcb']['placements']))
            self.assertTrue(all(loaded['pcb'][field] == [] for field in project.PCB_SILK_FIELDS))
            saved, _ = storage.save(target, loaded, stamp)
            self.assertEqual(saved['revision'], 12)
            self.assertEqual(storage.load(target)[0], saved)

    def test_placement_centers_first_pad_units_side_and_angle(self):
        entries = {item['Designator']: item for item in placement.rows(self.document)}
        columns = ('Mid X', 'Mid Y', 'Ref X', 'Ref Y', 'Pad X', 'Pad Y', 'Layer', 'Rotation', 'SMD')
        expected = {'C1': (43, 11, 43, 11, 44.25, 11, 'Bottom', 0, 'No'),
                    'R1': (10.125, 16.75, 10, 17, 11, 19, 'Top', 270, 'Yes'),
                    'R2': (32.125, 16.25, 32, 16, 33, 14, 'Bottom', 270, 'Yes')}
        self.assertEqual({ref: tuple(item[column] for column in columns) for ref, item in entries.items()}, expected)
        top, bottom = placement.rows(self.document, 'mil', True, True, True)
        self.assertAlmostEqual(top['Mid X'], 10.125 / 0.0254, places=5)
        self.assertAlmostEqual(bottom['Mid X'], 17.875 / 0.0254, places=5)
        self.assertEqual((top['Rotation'], bottom['Rotation']), (270, 90))
        self.assertEqual(placement.statistics(self.layout, self.catalog), {'top': 1, 'bottom': 2, 'smd_top': 1, 'smd_bottom': 1})

    def test_cli_profile_files_and_outdated_placement_rejection(self):
        def cli(*args, status=0):
            call = subprocess.run([sys.executable, '-m', 'gencircuit', *map(str, args)], encoding='utf-8', capture_output=True, timeout=20)
            self.assertEqual(call.returncode, status, call.stderr)
            return json.loads(call.stderr if status else call.stdout)

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            target = root / 'assembly.gcp'
            cli('new', target)
            self.assertEqual(cli('apply', target, '--ops', BATCH)['revision'], 2)
            self.assertEqual(cli('check', target, '--strict')['errors'], 0)
            csv_target, txt_target, xlsx_target, zip_target = (root / f'export.{suffix}' for suffix in ('csv', 'txt', 'xlsx', 'zip'))
            cli('export', target, '--format', 'cpl', '--out', csv_target)
            self.assertIn('Designator,Comment,Footprint,Mid X,Mid Y', csv_target.read_text(encoding='utf-8-sig'))
            cli('export', target, '--format', 'cpl', '--out', txt_target, '--unit', 'mil', '--smd-only', '--suffix-unit')
            with txt_target.open(encoding='utf-8-sig', newline='') as stream:
                rows = list(csv.DictReader(stream, delimiter='\t'))
            self.assertEqual([row['Designator'] for row in rows], ['R1', 'R2'])
            self.assertTrue(all(row['Pad Y'].endswith('mil') for row in rows))
            cli('export', target, '--format', 'cpl', '--out', xlsx_target)
            with ZipFile(xlsx_target) as archive:
                self.assertIsNone(archive.testzip())
                self.assertIn(b'<c r="E4"><v>16.25</v></c>', archive.read('xl/worksheets/sheet1.xml'))
            cli('export', target, '--format', 'gerber', '--out', zip_target)
            with ZipFile(zip_target) as archive:
                self.assertIn('F.Paste.gbr', archive.namelist())
                self.assertIn('B.Paste.gbr', archive.namelist())
                self.assertIn(b'%TF.FileFunction,Legend,Bot*%', archive.read('B.SilkS.gbr'))
                self.assertIn(b'G36*', archive.read('B.SilkS.gbr'))
            broken = project.apply(self.document, [{'op': 'part.remove', 'ref': 'C1'}])
            self.assertRaisesRegex(project.ProjectError, '先更新 PCB', placement.write_placement, broken, csv_target)
            self.assertIn('须包含', cli('export', target, '--format', 'cpl', '--out', csv_target, '--column', 'Rotation', status=2)['message'])
