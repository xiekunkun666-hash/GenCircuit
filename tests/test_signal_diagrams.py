from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PySide6.QtCore import QPointF

from gencircuit import fragments, jump, paint, paper, project, schematic, schematic_graphics as graphics, search, silk, storage


def source():
    return project.apply(project.blank('控制板'), [
        {'op': 'sheet.add', 'id': 'IO', 'name': '输入输出'},
        {'op': 'graphic.add', 'id': 'PathToIO', 'type': 'rect', 'points': [[0, 0], [120, 60]],
         'caption': {'text': '输入整形\r\n信号路径', 'size': 17, 'bold': True}, 'fill': '#e3efff',
         'corner_radius': 12, 'rotation': 90, 'link': 'sheet:IO'},
        {'op': 'graphic.add', 'id': 'Board', 'sheet': 'IO', 'type': 'circle', 'points': [[60, 35], [60, 67]],
         'caption': {'text': 'PCB'}, 'link': 'pcb'},
        {'op': 'graphic.add', 'id': 'Top', 'sheet': 'IO', 'type': 'ellipse', 'points': [[0, 80], [120, 125]],
         'caption': {'text': '返回'}, 'link': 'schematic'},
    ])


class SignalDiagramTests(unittest.TestCase):
    def test_model_rotation_style_links_and_no_electrical_changes(self):
        document = source()
        item = document['schematic']['sheets'][0]['graphics'][0]
        self.assertEqual(graphics.frame(item), (30, -30, 90, 90))
        self.assertEqual(item['caption']['text'], '输入整形\n信号路径')
        self.assertEqual(item['caption']['font'], 'Arial')
        self.assertEqual(item['caption']['color'], '#1b2b45')
        self.assertEqual(schematic.analyze(document['schematic'])[:2], ([], []))
        updated = project.apply(document, [{'op': 'sheet.update', 'id': 'IO', 'name': '接口板'},
                                           {'op': 'graphic.update', 'id': 'PathToIO', 'rotation': 0, 'corner_radius': 0}])
        record = updated['schematic']['sheets'][0]['graphics'][0]
        self.assertEqual(record['link'], 'sheet:IO')
        self.assertNotIn('rotation', record)
        self.assertNotIn('corner_radius', record)
        removed = project.apply(updated, [{'op': 'sheet.remove', 'id': 'IO'}])
        shape = removed['schematic']['sheets'][0]['graphics'][0]
        self.assertNotIn('link', shape)
        self.assertEqual(shape['caption'], item['caption'])
        cleared = project.apply(document, [{'op': 'graphic.update', 'id': 'PathToIO', 'link': None, 'caption': None}])
        shape = cleared['schematic']['sheets'][0]['graphics'][0]
        self.assertNotIn('caption', shape)
        self.assertNotIn('link', shape)

    def test_rejects_bad_shapes_style_and_dangling_links(self):
        document = source()
        for fields in ({'link': 'https://example.com'}, {'link': 'sheet:Missing'}, {'rotation': 180}, {'corner_radius': -2},
                       {'caption': {'text': 'a\x01b'}}, {'caption': {'text': 'a' * 501}},
                       {'caption': {'text': '', 'size': 0}}, {'caption': {'text': '', 'italic': 1}}):
            with self.subTest(fields=fields), self.assertRaises(project.ProjectError):
                project.apply(document, [{'op': 'graphic.update', 'id': 'PathToIO', **fields}])
        with self.assertRaisesRegex(project.ProjectError, '信号框图'):
            project.apply(document, [{'op': 'graphic.add', 'type': 'polyline', 'points': [[0, 0], [5, 5]], 'link': 'pcb'}])

    def test_association_query_resolves_page_board_and_main_schematic(self):
        document = source()
        for sheet, identity, expected in (('P1', 'PathToIO', 'sheet:IO'), ('IO', 'Board', 'pcb'), ('IO', 'Top', 'sheet:P1')):
            query = {'kind': 'association', 'sheet': sheet, 'id': identity}
            result = jump.report(document, query)
            self.assertEqual(result['count'], 1)
            self.assertEqual(result['rows'][0]['document'], expected)
        cleared = project.apply(document, [{'op': 'sheet.remove', 'id': 'IO'}])
        self.assertEqual(jump.report(cleared, {'kind': 'association', 'sheet': 'P1', 'id': 'PathToIO'})['count'], 0)

    def test_copies_signal_style_and_remaps_links_inside_copied_modules(self):
        document = project.apply(source(), [
            {'op': 'sheet.add', 'id': 'Module', 'name': '采样模块'},
            {'op': 'block.add', 'child': 'Module', 'at': [0, 0]},
            {'op': 'block.add', 'sheet': 'Module', 'child': 'IO', 'at': [110, 0]},
            {'op': 'graphic.add', 'id': 'Scope', 'sheet': 'Module', 'type': 'ellipse', 'points': [[0, 25], [100, 85]],
             'caption': {'text': '外部接口'}, 'link': 'sheet:IO'},
            {'op': 'graphic.update', 'sheet': 'IO', 'id': 'Top', 'link': 'sheet:Module'},
        ])
        fragment = fragments.capture(document, 'schematic', [['block', 'Block1'], ['graphic', 'PathToIO']], 'P1')
        pasted = project.apply(project.blank(), [{'op': 'selection.paste', 'fragment': fragment, 'offset': [80, 10]}])
        root, child, grandchild = pasted['schematic']['sheets']
        self.assertEqual(root['graphics'][0]['link'], f'sheet:{grandchild["id"]}')
        self.assertEqual(child['graphics'][0]['link'], f'sheet:{grandchild["id"]}')
        self.assertEqual(grandchild['graphics'][1]['link'], f'sheet:{child["id"]}')
        self.assertEqual(grandchild['graphics'][0]['link'], 'pcb')
        self.assertEqual(root['graphics'][0]['points'], [[80, 10], [200, 70]])
        shape_only = fragments.capture(document, 'schematic', [['graphic', 'PathToIO']])
        copied = project.apply(document, [{'op': 'selection.paste', 'fragment': shape_only, 'sheet': 'Module', 'offset': [-10, 0]}])
        self.assertEqual(copied['schematic']['sheets'][2]['graphics'][-1]['link'], 'sheet:IO')
        imported = project.apply(project.blank(), [{'op': 'selection.paste', 'fragment': shape_only, 'offset': [0, 0]}])
        self.assertNotIn('link', imported['schematic']['sheets'][0]['graphics'][0])

    def test_chinese_caption_search_and_image_pdf_use_same_frame(self):
        silk.ensure_gui()
        document = source()
        query = {'type': 'text', 'scope': 'project', 'kinds': ['graphic'], 'text': '整形'}
        self.assertEqual(search.report(document, query)['count'], 1)
        replaced = project.apply(document, [{'op': 'search.replace', 'query': query, 'replacement': '滤波'}])
        item = replaced['schematic']['sheets'][0]['graphics'][0]
        self.assertEqual(item['caption']['text'], '输入滤波\n信号路径')
        self.assertTrue(item['caption']['bold'])
        self.assertEqual(item['link'], 'sheet:IO')
        outline = paint.schematic_graphic_path(item)
        self.assertTrue(outline.contains(QPointF(60, 30)))
        self.assertFalse(outline.contains(QPointF(30.5, -29.5)))
        self.assertEqual(len(paint.graphic_handles(document['schematic']['sheets'][1]['graphics'][0])), 4)
        transparent = paper.graphic_image(item)
        white = paper.graphic_image(item, False)
        self.assertFalse(transparent.isNull())
        self.assertEqual(transparent.pixelColor(0, 0).alpha(), 0)
        self.assertEqual(white.pixelColor(0, 0).name(), '#ffffff')
        self.assertGreater(transparent.pixelColor(transparent.width() // 2, transparent.height() // 2).alpha(), 240)
        with TemporaryDirectory() as folder:
            path = Path(folder) / '图页.gcp'
            saved, _ = storage.save(path, replaced)
            self.assertEqual(storage.load(path)[0], saved)
            pdf = path.with_suffix('.pdf')
            paper.write_schematic_pdf(saved, pdf)
            self.assertTrue(pdf.read_bytes().startswith(b'%PDF'))
            self.assertGreater(pdf.stat().st_size, 4000)
