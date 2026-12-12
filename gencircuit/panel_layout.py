from dataclasses import asdict, dataclass, field, replace
import json
from math import isfinite

from PySide6.QtCore import QObject, Property, Signal, Slot


SETTINGS_KEY = 'editor/panels-v1'
ZONES = ('left', 'right', 'bottom')
CONTEXTS = ('schematic', 'pcb', 'home', 'library', 'preview')
MINIMUM = {'left': 176, 'right': 197, 'bottom': 139}
DEFAULT_SIZES = {'left': 227, 'right': 241, 'bottom': 222}
DEFAULT_TABS = {
    'left': ('sheets', 'nets', 'parts', 'objects', 'homeProjects', 'libraryNavigator'),
    'right': ('layers', 'filters', 'properties', 'libraryProperties', 'previewProperties'),
    'bottom': ('library', 'projectLibrary', 'log', 'checks', 'search'),
}
PANELS = frozenset(panel for tabs in DEFAULT_TABS.values() for panel in tabs)
FLOAT_LIMIT = 10000


def rounded(value, low, high=FLOAT_LIMIT):
    if type(value) not in (int, float) or not isfinite(value):
        raise ValueError('Invalid panel geometry')
    return round(max(low, min(high, value)))


def rectangle(value):
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        raise ValueError('Invalid floating panel rectangle')
    return tuple(rounded(number, minimum) for number, minimum in zip(value, (0, 0, 230, 300)))


@dataclass(frozen=True)
class PanelGroup:
    key: str
    tabs: tuple
    active: dict = field(default_factory=dict)
    expanded: dict = field(default_factory=dict)
    size: int = 0
    rect: tuple = ()
    rank: int = 0

    def with_tabs(self, tabs):
        return replace(self, tabs=tuple(tabs), active={context: panel for context, panel in self.active.items() if panel in tabs})


def defaults():
    return {key: PanelGroup(key, DEFAULT_TABS[key], size=DEFAULT_SIZES[key]) for key in ZONES}


def decode(text):
    data = json.loads(text)
    if not isinstance(data, dict) or data.get('version') != 1:
        raise ValueError('Unknown panel layout version')
    groups, occupied = {}, set()
    for entry in data['groups']:
        key, tabs = entry['key'], tuple(entry['tabs'])
        floating = key not in ZONES
        if key in groups or (floating and (not key.startswith('float-') or not tabs)):
            raise ValueError('Invalid panel group')
        if not set(tabs) <= PANELS or len(set(tabs)) != len(tabs) or occupied.intersection(tabs):
            raise ValueError('Duplicate or unknown panel')
        occupied.update(tabs)
        active = {context: panel for context, panel in entry['active'].items() if context in CONTEXTS and panel in tabs}
        expanded = {context: value for context, value in entry['expanded'].items() if context in CONTEXTS and type(value) is bool}
        groups[key] = PanelGroup(key, tabs, active, expanded,
                                 0 if floating else rounded(entry['size'], MINIMUM[key]),
                                 rectangle(entry['rect']) if floating else (),
                                 rounded(entry['rank'], 0) if floating else 0)
    hidden = frozenset(data['hidden'])
    if not set(ZONES) <= groups.keys() or not hidden <= occupied or occupied != PANELS:
        raise ValueError('Incomplete panel layout')
    ordered = {key: groups[key] for key in ZONES}
    ordered.update((key, group) for key, group in groups.items() if key not in ZONES)
    return ordered, hidden


class PanelLayout(QObject):
    changed = Signal()

    def __init__(self, settings=None, parent=None):
        super().__init__(parent)
        self._settings = settings
        self._groups, self._hidden = defaults(), frozenset()
        if settings is not None and settings.contains(SETTINGS_KEY):
            try:
                self._groups, self._hidden = decode(settings.value(SETTINGS_KEY, type=str))
            except (ValueError, TypeError, AttributeError, KeyError, OverflowError):
                pass

    @Property('QVariantMap', notify=changed)
    def state(self):
        rows = []
        for group in self._groups.values():
            row = asdict(group)
            row['tabs'], row['rect'] = list(group.tabs), list(group.rect)
            rows.append(row)
        return {'version': 1, 'groups': rows, 'hidden': sorted(self._hidden)}

    def _update(self, groups=None, hidden=None):
        groups = self._groups if groups is None else groups
        hidden = self._hidden if hidden is None else hidden
        if groups == self._groups and hidden == self._hidden:
            return False
        self._groups, self._hidden = groups, hidden
        if self._settings is not None:
            self._settings.setValue(SETTINGS_KEY, json.dumps(self.state, separators=(',', ':')))
        self.changed.emit()
        return True

    def _group_for(self, panel):
        return next((group for group in self._groups.values() if panel in group.tabs), None)

    @staticmethod
    def _raised(group, groups):
        highest = max((entry.rank for entry in groups.values()), default=0)
        return replace(group, rank=highest + 1) if group.rect and group.rank < highest else group

    @staticmethod
    def _revealed(group, panel, context):
        return replace(group, active={**group.active, context: panel}, expanded={**group.expanded, context: True})

    @Slot(str, str, result=bool)
    def reveal(self, panel, context):
        group = self._group_for(panel)
        if group is None or context not in CONTEXTS:
            return False
        raised = self._raised(self._revealed(group, panel, context), self._groups)
        return self._update({**self._groups, group.key: raised}, self._hidden - {panel})

    @Slot(str, str, bool, result=bool)
    def setExpanded(self, key, context, expanded):
        if key not in ZONES or context not in CONTEXTS:
            return False
        group = self._groups[key]
        if group.expanded.get(context, key != 'bottom') == expanded:
            return False
        return self._update({**self._groups, key: replace(group, expanded={**group.expanded, context: expanded})})

    @Slot(str, result=bool)
    def hidePanel(self, panel):
        return panel in PANELS and self._update(hidden=self._hidden | {panel})

    @Slot(str, result=bool)
    def hideGroup(self, key):
        group = self._groups.get(key)
        return bool(group and self._update(hidden=self._hidden.union(group.tabs)))

    @Slot(str, result=bool)
    def raiseGroup(self, key):
        group = self._groups.get(key)
        return bool(group and self._update({**self._groups, key: self._raised(group, self._groups)}))

    @Slot(str, float, result=bool)
    def resizeZone(self, key, size):
        if key not in ZONES or not isfinite(size):
            return False
        group = self._groups[key]
        return self._update({**self._groups, key: replace(group, size=rounded(size, MINIMUM[key]))})

    @Slot(str, 'QVariantList', result=bool)
    def resizeFloating(self, key, bounds):
        group = self._groups.get(key)
        if group is None or not group.rect:
            return False
        try:
            resized = replace(group, rect=rectangle(bounds))
        except (TypeError, ValueError, OverflowError):
            return False
        return self._update({**self._groups, key: resized})

    @Slot(str, str, str, str, str, 'QVariantList', result=bool)
    def drop(self, source, panel, target, before, context, bounds):
        origin = self._groups.get(source)
        if origin is None or (panel and panel not in origin.tabs) or context not in CONTEXTS:
            return False
        if not panel and not origin.rect:
            return False
        destination = self._groups.get(target) if target else None
        if target and destination is None or panel and before == panel:
            return False
        moved = (panel,) if panel else origin.tabs
        if not destination:
            if origin.rect and moved == origin.tabs:
                return self.resizeFloating(source, bounds)
            try:
                bounds = rectangle(bounds)
            except (TypeError, ValueError, OverflowError):
                return False
            suffix = next(number for number in range(1, len(PANELS) + 1) if f'float-{number}' not in self._groups)
            destination = PanelGroup(f'float-{suffix}', (), rect=bounds, rank=max(group.rank for group in self._groups.values()) + 1)
        if origin.key == destination.key and not panel:
            return False
        remaining = tuple(entry for entry in origin.tabs if entry not in moved)
        if origin.key == destination.key:
            destination = origin.with_tabs(remaining)
        chosen = panel or origin.active.get(context) or next((entry for entry in moved if entry not in self._hidden), moved[0])
        target_tabs = destination.tabs
        position = target_tabs.index(before) if before in target_tabs else len(target_tabs)
        destination = self._raised(self._revealed(replace(destination, tabs=target_tabs[:position] + moved + target_tabs[position:]),
                                                 chosen, context), self._groups)
        groups = dict(self._groups)
        if remaining or not origin.rect:
            groups[origin.key] = origin.with_tabs(remaining)
        elif origin.key != destination.key:
            del groups[origin.key]
        groups[destination.key] = destination
        return self._update(groups, self._hidden - {chosen})

    @Slot()
    def reset(self):
        self._update(defaults(), frozenset())
