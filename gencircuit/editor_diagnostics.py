from PySide6.QtCore import Property, Slot

from .editor_signals import diagnosticsChanged, noticeChanged


class EditorDiagnostics:
    def _announce(self, text, error=False, entries=()):
        self.notice, self.failed = text, error
        self.log = [{'message': text, 'error': error}, *entries, *self.log][:150]
        self.noticeChanged.emit()

    @Property(str, notify=noticeChanged)
    def statusText(self):
        return self.notice

    @Property(bool, notify=noticeChanged)
    def statusError(self):
        return self.failed

    @Property('QVariantList', notify=noticeChanged)
    def noticeLog(self):
        return self.log

    @Slot()
    def clearNoticeLog(self):
        self.log = []
        self.noticeChanged.emit()

    @Property(bool, notify=diagnosticsChanged)
    def drawerOpen(self):
        return self.drawer

    @Property('QVariantList', notify=diagnosticsChanged)
    def diagnostics(self):
        return self.erc if self.view == 'schematic' else self.drc

    @Property(int, notify=diagnosticsChanged)
    def errorCount(self):
        return sum(issue['severity'] == 'error' for issue in self.diagnostics)

    @Slot()
    def runChecks(self):
        self.drawer = True
        self.diagnosticsChanged.emit()
        self._announce(f'设计检查：{self.errorCount} 个错误，{len(self.diagnostics) - self.errorCount} 个警告')

    @Slot()
    def closeChecks(self):
        self.drawer = False
        self.diagnosticsChanged.emit()

    @Slot(int)
    def focusIssue(self, index):
        if 0 <= index < len(self.diagnostics):
            issue = self.diagnostics[index]
            if issue['code'] == 'schematic-errors' and self.view == 'pcb':
                self.setView('schematic')
                self.focusIssue(next(index for index, entry in enumerate(self.erc) if entry['severity'] == 'error'))
                return
            if 'sheet' in issue:
                self.setSheet(issue['sheet'])
            if 'object' in issue and self.item(*issue['object']) is not None:
                self.setTool('select')
                self.select(tuple(issue['object']))
            if 'at' in issue:
                self.centerRequested.emit(*issue['at'])
