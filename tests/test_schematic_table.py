from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PySide6.QtGui import QColor, QImage, QPainter

from gencircuit import fragments, paint, project, schematic, schematic_table as tables, search, silk, storage
from gencircuit.demo import led_demo
from gencircuit.validation import ProjectError


def one_table(document, identity='Table1', sheet=0):
    return project.find(document['schematic']['sheets'][sheet]['tables'], 'id', identity)


class SchematicTableTests(unittest.TestCase):
    def setUp(self):
        self.source = led_demo()
        self.document = project.apply(self.source, [
            {'op': 'table.add', 'at': [20, 50], 'row_heights': [30, 40, 50], 'column_widths': [70, 80, 90, 100],
             'cells': [{'row': 0, 'column': 0, 'text': '调试接口\n端子定义', 'style': {'bold': True, 'fill': '#DEEBFF'}},
                       {'row': 0, 'column': 1, 'text': '此文字在合并时移除', 'style': {'italic': True}},
                       {'row': 2, 'column': 3, 'text': '检测通过'}]},
        ])

    def apply(self, *changes):
        self.document = project.apply(self.document, [{'id': 'Table1', **operation} for operation in changes])
        return one_table(self.document)

    def test_table_does_not_change_connectivity_or_erc_and_can_be_found(self):
        self.assertEqual(schematic.analyze(self.document['schematic']), schematic.analyze(self.source['schematic']))
        self.assertEqual(project.check(self.document, 'schematic'), project.check(self.source, 'schematic'))
        self.assertEqual(project.apply(self.document, [{'op': 'pcb.sync'}])['pcb'],
                         project.apply(self.source, [{'op': 'pcb.sync'}])['pcb'])
        self.assertEqual(tables.bounds(one_table(self.document)), (20, 50, 360, 170))
        hits = search.report(self.document, {'type': 'text', 'kind': 'table', 'text': '调试接口'})
        self.assertEqual(hits['rows'][0]['object'], ['table', 'Table1'])
        self.assertFalse(hits['rows'][0]['replaceable'])

    def test_merge_edit_insert_delete_and_split_keep_top_left(self):
        item = self.apply({'op': 'table.merge', 'range': [0, 0, 1, 1]})
        grid = tables.Grid(item)
        self.assertEqual(grid.owner((1, 1)), (0, 0))
        self.assertEqual(grid.area(grid.span((1, 1))), (20, 50, 170, 120))
        self.assertIsNone(grid.edge_at((90, 66), 1))
        self.assertEqual(grid.edge_at((170, 66), 1), ('column', 2, False))
        self.assertEqual(grid.records[0, 0]['style'], {'bold': True, 'fill': '#deebff'})
        self.assertNotIn('移除', str(item['cells']))
        item = self.apply({'op': 'table.insert', 'axis': 'row', 'index': 1},
                          {'op': 'table.insert', 'axis': 'column', 'index': 0},
                          {'op': 'table.cell', 'cells': [[2, 2]], 'text': '网络信号\n说明'})
        self.assertEqual(item['merges'], [[0, 1, 2, 2]])
        self.assertEqual(item['row_heights'], [30, 40, 40, 50])
        self.assertEqual(tables.Grid(item).records[0, 1]['text'], '网络信号\n说明')
        item = self.apply({'op': 'table.delete', 'axis': 'row', 'indices': [0, 2]},
                          {'op': 'table.split', 'cells': [[0, 2]]})
        self.assertEqual(item['merges'], [])
        self.assertEqual(tables.Grid(item).records[0, 1]['text'], '网络信号\n说明')
        self.assertNotIn((0, 2), tables.Grid(item).records)
        self.assertEqual(tables.Grid(item).records[1, 4]['text'], '检测通过')

    def test_rejected_styles_invalid_ranges_and_batch_rollback(self):
        prior = deepcopy(self.document)
        for operation in [
            {'op': 'table.update', 'style': {'line_width': True}},
            {'op': 'table.update', 'row_heights': [21, 20]},
            {'op': 'table.update', 'column_widths': [19.9, 80, 90, 100]},
            {'op': 'table.update', 'at': [99990, 99990]},
            {'op': 'table.cell', 'cells': [[True, 0]], 'text': '无效'},
            {'op': 'table.cell', 'cells': [[0, 1]], 'text': 'a\x00'},
            {'op': 'table.cell', 'cells': [[0, 0]], 'style': {'vertical': 'other'}},
            {'op': 'table.merge', 'range': [0, 1, 0, 1]},
            {'op': 'table.delete', 'axis': 'row', 'indices': [0, 1, 2]},
        ]:
            with self.subTest(operation=operation), self.assertRaises(ProjectError):
                self.apply({'op': 'table.update', 'at': [15, 15]}, operation)
            self.assertEqual(prior, self.document)
        self.apply({'op': 'table.merge', 'range': [0, 0, 1, 1]})
        with self.assertRaisesRegex(ProjectError, '完整单元格'):
            self.apply({'op': 'table.merge', 'range': [1, 1, 2, 3]})

    def test_formatted_paste_plain_paste_noncontiguous_and_clipping(self):
        item = self.apply({'op': 'table.merge', 'range': [0, 0, 0, 1]},
                          {'op': 'table.cell', 'cells': [[1, 0]], 'text': '输出'})
        clip = tables.cell_fragment(item, [(0, 0), (1, 0), (2, 3)])
        self.assertIn('调试接口', tables.fragment_text(clip))
        self.assertTrue(tables.fragment_text(clip).endswith('\t检测通过'))
        self.document = project.apply(self.document, [{'op': 'table.add', 'id': 'Target', 'at': [30, 400]},
                                                       {'op': 'table.merge', 'id': 'Target', 'range': [1, 0, 1, 1]}])
        paste = {'op': 'table.paste', 'id': 'Target', 'cell': [0, 0], 'fragment': clip}
        with self.assertRaisesRegex(ProjectError, '冲突'):
            project.apply(self.document, [paste])
        result = project.apply(self.document, [{**paste, 'text_only': True}])
        grid = tables.Grid(one_table(result, 'Target'))
        self.assertEqual(grid.merges, {(1, 0): (1, 0, 1, 1)})
        self.assertFalse(grid.style((0, 0))['bold'])
        self.assertEqual(grid.records[1, 0]['text'], '输出')
        result = project.apply(self.document, [{**paste, 'cell': [1, 1]}])
        grid = tables.Grid(one_table(result, 'Target'))
        self.assertEqual(grid.merges, {(1, 0): (1, 0, 1, 1)})
        self.assertTrue(grid.style((1, 1))['bold'])
        self.assertEqual(grid.records[2, 0]['text'], '输出')
        self.assertNotIn((2, 3), grid.records)
        data = tables.plain_fragment('"甲\n乙"\t输入\r\n输出\t测量')
        text, _ = tables.read_fragment(data)
        self.assertEqual(text[0, 0]['text'], '甲\n乙')
        self.assertEqual(text[1, 1]['text'], '测量')

    def test_geometry_selection_clipboard_and_existing_project_upgrade(self):
        item = one_table(self.document)
        edge = tables.resize_edge(item, 'column', 1, (30, 70))
        self.assertEqual(edge['column_widths'], [20, 130, 90, 100])
        self.assertEqual(tables.bounds(item), tables.bounds(edge))
        resized = tables.resize_corner(item, (True, True), (-320, -70), True)
        self.assertEqual(resized['column_widths'], [140, 160, 180, 200])
        self.assertEqual(tables.bounds(resized), (-320, -70, 360, 170))
        document = project.apply(self.document, [{'op': 'sheet.add', 'id': 'Notes', 'name': '接线说明'}])
        fragment = fragments.capture(document, 'schematic', [['table', 'Table1']], 'P1')
        updated = project.apply(document, [{'op': 'selection.paste', 'sheet': 'Notes', 'offset': [50, -20], 'fragment': fragment},
                                           {'op': 'selection.move', 'sheet': 'Notes', 'objects': [['table', 'Table1']], 'offset': [10, 10]},
                                           {'op': 'selection.align', 'sheet': 'Notes', 'mode': 'grid', 'grid': 50, 'objects': [['table', 'Table1']]}])
        self.assertEqual(one_table(updated, sheet=1), {**item, 'at': [100, 50]})
        previous = deepcopy(self.source)
        previous['format'] = 15
        for page in previous['schematic']['sheets']:
            del page['tables']
            del page['shorts']
        self.assertEqual(project.validate(project.migrate(previous)), self.source)

    def test_painter_preserves_merges_and_visible_border_styles(self):
        silk.ensure_gui()
        item = self.apply({'op': 'table.merge', 'range': [0, 0, 0, 1]},
                          {'op': 'table.cell', 'cells': [[2, 3]], 'style': {'borders': [], 'fill': '#e0eeff'}})
        raster = QImage(390, 200, QImage.Format.Format_ARGB32_Premultiplied)
        raster.fill(QColor('white'))
        painter = QPainter(raster)
        paint.draw_table(painter, item, 1)
        painter.end()
        self.assertEqual(raster.pixelColor(90, 53).name(), '#deebff')
        self.assertEqual(raster.pixelColor(90, 90).name(), '#3f5370')
        self.assertEqual(raster.pixelColor(359, 146).name(), '#e0eeff')
        self.assertEqual(raster.pixelColor(360, 146).name(), '#ffffff')

    def test_cli_schema_apply_inspect_copy_and_atomic_failure(self):
        def cli(*args, status=0):
            result = subprocess.run([sys.executable, '-m', 'gencircuit', *map(str, args)], encoding='utf-8',
                                    capture_output=True, check=False)
            self.assertEqual(result.returncode, status, (result.stdout, result.stderr))
            return json.loads(result.stdout if status == 0 else result.stderr)

        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'table.gcp'
            document, stamp = storage.save(target, self.document)
            schema = cli('schema')
            self.assertEqual(schema['format'], project.FORMAT)
            self.assertEqual(schema['schematic']['tables']['index_base'], 0)
            self.assertIn(15, schema['readable_project_formats'])
            command = Path(folder) / 'edit.json'
            command.write_text(json.dumps({'base_revision': document['revision'], 'ops': [
                {'op': 'table.merge', 'id': 'Table1', 'range': [0, 0, 0, 1]},
                {'op': 'table.cell', 'id': 'Table1', 'cells': [[0, 1]], 'text': '电源接口'},
            ]}), encoding='utf-8')
            cli('apply', target, '--ops', command)
            self.assertEqual(cli('sheets', target)['sheets'][0]['tables'], 1)
            cells = cli('copy-cells', target, '--table', 'Table1', '--range', '0', '0', '0', '1')
            self.assertEqual(cells['merges'], [[0, 0, 0, 1]])
            self.assertEqual(cells['cells'][0]['style']['fill'], '#deebff')
            self.assertEqual(cli('copy-cells', target, '--table', 'Table1', '--cell', '0', '1'), cells)
            clip = cli('copy', target, '--object', 'table:Table1')
            self.assertEqual(clip['root']['tables'][0]['cells'][0]['text'], '电源接口')
            outcome = cli('apply', target, '--ops', command, status=2)
            self.assertIn('revision', outcome['message'])
            after, new_stamp = storage.load(target)
            self.assertNotEqual(stamp, new_stamp)
            self.assertEqual(one_table(after)['merges'], [[0, 0, 0, 1]])
