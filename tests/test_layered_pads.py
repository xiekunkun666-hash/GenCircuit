from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from shapely.geometry import Point

from gencircuit import board, export, fabrication, fragments, library, measurement, preview, profile, project, storage
from gencircuit.editor import Workbench


EXAMPLE = Path(__file__).resolve().parents[1] / 'examples' / 'pcb-layered-pads.json'


def example():
    return project.apply(project.blank(), json.loads(EXAMPLE.read_text(encoding='utf-8'))['ops'])


def record(document, identity='Stack'):
    return project.find(document['pcb']['pads'], 'id', identity)


def codes(document):
    return {issue['code'] for issue in project.check(document, 'pcb')['pcb']}


class LayeredPadTests(unittest.TestCase):
    def test_layer_geometry_and_connection_share_one_plated_terminal(self):
        document = example()
        layout = document['pcb']
        catalog = library.Catalog(document['library'])
        stack = board.copper_layers(layout)
        shapes = {shape.layers[0]: shape for shape in board.copper_shapes(layout, catalog) if shape.key == ('pad', 'Stack')}
        self.assertEqual(tuple(shapes), stack)
        self.assertEqual({shape.drill_path for shape in shapes.values()}, {((11.65, 10), (12.35, 10))})
        self.assertEqual(board.nets_at(layout, (14.4, 10), ('In1.Cu',), catalog), set())
        self.assertEqual(board.nets_at(layout, (14.4, 10), ('In2.Cu',), catalog), {'LINK'})
        self.assertEqual(project.check(document, 'all'), {'schematic': [], 'pcb': []})
        changed = deepcopy(record(document)['layer_shapes'])
        changed['B.Cu'] = {'shape': 'circle', 'size': [2, 2]}
        disconnected = project.apply(document, [{'op': 'pad.update', 'id': 'Stack', 'layer_shapes': changed}])
        findings, airwires = board.analyze(disconnected['pcb'], catalog=catalog)
        self.assertEqual({issue['code'] for issue in findings}, {'unrouted'})
        self.assertEqual([sorted(pair) for pair in airwires], [[('BottomContact',), ('Stack',)]])

    def test_layer_specific_drc_pour_keepout_and_measurement(self):
        document = project.apply(example(), [
            {'op': 'pcb.net.add', 'name': 'OTHER'},
            {'op': 'track.add', 'id': 'Cross', 'net': 'OTHER', 'layer': 'In1.Cu', 'points': [[14.4, 9.9], [14.4, 10.2]]},
            {'op': 'keepout.add', 'id': 'LayerGuard', 'layers': ['In1.Cu'], 'blocks': ['pad'],
             'shape': profile.rectangle([14.25, 9.5, 16, 10.5])},
        ])
        self.assertEqual(codes(document), set())
        violations = project.apply(document, [
            {'op': 'track.update', 'id': 'Cross', 'layer': 'In2.Cu'},
            {'op': 'keepout.update', 'id': 'LayerGuard', 'layers': ['In2.Cu']},
        ])
        self.assertEqual(codes(violations), {'short', 'keepout-pad'})
        without_track = project.apply(document, [{'op': 'track.remove', 'id': 'Cross'}, *(
            {'op': 'pour.add', 'id': name, 'net': 'LINK', 'layer': layer, 'connection': 'solid',
             'shape': profile.rectangle([14.25, 9.5, 16, 10.5])}
            for name, layer in (('Wider', 'In2.Cu'), ('Narrow', 'In1.Cu')))])
        catalog = library.Catalog(document['library'])
        fills = board.fill_pours(without_track['pcb'], catalog=catalog)
        self.assertFalse(fills['Narrow'])
        self.assertEqual(fills['Wider'][0].contacts, (('pad', 'Stack'),))
        index = measurement.SnapIndex(document['pcb'], catalog)
        shown = {'Pads': True, **dict.fromkeys(board.copper_layers(document['pcb']), True)}
        well = index.candidates((14.54, 10), (14.5, 10), 0.1, shown, 'In2.Cu')
        self.assertTrue(any('焊盘 Stack' in choice.label and choice.at == (14.5, 10) for choice in well))
        narrow = index.candidates((14.54, 10), (14.5, 10), 0.1, shown, 'In1.Cu')
        self.assertFalse(any('焊盘 Stack' in choice.label for choice in narrow))

    def test_outer_openings_inner_preview_and_flip(self):
        document = example()
        layout = document['pcb']
        stack = board.copper_layers(layout)
        catalog = library.Catalog(document['library'])
        pads = [(at, pad) for at, pad, _ in board.pad_targets(layout, catalog).values()]
        self.assertEqual(len(fabrication.drill_spans(layout, pads, stack)[(0, 3)]), 2)
        model = preview.make_board(layout, catalog)
        self.assertTrue(model.surfaces[0].pads.covers(Point(13.7, 10)))
        self.assertFalse(model.surfaces[1].pads.covers(Point(13.7, 10)))
        self.assertTrue(model.surfaces[1].opening.covers(Point(13.29, 10)))
        self.assertFalse(model.inner_copper[0].covers(Point(14.4, 10)))
        self.assertTrue(model.inner_copper[1].covers(Point(14.4, 10)))
        placed = board.pad_targets(layout, catalog)['J1', '1'][1]
        self.assertEqual([placed.at_layer(layer, stack).size for layer in stack], [(4.8, 1.5), (2.8, 3.4), (2.6, 2.6), (4, 2)])
        flipped = project.apply(document, [{'op': 'pcb.flip', 'kind': 'pad', 'id': 'Stack'}])
        self.assertEqual(record(flipped)['size'], [2.4, 4.2])
        self.assertEqual(list(record(flipped)['layer_shapes'].values()), list(reversed(record(document)['layer_shapes'].values())))
        restored = project.apply(flipped, [{'op': 'pcb.flip', 'kind': 'pad', 'id': 'Stack'}])
        self.assertEqual(restored, document)

    def test_stack_resize_clipboard_and_common_switch(self):
        source = example()
        reduced = project.apply(source, [{'op': 'pcb.stackup', 'count': 2}])
        saved = record(reduced)
        rows = library.pad_layer_table(saved, board.OUTER_LAYERS, 'F.Cu')['rows']
        self.assertEqual([(row['id'], row['removed']) for row in rows],
                         [('F.Cu', False), ('B.Cu', False), ('In1.Cu', True), ('In2.Cu', True)])
        with self.assertRaises(project.ProjectError):
            library.edit_pad_layer(saved, board.OUTER_LAYERS, 'In1.Cu', 'size-x', '3')
        expanded = project.apply(reduced, [{'op': 'pcb.stackup', 'count': 6}])
        rows = record(expanded)['layer_shapes']
        self.assertEqual(rows['In1.Cu'], saved['layer_shapes']['In1.Cu'])
        self.assertEqual(rows['In3.Cu'], rows['F.Cu'])
        self.assertEqual(rows['In4.Cu'], rows['F.Cu'])
        pad = record(expanded)
        stack = board.copper_layers(expanded['pcb'])
        changes = library.edit_pad_layer(pad, stack, 'F.Cu', 'size-x', '5.2')
        updated = project.apply(expanded, [{'op': 'pad.update', 'id': 'Stack', **changes}])
        self.assertEqual(record(updated)['size'], [5.2, 2.8])
        self.assertEqual(record(updated)['layer_shapes']['In3.Cu'], rows['F.Cu'])
        clip = fragments.capture(updated, 'pcb', [['pad', 'Stack']])
        pasted = project.apply(updated, [{'op': 'selection.paste', 'fragment': clip, 'offset': [0, 7], 'view': 'footprint',
                                         'entry': 'LayeredLead'}])
        self.assertEqual(pasted['library']['footprint'][0]['pads'][1]['layer_shapes'], record(updated)['layer_shapes'])
        common = project.apply(updated, [{'op': 'pad.update', 'id': 'Stack', 'layer_shapes': None}])
        self.assertNotIn('layer_shapes', record(common))
        self.assertEqual(record(common)['size'], [5.2, 2.8])

    def test_rejects_invalid_dimensions_layers_and_locked_edit(self):
        document = example()
        for profile_update in (
            {'drill': 0, 'slot': 0, 'layer_shapes': {}}, {'layer_shapes': []},
            {'layer_shapes': {'In31.Cu': {'shape': 'rect', 'size': [3, 3]}}},
            {'layer_shapes': {'In1.Cu': {'shape': 'circle', 'size': [3, 4]}}},
            {'layer_shapes': {'In1.Cu': {'shape': 'rect', 'size': [1.5, 0.8]}}},
            {'layer_shapes': {'B.Cu': {'shape': 'oval', 'size': [1.2, 2]}}},
            {'layer_shapes': {'B.Cu': {'shape': 'rect', 'size': [2, 2], 'corner': 51}}},
            {'layer_shapes': {'B.Cu': {'shape': 'circle', 'size': [2, 2], 'corner': 1}}},
            {'layer_shapes': {'B.Cu': {'shape': 'polygon', 'size': [2, 2]}}},
            {'size': [3, 2]},
        ):
            with self.subTest(profile=profile_update), self.assertRaises(project.ProjectError):
                project.apply(document, [{'op': 'pad.update', 'id': 'Stack', **profile_update}])
        locked = project.apply(document, [{'op': 'pad.update', 'id': 'Stack', 'locked': True}])
        for action in ({'op': 'pad.update', 'id': 'Stack', 'layer_shapes': None},
                       {'op': 'pcb.flip', 'kind': 'pad', 'id': 'Stack'}):
            with self.assertRaisesRegex(project.ProjectError, '已锁定'):
                project.apply(locked, [action])
        smd = project.apply(document, [{'op': 'pad.update', 'id': 'Stack', 'drill': 0, 'side': 'B.Cu'}])
        self.assertNotIn('layer_shapes', record(smd))
        self.assertNotIn('slot', record(smd))

    def test_format_14_preserves_copper_and_pastes(self):
        common = project.apply(project.blank(), [{'op': 'pad.add', 'at': [10, 10], 'shape': 'rect', 'size': [3.4, 2.8],
                                                 'corner': 23, 'rotation': 17, 'slot': 1.8, 'paste': -0.1}])
        previous = deepcopy(common)
        del previous['schematic']['sheets'][0]['tables']
        del previous['schematic']['sheets'][0]['shorts']
        payload = json.dumps({**previous, 'format': 14}).encode('utf-8')
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'v14.gcp'
            target.write_bytes(payload)
            migrated, _ = storage.load(target)
            self.assertEqual(target.read_bytes(), payload)
            self.assertEqual(migrated, common)
            self.assertEqual(export.manufacturing_layers(migrated['pcb']), export.manufacturing_layers(common['pcb']))

    def test_editor_rebuilds_pour_as_pad_width_changes(self):
        layout = project.apply(example(), [{'op': 'pour.add', 'id': 'NearPad', 'net': 'LINK', 'layer': 'In2.Cu',
                                            'shape': profile.rectangle([14.25, 9.5, 16, 10.5])}])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'live.gcp'
            storage.save(path, layout)
            editor = Workbench(path)
            editor.setView('pcb')
            editor.select(('pad', 'Stack'))
            self.assertTrue(editor.fill['NearPad'])
            self.assertTrue(editor.editPadLayer('Stack', 'In2.Cu', 'size-x', '3.5'), editor.statusText)
            self.assertFalse(editor.fill['NearPad'])
            editor.undo()
            self.assertTrue(editor.fill['NearPad'])
