import json
from pathlib import Path
import tempfile
import unittest

from PySide6.QtCore import QSettings

from gencircuit.panel_layout import DEFAULT_TABS, PANELS, SETTINGS_KEY, PanelLayout


def group_for(layout, panel):
    return next(group for group in layout.state['groups'] if panel in group['tabs'])


class PanelLayoutTests(unittest.TestCase):
    def test_move_sort_split_and_merge_preserve_every_panel(self):
        layout = PanelLayout()
        self.assertEqual({group['key']: tuple(group['tabs']) for group in layout.state['groups']}, DEFAULT_TABS)
        self.assertTrue(layout.drop('left', 'objects', 'left', 'sheets', 'schematic', []))
        self.assertEqual(group_for(layout, 'objects')['tabs'][:4], ['objects', 'sheets', 'nets', 'parts'])

        self.assertTrue(layout.drop('bottom', 'library', '', '', 'schematic', [300, 55, 430, 352]))
        self.assertTrue(layout.drop('right', 'filters', '', '', 'pcb', [375, 120, 100, 225]))
        library = group_for(layout, 'library')
        filtering = group_for(layout, 'filters')
        self.assertEqual(library['rect'], [300, 55, 430, 352])
        self.assertEqual(filtering['rect'], [375, 120, 230, 300])
        self.assertGreater(filtering['rank'], library['rank'])
        self.assertTrue(layout.raiseGroup(library['key']))
        self.assertGreater(group_for(layout, 'library')['rank'], filtering['rank'])

        self.assertTrue(layout.drop(library['key'], '', filtering['key'], 'filters', 'schematic', []))
        joined = group_for(layout, 'library')
        self.assertEqual(joined['tabs'], ['library', 'filters'])
        self.assertEqual(joined['active'], {'pcb': 'filters', 'schematic': 'library'})
        self.assertTrue(layout.drop(joined['key'], 'filters', joined['key'], 'library', 'schematic', []))
        self.assertEqual(group_for(layout, 'library')['tabs'], ['filters', 'library'])
        self.assertTrue(layout.drop(joined['key'], 'filters', '', '', 'pcb', [480, 135, 261, 404]))
        self.assertEqual(group_for(layout, 'library')['tabs'], ['library'])
        self.assertNotEqual(group_for(layout, 'filters')['key'], joined['key'])
        self.assertTrue(layout.drop(joined['key'], '', 'left', 'nets', 'schematic', []))
        self.assertEqual(group_for(layout, 'library')['tabs'][:5], ['objects', 'sheets', 'library', 'nets', 'parts'])
        all_tabs = [panel for group in layout.state['groups'] for panel in group['tabs']]
        self.assertEqual(set(all_tabs), PANELS)
        self.assertEqual(len(all_tabs), len(PANELS))

    def test_visibility_sizes_and_context_are_saved_then_reset(self):
        with tempfile.TemporaryDirectory() as folder:
            filename = str(Path(folder) / 'layout.ini')
            settings = QSettings(filename, QSettings.Format.IniFormat)
            layout = PanelLayout(settings)
            self.assertTrue(layout.resizeZone('right', 320))
            self.assertTrue(layout.setExpanded('right', 'pcb', False))
            self.assertTrue(layout.reveal('filters', 'schematic'))
            self.assertTrue(layout.drop('bottom', 'log', '', '', 'pcb', [505, 115, 360, 340]))
            floating = group_for(layout, 'log')['key']
            self.assertTrue(layout.resizeFloating(floating, [-30, 140, 390, 360]))
            self.assertTrue(layout.hideGroup(floating))
            self.assertTrue(layout.hidePanel('sheets'))
            settings.sync()

            reopened = PanelLayout(QSettings(filename, QSettings.Format.IniFormat))
            self.assertEqual(reopened.state, layout.state)
            self.assertEqual(group_for(reopened, 'filters')['expanded'], {'pcb': False, 'schematic': True})
            self.assertEqual(group_for(reopened, 'filters')['size'], 320)
            self.assertEqual(group_for(reopened, 'log')['rect'], [0, 140, 390, 360])
            self.assertEqual(reopened.state['hidden'], ['log', 'sheets'])
            self.assertTrue(reopened.reveal('log', 'schematic'))
            self.assertEqual(reopened.state['hidden'], ['sheets'])
            reopened.reset()
            self.assertEqual(reopened.state, PanelLayout().state)

    def test_invalid_pref_and_drop_leave_valid_layout(self):
        with tempfile.TemporaryDirectory() as folder:
            settings = QSettings(str(Path(folder) / 'layout.ini'), QSettings.Format.IniFormat)
            clean = PanelLayout().state
            duplicate = json.loads(json.dumps(clean))
            duplicate['groups'][1]['tabs'].append('sheets')
            unknown = json.loads(json.dumps(clean))
            unknown['groups'][0]['tabs'][0] = 'missing-panel'
            for entry in ('x', '{}', json.dumps(duplicate), json.dumps(unknown)):
                with self.subTest(entry=entry):
                    settings.setValue(SETTINGS_KEY, entry)
                    self.assertEqual(PanelLayout(settings).state, clean)
            layout = PanelLayout()
            self.assertFalse(layout.drop('right', 'sheets', '', '', 'pcb', [30, 20, 200, 200]))
            self.assertFalse(layout.drop('right', 'filters', '', '', 'pcb', [float('nan'), 0, 250, 350]))
            self.assertFalse(layout.drop('right', 'filters', 'nowhere', '', 'pcb', []))
            self.assertFalse(layout.resizeZone('left', float('inf')))
            self.assertEqual(layout.state, clean)
