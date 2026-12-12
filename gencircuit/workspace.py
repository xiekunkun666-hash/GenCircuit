from dataclasses import dataclass, replace

from PySide6.QtCore import QObject, Property, Signal, Slot


BOARD = 'pcb'
SHEET = 'sheet:'
PREVIEW = 'preview:'
PREVIEWS = (PREVIEW + '2d', PREVIEW + '3d')
DIVIDER = 5


def library_tab(key):
    kind, _, identity = key.partition(':')
    return (kind, identity) if identity and kind in ('symbol', 'footprint') else None


@dataclass(frozen=True)
class Pane:
    tabs: tuple
    current: str


@dataclass(frozen=True)
class Division:
    side_by_side: bool
    first: 'Pane | Division'
    second: 'Pane | Division'
    ratio: float = 0.5


def panes(node):
    if isinstance(node, Pane):
        yield node
    else:
        yield from panes(node.first)
        yield from panes(node.second)


def map_panes(node, function):
    if isinstance(node, Pane):
        return function(node)
    first, second = (map_panes(child, function) for child in (node.first, node.second))
    if first is None or second is None:
        return first if second is None else second
    return replace(node, first=first, second=second)


def keep_tabs(pane, tabs):
    if not tabs:
        return None
    index = pane.tabs.index(pane.current) if pane.current in pane.tabs else 0
    candidates = (*pane.tabs[index:], *reversed(pane.tabs[:index]))
    return Pane(tabs, next((tab for tab in candidates if tab in tabs), tabs[0]))


def distribute(tabs, side_by_side):
    if len(tabs) == 1:
        return Pane(tabs, tabs[0])
    middle = (len(tabs) + 1) // 2
    return Division(side_by_side, distribute(tabs[:middle], side_by_side), distribute(tabs[middle:], side_by_side), middle / len(tabs))


def resize(node, path, ratio):
    if not isinstance(node, Division):
        return node
    if not path:
        return replace(node, ratio=ratio)
    branch = 'first' if path[0] == '0' else 'second'
    return replace(node, **{branch: resize(getattr(node, branch), path[1:], ratio)})


class DocumentLayout(QObject):
    changed = Signal()

    def __init__(self, keys, current, parent=None):
        super().__init__(parent)
        self.keys = tuple(keys)
        self._active = current if current in self.keys else next(iter(self.keys), '')
        self.tree = Pane(self.keys, self._active)

    @Property(bool, notify=changed)
    def multiple(self):
        return isinstance(self.tree, Division)

    @Property(int, notify=changed)
    def count(self):
        return len(self.keys)

    @Property('QStringList', notify=changed)
    def tabKeys(self):
        return list(self.keys)

    @Property(str, notify=changed)
    def active(self):
        return self._active

    def update(self, tree, keys=None, current=None):
        keys = self.keys if keys is None else keys
        current = self._active if current is None else current
        if (tree, keys, current) != (self.tree, self.keys, self._active):
            self.tree, self.keys, self._active = tree, keys, current
            self.changed.emit()
            return True
        return False

    def sync(self, keys, current=None, reset=False):
        keys = tuple(keys)
        if reset:
            current = current if current in keys else next(iter(keys), '')
            return self.update(Pane(keys, current), keys, current)
        current = current if current in keys else self._active if self._active in keys else ''
        if not self.multiple:
            pane = keep_tabs(self.tree, keys) or Pane((), '')
            current = current or pane.current
            return self.update(Pane(keys, current), keys, current)

        anchor = current if current in self.keys else self._active
        old_pane = next((pane for pane in panes(self.tree) if anchor in pane.tabs), next(panes(self.tree)))
        additions = tuple(key for key in keys if key not in self.keys)

        def refresh(pane):
            tabs = tuple(key for key in pane.tabs if key in keys) + (additions if pane is old_pane else ())
            return Pane(tabs, current) if current in tabs else keep_tabs(pane, tabs)

        tree = map_panes(self.tree, refresh) or Pane((), '')
        fallback = refresh(old_pane) or next(panes(tree))
        return self.update(tree, keys, current or fallback.current)

    @Slot(str, result=bool)
    def canSplit(self, key):
        return any(key in pane.tabs and len(pane.tabs) > 1 for pane in panes(self.tree))

    @Slot(str, bool, result=bool)
    def split(self, key, side_by_side):
        if not self.canSplit(key):
            return False

        def divide(pane):
            if key not in pane.tabs:
                return pane
            remaining = keep_tabs(pane, tuple(tab for tab in pane.tabs if tab != key))
            return Division(side_by_side, remaining, Pane((key,), key))

        return self.update(map_panes(self.tree, divide), current=key)

    @Slot(str)
    def arrange(self, mode):
        if mode == 'merge':
            self.update(Pane(self.keys, self._active))
        elif len(self.keys) > 1:
            if mode == 'grid':
                middle = (len(self.keys) + 1) // 2
                self.update(Division(False, distribute(self.keys[:middle], True), distribute(self.keys[middle:], True)))
            elif mode in ('horizontal', 'vertical'):
                self.update(distribute(self.keys, mode == 'vertical'))

    @Slot(str, str, result=bool)
    def moveTab(self, source, destination):
        if source not in self.keys or destination not in self.keys:
            return False
        if any(source in pane.tabs and destination in pane.tabs for pane in panes(self.tree)):
            return False

        def move(pane):
            if destination in pane.tabs:
                return Pane((*pane.tabs, source), source)
            return keep_tabs(pane, tuple(key for key in pane.tabs if key != source))

        return self.update(map_panes(self.tree, move), current=source)

    @Slot(str, str, result=bool)
    def closeTabs(self, document, mode):
        if mode == 'all':
            return self.sync(())
        if document not in self.keys:
            return False
        if mode == 'others':
            return self.sync((document,), document)
        if mode == 'one':
            return self.sync(key for key in self.keys if key != document)
        return False

    @Slot(str, float)
    def setRatio(self, path, ratio):
        if set(path) <= {'0', '1'} and 0 < ratio < 1:
            self.update(resize(self.tree, path, min(0.94, max(0.06, ratio))))

    @Slot(float, float, result='QVariantMap')
    def frames(self, width, height):
        groups, grips = [], []

        def visit(node, path, left, top, w_available, h_available):
            if isinstance(node, Pane):
                groups.append(dict(path=path, x=left, y=top, width=w_available, height=h_available,
                                   tabs=list(node.tabs), current=node.current))
                return
            vertical = node.side_by_side
            distance = w_available if vertical else h_available
            gap = min(DIVIDER, distance * 0.06)
            span = distance - gap
            minimum = min(106 if vertical else 92, span * 0.22)
            first = max(minimum, min(span - minimum, span * node.ratio))
            boundary = left + first if vertical else top + first
            grips.append(dict(path=path, vertical=vertical, span=span, ratio=first / span if span else node.ratio,
                              x=boundary if vertical else left, y=top if vertical else boundary,
                              width=gap if vertical else w_available, height=h_available if vertical else gap))
            if vertical:
                visit(node.first, path + '0', left, top, first, h_available)
                visit(node.second, path + '1', boundary + gap, top, span - first, h_available)
            else:
                visit(node.first, path + '0', left, top, w_available, first)
                visit(node.second, path + '1', left, boundary + gap, w_available, span - first)

        visit(self.tree, '', 0, 0, max(0, width), max(0, height))
        return dict(groups=groups, grips=grips)
