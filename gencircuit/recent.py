from datetime import datetime
import json
import os
from pathlib import Path

KEY = 'recent-projects/v1'
MAX_RECENT = 12


class RecentProjects:
    def __init__(self, settings=None):
        self.settings = settings
        self.rows = []
        self.refresh()

    def refresh(self):
        if self.settings is None:
            return
        self.settings.sync()
        try:
            records = json.loads(self.settings.value(KEY, '[]', type=str))
        except (ValueError, RecursionError):
            records = []
        seen, rows = set(), []
        for entry in records if isinstance(records, list) else ():
            if not isinstance(entry, dict) or any(not isinstance(entry.get(key), str) for key in ('path', 'name', 'opened')):
                continue
            path = entry['path']
            identity = os.path.normcase(path)
            if not Path(path).is_absolute() or identity in seen:
                continue
            seen.add(identity)
            rows.append({key: entry[key] for key in ('path', 'name', 'opened')})
            if len(rows) == MAX_RECENT:
                break
        self.rows = rows

    def write(self, rows):
        self.rows = rows
        if self.settings is not None:
            self.settings.setValue(KEY, json.dumps(rows, ensure_ascii=False))
            self.settings.sync()

    def remember(self, path, name):
        self.refresh()
        identity = os.path.normcase(str(path))
        entry = {'path': str(path), 'name': name, 'opened': datetime.now().strftime('%Y-%m-%d %H:%M')}
        others = [row for row in self.rows if os.path.normcase(row['path']) != identity]
        self.write([entry, *others[:MAX_RECENT - 1]])

    def remove(self, path):
        self.refresh()
        self.write([row for row in self.rows if row['path'] != path])

    def clear(self):
        self.write([])
