import json
from pathlib import Path
import tempfile
import unittest

from PySide6.QtCore import QSettings

from gencircuit import toolbar
from gencircuit.validation import ProjectError


class ToolbarConfigTests(unittest.TestCase):
    def test_portable_config_round_trip_and_validation(self):
        orders = {'schematic': ['arrayButton', 'similarButton', 'fileOpen', 'divider', 'editCopy'],
                  'pcb': ['pcbPreviewButton', 'divider', 'tool-measure', 'unitChoice', 'gerberButton']}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'toolbar.json'
            payload = toolbar.encode_config(orders)
            path.write_bytes(b'\xef\xbb\xbf' + payload)
            self.assertEqual(toolbar.read_config(path), orders)
            self.assertEqual(json.loads(payload)['version'], 1)
            for bad in (b'\xff', b'{"toolbars":{}}', b' ' * (toolbar.MAX_CONFIG_SIZE + 1),
                        payload.replace(b'"version": 1', b'"version": 9'), payload.replace(b'"version": 1', b'"version": true'),
                        payload.replace(b'"unitChoice"', b'"tool-measure"'), payload.replace(b'"unitChoice"', b'"tool-wire"')):
                with self.subTest(bad=bad[:60]), self.assertRaises(ProjectError):
                    path.write_bytes(bad)
                    toolbar.read_config(path)
            with self.assertRaises(ProjectError):
                toolbar.encode_config({'schematic': ['divider'], 'pcb': ['fileSave']})

    def test_legacy_default_upgrades_and_custom_order_is_retained(self):
        with tempfile.TemporaryDirectory() as folder:
            custom_board = ['fileOpen', 'tool-route', 'pcbPreviewButton', 'tool-measure']
            older_defaults = {'editor-toolbar/v1': ('arrayButton', 'similarButton', 'tool-table'),
                              'editor-toolbar/v2': ('similarButton', 'tool-table'), 'editor-toolbar/v5': ('tool-table',),
                              'editor-toolbar/v6': ()}
            for old_key, missing in older_defaults.items():
                with self.subTest(key=old_key):
                    settings = QSettings(str(Path(folder) / (old_key[-2:] + '.ini')), QSettings.Format.IniFormat)
                    legacy_default = [key for key in toolbar.V8_SCHEMATIC if key not in (*missing, *toolbar.NEW_MARKERS)]
                    settings.setValue(old_key, json.dumps({'schematic': legacy_default, 'pcb': custom_board}))
                    migrated = toolbar.ToolbarSettings(settings)
                    self.assertEqual(migrated.orders['schematic'], list(toolbar.DEFAULTS['schematic']))
                    self.assertEqual(migrated.orders['pcb'], custom_board)
                    migrated.save({'schematic': legacy_default, 'pcb': custom_board})
                    reopened = toolbar.ToolbarSettings(settings)
                    self.assertEqual(reopened.orders, {'schematic': legacy_default, 'pcb': custom_board})

    def test_pcb_default_adds_shaped_pad_after_regular_pad(self):
        with tempfile.TemporaryDirectory() as folder:
            for version, missing in ((3, ('tool-pad', 'tool-shapedpad')), (4, ('tool-shapedpad',))):
                with self.subTest(version=version):
                    settings = QSettings(str(Path(folder) / f'toolbar-{version}.ini'), QSettings.Format.IniFormat)
                    board = [key for key in toolbar.DEFAULTS['pcb'] if key not in missing]
                    settings.setValue(f'editor-toolbar/v{version}', json.dumps({'pcb': board}))
                    migrated = toolbar.ToolbarSettings(settings).orders['pcb']
                    start = migrated.index('tool-via')
                    self.assertEqual(migrated[start:start + 4], ['tool-via', 'tool-pad', 'tool-shapedpad', 'tool-outline'])

    def test_v7_default_gains_new_electrical_buttons_in_reference_order(self):
        with tempfile.TemporaryDirectory() as folder:
            settings = QSettings(str(Path(folder) / 'v7.ini'), QSettings.Format.IniFormat)
            settings.setValue('editor-toolbar/v7', json.dumps({'schematic': toolbar.V7_SCHEMATIC}))
            order = toolbar.ToolbarSettings(settings).orders['schematic']
            self.assertEqual(order[order.index('tool-short'):order.index('tool-port') + 1], ['tool-short', 'tool-power', 'tool-port'])
            self.assertEqual(order[order.index('tool-graphic-arc'):order.index('tool-graphic-circle') + 1],
                             ['tool-graphic-arc', 'tool-junction', 'tool-graphic-bezier', 'tool-diffmarker', 'tool-graphic-circle'])

    def test_v8_default_places_probe_and_mask_in_reference_order(self):
        with tempfile.TemporaryDirectory() as folder:
            settings = QSettings(str(Path(folder) / 'v8.ini'), QSettings.Format.IniFormat)
            settings.setValue('editor-toolbar/v8', json.dumps({'schematic': toolbar.V8_SCHEMATIC}))
            order = toolbar.ToolbarSettings(settings).orders['schematic']
            start = order.index('tool-port')
            self.assertEqual(order[start:start + 6], ['tool-port', 'tool-noconnect', 'tool-connector', 'tool-schematic-testpoint',
                                                      'tool-graphic-polyline', 'tool-graphic-arc'])
            start = order.index('tool-graphic-ellipse')
            self.assertEqual(order[start:start + 3], ['tool-graphic-ellipse', 'tool-mask', 'tool-graphic-rect'])
