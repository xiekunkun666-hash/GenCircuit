import unittest

from gencircuit.editor import Workbench
from gencircuit.workspace import DocumentLayout


class WindowArrangementTests(unittest.TestCase):
    def test_split_resize_move_and_collapse(self):
        layout = DocumentLayout(('pcb', 'sheet:P1', 'sheet:P2'), 'sheet:P1')
        self.assertFalse(layout.split('missing', True))
        self.assertTrue(layout.split('pcb', True))
        self.assertTrue(layout.multiple)
        self.assertEqual(layout.active, 'pcb')
        self.assertFalse(layout.canSplit('pcb'))
        self.assertTrue(layout.split('sheet:P2', False))
        frame = layout.frames(805, 405)
        self.assertEqual([(pane['current'], pane['x'], pane['y'], pane['width'], pane['height']) for pane in frame['groups']],
                         [('sheet:P1', 0, 0, 400, 200), ('sheet:P2', 0, 205, 400, 200), ('pcb', 405, 0, 400, 405)])
        layout.setRatio('0', 0.6)
        self.assertEqual(layout.frames(805, 405)['groups'][0]['height'], 240)
        self.assertTrue(layout.moveTab('sheet:P2', 'pcb'))
        self.assertEqual(layout.active, 'sheet:P2')
        self.assertFalse(layout.moveTab('sheet:P2', 'pcb'))
        self.assertEqual([pane['tabs'] for pane in layout.frames(805, 405)['groups']],
                         [['sheet:P1'], ['pcb', 'sheet:P2']])
        layout.sync(layout.keys, 'pcb')
        self.assertEqual(layout.frames(805, 405)['groups'][1]['current'], 'pcb')

    def test_equal_tiling_grips_and_pruning(self):
        keys = ('pcb', 'sheet:P1', 'sheet:P2', 'sheet:P3', 'sheet:P4')
        layout = DocumentLayout(keys, 'sheet:P2')
        for mode in ('vertical', 'horizontal', 'grid'):
            with self.subTest(mode=mode):
                layout.arrange(mode)
                frame = layout.frames(1400, 900)
                groups = frame['groups']
                self.assertEqual([pane['current'] for pane in groups], list(keys))
                self.assertEqual(len(frame['grips']), len(keys) - 1)
                if mode == 'vertical':
                    self.assertTrue(all(pane['y'] == 0 and pane['height'] == 900 for pane in groups))
                elif mode == 'horizontal':
                    self.assertTrue(all(pane['x'] == 0 and pane['width'] == 1400 for pane in groups))
                else:
                    self.assertEqual(len({pane['y'] for pane in groups}), 2)
                for width, height in ((1400, 900), (0, 0), (120, 85)):
                    regions = layout.frames(width, height)
                    area = sum(row['width'] * row['height'] for row in (*regions['groups'], *regions['grips']))
                    self.assertAlmostEqual(area, width * height)
        layout.sync(('pcb', 'sheet:P1', 'sheet:P5'), 'sheet:P5')
        groups = layout.frames(400, 400)['groups']
        self.assertEqual({key for pane in groups for key in pane['tabs']}, {'pcb', 'sheet:P1', 'sheet:P5'})
        self.assertIn('sheet:P5', {pane['current'] for pane in groups})
        layout.arrange('merge')
        self.assertFalse(layout.multiple)
        self.assertEqual(layout.active, 'sheet:P5')

    def test_mixed_tabs_close_falls_back_within_the_active_pane(self):
        layout = DocumentLayout(('pcb', 'sheet:P1', 'symbol:Signal', 'preview:2d', 'preview:3d'), 'sheet:P1')
        self.assertTrue(layout.split('pcb', True))
        layout.sync((*layout.keys, 'footprint:Lands'), 'footprint:Lands')
        self.assertTrue(layout.moveTab('preview:3d', 'pcb'))
        groups = layout.frames(800, 900)['groups']
        self.assertEqual(groups[1]['tabs'], ['pcb', 'footprint:Lands', 'preview:3d'])
        self.assertTrue(layout.closeTabs('preview:3d', 'one'))
        self.assertEqual(layout.active, 'footprint:Lands')
        self.assertFalse(layout.closeTabs('preview:3d', 'others'))
        self.assertTrue(layout.closeTabs('symbol:Signal', 'others'))
        self.assertEqual(layout.tabKeys, ['symbol:Signal'])
        self.assertEqual(layout.active, 'symbol:Signal')
        self.assertFalse(layout.multiple)
        self.assertTrue(layout.closeTabs(layout.active, 'all'))
        self.assertEqual(layout.frames(200, 200)['groups'][0]['tabs'], [])
        self.assertEqual(layout.active, '')

    def test_workbench_layout_is_session_only(self):
        editor = Workbench(demo=True)
        layout = editor.documentLayout
        start = editor.doc
        self.assertTrue(layout.split('pcb', True))
        editor.setView('pcb')
        self.assertEqual(editor.activeDesignDocument, 'pcb')
        self.assertIs(start, editor.doc)
        self.assertFalse(editor.dirty)
        self.assertTrue(editor.commit([{'op': 'sheet.add', 'id': 'Aux'}]))
        editor.setSheet('Aux')
        self.assertIn('sheet:Aux', {pane['current'] for pane in layout.frames(600, 500)['groups']})
        editor.undo()
        self.assertNotIn('sheet:Aux', layout.keys)
        self.assertEqual(editor.activeDesignDocument, 'sheet:P1')
        editor.closeProject()
        self.assertFalse(layout.multiple)
        self.assertEqual(layout.tabKeys, [])

    def test_active_preview_and_library_leave_design_selection_and_saved_data_intact(self):
        editor = Workbench(demo=True)
        self.assertTrue(editor.commit([
            {'op': 'library.symbol.add', 'id': 'Signal', 'name': '自建信号'},
            {'op': 'sheet.add', 'id': 'Aux', 'name': '辅助页'},
        ]))
        editor.setView('pcb')
        editor.select(('placement', 'R1'))
        layout = editor.documentLayout
        self.assertTrue(editor.openDocument('symbol:Signal'))
        self.assertEqual(editor.library_editor.active, ('symbol', 'Signal'))
        self.assertEqual(editor.documentTitles['symbol:Signal'], '自建信号')
        self.assertTrue(editor.openDocument('preview:3d'))
        self.assertIsNone(editor.library_editor.active)
        self.assertEqual(editor.activeDesignDocument, 'pcb')
        self.assertEqual(editor.selected, ('placement', 'R1'))
        document, history = editor.doc, tuple(editor.undo_stack)
        self.assertTrue(layout.closeTabs(layout.active, 'all'))
        self.assertTrue(editor.openDocument('sheet:Aux'))
        self.assertEqual(editor.activeDesignDocument, 'sheet:Aux')
        self.assertEqual(layout.tabKeys, ['sheet:Aux'])
        self.assertFalse(editor.openDocument('sheet:unknown'))
        self.assertFalse(editor.openDocument('footprint:unknown'))
        self.assertIs(editor.doc, document)
        self.assertEqual(tuple(editor.undo_stack), history)
        self.assertTrue(editor.openDocument('symbol:Signal'))
        self.assertTrue(editor.commit([{'op': 'library.symbol.remove', 'id': 'Signal'}]))
        self.assertEqual(layout.tabKeys, ['sheet:Aux'])
        self.assertEqual(layout.active, 'sheet:Aux')
        editor.undo()
        self.assertNotIn('symbol:Signal', layout.tabKeys)
        self.assertEqual(layout.active, 'sheet:Aux')
