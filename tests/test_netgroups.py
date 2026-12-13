from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from gencircuit import board, cli, exchange, library, netgroups, project, reuse, storage
from tests.test_reuse import source_board


EXAMPLE = Path(__file__).resolve().parents[1] / 'examples' / 'network-rules.json'
SIGNAL_CLASS = {'id': 'Class1', 'name': '信号规则', 'nets': ['DATA_P', 'DATA_N'], 'track_width': 0.36,
                'clearance': 0.42, 'via_diameter': 0.8, 'via_drill': 0.35}
SIGNAL_LENGTHS = {'id': 'Length1', 'name': '数据线等长', 'nets': ['DATA_P', 'DATA_N'], 'max_delta': 0.15}


def example():
    return project.apply(project.blank(), json.loads(EXAMPLE.read_bytes())['ops'])


def prepared():
    operations = []
    for op in json.loads(EXAMPLE.read_bytes())['ops']:
        if op['op'] in ('schematic.pcb_widths', 'netclass.set', 'lengthgroup.set'):
            continue
        op.pop('pcb_side', None)
        op.pop('include_rules', None)
        if op['op'] == 'pcb.place' and op['ref'] in ('J2', 'J4'):
            op['side'] = 'bottom'
        operations.append(op)
    return project.apply(project.blank(), operations)


def groups(kind, rows, view='schematic'):
    return {'op': kind + '.set', 'view': view, 'groups': rows}


def preview(document, include_rules=True):
    return exchange.Transfer(document, 'pcb', include_rules=include_rules).report()


def choose(report, *kinds):
    return {'op': 'sync.apply', 'target': 'pcb', 'preview': report['preview'], 'include_rules': report['include_rules'],
            'changes': [row['id'] for row in report['rows'] if row['allowed'] and (not kinds or row['kind'] in kinds)]}


class NetworkGroupTests(unittest.TestCase):
    def test_batch_sync_independent_rows_change_rules_not_existing_copper(self):
        base = prepared()
        staged = project.apply(base, [groups('netclass', [SIGNAL_CLASS]), groups('lengthgroup', [SIGNAL_LENGTHS]),
                                     {'op': 'part.update', 'ref': 'J2', 'pcb_side': 'top'}])
        self.assertEqual(staged['pcb'], base['pcb'])
        self.assertEqual([row['kind'] for row in preview(staged, False)['rows']], ['side'])
        report = preview(staged)
        self.assertEqual({row['kind'] for row in report['rows']}, {'side', 'diffpair', 'netclass', 'lengthgroup'})
        self.assertTrue(all(row['allowed'] for row in report['rows']))
        applied = project.apply(staged, [choose(report, 'netclass', 'lengthgroup')])
        layout = applied['pcb']
        self.assertEqual(layout['tracks'], base['pcb']['tracks'])
        self.assertEqual(layout['placements'], base['pcb']['placements'])
        self.assertEqual(layout['net_classes'][0], base['pcb']['net_classes'][0])
        self.assertEqual(layout['net_classes'][1]['source'], 'schematic')
        self.assertEqual(board.CopperRules(layout).route_width('DATA_P'), 0.36)
        self.assertEqual(board.CopperRules(layout).clearance('DATA_N', 'GND'), 0.42)
        self.assertEqual(board.CopperRules(layout).via_size('DATA_N'), {'diameter': 0.8, 'drill': 0.35})
        with self.assertRaisesRegex(project.ProjectError, '重新预览'):
            project.apply(applied, [choose(report, 'side')])
        side = project.apply(applied, [choose(preview(applied, False))])
        before = project.find(layout['placements'], 'ref', 'J2')
        self.assertEqual(project.find(side['pcb']['placements'], 'ref', 'J2'), {**before, 'side': 'top'})
        self.assertEqual(side['pcb']['tracks'], layout['tracks'])
        self.assertIn('unrouted', {issue['code'] for issue in project.check(side, 'pcb')['pcb']})

    def test_rename_and_transfer_keep_group_identity_and_unrelated_rules(self):
        base = example()
        renamed = project.apply(base, [{'op': 'label.update', 'id': 'PositiveNet', 'name': 'CLK_P'}])
        expected = ['CLK_P', 'DATA_N']
        self.assertEqual(renamed['schematic']['net_classes'][0]['nets'], expected)
        self.assertEqual(renamed['schematic']['length_groups'][0]['nets'], expected)
        report = preview(renamed)
        with self.assertRaisesRegex(project.ProjectError, '同时勾选.*网络变更'):
            project.apply(renamed, [choose(report, 'netclass')])
        updated = project.apply(renamed, [choose(report)])
        self.assertEqual(updated['pcb']['net_classes'][1]['id'], base['pcb']['net_classes'][0]['id'])
        self.assertEqual(updated['pcb']['length_groups'][0]['nets'], expected)
        self.assertEqual(project.find(updated['pcb']['tracks'], 'id', 'TopP')['net'], 'CLK_P')
        self.assertEqual(preview(updated)['rows'], [])
        removed = project.apply(updated, [{'op': 'label.remove', 'id': 'NegativeNet'}, {'op': 'wire.remove', 'id': 'Negative'}])
        self.assertEqual(netgroups.report(removed['schematic'], {'CLK_P', 'GND'})['length_groups'][0]['missing'], ['DATA_N'])
        trimmed = project.apply(removed, [{'op': 'pcb.sync', 'include_rules': True}])
        self.assertEqual(trimmed['pcb']['length_groups'][0]['nets'], ['CLK_P'])
        self.assertTrue(any('DATA_N' in row['reason'] for row in preview(trimmed)['rows'] if row['kind'] == 'lengthgroup'))
        self.assertEqual(next(group for group in trimmed['pcb']['net_classes'] if not group.get('source')), base['pcb']['net_classes'][1])

    def test_manual_conflicts_and_member_moves_remain_atomic(self):
        base = project.apply(prepared(), [{'op': 'netclass.add', 'id': 'ManualData', 'name': '板上数据线', 'nets': ['DATA_P']},
                                          groups('netclass', [SIGNAL_CLASS]), groups('lengthgroup', [SIGNAL_LENGTHS])])
        report = preview(base)
        row = next(row for row in report['rows'] if row['kind'] == 'netclass')
        self.assertFalse(row['allowed'])
        self.assertIn('板上数据线', row['reason'])
        partial = project.apply(base, [choose(report)])
        self.assertEqual(partial['pcb']['net_classes'], base['pcb']['net_classes'])
        self.assertEqual(partial['pcb']['length_groups'][0]['nets'], ['DATA_N', 'DATA_P'])
        pending = project.apply(partial, [groups('lengthgroup', [{**SIGNAL_LENGTHS, 'id': 'Delay', 'name': '时序'}])])
        report = preview(pending)
        moved = [row for row in report['rows'] if row['kind'] == 'lengthgroup']
        self.assertEqual(len(moved), 2)
        only_add = {**choose(report, 'lengthgroup'), 'changes': [row['id'] for row in moved if row['after']]}
        with self.assertRaisesRegex(project.ProjectError, '只能加入一个等长网络组'):
            project.apply(pending, [only_add])
        self.assertEqual(project.apply(pending, [choose(report, 'lengthgroup')])['pcb']['length_groups'][0]['name'], '时序')
        readonly = partial['pcb']['length_groups'][0]
        with self.assertRaisesRegex(project.ProjectError, '未知字段.*source'):
            project.apply(partial, [groups('lengthgroup', [readonly], 'pcb')])

    def test_local_net_membership_and_validation(self):
        base = project.apply(project.blank(), [{'op': 'pcb.net.add', 'name': 'Local'}, {'op': 'pcb.net.add', 'name': 'Other'},
                                             groups('lengthgroup', [{**SIGNAL_LENGTHS, 'nets': ['Local', 'Other']}], 'pcb')])
        with self.assertRaisesRegex(project.ProjectError, '仍在使用'):
            project.apply(base, [{'op': 'pcb.net.remove', 'name': 'Local'}])
        renamed = project.apply(base, [{'op': 'pcb.net.rename', 'name': 'Local', 'new_name': 'Changed'}])
        self.assertEqual(renamed['pcb']['length_groups'][0]['nets'], ['Changed', 'Other'])
        invalid = [({**SIGNAL_LENGTHS, 'nets': ['Local', 'Local']}, '不能重复'),
                   ({**SIGNAL_LENGTHS, 'nets': ['Unknown']}, '找不到网络'),
                   ({**SIGNAL_LENGTHS, 'nets': [], 'max_delta': -0.1}, '长度差')]
        for row, reason in invalid:
            with self.subTest(reason=reason), self.assertRaisesRegex(project.ProjectError, reason):
                project.apply(base, [groups('lengthgroup', [row], 'pcb')])
        with self.assertRaisesRegex(project.ProjectError, '找不到网络'):
            project.apply(base, [groups('netclass', [SIGNAL_CLASS])])
        with self.assertRaisesRegex(project.ProjectError, '过孔外径必须大于孔径'):
            project.apply(example(), [groups('netclass', [{**SIGNAL_CLASS, 'via_diameter': 0.35}])])

    def test_width_limit_conflicts_are_listed_and_leave_other_rules_syncable(self):
        base = example()
        narrow = {'op': 'schematic.pcb_widths', 'widths': {'track_width': 0.17, 'route_width': 0.25, 'max_track_width': 0.4}}
        staged = project.apply(base, [narrow, groups('lengthgroup', [{**SIGNAL_LENGTHS, 'max_delta': 0.18}])])
        report = preview(staged)
        width = next(row for row in report['rows'] if row['kind'] == 'width')
        self.assertFalse(width['allowed'])
        self.assertIn('板上地线', width['reason'])
        partial = project.apply(staged, [choose(report)])
        self.assertEqual(partial['pcb']['rules']['max_track_width'], 0.7)
        self.assertEqual(partial['pcb']['length_groups'][0]['max_delta'], 0.18)
        widened = project.apply(partial, [{'op': 'netclass.remove', 'id': 'BoardGround'},
                                         {'op': 'pcb.rules', 'rules': {'max_track_width': 0.6}},
                                         {'op': 'schematic.pcb_widths', 'widths': {'track_width': 0.17, 'route_width': 0.25, 'max_track_width': 1}},
                                         groups('netclass', [{**SIGNAL_CLASS, 'track_width': 0.8}])])
        report = preview(widened)
        with self.assertRaisesRegex(project.ProjectError, '最小线宽大于 PCB 最大线宽'):
            project.apply(widened, [choose(report, 'netclass')])
        self.assertEqual(project.apply(widened, [choose(report)])['pcb']['net_classes'][0]['track_width'], 0.8)

    def test_drc_class_spacing_width_and_length_only_on_connected_nets(self):
        base = example()
        self.assertEqual(project.check(base, 'all'), {'schematic': [], 'pcb': []})
        pcb = base['pcb']
        self.assertEqual({item['width'] for item in pcb['tracks']}, {0.36})
        self.assertEqual({(item['diameter'], item['drill']) for item in pcb['vias']}, {(0.8, 0.35)})
        drifted = project.apply(base, [{'op': 'track.update', 'id': 'TopP', 'width': 0.28,
                                       'points': [[8, 10], [12, 7], [16, 10], [32, 10]]},
                                      {'op': 'pcb.net.add', 'name': 'Other'},
                                      {'op': 'track.add', 'id': 'CloseTrace', 'layer': 'F.Cu', 'net': 'Other',
                                       'width': 0.2, 'points': [[20, 10.57], [27, 10.57]]}])
        findings = project.check(drifted, 'pcb')['pcb']
        self.assertEqual({item['code'] for item in findings}, {'track-width', 'clearance', 'length-group-delta'})
        length = next(item for item in findings if item['code'] == 'length-group-delta')
        self.assertEqual(length['object'], ['track', 'TopP'])
        self.assertIn('2.000 mm', length['message'])
        cut = project.apply(drifted, [{'op': 'track.remove', 'id': 'BottomN'}])
        issues, airwires = board.analyze(cut['pcb'], catalog=library.Catalog(cut['library']))
        self.assertTrue(airwires)
        self.assertEqual({item['code'] for item in issues}, {'track-width', 'clearance', 'unrouted'})

    def test_component_preferences_route_new_footprint_and_can_be_cleared(self):
        base = example()
        footprint = board.pad_positions(base['pcb'], catalog=library.Catalog(base['library']))
        self.assertEqual(footprint['J2', '1'][0], (42, 10))
        self.assertEqual(footprint['J2', '1'][1].layers, ('B.Cu',))
        ops = [{'op': 'selection.properties', 'view': 'schematic', 'objects': [['part', 'J2'], ['part', 'J4']],
                'fields': {'pcb_side': None}}]
        cleared = project.apply(base, ops)
        self.assertTrue(all('pcb_side' not in item for item in cleared['schematic']['sheets'][0]['parts']))
        self.assertEqual(project.apply(cleared, [{'op': 'pcb.sync'}])['pcb'], base['pcb'])
        with self.assertRaisesRegex(project.ProjectError, '面别'):
            project.apply(cleared, [{'op': 'part.update', 'ref': 'J2', 'pcb_side': 'left'}])

    def test_format_20_embedded_module_and_cli_round_trip(self):
        module = reuse.capture(source_board(), 'P1', with_pcb=True)
        old_module = deepcopy(module)
        old_module['project']['format'] = 20
        host = project.apply(project.blank(), [{'op': 'module.place', 'module': old_module, 'at': [20, 0]}])
        old_host = {**host, 'format': 20}
        parser = cli.parser()
        with TemporaryDirectory() as folder:
            legacy, path = (Path(folder) / name for name in ('old.gcp', 'sample.gcp'))
            legacy.write_text(json.dumps(old_host, ensure_ascii=False), encoding='utf-8')
            loaded, _ = storage.load(legacy)
            self.assertEqual(loaded, host)
            self.assertEqual(reuse.layouts(loaded)[0]['tracks'], 3)
            saved, _ = storage.save(path, example())
            pcb, status = cli.execute(parser.parse_args(('netgroups', str(path))))
            self.assertEqual((status, pcb['revision']), (0, saved['revision']))
            self.assertEqual(pcb['length_groups'][0]['lengths_mm'], {'DATA_N': 34, 'DATA_P': 34})
            self.assertEqual(pcb['length_groups'][0]['delta_mm'], 0)
            diagram, _ = cli.execute(parser.parse_args(('netgroups', str(path), '--view', 'schematic')))
            self.assertEqual(diagram['net_classes'][0]['missing'], [])
            self.assertNotIn('source', diagram['net_classes'][0])
            schema, _ = cli.execute(parser.parse_args(('schema',)))
            self.assertIn('lengthgroup.set', schema['operations'])
            self.assertIn('pcb_side', schema['operations']['part.update']['optional'])


if __name__ == '__main__':
    unittest.main()
