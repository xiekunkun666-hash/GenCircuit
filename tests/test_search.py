from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from gencircuit import project, schematic, search, storage
from gencircuit.demo import led_demo


def search_board():
    return project.apply(led_demo(), [
        {'op': 'sheet.add', 'id': 'IO', 'name': '接口'},
        {'op': 'part.add', 'sheet': 'IO', 'ref': 'R2', 'symbol': 'resistor', 'value': '330R', 'at': [-20, 0]},
        {'op': 'part.add', 'sheet': 'IO', 'ref': 'R3', 'symbol': 'resistor', 'value': '330R', 'at': [130, 80]},
        {'op': 'pcb.sync'},
    ])


def refs(value, **extra):
    return {'type': 'text', 'field': 'ref', 'kind': 'part', 'text': value, 'match': 'exact', **extra}


def substitute(query, replacement, **extra):
    return {'op': 'search.replace', 'query': query, 'replacement': replacement, **extra}


class FindTests(unittest.TestCase):
    def test_cross_page_scopes_pagination_and_refinement(self):
        document = project.apply(search_board(), [
            {'op': 'block.add', 'child': 'IO', 'at': [-160, 190]},
            {'op': 'sheet.add', 'id': 'Other'},
            {'op': 'part.add', 'sheet': 'Other', 'ref': 'R4', 'symbol': 'resistor', 'at': [0, 0]},
        ])
        query = refs('r?', match='wildcard')
        self.assertEqual(search.report(document, query)['count'], 1)
        hierarchy = search.report(document, {**query, 'sheet': 'IO', 'scope': 'hierarchy'})
        self.assertEqual([row['key'] for row in hierarchy['rows']],
                         [['P1', 'part', 'R1', 'ref'], ['IO', 'part', 'R2', 'ref'], ['IO', 'part', 'R3', 'ref']])
        page = search.report(document, {**query, 'scope': 'project'}, limit=1, offset=2)
        self.assertEqual((page['count'], page['replaceable'], page['offset'], page['limited']), (4, 4, 2, True))
        self.assertEqual(page['rows'][0]['object'], ['part', 'R3'])
        self.assertEqual(search.report(document, {**query, 'case_sensitive': True})['count'], 0)
        narrowed = {'type': 'text', 'text': '330r', 'match': 'exact', 'field': 'value', 'kinds': ['part', 'text'],
                    'scope': 'project', 'within': [['P1', 'part', 'R1'], ['IO', 'part', 'R3']]}
        result = search.report(document, narrowed)
        self.assertEqual([row['object'][1] for row in result['rows']], ['R1', 'R3'])

    def test_pin_and_placed_pad_search_select_their_owners(self):
        document = led_demo()
        query = {'type': 'text', 'kind': 'pin', 'text': 'VCC', 'field': 'net', 'match': 'exact',
                 'scope': 'selection', 'objects': [['part', 'R1']]}
        pin, = search.report(document, query)['rows']
        self.assertEqual((pin['object'], pin['selection'], pin['replaceable']), (['pin', 'R1.1'], ['part', 'R1'], False))
        query = {'type': 'similar', 'view': 'pcb', 'kind': 'pad', 'criteria': [
            {'field': 'net', 'match': 'eq', 'value': 'gnd'}, {'field': 'drill', 'match': 'ne', 'value': '0'},
        ]}
        pads = search.report(document, query)['rows']
        self.assertEqual({tuple(row['object']) for row in pads}, {('pad', 'J1.2'), ('pad', 'D1.1')})
        self.assertEqual({tuple(row['selection']) for row in pads}, {('placement', 'J1'), ('placement', 'D1')})

    def test_expression_matches_unicode_and_rejects_invalid_or_expensive_patterns(self):
        document = project.apply(led_demo(), [{'op': 'text.add', 'at': [0, 130], 'text': '电🟦压 120mV / 3mV'}])
        query = {'type': 'text', 'kind': 'text', 'field': 'text', 'text': r'\d+mV', 'match': 'regex'}
        self.assertEqual(search.report(document, query)['count'], 1)
        updated = project.apply(document, [substitute(query, '测量')])
        self.assertEqual(updated['schematic']['sheets'][0]['texts'][0]['text'], '电🟦压 测量 / 测量')
        with self.assertRaisesRegex(project.ProjectError, '表达式无效'):
            search.report(document, {**query, 'text': '['})
        pattern = search.text_pattern('(A+)+B', 'regex', True)
        with self.assertRaisesRegex(project.ProjectError, '匹配步骤太多'):
            pattern.search('A' * 100 + 'C B')

    def test_rename_ref_preserves_anchors_and_unnamed_copper_nets(self):
        document = project.apply(led_demo(), [
            {'op': 'label.remove', 'id': 'L2'}, {'op': 'pcb.sync'},
            {'op': 'via.add', 'net': 'N$D1.2', 'at': [27, 11.73]},
            {'op': 'pour.add', 'net': 'N$D1.2', 'layer': 'B.Cu', 'shape': {'type': 'rect', 'bounds': [25, 10, 31, 16]}},
            {'op': 'netclass.add', 'name': 'LED drive', 'nets': ['N$D1.2']},
            {'op': 'part.add', 'ref': 'TP1', 'symbol': 'testpoint', 'at': [0, 180]},
            {'op': 'noconnect.set', 'ref': 'TP1', 'pin': '1', 'enabled': True},
            {'op': 'pcb.sync'},
        ])
        updated = project.apply(document, [substitute(refs('D1'), 'Z1'), substitute(refs('TP1'), 'TP2')])
        sheet = updated['schematic']['sheets'][0]
        layout = updated['pcb']
        self.assertEqual(sheet['wires'][1]['points'][-1], {'pin': ['Z1', '2']})
        self.assertEqual(sheet['no_connects'], [{'ref': 'TP2', 'pin': '1'}])
        self.assertEqual(layout['nets'], schematic.analyze(updated['schematic'])[0])
        self.assertIn({'name': 'N$R1.2', 'pins': [['R1', '2'], ['Z1', '2']]}, layout['nets'])
        self.assertEqual(layout['tracks'][1], {**document['pcb']['tracks'][1], 'net': 'N$R1.2'})
        self.assertEqual(layout['vias'][0], {**document['pcb']['vias'][0], 'net': 'N$R1.2'})
        self.assertEqual(layout['pours'][0], {**document['pcb']['pours'][0], 'net': 'N$R1.2'})
        self.assertEqual(layout['net_classes'][0]['nets'], ['N$R1.2'])
        self.assertEqual(project.check(updated, 'all'), {'schematic': [], 'pcb': []})

        orphaned = deepcopy(document)
        orphaned['pcb']['tracks'].append({**document['pcb']['tracks'][1], 'id': 'Orphan', 'net': 'N$R1.2'})
        with self.assertRaisesRegex(project.ProjectError, '旧铜对象'):
            project.apply(orphaned, [substitute(refs('D1'), 'Z1')])

    def test_collision_rolls_back_and_target_must_be_a_match(self):
        document = search_board()
        before = deepcopy(document)
        with self.assertRaisesRegex(project.ProjectError, '位号不能重复'):
            project.apply(document, [substitute(refs('r*', match='wildcard', scope='project'), 'R10')])
        self.assertEqual(document, before)
        with self.assertRaisesRegex(project.ProjectError, '不能替换或已不匹配'):
            project.apply(document, [substitute(refs('R1'), 'R7', target=['P1', 'part', 'D1', 'ref'])])
        updated = project.apply(document, [substitute(refs('r*', match='wildcard', scope='project'), 'R10',
                                                      target=['IO', 'part', 'R2', 'ref'])])
        self.assertEqual([part['ref'] for part in schematic.all_parts(updated['schematic'])], ['J1', 'R1', 'D1', 'R10', 'R3'])

    def test_renamed_label_retains_named_copper_after_board_update(self):
        document = project.apply(led_demo(), [{'op': 'netclass.add', 'name': 'Power', 'nets': ['VCC']}])
        query = {'type': 'text', 'kind': 'label', 'field': 'name', 'match': 'exact', 'text': 'VCC'}
        changed = project.apply(document, [substitute(query, 'VDD')])
        self.assertEqual(changed['pcb'], document['pcb'])
        self.assertIn('VDD', [net['name'] for net in schematic.analyze(changed['schematic'])[0]])
        synced = project.apply(changed, [{'op': 'pcb.sync'}])
        self.assertEqual(synced['pcb']['tracks'][0], {**document['pcb']['tracks'][0], 'net': 'VDD'})
        self.assertEqual(synced['pcb']['net_classes'][0]['nets'], ['VDD'])
        self.assertEqual(project.check(synced, 'all'), {'schematic': [], 'pcb': []})

    def test_batch_edit_validates_all_objects_before_returning(self):
        document = led_demo()
        operation = {'op': 'selection.properties', 'view': 'pcb', 'objects': [['track', 'T1'], ['track', 'T2']],
                     'fields': {'width': 0.62}}
        edited = project.apply(document, [operation])
        self.assertEqual([track['width'] for track in edited['pcb']['tracks']], [0.62, 0.62, 0.5])
        for invalid in ({**operation, 'fields': {'layer': 'In1.Cu', 'width': 0.8}},
                        {**operation, 'objects': [['track', 'T1'], ['placement', 'R1']]}):
            with self.subTest(invalid=invalid), self.assertRaises(project.ProjectError):
                project.apply(edited, [invalid])
            self.assertEqual([track['width'] for track in edited['pcb']['tracks']], [0.62, 0.62, 0.5])

    def test_cli_paginated_find_pipe_and_revision_checked_batch(self):
        def cli(*args, payload=None, code=0):
            result = subprocess.run([sys.executable, '-m', 'gencircuit', *map(str, args)], input=payload, encoding='utf-8',
                                    capture_output=True, timeout=20)
            self.assertEqual(result.returncode, code, result.stderr)
            return json.loads(result.stdout) if code == 0 else result.stderr

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'query.gcp'
            params = Path(folder) / 'query.json'
            sample, _ = storage.save(path, search_board())
            query = refs(r'^R\d+$', match='regex', scope='project')
            params.write_text(json.dumps(query), encoding='utf-8-sig')
            result = cli('find', path, '--query', params, '--limit', 1, '--offset', 1)
            self.assertEqual((result['revision'], result['count'], result['rows'][0]['key']), (sample['revision'], 3, ['IO', 'part', 'R2', 'ref']))
            edited = cli('apply', path, '--ops', '-', payload=json.dumps({'base_revision': result['revision'],
                         'ops': [substitute(query, 'R20', target=result['rows'][0]['key'])]}))
            self.assertEqual(edited['revision'], sample['revision'] + 1)
            text = json.dumps(refs('R20', scope='project'))
            self.assertEqual(cli('find', path, '--query', '-', payload=text)['count'], 1)
            self.assertEqual(json.loads(cli('find', path, '--query', '-', '--offset', -1, payload=text, code=2))['error'], 'invalid_request')
            self.assertEqual(cli('check', path, '--view', 'pcb')['issues']['pcb'], [])
            schema = cli('schema')['search']
            self.assertIn('regex', schema['text_matches'])
            self.assertIn('within', schema['query_fields'])
