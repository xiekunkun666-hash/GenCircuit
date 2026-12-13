import hashlib
from pathlib import Path
import re

from PySide6.QtCore import Property, QStandardPaths, QUrl, Slot
from PySide6.QtGui import QImage

from . import placement, project, specctra, testpoints
from .editor_signals import documentChanged
from .export import write_bom, write_gerber


class EditorExport:
    def preview_board(self):
        layout = self.doc['pcb']
        key = layout, self.catalog, self.fill
        if self._preview_input is None or any(old is not current for old, current in zip(self._preview_input, key)):
            from .preview import make_board

            self._preview_geometry = make_board(layout, self.catalog, self.fill)
            self._preview_input = key
        return self._preview_geometry

    @Property('QVariantMap', notify=documentChanged)
    def placementStats(self):
        return placement.statistics(self.doc['pcb'], self.catalog)

    @Property('QVariantMap', constant=True)
    def placementColumns(self):
        return {'all': list(placement.COLUMNS), 'required': list(placement.REQUIRED_COLUMNS)}

    @Slot(str)
    def previewFailure(self, message):
        self._announce(message, True)

    @Slot(QUrl, QImage, result=bool)
    def savePreviewImage(self, url, image):
        from .preview import write_image

        try:
            if not url.isLocalFile():
                raise project.ProjectError('请选择本地 PNG 文件')
            target = Path(url.toLocalFile()).resolve()
            if target == self.path:
                raise project.ProjectError('导出目标不能是工程文件本身')
            write_image(target, image)
            self._announce(f'已导出预览图片 {target.name}')
            return True
        except (OSError, project.ProjectError) as error:
            self._announce(f'导出失败：{error}', True)
            return False

    @Slot(QUrl, 'QVariantMap', result=bool)
    def exportPlacement(self, url, options):
        try:
            target = Path(url.toLocalFile()).resolve()
            if target == self.path:
                raise project.ProjectError('导出目标不能是工程文件本身')
            placement.write_placement(self.doc, target, **options)
            self._announce(f'已导出坐标文件 {target.name}')
            return True
        except (OSError, project.ProjectError) as error:
            self._announce(f'导出失败：{error}', True)
            return False

    @Slot(result=QUrl)
    def testpointReportFolder(self):
        if self.path:
            return QUrl.fromLocalFile(str(self.path.parent))
        directory = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        return QUrl.fromLocalFile(directory if directory and Path(directory).is_dir() else str(Path.home()))

    @Slot(QUrl, result=str)
    def localFolderName(self, folder):
        return str(Path(folder.toLocalFile())) if folder.isLocalFile() else ''

    @Slot(QUrl, str, str, bool, result='QVariantMap')
    def exportTestpoints(self, folder, name, file_type, overwrite):
        try:
            if not folder.isLocalFile() or not Path(folder.toLocalFile()).is_dir():
                raise project.ProjectError('请选择有效的本地文件夹')
            if not name or re.search(r'[<>:"/\\|?*\x00-\x1f]', name) or Path(name).suffix != '.' + file_type:
                raise project.ProjectError('报告文件名或后缀无效')
            target = (Path(folder.toLocalFile()) / name).resolve()
            if target == self.path:
                raise project.ProjectError('导出目标不能是工程文件本身')
            if target.exists() and not overwrite:
                return {'exists': str(target)}
            unit = self.displayUnit if self.displayUnit in placement.UNITS else 'mm'
            rows = testpoints.write_report(self.doc['pcb'], target, file_type=file_type, unit=unit)
            self._announce(f'已导出 {rows} 个测试点 · {target.name}')
            return {'path': str(target)}
        except (OSError, project.ProjectError) as error:
            return {'error': str(error)}

    @Slot(str, QUrl, result=bool)
    @Slot(str, QUrl, 'QVariantList', result=bool)
    def exportProject(self, kind, url, grouping=()):
        try:
            target = Path(url.toLocalFile()).resolve()
            if target == self.path:
                raise project.ProjectError('导出目标不能是工程文件本身')
            if kind in ('pdf', 'pdf-sheet'):
                from .paper import write_schematic_pdf

                write_schematic_pdf(self.doc, target, self.sheet_id if kind == 'pdf-sheet' else None)
            elif kind == 'bom':
                write_bom(self.doc, target, grouping or None)
            elif kind == 'dsn':
                specctra.write_dsn(self.doc, target)
                self._specctra_design, self._specctra_design_key = target.stem, self._specctra_key()
                if self._route_settings is not None:
                    self._route_settings.setValue(self._specctra_design_key, target.stem)
            else:
                project.lookup(kind, {'gerber': write_gerber}, '导出格式')(self.doc, target)
            self._announce(f'已导出 {target.name}')
            return True
        except (OSError, project.ProjectError) as error:
            self._announce(f'导出失败：{error}', True)
            return False

    def _specctra_key(self):
        identity = str(self.path.resolve()) if self.path is not None else str(self.doc.get('name', 'GenCircuit'))
        return 'specctra/last-design/' + hashlib.sha256(identity.encode('utf-8')).hexdigest()

    @Slot(QUrl, result=bool)
    def importRouteSession(self, url):
        try:
            if not url.isLocalFile():
                raise project.ProjectError('请选择本地 SES 文件')
            self.refresh_disk()
            if self.external:
                raise project.ProjectError('工程文件已在磁盘上更改，请重新载入后再导入')
            key = self._specctra_key()
            expected = self._specctra_design if self._specctra_design_key == key else None
            if expected is None and self._route_settings is not None:
                expected = self._route_settings.value(key, self.doc.get('name', ''), type=str)
            updated, operations = specctra.apply_session(self.doc, Path(url.toLocalFile()).read_text(encoding='utf-8-sig'), expected)
            self._record_update(updated)
            tracks = sum(item['op'] == 'track.add' for item in operations)
            vias = sum(item['op'] == 'via.add' for item in operations)
            self._announce(f'已导入自动布线 · {tracks} 条走线、{vias} 个过孔 · 可撤销')
            return True
        except (OSError, project.ProjectError) as error:
            self._announce(f'导入 SES 失败：{error}', True)
            return False
