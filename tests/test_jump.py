import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from gencircuit import jump, project, storage


def jump_board():
    example = Path(__file__).resolve().parents[1] / 'examples' / 'cross-page.json'
    return project.apply(project.blank('跳转演示'), json.loads(example.read_bytes())['ops'])


def objects(field, text, view='schematic'):
    return {'kind': 'object', 'view': view, 'field': field, 'text': text}


class JumpTests(unittest.TestCase):
    def test_components_search_both_editors_and_keep_page_order(self):
        document = jump_board()
        result = jump.report(document, objects('ref', 'tp?'))
        self.assertEqual(result['count'], 3)
        self.assertEqual([(row['sheet'], row['id'], row['at']) for row in result['rows']],
                         [('P1', 'TP1', [-60, 0]), ('P2', 'TP2', [60, 0]), ('P2', 'TP3', [145, 70])])
        for view in ('schematic', 'pcb'):
            named, = jump.report(document, objects('name', 'rx', view))['rows']
            self.assertEqual(named['id'], 'TP2')
            symbol = jump.report(document, objects('name', 'testpoint', view))
            self.assertEqual(symbol['count'], 3)
            footprint = document['pcb']['placements'][0]['footprint']
            self.assertEqual(jump.report(document, objects('footprint', footprint, view))['count'], 3)
        placed, = jump.report(document, objects('ref', 'TP3', 'pcb'))['rows']
        self.assertEqual((placed['sheet'], placed['at']), ('', [28, 22]))
        self.assertEqual(jump.report(document, objects('ref', 'missing'))['rows'], [])

    def test_network_anchors_on_each_page_without_recomputing_the_board(self):
        document = jump_board()
        result = jump.report(document, objects('net', 's*'))
        self.assertEqual([(row['sheet'], row['id'], row['at']) for row in result['rows']],
                         [('P1', 'SIG', [40, 50]), ('P2', 'SIG', [-40, 50])])
        with self.assertRaisesRegex(project.ProjectError, '不支持跳转筛选项'):
            jump.report(document, objects('net', 'sig', 'pcb'))

    def test_local_label_wildcard_preserves_literal_bus_brackets(self):
        document = project.apply(jump_board(), [{'op': 'label.add', 'sheet': 'P2', 'name': 'DATA[3]', 'anchor': [20, 70]}])
        target, = jump.report(document, objects('net', 'data[?]'))['rows']
        self.assertEqual((target['sheet'], target['id'], target['detail'], target['at']),
                         ('P2', 'N$P2/DATA[3]', 'DATA[3]', [20, 70]))

    def test_coordinates_use_editor_units_and_reject_invalid_arithmetic(self):
        document = jump_board()
        resolve = lambda **query: jump.report(document, {'kind': 'point', **query})['rows'][0]['at']
        self.assertEqual(resolve(at=['(100+50)/2', '-(3*8)']), [75, -24])
        self.assertEqual(resolve(view='pcb', unit='mil', at=['500+500', '-250']), [25.4, -6.35])
        self.assertEqual(resolve(view='pcb', unit='mm', at=[3, -6.25]), [3, -6.25])
        for value in ('1/0', '1//2', '2**3', 'nan', '(1+2', '1e999', '1e99*1e999', '()', 'abc', 100001, True, [], float('nan')):
            with self.subTest(value=value), self.assertRaises(project.ProjectError):
                resolve(at=[value, 0])
        with self.assertRaisesRegex(project.ProjectError, '单位'):
            resolve(unit='mm', at=[0, 0])

    def test_origin_sheet_and_query_validation(self):
        document = jump_board()
        self.assertEqual(jump.report(document, {'view': 'pcb', 'kind': 'origin'})['rows'][0]['at'], [0, 0])
        self.assertEqual(jump.report(document, {'kind': 'sheet', 'sheet': 'P2'})['rows'][0]['sheet_name'], '信号接收')
        for query in ({'view': 'pcb', 'kind': 'sheet', 'sheet': 'P2'}, {'kind': 'sheet', 'sheet': 'invalid'},
                      {'kind': 'point', 'at': [1]}, {'kind': 'origin', 'at': [1, 2]}, objects('ref', '  ')):
            with self.subTest(query=query), self.assertRaises(project.ProjectError):
                jump.report(document, query)

    def test_cli_resolves_without_changing_project_bytes(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'when.gcp'
            saved, _ = storage.save(target, jump_board())
            before = target.read_bytes()
            call = [sys.executable, '-m', 'gencircuit', 'jump', str(target), '--query', '-']
            result = subprocess.run(call, input=json.dumps(objects('net', 'SIG')).encode(), capture_output=True, check=True)
            report = json.loads(result.stdout)
            self.assertEqual((report['revision'], report['count']), (saved['revision'], 2))
            self.assertEqual(report['rows'][1]['at'], [-40, 50])
            invalid = subprocess.run(call, input=b'{"kind":"point","at":["1/0",0]}', capture_output=True)
            self.assertEqual(invalid.returncode, 2)
            self.assertEqual(target.read_bytes(), before)
