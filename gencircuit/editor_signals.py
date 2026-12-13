from PySide6.QtCore import Signal


documentChanged = Signal(name='documentChanged')
settingsChanged = Signal(name='settingsChanged')
selectionChanged = Signal(name='selectionChanged')
noticeChanged = Signal(name='noticeChanged')
pointerChanged = Signal(name='pointerChanged')
diagnosticsChanged = Signal(name='diagnosticsChanged')
navigationChanged = Signal(name='navigationChanged')
recentProjectsChanged = Signal(name='recentProjectsChanged')
modulesChanged = Signal(name='modulesChanged')
toolbarChanged = Signal(name='toolbarChanged')
searchChanged = Signal(name='searchChanged')
findIndexChanged = Signal(name='findIndexChanged')
