from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

from shapely.geometry import Point

from gencircuit import board, fragments, library, measurement, preview, profile, project, search, storage
from gencircuit.demo import led_demo


EXAMPLE = Path(__file__).resolve().parents[1] / 'examples' / 'independent-pads.json'


def sample_board():
    return project.apply(project.blank(), json.loads(EXAMPLE.read_text(encoding='utf-8'))['ops'])


class IndependentPadTests(unittest.TestCase):
    def test_standalone_connections_and_layered_clearance(self):
        document = sample_board()
        layout = document['pcb']
        self.assertEqual((layout['placements'], layout['nets'], layout['vias']), ([], [], []))
        self.assertEqual(board.analyze(layout, current_nets=[]), ([], []))
        pads = {item.key[1]: item for item in board.copper_shapes(layout) if item.key[0] == 'pad'}
        self.assertEqual(pads['Slot'].layers, ('F.Cu', 'In1.Cu', 'In2.Cu', 'B.Cu'))
        self.assertEqual(pads['TopTest'].layers, ('F.Cu',))
        self.assertEqual(pads['BottomTest'].layers, ('B.Cu',))
        moved = project.apply(document, [{'op': 'pad.update', 'id': 'BottomTest', 'at': [23, 24]}])
        issues, airwires = board.analyze(moved['pcb'])
        self.assertEqual({frozenset(wire) for wire in airwires}, {frozenset((('Slot',), ('BottomTest',)))})
        self.assertIn('unrouted', {issue['code'] for issue in issues})
        crossed = project.apply(document, [
            {'op': 'pcb.net.add', 'name': 'OTHER'},
            {'op': 'track.add', 'net': 'OTHER', 'layer': 'In1.Cu', 'points': [[11, 10], [29, 10]]},
        ])
        shorts = [issue['message'] for issue in board.analyze(crossed['pcb'])[0] if issue['code'] == 'short']
        self.assertEqual(len(shorts), 1)
        self.assertIn('Slot', shorts[0])
        self.assertNotIn('TopTest', shorts[0])

    def test_autonetwork_sync_and_board_local_rename(self):
        document = project.apply(sample_board(), [
            {'op': 'part.add', 'ref': 'TP1', 'symbol': 'testpoint', 'at': [0, 0]},
            {'op': 'label.add', 'id': 'PortLabel', 'name': 'SIGNAL', 'anchor': {'pin': ['TP1', '1']}},
            {'op': 'pcb.sync'},
            {'op': 'track.add', 'net': 'SIGNAL', 'layer': 'F.Cu', 'points': [[32, 9], [36, 9]]},
            {'op': 'pad.add', 'id': 'Auto', 'at': [33, 9], 'drill': 0},
            {'op': 'pad.add', 'id': 'NoNet', 'at': [35, 9], 'drill': 0, 'size': [0.6, 0.6], 'net': None},
            {'op': 'pad.add', 'id': 'OtherSide', 'at': [35, 9], 'drill': 0, 'side': 'B.Cu'},
            {'op': 'netclass.add', 'name': 'Probes', 'nets': ['TEST']},
            {'op': 'label.update', 'id': 'PortLabel', 'name': 'RENAMED'},
            {'op': 'pcb.sync'},
            {'op': 'pcb.net.rename', 'name': 'TEST', 'new_name': 'LOCAL'},
        ])
        layout = document['pcb']
        self.assertEqual(board.net_names(layout), {'RENAMED', 'LOCAL'})
        nets = {pad['id']: pad['net'] for pad in layout['pads']}
        self.assertEqual((nets['Auto'], nets['NoNet'], nets['OtherSide'], nets['TopTest']), ('RENAMED', None, None, 'LOCAL'))
        self.assertEqual(layout['net_classes'][0]['nets'], ['LOCAL'])
        self.assertEqual({track['net'] for track in layout['tracks']}, {'LOCAL', 'RENAMED'})
        with self.assertRaisesRegex(project.ProjectError, '仍在使用'):
            project.apply(document, [{'op': 'pcb.net.remove', 'name': 'LOCAL'}])

    def test_pour_connections_hole_and_keepout(self):
        document = project.apply(project.blank(), [
            {'op': 'pcb.net.add', 'name': 'GND'},
            {'op': 'pad.add', 'id': 'Thermal', 'at': [10, 10], 'net': 'GND', 'connection': 'thermal',
             'size': [4, 2], 'shape': 'rect', 'slot': 2, 'drill': 0.8, 'rotation': 30},
            {'op': 'pad.add', 'id': 'Solid', 'at': [20, 10], 'net': 'GND', 'connection': 'solid'},
            {'op': 'pad.add', 'id': 'Isolated', 'at': [25, 12], 'net': 'GND', 'connection': 'none'},
            {'op': 'pour.add', 'id': 'Ground', 'net': 'GND', 'shape': profile.rectangle([3, 3, 30, 20])},
            {'op': 'keepout.add', 'id': 'InnerBoundary', 'blocks': ['pad'], 'layers': ['B.Cu'], 'shape': profile.rectangle([9, 9, 11, 11])},
        ])
        layout = document['pcb']
        fills = board.fill_pours(layout)
        self.assertEqual(len(fills['Ground']), 1)
        island = fills['Ground'][0]
        self.assertEqual(set(island.contacts), {('pad', 'Thermal'), ('pad', 'Solid')})
        self.assertFalse(island.polygon.covers(Point(10, 10)))
        self.assertTrue(island.polygon.covers(Point(20, 10.85)))
        self.assertFalse(island.polygon.covers(Point(25, 12.9)))
        issues, rats = board.analyze(layout, fills=fills)
        self.assertEqual(next(issue['object'] for issue in issues if issue['code'] == 'keepout-pad'), ['pad', 'Thermal'])
        self.assertEqual(len(rats), 1)

    def test_clipboard_preserves_local_geometry_and_search_identity(self):
        document = project.apply(sample_board(), [{'op': 'library.footprint.add', 'id': 'Reusable', 'name': 'Test lands'}])
        fragment = fragments.capture(document, 'pcb', [['pad', 'TopTest'], ['pad', 'Slot']])
        prepared, _, _ = fragments.prepare(fragment, 'footprint')
        document = project.apply(document, [{'op': 'selection.paste', 'view': 'footprint', 'entry': 'Reusable',
                                             'fragment': fragment, 'offset': [-12, -10]}])
        pads = document['library']['footprint'][0]['pads']
        self.assertEqual([(pad['number'], pad['at'], pad['rotation']) for pad in pads], [('1', [0, 0], 30), ('2', [13, 0], 30)])
        self.assertEqual(prepared['objects']['pads'][0]['paste'], -0.2)
        self.assertEqual(pads[1]['slot'], 2.4)
        library_fragment = fragments.capture(document, 'footprint', [['pads', '1']], entry_id='Reusable')
        document = project.apply(document, [{'op': 'selection.paste', 'view': 'pcb', 'fragment': library_fragment, 'offset': [19, 10]}])
        added = document['pcb']['pads'][-1]
        self.assertEqual((added['at'], added['net'], added['corner']), ([19, 10], 'TEST', 20))
        rows = search.report(document, {'type': 'similar', 'view': 'pcb', 'kind': 'pad',
                                        'criteria': [{'field': 'pin', 'match': 'eq', 'value': '1'}]})['rows']
        self.assertEqual({tuple(row['selection']) for row in rows}, {('pad', 'TopTest'), ('pad', added['id'])})
        document = project.apply(document, [{'op': 'pcb.flip', 'kind': 'pad', 'id': added['id']}])
        self.assertEqual((document['pcb']['pads'][-1]['side'], document['pcb']['pads'][-1]['rotation']), ('B.Cu', 330))

    def test_preview_and_measurement_show_slot_and_mask(self):
        layout = sample_board()['pcb']
        model = preview.make_board(layout)
        drill = model.drills[0, 3]
        self.assertTrue(drill.covers(Point(25.8, 10.45)))
        self.assertFalse(drill.covers(Point(25.8, 9.55)))
        self.assertFalse(model.surfaces[0].substrate.covers(Point(25.8, 10.45)))
        self.assertFalse(model.surfaces[1].copper.covers(Point(25, 10)))
        self.assertTrue(model.surfaces[0].opening.covers(Point(11.5, 10.96)))
        self.assertFalse(model.surfaces[0].copper.covers(Point(11.5, 10.96)))
        self.assertFalse(model.surfaces[1].opening.covers(Point(12, 10)))
        shapes = {shape.key: shape for shape in board.copper_shapes(layout)}
        _, options = measurement.target_options(shapes['pad', 'Slot'], (25.8, 10.45), 1)
        self.assertEqual([label for label, _ in options], ['中心', '铜边', '孔边'])
        pads = layout['pads']
        self.assertTrue(board.hit_pad((12, 10), (12, 10), library.make_pad(pads[0]), 0))

    def test_validation_and_legacy_projects(self):
        source = sample_board()
        for change in ({'slot': 1.8}, {'drill': 2.4}, {'rotation': 361}, {'rotation': float('nan')}, {'net': 'Missing'},
                       {'corner': 20}, {'side': 'In1.Cu'}, {'at': [0, 100001]}, {'size': [1, 2]}):
            with self.subTest(change=change), self.assertRaises(project.ProjectError):
                project.apply(source, [{'op': 'pad.remove', 'id': 'BottomTest'}, {'op': 'pad.update', 'id': 'Mount', **change}])
        self.assertEqual(len(source['pcb']['pads']), 4)
        rotated = project.apply(source, [{'op': 'pad.update', 'id': 'Slot', 'rotation': -33.123456}])
        self.assertAlmostEqual(rotated['pcb']['pads'][1]['rotation'], 326.876544)
        self.assertEqual([operation for operation in project.OPERATIONS if operation.startswith('pad.')], ['pad.add', 'pad.update', 'pad.remove'])
        previous = project.apply(led_demo(), [{'op': 'silkshape.add', 'shape': {'type': 'circle', 'center': [10, 14], 'radius': 1}}])
        legacy = deepcopy(previous)
        legacy['format'] = 11
        for page in legacy['schematic']['sheets']:
            del page['tables']
            del page['shorts']
        for field in project.PCB_PAD_FIELDS:
            del legacy['pcb'][field]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'previous.gcp'
            data = json.dumps(legacy, ensure_ascii=False).encode('utf-8')
            path.write_bytes(data)
            self.assertEqual(storage.load(path)[0], previous)
            self.assertEqual(path.read_bytes(), data)

    def test_auto_placement_and_rotating_array_keep_pad_geometry(self):
        first = project.apply(project.blank(), [{'op': 'part.add', 'symbol': 'testpoint', 'at': [0, 0]}, {'op': 'pcb.sync'}])
        at = first['pcb']['placements'][0]['at']
        document = project.apply(project.blank(), [
            {'op': 'pad.add', 'id': 'Slot', 'at': at, 'shape': 'oval', 'size': [4, 2], 'slot': 2, 'rotation': 20},
            {'op': 'part.add', 'symbol': 'testpoint', 'at': [0, 0]}, {'op': 'pcb.sync'},
            {'op': 'selection.array', 'view': 'pcb', 'objects': [['pad', 'Slot']],
             'pattern': {'type': 'rect', 'rows': 1, 'columns': 2, 'pitch_x': 12, 'pitch_y': 12, 'rotation': 90}},
        ])
        self.assertNotEqual(document['pcb']['placements'][0]['at'], at)
        second = document['pcb']['pads'][-1]
        self.assertEqual((second['at'], second['rotation'], second['slot']), ([round(at[0] + 12, 6), at[1]], 110, 2))

    def test_cli_sample_writes_and_exports_only_real_board_objects(self):
        def run(*args):
            result = subprocess.run([sys.executable, '-m', 'gencircuit', *map(str, args)], capture_output=True, encoding='utf-8', timeout=25)
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            return json.loads(result.stdout)

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'pads.gcp'
            target = path.with_suffix('.zip')
            run('new', path)
            run('apply', path, '--ops', EXAMPLE)
            run('check', path, '--strict')
            result = run('inspect', path)
            self.assertEqual((result['format'], result['pcb']['local_nets']), (project.FORMAT, ['TEST']))
            clip = run('copy', path, '--view', 'pcb', '--object', 'pad:Slot')
            self.assertEqual(clip['objects']['pad'][0]['slot'], 2.4)
            run('export', path, '--format', 'gerber', '--out', target)
            with ZipFile(target) as output:
                self.assertIn(b'X24.393782Y25.350000G85X25.606218Y24.650000', output.read('PTH.drl'))
                self.assertIn('B.Paste.gbr', output.namelist())
                self.assertIn(b'G36*', output.read('F.Mask.gbr'))
                self.assertIn(b'D03*', output.read('In1.Cu.gbr'))


if __name__ == '__main__':
    unittest.main()
