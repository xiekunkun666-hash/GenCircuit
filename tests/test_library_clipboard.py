from copy import deepcopy
import json
from math import dist
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from gencircuit import fabrication, fragments, library, project, schematic, storage
from gencircuit.demo import led_demo
from tests.test_library import example_project


def paste(document, fragment, offset=(0, 0), **target):
    return project.apply(document, [{'op': 'selection.paste', 'fragment': fragment, 'offset': offset, **target}])


class LibraryClipboardTests(unittest.TestCase):
    def test_symbol_round_trip_keeps_schematic_vectors_styles_and_connectivity(self):
        items = [
            {'type': 'polyline', 'points': [[0, 0], [20, 0], [20, 25]], 'style': 'dot', 'color': '#285d9b'},
            {'type': 'rect', 'points': [[50, 0], [70, 25]], 'fill': '#cbdffa', 'style': 'dash'},
            {'type': 'circle', 'points': [[100, 0], [93, 24]], 'width': 2.5},
            {'type': 'ellipse', 'points': [[150, 0], [185, 25]], 'fill': '#e9edfd'},
            {'type': 'arc', 'points': [[200, 25], [240, 25], [220, 5]], 'style': 'dot'},
            {'type': 'bezier', 'points': [[245, 30], [250, 5], [270, 5], [280, 30]]},
        ]
        original = project.apply(led_demo(), [
            {'op': 'library.symbol.add', 'id': 'Vector', 'name': '非电气符号'},
            {'op': 'sheet.add', 'id': 'Drawings'},
            *({'op': 'graphic.add', **item} for item in items),
        ])
        expected = original['schematic']['sheets'][0]['graphics']
        selection = [('graphic', item['id']) for item in expected]
        captured = fragments.capture(original, 'schematic', selection)
        with_symbol = paste(original, captured, (50, 50), view='symbol', entry='Vector')
        self.assertEqual(original['library']['symbol'][0]['graphics'], [])
        graphics = with_symbol['library']['symbol'][0]['graphics']
        self.assertEqual([item['type'] for item in graphics], [item['type'] for item in items])
        self.assertEqual(graphics[2]['radius'], 25)
        self.assertEqual(graphics[4]['style'], 'dot')
        copied = fragments.capture(with_symbol, 'symbol', [('graphics', item['id']) for item in graphics], entry_id='Vector')
        restored = paste(with_symbol, json.loads(json.dumps(copied)), (-50, -50), view='schematic', sheet='Drawings')
        shapes = restored['schematic']['sheets'][1]['graphics']
        self.assertEqual(shapes[:2] + shapes[3:], expected[:2] + expected[3:])
        self.assertEqual(shapes[2]['points'][0], expected[2]['points'][0])
        self.assertEqual(dist(*shapes[2]['points']), dist(*expected[2]['points']))
        self.assertEqual(schematic.analyze(restored['schematic'])[0], schematic.analyze(original['schematic'])[0])

    def test_pcb_footprint_round_trip_stays_manufacturable_and_uses_target_silk_side(self):
        document = project.apply(example_project(), [
            {'op': 'silkline.add', 'layer': 'B.SilkS', 'width': 0.23, 'points': [[12, 9], [14, 9], [14, 12]]},
            {'op': 'silkshape.add', 'layer': 'B.SilkS', 'width': 0.3, 'shape': {'type': 'rect', 'bounds': [15, 9, 22, 13]}},
            {'op': 'silkshape.add', 'layer': 'B.SilkS', 'width': 0.4, 'shape': {'type': 'circle', 'center': [25, 12], 'radius': 1.75}},
        ])
        footprint = document['library']['footprint'][0]
        source = fragments.capture(document, 'pcb', [('silkline', 'SL1'), ('silkshape', 'SS1'), ('silkshape', 'SS2')])
        copied = paste(document, source, (-12, -9), view='footprint', entry=footprint['id'])
        new = copied['library']['footprint'][0]['graphics'][len(footprint['graphics']):]
        self.assertEqual([item['type'] for item in new], ['polyline', 'rect', 'circle'])
        self.assertEqual(new[0]['points'], [[0, 0], [2, 0], [2, 3]])
        self.assertEqual(copied['pcb'], document['pcb'])
        catalog = library.Catalog(copied['library'])
        place = next(item for item in copied['pcb']['placements'] if item['footprint'] == footprint['id'])
        strokes, _ = fabrication.legend_primitives(copied['pcb'], catalog)
        self.assertEqual(sum(width == 0.23 for width, *_ in strokes['F.SilkS']), 2)
        self.assertEqual(place['side'], 'top')
        fragment = fragments.capture(copied, 'footprint', [('graphics', item['id']) for item in new], entry_id=footprint['id'])
        restored = paste(copied, fragment, (12, 9), view='pcb', layer='F.SilkS')
        for field, count in [('silk_lines', 1), ('silk_shapes', 2)]:
            originals = document['pcb'][field]
            entries = restored['pcb'][field][-count:]
            self.assertEqual(entries, [{**item, 'layer': 'F.SilkS', 'id': new_item['id']}
                                       for item, new_item in zip(originals[-count:], entries)])
        self.assertEqual(restored['pcb']['nets'], document['pcb']['nets'])

    def test_same_library_kind_renumbers_only_collisions(self):
        pin = {'number': '1', 'at': [0, 0], 'name': 'INPUT', 'electrical': 'input'}
        document = project.apply(project.blank(), [
            {'op': 'library.symbol.add', 'id': 'Source', 'name': '原符号', 'pins': [pin, {'number': '2', 'at': [0, 20]}]},
            {'op': 'library.symbol.add', 'id': 'Target', 'name': '新符号', 'pins': [{**pin, 'at': [40, 40]}]},
        ])
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'clipboard.gcp'
            saved, _ = storage.save(target, document)
            payload = subprocess.check_output([sys.executable, '-m', 'gencircuit', 'copy', str(target), '--view', 'symbol',
                                               '--entry', 'Source', '--object', 'pins:1', '--object', 'pins:2'])
            self.assertEqual(storage.load(target)[0], saved)
            restored = paste(saved, json.loads(payload), (10, 10), entry='Target')
        pins = restored['library']['symbol'][1]['pins']
        self.assertEqual([item['number'] for item in pins], ['1', '3', '2'])
        self.assertEqual({key: pins[1][key] for key in ('at', 'name', 'electrical')},
                         {'at': [10, 10], 'name': 'INPUT', 'electrical': 'input'})

    def test_rejects_terminal_and_copper_conversions_without_partial_edits(self):
        document = project.apply(led_demo(), [
            {'op': 'library.symbol.add', 'id': 'S', 'name': '符号', 'pins': [{'number': '1', 'at': [10, 0]}]},
            {'op': 'library.footprint.add', 'id': 'F', 'name': '封装', 'pads': [{'number': '1', 'at': [10, 0], 'size': [2, 2]}]},
            {'op': 'silkline.add', 'points': [[8, 9], [10, 9]]},
            {'op': 'silkline.add', 'layer': 'B.SilkS', 'points': [[10, 9], [12, 9]]},
        ])
        before = deepcopy(document)
        cases = [
            ('schematic', [('wire', 'W1')], None, {'view': 'symbol', 'entry': 'S'}, '非电气图形'),
            ('symbol', [('pins', '1')], 'S', {'view': 'schematic'}, '引脚'),
            ('pcb', [('track', 'T1'), ('silkline', 'SL1')], None, {'view': 'footprint', 'entry': 'F'}, '丝印线条'),
            ('pcb', [('silkline', 'SL1'), ('silkline', 'SL2')], None, {'view': 'footprint', 'entry': 'F'}, '同一层'),
            ('footprint', [('pads', '1')], 'F', {'view': 'pcb'}, '焊盘'),
            ('symbol', [('pins', '1')], 'S', {'view': 'pcb'}, '同类编辑器'),
        ]
        for view, objects, entry, target, message in cases:
            with self.subTest(view=view, objects=objects), self.assertRaisesRegex(project.ProjectError, message):
                paste(document, fragments.capture(document, view, objects, entry_id=entry), **target)
            self.assertEqual(document, before)
        fragment = fragments.capture(document, 'symbol', [('pins', '1')], entry_id='S')
        with self.assertRaisesRegex(project.ProjectError, '引脚电气端坐标'):
            paste(document, fragment, entry='S')
        self.assertEqual(document, before)
