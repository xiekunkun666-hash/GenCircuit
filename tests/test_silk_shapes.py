from copy import deepcopy
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from zipfile import ZipFile

from PySide6.QtCore import QPointF
from shapely.geometry import Point

from gencircuit import arrange, fabrication, fragments, library, preview, project, selection_area, storage
from gencircuit.export import write_gerber


class SilkShapeTests(unittest.TestCase):
    def setUp(self):
        self.rect = {'type': 'rect', 'bounds': [5, 6, 9, 9]}
        self.circle = {'type': 'circle', 'center': [15.25, 12.5], 'radius': 2.125}
        self.document = project.apply(project.blank(), [
            {'op': 'silkshape.add', 'shape': self.rect, 'width': 0.4},
            {'op': 'silkshape.add', 'shape': self.circle, 'layer': 'B.SilkS'},
        ])
        self.shapes = self.document['pcb']['silk_shapes']
        self.keys = [('silkshape', 'SS1'), ('silkshape', 'SS2')]

    def test_operations_preserve_geometry_and_flip_side(self):
        self.assertEqual(self.shapes, [
            {'id': 'SS1', 'shape': self.rect, 'layer': 'F.SilkS', 'width': 0.4},
            {'id': 'SS2', 'shape': self.circle, 'layer': 'B.SilkS', 'width': 0.2},
        ])
        flip = {'op': 'pcb.flip', 'kind': 'silkshape', 'id': 'SS1'}
        self.assertEqual(project.apply(self.document, [flip, flip]), self.document)
        updated = project.apply(self.document, [flip, {'op': 'selection.properties', 'view': 'pcb', 'objects': self.keys,
                                                      'fields': {'width': '0.35'}}])
        self.assertEqual(updated['pcb']['silk_shapes'], [{**item, 'layer': 'B.SilkS', 'width': 0.35} for item in self.shapes])
        changed = project.apply(updated, [
            {'op': 'silkshape.update', 'id': 'SS2', 'shape': {**self.circle, 'radius': 1.1234564}},
            {'op': 'silkshape.remove', 'id': 'SS1'},
        ])
        self.assertEqual(changed['pcb']['silk_shapes'], [
            {**self.shapes[1], 'width': 0.35, 'shape': {**self.circle, 'radius': 1.123456}},
        ])

    def test_invalid_project_and_fragment_shapes_are_rejected(self):
        before = deepcopy(self.document)
        fragment = fragments.capture(self.document, 'pcb', self.keys)
        for update in (
            {'shape': {'type': 'rect', 'bounds': [9, 6, 5, 9]}},
            {'shape': {'type': 'rect', 'bounds': [5, 6, 5, 9]}},
            {'shape': {'type': 'polygon', 'points': [[5, 6], [9, 6], [9, 9]]}},
            {'shape': {**self.circle, 'radius': 0}},
            {'shape': {**self.circle, 'radius': float('inf')}},
            {'shape': {**self.circle, 'center': [99999, 0]}},
            {'shape': {**self.circle, 'points': [[0, 0]]}},
            {'width': 0}, {'layer': 'B.Cu'},
        ):
            with self.subTest(update=update):
                with self.assertRaises(project.ProjectError):
                    project.apply(self.document, [{'op': 'silkshape.update', 'id': 'SS2', **update}])
                bad_fragment = deepcopy(fragment)
                bad_fragment['objects']['silkshape'][1].update(update)
                with self.assertRaises(project.ProjectError):
                    fragments.read(bad_fragment)
        self.assertEqual(self.document, before)

    def test_fragment_round_trip_moves_and_arrays_exact_shapes(self):
        fragment = json.loads(json.dumps(fragments.capture(self.document, 'pcb', self.keys)))
        self.assertEqual(fragments.read(fragment), (None, {}))
        self.assertEqual(fragment['origin'], [5, 6])
        self.assertEqual(fragment['objects']['silkshape'], self.shapes)
        pasted = project.apply(project.blank(), [{'op': 'selection.paste', 'fragment': fragment, 'offset': [3, 2]}])
        self.assertEqual(pasted['pcb']['silk_shapes'], [
            {**self.shapes[0], 'shape': {**self.rect, 'bounds': [8, 8, 12, 11]}},
            {**self.shapes[1], 'shape': {**self.circle, 'center': [18.25, 14.5]}},
        ])
        moved = project.apply(pasted, [{'op': 'selection.move', 'view': 'pcb', 'objects': self.keys, 'offset': [-3, -2]}])
        self.assertEqual(moved, self.document)

        pattern = {'type': 'rect', 'rows': 1, 'columns': 2, 'pitch_x': 10, 'pitch_y': 0, 'rotation': 90}
        arrayed = project.apply(moved, [{'op': 'selection.array', 'view': 'pcb', 'objects': self.keys, 'pattern': pattern}])
        copies = arrayed['pcb']['silk_shapes'][2:]
        self.assertEqual(copies, [
            {**self.shapes[0], 'id': 'SS3', 'shape': {**self.rect, 'bounds': [12, 6, 15, 10]}},
            {**self.shapes[1], 'id': 'SS4', 'shape': {**self.circle, 'center': [8.5, 16.25]}},
        ])
        ghost, *_ = fragments.added_preview(moved, arrayed, 'pcb', None, library.BUILTIN)
        self.assertEqual(ghost['objects']['silkshape'], copies)

    def test_alignment_uses_stroke_bounds_and_geometric_grid_anchors(self):
        grid = {'op': 'selection.align', 'view': 'pcb', 'objects': self.keys, 'mode': 'grid', 'grid': 0.25}
        self.assertEqual(project.apply(self.document, [grid]), self.document)
        aligned = project.apply(self.document, [
            {'op': 'selection.align', 'view': 'pcb', 'objects': self.keys, 'mode': 'left', 'reference': self.keys[0]},
        ])
        first, second = aligned['pcb']['silk_shapes']
        self.assertEqual(first, self.shapes[0])
        self.assertEqual(second['shape']['radius'], self.circle['radius'])
        left_edges = [arrange.bounds('pcb', 'silkshape', item, library.BUILTIN, {})[0] for item in (first, second)]
        self.assertAlmostEqual(*left_edges)

    def test_marquee_area_is_the_visible_stroke_not_the_interior(self):
        editor = SimpleNamespace(doc=self.document, shown_layers={'F.SilkS': True, 'B.SilkS': True},
                                 can_pick=lambda kind: kind == 'silkshape')
        areas = dict(selection_area.board_areas(editor, 0.05))
        rect_area, circle_area = (areas[key] for key in self.keys)
        self.assertTrue(rect_area.contains(QPointF(5, 7)))
        self.assertFalse(rect_area.contains(QPointF(7, 7)))
        self.assertTrue(circle_area.contains(QPointF(17.375, 12.5)))
        self.assertFalse(circle_area.contains(QPointF(15.25, 12.5)))
        self.assertFalse(selection_area.rect((15, 12, 16, 13)).intersects(circle_area))
        editor.shown_layers['B.SilkS'] = False
        self.assertEqual(set(dict(selection_area.board_areas(editor, 0.05))), {self.keys[0]})

    def test_storage_migrates_v10_and_reads_legacy_clipboard(self):
        old = project.apply(project.blank(), [
            {'op': 'silkline.add', 'points': [[1, 2], [3, 4]], 'layer': 'B.SilkS'},
            {'op': 'silktext.add', 'at': [10, 8], 'text': 'Silk'},
        ])
        fragment = fragments.capture(old, 'pcb', [('silkline', 'SL1')])
        del fragment['objects']['silkshape']
        del fragment['objects']['pad']
        accepted = project.apply(project.blank(), [{'op': 'selection.paste', 'fragment': fragment, 'offset': [0, 0]}])
        self.assertEqual(accepted['pcb']['silk_lines'], old['pcb']['silk_lines'])
        legacy = {**deepcopy(old), 'format': 10, 'revision': 3}
        del legacy['schematic']['sheets'][0]['tables']
        del legacy['schematic']['sheets'][0]['shorts']
        for field in ('silk_shapes', *project.PCB_PAD_FIELDS):
            del legacy['pcb'][field]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'silk.gcp'
            payload = json.dumps(legacy).encode('utf-8')
            path.write_bytes(payload)
            loaded, stamp = storage.load(path)
            self.assertEqual(loaded, {**old, 'revision': 3})
            self.assertEqual(path.read_bytes(), payload)
            combined = project.apply(loaded, [
                {'op': 'silkshape.add', 'shape': self.rect},
                {'op': 'silkshape.add', 'shape': self.circle, 'layer': 'B.SilkS'},
            ])
            saved, _ = storage.save(path, combined, stamp)
            self.assertEqual(storage.load(path)[0], saved)
            self.assertEqual(saved['revision'], 4)
            self.assertEqual(saved['pcb']['silk_shapes'][1], self.shapes[1])

    def test_legend_preview_and_export_preserve_sides_and_circle_arcs(self):
        layout = self.document['pcb']
        strokes, circles = fabrication.legend_primitives(layout, library.BUILTIN)
        self.assertEqual(strokes['F.SilkS'], [
            (0.4, (5, 6), (9, 6)), (0.4, (9, 6), (9, 9)), (0.4, (9, 9), (5, 9)), (0.4, (5, 9), (5, 6)),
        ])
        self.assertEqual(circles['B.SilkS'], [(0.2, (15.25, 12.5), 2.125)])
        top, bottom = preview.make_board(layout).surfaces
        self.assertTrue(top.legend.covers(Point(5, 7)))
        self.assertFalse(bottom.legend.covers(Point(5, 7)))
        self.assertTrue(bottom.legend.covers(Point(17.375, 12.5)))
        self.assertFalse(top.legend.covers(Point(17.375, 12.5)))
        self.assertFalse(bottom.legend.covers(Point(*self.circle['center'])))

        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'silk.zip'
            write_gerber(self.document, target)
            with ZipFile(target) as archive:
                front = archive.read('F.SilkS.gbr').decode('ascii')
                back = archive.read('B.SilkS.gbr').decode('ascii')
        self.assertIn('%TF.FileFunction,Legend,Top*%', front)
        self.assertIn('%ADD10C,0.400000*%', front)
        self.assertEqual(front.count('D01*'), 4)
        self.assertIn('%TF.FileFunction,Legend,Bot*%', back)
        self.assertIn('%ADD10C,0.200000*%', back)
        self.assertIn('G75*', back)
        self.assertEqual(back.split('G03*\n')[1].splitlines(), [
            'X15250000Y24625000I-2125000J0D01*', 'X13125000Y22500000I0J-2125000D01*',
            'X15250000Y20375000I2125000J0D01*', 'X17375000Y22500000I0J2125000D01*', 'M02*',
        ])
