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
            older_defaults = {'editor-toolbar/v1': ('arrayButton', 'similarButton'), 'editor-toolbar/v2': ('similarButton',)}
            for old_key, missing in older_defaults.items():
                with self.subTest(key=old_key):
                    settings = QSettings(str(Path(folder) / (old_key[-2:] + '.ini')), QSettings.Format.IniFormat)
                    legacy_default = [key for key in toolbar.DEFAULTS['schematic'] if key not in missing]
                    settings.setValue(old_key, json.dumps({'schematic': legacy_default, 'pcb': custom_board}))
                    migrated = toolbar.ToolbarSettings(settings)
                    self.assertEqual(migrated.orders['schematic'], list(toolbar.DEFAULTS['schematic']))
                    self.assertEqual(migrated.orders['pcb'], custom_board)
                    migrated.save({'schematic': legacy_default, 'pcb': custom_board})
                    reopened = toolbar.ToolbarSettings(settings)
                    self.assertEqual(reopened.orders, {'schematic': legacy_default, 'pcb': custom_board})
