from pathlib import Path

from PySide6.QtCore import Property, QUrl, Slot

from . import project, storage
from .demo import led_demo
from .editor_signals import documentChanged, recentProjectsChanged


class EditorFiles:
    @Property('QVariantList', notify=recentProjectsChanged)
    def recentProjects(self):
        return self._recent.rows

    @Property(str, notify=documentChanged)
    def filePath(self):
        return str(self.path) if self.path else ''

    @Property(str, notify=documentChanged)
    def fileName(self):
        return self.path.name if self.path else '未保存.gcp'

    @Property(bool, notify=documentChanged)
    def conflict(self):
        return self.external

    def _signature(self):
        status = self.path.stat()
        return status.st_mtime_ns, status.st_ctime_ns, status.st_size

    def _read(self, target):
        for _ in range(2):
            before = target.stat()
            document, stamp = storage.load(target)
            after = target.stat()
            signature = after.st_mtime_ns, after.st_ctime_ns, after.st_size
            if (before.st_mtime_ns, before.st_ctime_ns, before.st_size) == signature:
                return document, stamp, signature
        raise storage.RevisionConflict('磁盘工程正在更新，请重试')

    def refresh_disk(self):
        if self.path is None:
            return
        try:
            signature = self._signature()
        except OSError:
            if not self.external:
                self.external = True
                self._announce('找不到磁盘上的工程，可以另存为', True)
                self.documentChanged.emit()
            return
        if signature == self.disk_signature:
            return
        if self.dirty:
            if not self.external:
                self.external = True
                self._announce('磁盘上有新版本。本地改动可以另存为', True)
                self.documentChanged.emit()
            return
        try:
            document, stamp, signature = self._read(self.path)
        except (OSError, project.ProjectError) as error:
            self.disk_signature = signature
            self.external = True
            self._announce(f'无法载入磁盘上的版本：{error}', True)
            self.documentChanged.emit()
            return
        if stamp != self.stamp:
            self._replace(document, self.path, stamp, signature, keep_view=True)
            self._announce(f'已载入磁盘上的版本 r{document["revision"]}')
        else:
            self.disk_signature = signature
            if self.external:
                self.external = False
                self.documentChanged.emit()

    @Slot(bool)
    def newProject(self, demo=False):
        self._replace(led_demo() if demo else project.blank(wire_mode='strict'))
        self._announce('已载入 LED 示例' if demo else '已新建工程')

    @Slot(str, result=bool)
    def createProject(self, name):
        try:
            document = project.blank(name, wire_mode='strict')
        except project.ProjectError as error:
            self._announce(str(error), True)
            return False
        self._replace(document)
        self._announce(f'已新建 {document["name"]}')
        return True

    @Slot()
    def closeProject(self):
        self._replace(project.blank(), open_project=False)
        self._announce('已关闭工程')

    def _remember_project(self):
        self._recent.remember(self.path, self.doc['name'])
        self.recentProjectsChanged.emit()

    @Slot(str, result=bool)
    def openRecentProject(self, path):
        if any(row['path'] == path for row in self._recent.rows):
            return self.openProject(QUrl.fromLocalFile(path))
        return False

    @Slot(str)
    def removeRecentProject(self, path):
        self._recent.remove(path)
        self.recentProjectsChanged.emit()

    @Slot()
    def clearRecentProjects(self):
        self._recent.clear()
        self.recentProjectsChanged.emit()

    @Slot(QUrl, result=bool)
    def openProject(self, url):
        try:
            if not url.isLocalFile():
                raise project.ProjectError('请选择本地工程文件')
            target = Path(url.toLocalFile()).resolve()
            document, stamp, signature = self._read(target)
            self._replace(document, target, stamp, signature)
            self._remember_project()
            self._announce(f'已打开 {target.name}')
            return True
        except (OSError, project.ProjectError) as error:
            self._announce(f'打开失败：{error}', True)
            return False

    @Slot()
    def reloadProject(self):
        if self.path:
            self.openProject(QUrl.fromLocalFile(str(self.path)))

    @Slot(result=bool)
    @Slot(QUrl, result=bool)
    def saveProject(self, url=None):
        target = Path(url.toLocalFile()).resolve() if url is not None else self.path
        if target is None:
            return False
        try:
            expected_stamp = self.stamp if target == self.path else None
            if expected_stamp and not self.dirty:
                self.refresh_disk()
                if self.external:
                    raise storage.RevisionConflict('请另存为或重新载入磁盘版')
                self._remember_project()
                self._announce(f'已保存 {target.name} · r{self.doc["revision"]}')
                return True
            current_find = self._find_document is self.doc
            self.doc, self.stamp = storage.save(target, self.doc, expected_stamp)
            if current_find:
                self._find_document = self.doc
            self.saved, self.path, self.external = self.doc, target, False
            self.disk_signature = None
            self.documentChanged.emit()
            self._remember_project()
            self._announce(f'已保存 {target.name} · r{self.doc["revision"]}')
            self.refresh_disk()
            return True
        except (OSError, project.ProjectError) as error:
            if isinstance(error, storage.RevisionConflict) and target == self.path:
                self.external = True
                self.documentChanged.emit()
            self._announce(f'保存失败：{error}', True)
            return False
