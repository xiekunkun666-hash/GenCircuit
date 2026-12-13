from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from gencircuit import board, exchange, fragments, network_marks, project, schematic, storage
from gencircuit.cli import execute, parser
from tests.test_wire_markers import crossing_wires, pin, separated_nets


EXAMPLE = Path(__file__).resolve().parents[1] / 'examples' / 'schematic-networks.json'
BRIDGE = {'op': 'wire.add', 'id': 'Bridge', 'points': [[-20, 0], [20, 0]]}


def analyze(document):
    data, objects = {}, {}
    nets, issues, junctions = schematic.analyze(document['schematic'], objects, wire_data=data)
    return {'nets': nets, 'issues': issues, 'junctions': junctions, 'objects': objects, **data}


def example():
    return project.apply(project.blank(), json.loads(EXAMPLE.read_text(encoding='utf-8'))['ops'])


class NetworkingTests(unittest.TestCase):
    def test_power_crosses_pages_even_with_local_labels_and_keeps_anchors(self):
        original = project.apply(project.blank(), [
            {'op': 'schematic.settings', 'global_labels': False},
            {'op': 'sheet.add', 'id': 'Input'},
            {'op': 'part.add', 'symbol': 'testpoint', 'at': [20, 10]},
            {'op': 'part.add', 'sheet': 'Input', 'symbol': 'testpoint', 'at': [-30, 10]},
            {'op': 'power.add', 'anchor': pin(1), 'style': 'gnd'},
            {'op': 'power.add', 'sheet': 'Input', 'anchor': pin(2), 'style': 'gnd', 'rotation': 90},
            {'op': 'pcb.sync'},
        ])
        self.assertEqual(analyze(original)['nets'], [{'name': 'GND', 'pins': [['TP1', '1'], ['TP2', '1']]}])
        self.assertFalse(analyze(original)['issues'])
        changed = project.apply(original, [{'op': 'part.update', 'ref': 'TP1', 'at': [50, 10]},
                                           {'op': 'designator.rename', 'ref': 'TP1', 'new_ref': 'TP50'}])
        section = changed['schematic']['sheets'][0]
        self.assertEqual(section['power_flags'][0]['anchor'], pin(50))
        fragment = fragments.capture(changed, 'schematic', [['power', 'Power1']], 'P1')
        self.assertEqual(fragment['root']['power_flags'][0]['anchor'], [50, 30])
        legacy_clip = {**fragment, 'root': {key: value for key, value in fragment['root'].items() if key != 'diff_markers'}}
        pasted = project.apply(changed, [{'op': 'selection.paste', 'sheet': 'Input', 'fragment': legacy_clip, 'offset': [0, 20]}])
        self.assertEqual(pasted['schematic']['sheets'][1]['power_flags'][1]['anchor'], [50, 50])
        self.assertIn('power-unconnected', {issue['code'] for issue in analyze(pasted)['issues']})
        for bad_style in ('other', [], None):
            with self.assertRaises(project.ProjectError):
                project.apply(original, [{'op': 'power.add', 'anchor': [0, 0], 'style': bad_style}])

    def test_strict_and_flexible_multi_network_and_safe_copper_rename(self):
        routed = project.apply(separated_nets(), [
            {'op': 'pcb.sync'},
            {'op': 'track.add', 'id': 'LegacyReturn', 'net': 'VSS', 'layer': 'F.Cu', 'points': [[10, 16], [24, 16]]},
            {'op': 'via.add', 'net': 'VSS', 'at': [24, 16]},
            BRIDGE,
        ])
        details = analyze(routed)
        self.assertEqual(details['wire_names']['P1']['Bridge'], ['DGND', 'VSS'])
        self.assertEqual(details['conflicts'][0]['allowed'], ['DGND', 'VSS'])
        self.assertEqual({item['code'] for item in details['issues']}, {'label-conflict'})
        self.assertTrue(exchange.Transfer(routed, 'pcb').report()['blocked'])
        flexible = project.apply(routed, [{'op': 'schematic.settings', 'wire_mode': 'flexible'}])
        self.assertEqual(analyze(flexible)['aliases'], {'VSS': 'DGND'})
        self.assertFalse(analyze(flexible)['issues'])
        self.assertEqual(analyze(flexible)['wire_names']['P1']['Left'], ['DGND', 'VSS'])
        explicit = project.apply(routed, [{'op': 'network.merge', 'kind': 'label', 'id': 'L1', 'name': 'DGND'}])
        self.assertEqual(analyze(explicit)['aliases'], {'VSS': 'DGND'})
        self.assertEqual(analyze(explicit)['wire_names']['P1']['Left'], ['DGND'])
        self.assertEqual(analyze(explicit)['nets'][0]['pins'], [[f'TP{index}', '1'] for index in range(1, 6)])
        self.assertEqual(explicit['schematic']['sheets'][1]['labels'][0]['name'], 'DGND')
        for document in (flexible, explicit):
            report = exchange.Transfer(document, 'pcb').report()
            partial = project.apply(document, [{'op': 'sync.apply', 'target': 'pcb', 'preview': report['preview'],
                                               'changes': [report['rows'][0]['id']]}])
            self.assertEqual(partial['pcb']['tracks'], routed['pcb']['tracks'])
            synced = project.apply(document, [{'op': 'pcb.sync'}])
            self.assertEqual(synced['pcb']['tracks'][0], {**routed['pcb']['tracks'][0], 'net': 'DGND'})
            self.assertEqual(synced['pcb']['vias'][0], {**routed['pcb']['vias'][0], 'net': 'DGND'})
            self.assertEqual(synced['pcb']['placements'], routed['pcb']['placements'])

    def test_ports_and_power_participate_but_bus_members_keep_their_own_names(self):
        root = project.apply(project.blank(), [
            {'op': 'schematic.settings', 'wire_mode': 'strict'},
            {'op': 'part.add', 'symbol': 'testpoint', 'at': [50, 0]},
            {'op': 'wire.add', 'id': 'Branch', 'points': [[0, 20], pin(1)]},
            {'op': 'port.add', 'name': 'ENABLE', 'anchor': pin(1)},
            {'op': 'power.add', 'style': 'vcc', 'anchor': [10, 20]},
        ])
        details = analyze(root)
        self.assertEqual(details['conflicts'][0]['preferred'], 'VCC')
        self.assertEqual(details['wire_names']['P1']['Branch'], ['ENABLE', 'VCC'])
        self.assertIn('label-conflict', {issue['code'] for issue in details['issues']})
        fixed = project.apply(root, [{'op': 'network.merge', 'kind': 'port', 'id': 'Port1', 'name': 'ENABLE'}])
        self.assertFalse(analyze(fixed)['issues'])
        self.assertEqual(analyze(fixed)['nets'][0]['name'], 'ENABLE')
        with_bus = project.apply(fixed, [{'op': 'bus.add', 'id': 'Data', 'name': 'D[0:1]', 'points': [[-60, 0], [30, 0]]},
                                         {'op': 'busentry.add', 'bus': 'Data', 'member': 0, 'at': [-20, 0], 'anchor': [0, 20]}])
        self.assertEqual(analyze(with_bus)['conflicts'][0]['allowed'], ['D0'])
        with self.assertRaisesRegex(project.ProjectError, '总线成员'):
            project.apply(with_bus, [{'op': 'network.merge', 'kind': 'power', 'id': 'Power1', 'name': 'ENABLE'}])

    def test_diff_markers_are_observations_not_junctions(self):
        before = project.apply(crossing_wires(), [{'op': 'label.update', 'id': 'L1', 'name': 'CLK+'},
                                                  {'op': 'label.add', 'name': 'CLK-', 'anchor': pin(2)},
                                                  {'op': 'diffmarker.add', 'anchor': [3, 1]}])
        details = analyze(before)
        self.assertEqual([net['name'] for net in details['nets']], ['CLK+', 'CLK-'])
        self.assertFalse(details['junctions']['P1'])
        self.assertEqual(details['objects']['P1']['diffmarker'], {'Diff1': None})
        self.assertEqual(details['issues'][0]['code'], 'diffmarker-network')
        marked = project.apply(before, [{'op': 'diffmarker.update', 'id': 'Diff1', 'anchor': [40, 1], 'name': '正信号', 'rotation': 270},
                                         {'op': 'diffmarker.add', 'anchor': [3, 45], 'name': '完全不同的文字'}])
        details = analyze(marked)
        self.assertFalse(details['issues'])
        self.assertEqual([(pair['name'], pair['positive'], pair['negative']) for pair in details['pairs']], [('CLK', 'CLK+', 'CLK-')])
        self.assertFalse(network_marks.infer_pairs(['USB_P', 'USB-']))
        self.assertEqual(len(network_marks.infer_pairs(['N$P2/RX_P', 'N$P2/RX_N', 'N$P3/RX_N'])), 1)

    def test_selective_pairs_widths_sync_and_roundtrip(self):
        strip = ('UsbP', 'UsbN', 'Supply')
        blank_board = project.apply(example(), [*({'op': 'track.remove', 'id': identity} for identity in strip),
            {'op': 'diffpair.set', 'view': 'pcb', 'pairs': [{'id': 'Manual', 'name': 'USB', 'positive': 'USB_P', 'negative': 'USB_N'}]},
            {'op': 'schematic.pcb_widths', 'widths': {'track_width': 0.2, 'route_width': 0.31, 'max_track_width': 0.36}},
            {'op': 'diffmarker.remove', 'id': 'DiffN'},
        ])
        off = exchange.Transfer(blank_board, 'pcb').report()
        on = exchange.Transfer(blank_board, 'pcb', include_rules=True).report()
        self.assertFalse(off['rows'])
        self.assertEqual({row['kind'] for row in on['rows']}, {'diffpair', 'width'})
        command = {'op': 'sync.apply', 'target': 'pcb', 'preview': on['preview'], 'include_rules': True}
        widths_only = project.apply(blank_board, [{**command, 'changes': ['width/routing']}])
        self.assertEqual(len(widths_only['pcb']['diff_pairs']), 2)
        self.assertEqual(board.CopperRules(widths_only['pcb']).route_width('USB_P'), 0.31)
        with self.assertRaisesRegex(project.ProjectError, '重新预览'):
            project.apply(blank_board, [{**command, 'include_rules': False, 'changes': []}])
        complete = project.apply(blank_board, [{'op': 'pcb.sync', 'include_rules': True},
                                                {'op': 'track.add', 'net': 'USB_P', 'layer': 'F.Cu', 'width': 0.39, 'points': [[8, 10], [42, 10]]}])
        self.assertEqual([row['id'] for row in complete['pcb']['diff_pairs']], ['Manual'])
        self.assertIn('track-width-max', {issue['code'] for issue in project.check(complete, 'pcb')['pcb']})
        with self.assertRaisesRegex(project.ProjectError, '最小值'):
            project.apply(complete, [{'op': 'schematic.pcb_widths', 'widths': {'track_width': 0.3, 'route_width': 0.2, 'max_track_width': 0.4}}])
        name = {'op': 'diffpair.set', 'view': 'schematic', 'pairs': [{'id': 'Local', 'name': 'USB', 'positive': 'USB_P', 'negative': 'USB_N'}]}
        both = project.apply(example(), [name, {'op': 'pcb.sync', 'include_rules': True}])
        self.assertEqual([row['name'] for row in both['pcb']['diff_pairs']], ['USB', 'USB'])
        self.assertFalse(exchange.Transfer(both, 'pcb', include_rules=True).report()['rows'])
        with TemporaryDirectory() as folder:
            target = Path(folder) / 'network.gcp'
            saved, _ = storage.save(target, both)
            self.assertEqual(storage.load(target)[0], saved)
            report, status = execute(parser().parse_args(['diffpairs', str(target), '--view', 'pcb']))
            self.assertEqual(status, 0)
            self.assertTrue(all(row['positiveLength'] == '34.000 mm' and row['delta'] == '0.000 mm' for row in report['pairs']))
            netlist, status = execute(parser().parse_args(['netlist', str(target), '--objects']))
            self.assertEqual((status, netlist['objects']['P1']['diffmarker']['DiffP']), (0, 'USB_P'))
            self.assertEqual(netlist['wire_names']['P1']['Positive'], ['USB_P'])

    def test_import_requires_selecting_both_differential_networks(self):
        pending = project.apply(project.blank(), [
            {'op': 'part.add', 'symbol': 'testpoint', 'at': [0, -20]},
            {'op': 'part.add', 'symbol': 'testpoint', 'at': [60, -20]},
            {'op': 'label.add', 'name': 'ETH_P', 'anchor': pin(1)},
            {'op': 'label.add', 'name': 'ETH_N', 'anchor': pin(2)},
            {'op': 'diffmarker.add', 'anchor': pin(1)}, {'op': 'diffmarker.add', 'anchor': pin(2)},
        ])
        report = exchange.Transfer(pending, 'pcb', include_rules=True).report()
        diff = next(row['id'] for row in report['rows'] if row['kind'] == 'diffpair')
        command = {'op': 'sync.apply', 'target': 'pcb', 'preview': report['preview'], 'include_rules': True}
        with self.assertRaisesRegex(project.ProjectError, '同时勾选差分对'):
            project.apply(pending, [{**command, 'changes': [diff]}])
        self.assertFalse(pending['pcb']['placements'])
        synced = project.apply(pending, [{**command, 'changes': [row['id'] for row in report['rows']]}])
        self.assertEqual(synced['pcb']['diff_pairs'][0]['positive'], 'ETH_P')

    def test_format_seventeen_retains_old_net_names_and_copper(self):
        document = project.apply(separated_nets(), [{'op': 'pcb.sync'}])
        old = deepcopy(document)
        old.update(format=17, revision=9)
        for page in old['schematic']['sheets']:
            del page['power_flags'], page['diff_markers']
        self.assertEqual(project.validate(project.migrate(old)), {**document, 'revision': 9})
        self.assertEqual(project.check(example(), 'all'), {'schematic': [], 'pcb': []})
