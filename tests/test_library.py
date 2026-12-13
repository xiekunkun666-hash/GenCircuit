import csv
from copy import deepcopy
import json
from math import pi
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from gencircuit import board, library, pours, project, schematic, storage


ROOT = Path(__file__).resolve().parents[1]
BATCH = ROOT / 'examples' / 'project-library.json'
NETS = [{'name': 'GND', 'pins': [['J1', 'GND'], ['TP2', '1']]},
        {'name': 'SIG', 'pins': [['J1', 'SIG'], ['TP1', '1']]}]


def example_ops():
    return json.loads(BATCH.read_text(encoding='utf-8'))['ops']


def example_project():
    return project.apply(project.blank(), example_ops())


class LibraryTests(unittest.TestCase):
    def test_format4_migration_preserves_sheets_pcb_and_revision(self):
        legacy = project.apply(project.blank('旧工程'), [
            {'op': 'sheet.add', 'id': 'IO', 'name': '接口'},
            {'op': 'sheet.update', 'id': 'IO', 'index': 0},
            {'op': 'schematic.settings', 'global_labels': False},
            {'op': 'text.add', 'sheet': 'P1', 'text': '旧版注释', 'at': [20, 40]},
            {'op': 'part.add', 'sheet': 'IO', 'symbol': 'testpoint', 'at': [40, 60]},
            {'op': 'label.add', 'sheet': 'IO', 'name': 'SIG', 'anchor': {'pin': ['TP1', '1']}},
            {'op': 'pcb.sync'},
        ])
        original = deepcopy(legacy)
        legacy.update(format=4, revision=17)
        del legacy['library']
        for sheet in legacy['schematic']['sheets']:
            del sheet['next_port_slot']
            for field in set(schematic.SHEET_CONTENTS) - set(schematic.LEGACY_CONTENTS):
                del sheet[field]
        for field in (*project.PCB_SILK_FIELDS, *project.PCB_PAD_FIELDS):
            del legacy['pcb'][field]
        for place in legacy['pcb']['placements']:
            del place['side']
        payload = json.dumps(legacy, ensure_ascii=False).encode('utf-8')
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'legacy.gcp'
            target.write_bytes(payload)
            migrated, stamp = storage.load(target)
            self.assertEqual(migrated, {**original, 'revision': 17})
            self.assertEqual(target.read_bytes(), payload)
            saved, _ = storage.save(target, migrated, stamp)
            self.assertEqual(saved['revision'], 18)
            self.assertEqual(json.loads(target.read_bytes()), saved)
            self.assertEqual(storage.load(target)[0], saved)

    def test_libraries_with_the_same_ids_stay_local_to_their_projects(self):
        original = example_project()
        unused = project.blank('另一个工程')
        add_part = {'op': 'part.add', 'symbol': 'ProbePigtail', 'at': [40, 0]}
        with self.assertRaisesRegex(project.ProjectError, '未知的器件：ProbePigtail'):
            project.apply(unused, [add_part])
        entries = [operation for operation in example_ops() if operation['op'].startswith('library.')]
        other = project.apply(unused, [*entries,
            {'op': 'library.symbol.update', 'id': 'PigtailSymbol', 'prefix': 'X'},
            {'op': 'library.device.update', 'id': 'ProbePigtail', 'value': 'SHIELDED'},
            add_part,
        ])
        with tempfile.TemporaryDirectory() as folder:
            for name, document, ref, value in [('original', original, 'J1', 'COAX'), ('other', other, 'X1', 'SHIELDED')]:
                with self.subTest(name=name):
                    path = Path(folder) / f'{name}.gcp'
                    storage.save(path, document)
                    reloaded, _ = storage.load(path)
                    self.assertEqual(reloaded['library'], document['library'])
                    part = next(part for part in reloaded['schematic']['sheets'][0]['parts'] if part['ref'] == ref)
                    catalog = library.Catalog(reloaded['library'])
                    self.assertEqual((part['value'], catalog.symbols['ProbePigtail'].value), (value, value))
                    self.assertIn('testpoint', catalog.symbols)
        self.assertNotIn('ProbePigtail', library.BUILTIN.symbols)
        self.assertNotIn('PigtailSymbol', library.BUILTIN.templates)
        self.assertNotIn('ProbeLands', library.BUILTIN.footprints)
        self.assertEqual(unused['library'], {'symbol': [], 'footprint': [], 'device': []})

    def test_rejected_library_batches_are_atomic(self):
        document = example_project()
        original = deepcopy(document)
        bad_operations = [
            ({'op': 'library.symbol.add', 'id': 'pigtailsymbol', 'name': '重复'}, '已存在'),
            ({'op': 'library.device.add', 'id': 'HEADER2', 'name': '内置冲突', 'symbol': 'header2', 'footprint': 'HDR_1x02'}, '内置库冲突'),
            ({'op': 'library.device.add', 'id': 'Mismatch', 'name': '焊盘不匹配', 'symbol': 'PigtailSymbol', 'footprint': 'HDR_1x02'}, '缺少焊盘.*SIG'),
            ({'op': 'library.footprint.update', 'id': 'ProbeLands', 'pads': deepcopy(original['library']['footprint'][0]['pads'][1:])}, '缺少焊盘.*SIG'),
            ({'op': 'library.symbol.remove', 'id': 'PigtailSymbol'}, '器件符号.*PigtailSymbol'),
            ({'op': 'library.footprint.remove', 'id': 'ProbeLands'}, '器件封装.*ProbeLands'),
            ({'op': 'library.device.remove', 'id': 'ProbePigtail'}, '未知的器件.*ProbePigtail'),
        ]
        for operation, message in bad_operations:
            with self.subTest(operation=operation):
                edits = [{'op': 'library.device.update', 'id': 'ProbePigtail', 'value': 'MUST ROLL BACK'}, operation]
                edits_before = deepcopy(edits)
                with self.assertRaisesRegex(project.ProjectError, f'第 2 条操作：.*{message}'):
                    project.apply(document, edits)
                self.assertEqual(document, original)
                self.assertEqual(edits, edits_before)

    def test_device_can_reuse_a_builtin_symbol_and_dotted_footprint_ids(self):
        document = project.apply(project.blank(), [
            {'op': 'library.device.add', 'id': 'ProjectResistor', 'name': '自选电阻', 'symbol': 'resistor',
             'footprint': 'R_AXIAL_7.62', 'alternates': ['R_0603']},
            {'op': 'part.add', 'symbol': 'ProjectResistor', 'at': [0, 0]},
            {'op': 'pcb.sync'},
            {'op': 'library.device.update', 'id': 'ProjectResistor', 'footprint': 'R_0603', 'alternates': ['R_AXIAL_7.62']},
        ])
        self.assertEqual(document['pcb']['placements'][0]['footprint'], 'R_AXIAL_7.62')
        chosen = library.Catalog(document['library']).symbols['ProjectResistor']
        self.assertEqual((chosen.drawing, chosen.footprint), ('resistor', 'R_0603'))
        self.assertEqual([(pin.rotation, pin.length, pin.end) for pin in chosen.pins], [(0, 20, (-20, 0)), (180, 20, (20, 0))])

    def test_typed_pins_reach_erc_and_block_pcb_sync(self):
        document = project.apply(project.blank(), [
            {'op': 'library.symbol.add', 'id': 'TypedPort', 'name': '驱动与反馈', 'pins': [
                {'number': '1', 'at': [-40, -20], 'electrical': 'output'},
                {'number': '2', 'at': [-40, 0], 'electrical': 'power_out'},
                {'number': '3', 'at': [-40, 20], 'electrical': 'no_connect'},
                {'number': '4', 'at': [40, 0], 'electrical': 'input'},
            ]},
            {'op': 'library.footprint.add', 'id': 'TypedLands', 'name': '反馈接口', 'pads': [
                {'number': str(index + 1), 'at': [index * 2.54, 0], 'size': [1.8, 1.8], 'drill': 0.8} for index in range(4)
            ]},
            {'op': 'library.device.add', 'id': 'TypedDriver', 'name': '驱动', 'symbol': 'TypedPort', 'footprint': 'TypedLands'},
            {'op': 'part.add', 'symbol': 'TypedDriver', 'at': [80, 80]},
            {'op': 'label.add', 'id': 'Drive', 'name': 'DRIVE', 'anchor': {'pin': ['U1', '1']}},
            {'op': 'label.add', 'id': 'Power', 'name': 'VOUT', 'anchor': {'pin': ['U1', '2']}},
            {'op': 'label.add', 'id': 'Feedback', 'name': 'DRIVE', 'anchor': {'pin': ['U1', '4']}},
            {'op': 'pcb.sync'},
        ])
        self.assertEqual(project.check(document, 'schematic')['schematic'], [])
        cases = [
            ({'op': 'label.update', 'id': 'Power', 'name': 'DRIVE'}, 'output-conflict', 'U1.1.*U1.2'),
            ({'op': 'wire.add', 'points': [{'pin': ['U1', '3']}, [10, 100]]}, 'pin-type-no-connect', 'U1.3.*不可连接'),
        ]
        for operation, code, message in cases:
            with self.subTest(code=code):
                invalid = project.apply(document, [operation])
                checks = project.check(invalid, 'all')
                self.assertEqual([(issue['code'], issue['severity'], issue['sheet']) for issue in checks['schematic']],
                                 [(code, 'error', 'P1')])
                self.assertIn('schematic-errors', {issue['code'] for issue in checks['pcb']})
                with self.assertRaisesRegex(project.ProjectError, message):
                    project.apply(invalid, [{'op': 'pcb.sync'}])

    def test_cross_sheet_custom_pads_connect_by_track_and_pour(self):
        document = example_project()
        layout = document['pcb']
        catalog = library.Catalog(document['library'])
        self.assertEqual(layout['nets'], NETS)
        self.assertEqual(project.check(document, 'all'), {'schematic': [], 'pcb': []})
        island, = board.fill_pours(layout, catalog=catalog)['ProbeGround']
        self.assertEqual(island.polygon.bounds, (7, 11.5, 27, 17))
        self.assertAlmostEqual(island.polygon.area, 110 - pi * 0.5**2, delta=0.005)
        self.assertCountEqual(island.contacts, [('pad', 'J1.GND'), ('pad', 'TP2.1')])
        for operation, ref, endpoint in [
            ({'op': 'track.remove', 'id': 'T1'}, ('J1', 'SIG'), ('TP1', '1')),
            ({'op': 'track.update', 'id': 'T1', 'layer': 'B.Cu'}, ('J1', 'SIG'), ('TP1', '1')),
            ({'op': 'pour.remove', 'id': 'ProbeGround'}, ('J1', 'GND'), ('TP2', '1')),
        ]:
            with self.subTest(operation=operation):
                disconnected = project.apply(document, [operation])
                issues, airwires = board.analyze(disconnected['pcb'], NETS, catalog=catalog)
                self.assertEqual([issue['code'] for issue in issues], ['unrouted'])
                self.assertEqual([set(pair) for pair in airwires], [{ref, endpoint}])

    def test_rect_and_obround_geometry_at_zero_and_ninety_degrees(self):
        document = project.apply(example_project(), [{'op': 'pcb.stackup', 'count': 4}])
        catalog = library.Catalog(document['library'])
        for rotation, rect_center, rect_size, rect_limits, oval_axis, oval_limits in [
            (0, (7.5, 11), (2.8, 1.4), (6.1, 10.3, 8.9, 11.7), ((11.8, 11.5), (13.2, 11.5)), (10.8, 10.5, 14.2, 12.5)),
            (90, (10, 8.5), (1.4, 2.8), (9.3, 7.1, 10.7, 9.9), ((9.5, 12.8), (9.5, 14.2)), (8.5, 11.8, 10.5, 15.2)),
        ]:
            with self.subTest(rotation=rotation):
                layout = project.apply(document, [{'op': 'pcb.place', 'ref': 'J1', 'rotation': rotation}])['pcb']
                shapes = {shape.key: shape for shape in board.copper_shapes(layout, catalog)}
                rect, oval = shapes['pad', 'J1.SIG'], shapes['pad', 'J1.GND']
                self.assertEqual((rect.center, rect.radius, rect.layers), (rect_center, 0, ('F.Cu',)))
                self.assertEqual(tuple(round(value, 6) for value in (rect.limits[2] - rect.limits[0], rect.limits[3] - rect.limits[1])), rect_size)
                self.assertEqual(tuple(round(value, 6) for value in rect.limits), rect_limits)
                self.assertEqual((oval.start, oval.end, oval.radius, oval.drill), (*oval_axis, 1.0, 1.0))
                self.assertEqual(oval.layers, ('F.Cu', 'In1.Cu', 'In2.Cu', 'B.Cu'))
                self.assertEqual(tuple(round(value, 6) for value in oval.limits), oval_limits)
                self.assertAlmostEqual(rect.distance_to(oval), 1.9)
                self.assertAlmostEqual(pours.copper_area(rect).area, 2.8 * 1.4)
                self.assertAlmostEqual(pours.copper_area(oval).area, 1.4 * 2 + pi, delta=0.02)

    def test_clearance_and_shorts_depend_on_pad_shape_and_copper_layer(self):
        document = project.apply(example_project(), [{'op': 'pcb.stackup', 'count': 4}])
        near_rect_corner = [[8, 6.8], [9.5, 6.8]]
        across_rect_corner = [[8, 7.25], [9.5, 7.25]]
        for layer, net, points, expected in [
            ('F.Cu', 'GND', near_rect_corner, ['clearance']),
            ('F.Cu', 'GND', across_rect_corner, ['short']),
            ('B.Cu', 'GND', across_rect_corner, []),
            ('In1.Cu', 'GND', across_rect_corner, []),
            ('In1.Cu', 'SIG', [[9.5, 15.1], [11, 15.1]], ['short']),
            ('In1.Cu', 'SIG', [[10.5, 15.2], [11.5, 15.2]], []),
        ]:
            with self.subTest(layer=layer, points=points):
                updated = project.apply(document, [{'op': 'track.add', 'net': net, 'layer': layer, 'points': points}])
                issues = project.check(updated, 'pcb')['pcb']
                self.assertEqual([issue['code'] for issue in issues], expected)
                if expected:
                    self.assertEqual(issues[0]['object'], ['placement', 'J1'])

        rect, oval = document['library']['footprint'][0]['pads']
        bottom = project.apply(document, [
            {'op': 'library.footprint.update', 'id': 'ProbeLands', 'pads': [{**rect, 'side': 'B.Cu'}, oval]},
            {'op': 'track.update', 'id': 'T1', 'layer': 'B.Cu'},
            {'op': 'via.add', 'net': 'SIG', 'at': [25, 8.5]},
        ])
        self.assertEqual(project.check(bottom, 'all'), {'schematic': [], 'pcb': []})
        for layer, expected in [('F.Cu', []), ('B.Cu', ['short'])]:
            with self.subTest(bottom_pad=True, layer=layer):
                updated = project.apply(bottom, [{'op': 'track.add', 'net': 'GND', 'layer': layer, 'points': across_rect_corner}])
                self.assertEqual([issue['code'] for issue in project.check(updated, 'pcb')['pcb']], expected)

    def test_cli_project_library_apply_check_and_export(self):
        def cli(*args, status=0):
            result = subprocess.run([sys.executable, '-B', '-m', 'gencircuit', *map(str, args)], cwd=ROOT,
                                    capture_output=True, encoding='utf-8', timeout=20)
            self.assertEqual(result.returncode, status, result.stderr or result.stdout)
            return json.loads(result.stdout if status == 0 else result.stderr)

        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'probe.gcp'
            self.assertEqual(cli('new', target)['revision'], 1)
            self.assertEqual(cli('library', target)['project_library'], {'symbol': [], 'footprint': [], 'device': []})
            self.assertEqual(cli('apply', target, '--ops', BATCH), {'revision': 2, 'operations': len(example_ops()), 'changed': True})
            library_report = cli('library', target)
            self.assertEqual(library_report['revision'], 2)
            self.assertEqual([item['id'] for item in library_report['symbols'] if item['project']], ['ProbePigtail'])
            self.assertEqual([item['id'] for item in library_report['templates'] if item['project']], ['PigtailSymbol'])
            footprint, = [item for item in library_report['footprints'] if item['project']]
            self.assertEqual(footprint['id'], 'ProbeLands')
            self.assertEqual([(pad['shape'], pad['layers'], pad['all_copper']) for pad in footprint['pads']],
                             [('rect', ['F.Cu'], False), ('oval', ['F.Cu', 'B.Cu'], True)])
            self.assertEqual(cli('inspect', target)['library'], library_report['project_library'])
            self.assertNotIn('ProbePigtail', {item['id'] for item in cli('library')['symbols']})
            netlist = cli('netlist', target)
            self.assertEqual(netlist['part_sheets'], {'J1': 'P1', 'TP1': 'P2', 'TP2': 'P2'})
            self.assertEqual(netlist['nets'], NETS)
            checks = cli('check', target, '--strict')
            self.assertEqual((checks['errors'], checks['warnings']), (0, 0))

            gerber, bom = Path(folder) / 'probe.zip', Path(folder) / 'probe.csv'
            self.assertEqual(cli('export', target, '--format', 'gerber', '--out', gerber)['revision'], 2)
            cli('export', target, '--format', 'bom', '--out', bom)
            with zipfile.ZipFile(gerber) as archive:
                self.assertIsNone(archive.testzip())
                self.assertCountEqual(archive.namelist(), ['F.Cu.gbr', 'B.Cu.gbr', 'F.Mask.gbr', 'B.Mask.gbr',
                                                           'F.Paste.gbr', 'F.SilkS.gbr', 'Edge.Cuts.gbr', 'PTH.drl'])
            with bom.open(encoding='utf-8-sig', newline='') as stream:
                self.assertEqual(list(csv.DictReader(stream)), [
                    {'Reference': 'J1', 'Value': 'COAX', 'Symbol': 'ProbePigtail', 'Footprint': 'ProbeLands'},
                    {'Reference': 'TP1', 'Value': 'SIGNAL', 'Symbol': 'testpoint', 'Footprint': 'TP_1.8'},
                    {'Reference': 'TP2', 'Value': 'GND', 'Symbol': 'testpoint', 'Footprint': 'TP_1.8'},
                ])

            before = target.read_bytes()
            self.assertEqual(cli('apply', target, '--ops', BATCH, status=2)['error'], 'revision_conflict')
            self.assertEqual(target.read_bytes(), before)
            invalid = Path(folder) / 'invalid.json'
            invalid.write_text(json.dumps({'base_revision': 2, 'ops': [
                {'op': 'library.device.update', 'id': 'ProbePigtail', 'value': 'MUST ROLL BACK'},
                {'op': 'library.footprint.remove', 'id': 'ProbeLands'},
            ]}), encoding='utf-8')
            failure = cli('apply', target, '--ops', invalid, status=2)
            self.assertEqual(failure['error'], 'invalid_request')
            self.assertIn('第 2 条操作', failure['message'])
            self.assertEqual(target.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
