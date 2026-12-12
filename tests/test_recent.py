import json
from pathlib import Path
import tempfile
import unittest

from PySide6.QtCore import QSettings

from gencircuit.recent import KEY, MAX_RECENT, RecentProjects


class RecentProjectTests(unittest.TestCase):
    def test_persistence_sorting_deduplication_and_cap(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            settings_path = str(directory / 'recent.ini')
            settings = QSettings(settings_path, QSettings.Format.IniFormat)
            history = RecentProjects(settings)
            for index in range(MAX_RECENT + 3):
                history.remember(directory / f'{index}.gcp', f'工程 {index}')
            self.assertEqual(len(history.rows), MAX_RECENT)
            self.assertEqual(Path(history.rows[-1]['path']).name, '3.gcp')
            history.remember(directory / '3.gcp', '重命名的工程')
            other = RecentProjects(QSettings(settings_path, QSettings.Format.IniFormat))
            self.assertEqual(other.rows, history.rows)
            self.assertEqual(other.rows[0]['name'], '重命名的工程')
            other.remove(str(directory / '3.gcp'))
            history.refresh()
            self.assertEqual(len(history.rows), MAX_RECENT - 1)
            self.assertEqual(Path(history.rows[0]['path']).name, f'{MAX_RECENT + 2}.gcp')
            history.clear()
            other.refresh()
            self.assertEqual(other.rows, [])

    def test_malformed_settings_are_ignored(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            settings = QSettings(str(directory / 'recent.ini'), QSettings.Format.IniFormat)
            settings.setValue(KEY, '{bad json')
            history = RecentProjects(settings)
            self.assertEqual(history.rows, [])
            valid = {'path': str(directory / '示例.gcp'), 'name': '本地工程', 'opened': '2026-12-11 12:05'}
            settings.setValue(KEY, json.dumps([None, 3, {'path': 'relative.gcp', 'name': 'bad', 'opened': ''}, valid, valid]))
            history.refresh()
            self.assertEqual(history.rows, [valid])
