from PySide6.QtCore import QBuffer, QIODevice, QMarginsF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetricsF, QGuiApplication, QImage, QPageLayout, QPageSize, QPainter, QPdfWriter

from . import library, paint, schematic
from .project import ProjectError, find
from .storage import atomic_write


def graphic_image(item, transparent=True):
    bounds = paint.graphic_area(item).boundingRect()
    scale = min(4, 2024 / max(bounds.width(), bounds.height()))
    width, height = (max(1, round(extent * scale)) + 24 for extent in (bounds.width(), bounds.height()))
    image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent if transparent else Qt.GlobalColor.white)
    painter = QPainter(image)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(width / 2, height / 2)
        painter.scale(scale, scale)
        painter.translate(-bounds.center())
        paint.draw_sheet_graphic(painter, item, 1 / scale)
    finally:
        painter.end()
    return image


def draw_page(painter, width, height, document_name, sheet, junctions, number, total, catalog, pages, shield_style=None):
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    font = QFont('Segoe UI')
    font.setPixelSize(23)
    font.setBold(True)
    painter.setFont(font)
    heading = f'{document_name}   /   {sheet["name"]}'
    heading = QFontMetricsF(font).elidedText(heading, Qt.TextElideMode.ElideRight, width - 32)
    painter.setPen(QColor('#243447'))
    painter.drawText(QRectF(16, 5, width - 32, 39), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, heading)
    paint.line(painter, (16, 48), (width - 16, 48), '#3977c9', 2)
    paint.line(painter, (16, height - 32), (width - 16, height - 32), '#b5c3d1', 1)
    font.setBold(False)
    font.setPixelSize(15)
    painter.setFont(font)
    painter.setPen(QColor('#526175'))
    painter.drawText(QRectF(16, height - 30, width - 32, 28), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, 'GenCircuit')
    painter.drawText(QRectF(16, height - 30, width - 32, 28), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                     f'{sheet["id"]}   ·   {number} / {total}')
    left, top, right, bottom = paint.schematic_bounds(sheet, catalog, pages)
    drawing = QRectF(16, 58, width - 32, height - 99)
    scale = min(drawing.width() / (right - left), drawing.height() / (bottom - top), 3.2)
    painter.save()
    painter.setClipRect(drawing)
    painter.translate(drawing.center())
    painter.scale(scale, scale)
    painter.translate(-(left + right) / 2, -(top + bottom) / 2)
    paint.draw_schematic(painter, sheet, 1 / scale, junctions, {'shield_style': shield_style}, catalog=catalog, pages=pages)
    painter.restore()


def write_schematic_pdf(document, target, sheet_id=None):
    diagram = document['schematic']
    all_sheets = diagram['sheets']
    pages = {sheet['id']: sheet for sheet in all_sheets}
    sheets = [find(all_sheets, 'id', sheet_id)] if sheet_id is not None else all_sheets
    if not isinstance(QGuiApplication.instance(), QGuiApplication) or not QFontDatabase.families():
        raise ProjectError('Qt 未载入系统字体，无法生成可读的 PDF')
    catalog = library.Catalog(document['library'])
    _, _, junctions = schematic.analyze(diagram, catalog=catalog)
    buffer = QBuffer()
    if not buffer.open(QIODevice.OpenModeFlag.WriteOnly):
        raise ProjectError('无法打开 PDF 写入缓冲区')
    writer = QPdfWriter(buffer)
    writer.setTitle(document['name'])
    writer.setCreator('GenCircuit')
    writer.setResolution(144)
    layout = QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Landscape,
                         QMarginsF(10, 10, 10, 10), QPageLayout.Unit.Millimeter)
    if not writer.setPageLayout(layout):
        raise ProjectError('无法设置 PDF 页面尺寸')
    painter = QPainter()
    if not painter.begin(writer):
        raise ProjectError('无法创建原理图 PDF')
    try:
        for index, sheet in enumerate(sheets):
            if index and not writer.newPage():
                raise ProjectError('无法添加 PDF 图页')
            draw_page(painter, writer.width(), writer.height(), document['name'], sheet, junctions[sheet['id']], index + 1,
                      len(sheets), catalog, pages, diagram.get('shield_style'))
    finally:
        painter.end()
    del writer
    atomic_write(target, bytes(buffer.data()))
