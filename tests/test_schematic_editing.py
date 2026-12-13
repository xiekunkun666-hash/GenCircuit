import base64
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QPointF
from PySide6.QtGui import QImage

from gencircuit import fragments, paint, project, schematic, schematic_graphics, storage
from gencircuit.demo import led_demo
from tests.test_library import example_project


def sample_image():
    image = QImage(48, 24, QImage.Format.Format_RGB32)
    image.fill(0xff216be8)
    for row in range(4, 20):
        for column in range(25, 44):
            image.setPixel(column, row, 0xffb6d9ff)
    return image


def png_data(image):
    payload = QByteArray()
    buffer = QBuffer(payload)
    assert buffer.open(QIODevice.OpenModeFlag.WriteOnly) and image.save(buffer, 'PNG')
    return base64.b64encode(bytes(payload)).decode('ascii')


def wiring():
    return project.apply(project.blank('Selection and graphics'), [
        {'op': 'part.add', 'symbol': 'resistor', 'at': [0, 0]},
        {'op': 'part.add', 'symbol': 'testpoint', 'at': [110, -20]},
        {'op': 'wire.add', 'points': [{'pin': ['R1', '2']}, {'pin': ['TP1', '1']}]},
        {'op': 'noconnect.set', 'ref': 'R1', 'pin': '1', 'enabled': True},
        {'op': 'bus.add', 'name': 'DATA[0:3]', 'points': [[25, 80], [270, 80]]},
        {'op': 'busentry.add', 'bus': 'Bus1', 'member': 2, 'at': [110, 80], 'anchor': [120, 70]},
        {'op': 'sheet.add', 'id': 'Child', 'name': 'Module'},
        {'op': 'part.add', 'symbol': 'resistor', 'sheet': 'Child', 'at': [0, 0]},
        {'op': 'port.add', 'sheet': 'Child', 'name': 'N1', 'anchor': {'pin': ['R2', '2']}},
        {'op': 'block.add', 'child': 'Child', 'at': [170, 30]},
        {'op': 'wire.add', 'points': [[120, 70], {'block': ['Block1', 'Port1']}]},
        {'op': 'port.add', 'name': 'TOP1', 'anchor': {'pin': ['TP1', '1']}},
        {'op': 'sheet.add', 'id': 'Other'},
        {'op': 'pcb.sync'},
    ])


def shapes():
    return [
        {'op': 'graphic.add', 'type': 'polyline', 'points': [[0, 0], [40, 20], [90, 0]], 'style': 'dot'},
        {'op': 'graphic.add', 'type': 'arc', 'points': [[0, 50], [100, 50], [50, 0]]},
        {'op': 'graphic.add', 'type': 'bezier', 'points': [[0, 80], [20, 110], [45, 140], [60, 90], [70, 70], [75, 60], [90, 90]]},
        {'op': 'graphic.add', 'type': 'circle', 'points': [[150, 20], [175, 20]], 'color': '#1873F1'},
        {'op': 'graphic.add', 'type': 'ellipse', 'points': [[120, 60], [210, 110]], 'style': 'dash', 'fill': '#DDEEFF'},
        {'op': 'graphic.add', 'type': 'rect', 'points': [[225, 0], [305, 50]], 'width': 3},
        {'op': 'graphic.add', 'type': 'image', 'points': [[225, 66], [307, 112]], 'data': png_data(sample_image())},
    ]


class SchematicEditingTests(unittest.TestCase):
    def test_geometry_and_non_electrical_semantics(self):
        source = wiring()
        edited = project.apply(source, shapes())
        sheet = edited['schematic']['sheets'][0]
        self.assertEqual([item['type'] for item in sheet['graphics']], list(schematic_graphics.TYPES))
        arc = paint.graphic_area(sheet['graphics'][1], 1)
        self.assertTrue(arc.contains(QPointF(50, 0)))
        self.assertFalse(arc.contains(QPointF(50, 100)))
        self.assertTrue(paint.graphic_area(sheet['graphics'][4]).contains(QPointF(150, 75)))
        self.assertFalse(paint.graphic_area(sheet['graphics'][5]).contains(QPointF(250, 20)))
        self.assertEqual(sheet['graphics'][3]['color'], '#1873f1')
        self.assertEqual(schematic.analyze(edited['schematic']), schematic.analyze(source['schematic']))
        self.assertEqual(edited['pcb'], source['pcb'])
        updated = project.apply(edited, [{'op': 'graphic.update', 'id': 'Graphic4', 'width': 5.5},
                                         {'op': 'graphic.remove', 'id': 'Graphic1'}])
        graphics = {item['id']: item for item in updated['schematic']['sheets'][0]['graphics']}
        self.assertNotIn('Graphic1', graphics)
        self.assertEqual(graphics['Graphic4']['width'], 5.5)

    def test_invalid_graphics_are_atomic(self):
        malformed = [
            {'type': 'polyline', 'points': [[0, 0], [0, 0]]},
            {'type': 'arc', 'points': [[0, 0], [20, 0], [6, 0]]},
            {'type': 'bezier', 'points': [[0, 0]] * 4},
            {'type': 'rect', 'points': [[0, 0], [100, 0]]},
            {'type': 'image', 'points': [[0, 0], [1, 1]], 'data': 'YQ=='},
            {'type': 'image', 'points': [[0, 0], [1, 1]], 'data': png_data(sample_image()), 'width': 2},
            {'type': 'arc', 'points': [[0, 50], [100, 50], [50, 0]], 'fill': '#ddeeff'},
            {'type': 'circle', 'points': [[0, 50], [100, 50]], 'style': 'broken'},
        ]
        source = project.blank()
        for item in malformed:
            with self.subTest(kind=item['type']), self.assertRaisesRegex(project.ProjectError, '第 2 条操作'):
                project.apply(source, [shapes()[0], {'op': 'graphic.add', **item}])
            self.assertEqual(source['schematic']['sheets'][0]['graphics'], [])

    def test_format_seven_preserves_electrical_and_board_data(self):
        current = wiring()
        legacy = deepcopy(current)
        legacy['format'] = 7
        for field in ('silk_shapes', *project.PCB_PAD_FIELDS):
            del legacy['pcb'][field]
        for sheet in legacy['schematic']['sheets']:
            del sheet['graphics']
            del sheet['tables']
            del sheet['shorts']
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'old.gcp'
            path.write_text(json.dumps(legacy), encoding='utf-8')
            read, stamp = storage.load(path)
            self.assertEqual(read, current)
            saved, _ = storage.save(path, project.apply(read, shapes()), stamp)
            self.assertEqual(storage.load(path)[0], saved)
            self.assertEqual(saved['format'], project.FORMAT)

    def test_format_eight_keeps_graphics_and_electrical_data(self):
        source = project.apply(wiring(), shapes())
        legacy = deepcopy(source)
        legacy['format'] = 8
        for page in legacy['schematic']['sheets']:
            del page['tables']
            del page['shorts']
        for field in ('silk_shapes', *project.PCB_PAD_FIELDS):
            del legacy['pcb'][field]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'graphics-v8.gcp'
            path.write_text(json.dumps(legacy), encoding='utf-8')
            loaded, stamp = storage.load(path)
            self.assertEqual(loaded, source)
            saved, _ = storage.save(path, loaded, stamp)
            self.assertEqual(storage.load(path)[0], saved)

    def test_cross_sheet_paste_remaps_all_dependencies(self):
        source = project.apply(wiring(), shapes())
        keys = [['part', 'R1'], ['wire', 'W1'], ['bus', 'Bus1'], ['wire', 'W2'], ['block', 'Block1'],
                ['port', 'Port1'], ['graphic', 'Graphic7']]
        fragment = fragments.capture(source, 'schematic', keys, 'P1')
        self.assertEqual(fragment['root']['wires'][0]['points'][1], [110, 0])
        self.assertEqual(fragment['root']['no_connects'], [{'ref': 'R1', 'pin': '1'}])
        result = project.apply(source, [{'op': 'selection.paste', 'sheet': 'Other', 'fragment': fragment, 'offset': [30, 40]}])
        pages = {item['id']: item for item in result['schematic']['sheets']}
        destination = pages['Other']
        self.assertEqual(destination['parts'][0]['ref'], 'R3')
        self.assertEqual(destination['wires'][0]['points'], [{'pin': ['R3', '2']}, [140, 40]])
        self.assertEqual(destination['wires'][1]['points'], [[150, 110], {'block': ['Block1', 'Port1']}])
        self.assertEqual(destination['bus_entries'][0]['bus'], destination['buses'][0]['id'])
        self.assertEqual(destination['bus_entries'][0]['at'], [140, 120])
        self.assertEqual(destination['no_connects'][0]['ref'], 'R3')
        self.assertEqual(destination['ports'][0]['slot'], 0)
        child = pages[destination['blocks'][0]['child']]
        self.assertNotEqual(child['id'], 'Child')
        self.assertEqual(child['ports'][0]['anchor'], {'pin': ['R4', '2']})
        self.assertEqual(destination['graphics'][0]['data'], fragment['root']['graphics'][0]['data'])
        self.assertEqual(pages['P1'], source['schematic']['sheets'][0])
        repeated = project.apply(result, [{'op': 'selection.duplicate', 'source': 'P1', 'sheet': 'Other', 'objects': keys, 'offset': [330, 40]}])
        destination = next(page for page in repeated['schematic']['sheets'] if page['id'] == 'Other')
        self.assertEqual(destination['wires'][-1]['points'][-1], {'block': ['Block2', 'Port1']})
        self.assertEqual(destination['bus_entries'][-1]['bus'], 'Bus2')
        self.assertEqual([item['slot'] for item in destination['ports']], [0, 1])

    def test_portable_library_and_conflicting_id(self):
        source = example_project()
        sheet = next(item for item in source['schematic']['sheets'] if any(part['ref'] == 'J1' for part in item['parts']))
        fragment = fragments.capture(source, 'schematic', [('part', 'J1')], sheet['id'])
        self.assertTrue(all(fragment['library'].values()))
        operation = {'op': 'selection.paste', 'fragment': fragment, 'offset': [50, 0]}
        pasted = project.apply(project.blank(), [operation])
        self.assertEqual(pasted['library'], fragment['library'])
        renamed = deepcopy(pasted)
        renamed['library']['device'][0]['name'] = 'Other definition'
        with self.assertRaisesRegex(project.ProjectError, '定义不同'):
            project.apply(renamed, [operation])

    def test_group_move_and_remove_keep_parent_anchors_valid(self):
        source = wiring()
        moved = project.apply(source, [{'op': 'selection.move', 'objects': [['bus', 'Bus1'], ['wire', 'W2'], ['block', 'Block1']],
                                        'offset': [20, -30]}])
        root = moved['schematic']['sheets'][0]
        self.assertEqual(root['bus_entries'][0]['at'], [130, 50])
        self.assertEqual(root['wires'][1]['points'], [[140, 40], {'block': ['Block1', 'Port1']}])
        deleted = project.apply(moved, [{'op': 'selection.remove', 'objects': [['part', 'R1'], ['bus', 'Bus1'], ['busentry', 'Entry1'],
                                                                            ['noconnect', 'R1.1'], ['block', 'Block1']]}])
        root = deleted['schematic']['sheets'][0]
        self.assertEqual((root['buses'], root['bus_entries'], root['no_connects'], root['blocks']), ([], [], [], []))
        self.assertTrue(all(isinstance(point, list) for point in root['wires'][1]['points']))
        self.assertEqual(len(deleted['schematic']['sheets']), 3)

    def test_board_batch_preserves_layers_nets_and_rejects_wrong_target(self):
        initial = project.apply(led_demo(), [{'op': 'silkline.add', 'layer': 'B.SilkS', 'points': [[3, 3], [5, 3]]}])
        selection = [['track', 'T1'], ['silkline', 'SL1']]
        fragment = fragments.capture(initial, 'pcb', selection)
        operation = {'op': 'selection.paste', 'fragment': fragment, 'offset': [0, 4]}
        updated = project.apply(initial, [operation])
        pcb = updated['pcb']
        track = pcb['tracks'][-1]
        self.assertEqual((track['net'], track['layer']), (pcb['tracks'][0]['net'], pcb['tracks'][0]['layer']))
        self.assertEqual(pcb['silk_lines'][-1]['points'], [[3, 7], [5, 7]])
        self.assertEqual(pcb['silk_lines'][-1]['layer'], 'B.SilkS')
        with self.assertRaisesRegex(project.ProjectError, '目标 PCB 没有网络'):
            project.apply(project.blank(), [operation])
        corrupted = deepcopy(fragment)
        corrupted['objects']['track'][0]['width'] = 'wide'
        with self.assertRaises(project.ProjectError):
            fragments.read(corrupted)

    def test_cli_copy_then_paste_and_export(self):
        def run(*arguments, payload=None):
            command = [sys.executable, '-m', 'gencircuit', *map(str, arguments)]
            completed = subprocess.run(command, input=None if payload is None else json.dumps(payload).encode('utf-8'),
                                       capture_output=True, timeout=30)
            self.assertEqual(completed.returncode, 0, completed.stderr.decode('utf-8'))
            return json.loads(completed.stdout)

        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'source.gcp'
            destination = Path(folder) / 'destination.gcp'
            pdf = Path(folder) / 'graphics.pdf'
            storage.save(source, project.apply(project.blank(), shapes()))
            fragment = run('copy', source, *(arg for index in range(1, 8) for arg in ('--object', f'graphic:Graphic{index}')))
            info = run('new', destination)
            run('apply', destination, '--ops', '-', payload={'base_revision': info['revision'], 'ops': [
                {'op': 'selection.paste', 'fragment': fragment, 'offset': [200, -100]},
            ]})
            sheet = run('inspect', destination)['schematic']['sheets'][0]
            self.assertEqual(len(sheet['graphics']), 7)
            self.assertEqual(sheet['graphics'][0]['points'][0], [200, -100])
            run('export', destination, '--format', 'pdf', '--out', pdf)
            self.assertIn(b'/Subtype /Image', pdf.read_bytes())
            self.assertIn('selection.paste', run('schema')['operations'])


if __name__ == '__main__':
    unittest.main()
