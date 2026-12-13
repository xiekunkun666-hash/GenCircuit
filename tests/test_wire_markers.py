from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from gencircuit import exchange, fragments, project, schematic, storage, wire_markers
from gencircuit.cli import execute, parser


def pin(number):
    return {'pin': [f'TP{number}', '1']}


def separated_nets(left='DGND', right='VSS'):
    return project.apply(project.blank('接地和交叉导线'), [
        *({'op': 'part.add', 'symbol': 'testpoint', 'at': [x_coord, -20]} for x_coord in (-170, -70, 70, 170)),
        {'op': 'wire.add', 'id': 'Left', 'points': [pin(1), pin(2), [-20, 0]]},
        {'op': 'wire.add', 'id': 'Right', 'points': [[20, 0], pin(3), pin(4)]},
        {'op': 'label.add', 'name': left, 'anchor': pin(1)},
        {'op': 'label.add', 'name': right, 'anchor': pin(4)},
        {'op': 'sheet.add', 'id': 'Return', 'name': '信号回路'},
        {'op': 'part.add', 'sheet': 'Return', 'symbol': 'testpoint', 'at': [0, -20]},
        {'op': 'label.add', 'sheet': 'Return', 'name': right, 'anchor': pin(5)},
    ])


def crossing_wires():
    return project.apply(project.blank(), [
        {'op': 'part.add', 'symbol': 'testpoint', 'at': [-100, -19]},
        {'op': 'part.add', 'symbol': 'testpoint', 'at': [3, -84]},
        {'op': 'wire.add', 'id': 'Horizontal', 'points': [pin(1), [100, 1]]},
        {'op': 'wire.add', 'id': 'Vertical', 'points': [pin(2), [3, 79]]},
        {'op': 'label.add', 'name': 'JOIN', 'anchor': pin(1)},
    ])


class WireMarkerTests(unittest.TestCase):
    def test_junction_inserts_the_actual_crossing_and_keeps_pin_anchors(self):
        before = crossing_wires()
        nets, _, junctions = schematic.analyze(before['schematic'])
        self.assertEqual(nets, [{'name': 'JOIN', 'pins': [['TP1', '1']]}])
        self.assertFalse(junctions['P1'])
        sheet = before['schematic']['sheets'][0]
        pins, wires, marks = schematic.sheet_geometry(sheet)
        self.assertEqual(wire_markers.crossing(wires, schematic.electrical_points(sheet, pins, marks), (4, 4), 10), (3, 1))
        joined = project.apply(before, [{'op': 'junction.add', 'at': [3, 1]}])
        nets, _, junctions = schematic.analyze(joined['schematic'])
        self.assertEqual(nets, [{'name': 'JOIN', 'pins': [['TP1', '1'], ['TP2', '1']]}])
        self.assertEqual(junctions['P1'], [(3, 1)])
        self.assertEqual(joined['schematic']['sheets'][0]['wires'][0]['points'], [pin(1), [3, 1], [100, 1]])
        self.assertNotIn('junction', fragments.SHEET_OBJECTS)
        for document, at in ((before, [8, 1]), (joined, [3, 1])):
            with self.assertRaisesRegex(project.ProjectError, '导线交叉'):
                project.apply(document, [{'op': 'junction.add', 'at': at}])
        diagonal = project.apply(project.blank(), [{'op': 'wire.add', 'points': [[0, 0], [80, 20]]},
                                                   {'op': 'wire.add', 'points': [[0, 25], [100, 0]]},
                                                   {'op': 'junction.add', 'at': [50, 12.5]}])
        self.assertEqual(schematic.analyze(diagonal['schematic'])[2]['P1'], [(50, 12.5)])

    def test_short_merges_aliases_but_does_not_hide_an_unintended_short(self):
        separated = separated_nets('GND2', 'GND10')
        self.assertEqual(len(schematic.analyze(separated['schematic'])[0]), 2)
        combined = project.apply(separated, [{'op': 'short.add', 'at': [0, 0]}])
        membership, aliases = {}, {}
        nets, errors, _ = schematic.analyze(combined['schematic'], membership, short_aliases=aliases)
        self.assertEqual(nets, [{'name': 'GND2', 'pins': [[f'TP{index}', '1'] for index in range(1, 6)]}])
        self.assertFalse(errors)
        self.assertEqual(aliases, {'GND10': 'GND2'})
        self.assertEqual(membership['P1']['short'], {'Short1': 'GND2'})
        self.assertEqual(membership['P1']['wire'], {'Left': 'GND2', 'Right': 'GND2'})
        wrong = project.apply(combined, [{'op': 'label.add', 'name': 'PWR', 'anchor': pin(1)}])
        self.assertIn('label-conflict', {row['code'] for row in schematic.analyze(wrong['schematic'])[1]})
        moved = project.apply(combined, [{'op': 'short.update', 'id': 'Short1', 'rotation': 90}])
        self.assertEqual(len(schematic.analyze(moved['schematic'])[0]), 2)
        self.assertIn('short-unconnected', {row['code'] for row in schematic.analyze(moved['schematic'])[1]})

    def test_inline_short_splits_wire_and_rejects_overlaps(self):
        sheet = project.apply(project.blank(), [{'op': 'wire.add', 'id': 'Run', 'points': [[6, 100], [6, -100]]}])
        added = project.apply(sheet, [{'op': 'short.insert', 'wire': 'Run', 'segment': 0, 'at': [6, 0]}])
        content = added['schematic']['sheets'][0]
        self.assertEqual([wire['points'] for wire in content['wires']], [[[6, 100], [6, 20]], [[6, -20], [6, -100]]])
        self.assertEqual(content['shorts'], [{'id': 'Short1', 'at': [6, 0], 'rotation': 270}])
        self.assertFalse(schematic.analyze(added['schematic'])[1])
        label = project.apply(sheet, [{'op': 'label.add', 'name': 'X', 'anchor': [6, 0]}])
        overlap = project.apply(sheet, [{'op': 'wire.add', 'points': [[6, 1], [6, -1]]}])
        invalid = {'op': 'short.insert', 'wire': 'Run', 'segment': 0, 'at': [6, 0]}
        for document in (label, overlap):
            with self.assertRaises(project.ProjectError):
                project.apply(document, [invalid])

    def test_free_short_snaps_both_ends_to_an_off_grid_gap(self):
        positions = {'Left': [(-100, 23), (-17, 23)], 'Right': [(23, 23), (100, 23)]}
        self.assertEqual(wire_markers.free_short(positions, set(), (1, 22), 10, 8, 0), (3, 23))
        self.assertEqual(wire_markers.free_short(positions, set(), (1, 22), 10, 8, 90), (0, 20))

    def test_pcb_sync_keeps_routes_and_relabels_only_a_complete_merge(self):
        board = project.apply(separated_nets(), [
            {'op': 'pcb.sync'},
            {'op': 'track.add', 'id': 'Ground', 'net': 'DGND', 'layer': 'F.Cu', 'points': [[5, 10], [7, 10]]},
            {'op': 'track.add', 'id': 'Return', 'net': 'VSS', 'layer': 'B.Cu', 'points': [[15, 10], [17, 10]]},
            {'op': 'via.add', 'net': 'VSS', 'at': [17, 10]},
            {'op': 'netclass.add', 'name': '数字地', 'nets': ['DGND']},
            {'op': 'netclass.add', 'name': '电源地', 'nets': ['VSS']},
            {'op': 'short.add', 'at': [0, 0]},
        ])
        report = exchange.Transfer(board, 'pcb').report()
        changed = [row['id'] for row in report['rows'] if row['kind'] == 'net']
        self.assertEqual(len(changed), 3)
        command = {'op': 'sync.apply', 'target': 'pcb', 'preview': report['preview']}
        partial = project.apply(board, [{**command, 'changes': changed[:1]}])
        self.assertEqual(partial['pcb']['tracks'], board['pcb']['tracks'])
        pin_only = project.apply(board, [{**command, 'changes': changed, 'update_track_nets': False}])
        self.assertEqual(pin_only['pcb']['tracks'], board['pcb']['tracks'])
        synced = project.apply(board, [{'op': 'pcb.sync'}])
        self.assertEqual(synced['pcb']['tracks'], [dict(item, net='DGND') for item in board['pcb']['tracks']])
        self.assertEqual(synced['pcb']['placements'], board['pcb']['placements'])
        self.assertEqual(synced['pcb']['vias'][0]['net'], 'DGND')
        self.assertEqual([row['nets'] for row in synced['pcb']['net_classes']], [['DGND'], []])

    def test_unnamed_side_keeps_existing_copper_after_sync(self):
        connected = project.apply(separated_nets(), [
            {'op': 'label.remove', 'id': 'L2'},
            {'op': 'pcb.sync'},
            {'op': 'track.add', 'net': 'N$TP3.1', 'layer': 'F.Cu', 'points': [[5, 12], [9, 12]]},
            {'op': 'short.add', 'at': [0, 0]},
            {'op': 'pcb.sync'},
        ])
        self.assertEqual(connected['pcb']['tracks'][0]['net'], 'DGND')
        self.assertEqual(connected['pcb']['tracks'][0]['points'], [[5, 12], [9, 12]])

    def test_project_v16_and_clipboard_read_and_cli_reports_aliases(self):
        source = project.apply(separated_nets(), [{'op': 'table.add', 'at': [20, 40], 'rows': 2, 'columns': 2}])
        legacy = deepcopy(source)
        legacy['format'] = 16
        for page in legacy['schematic']['sheets']:
            del page['shorts']
        fragment = fragments.capture(source, 'schematic', [['table', 'Table1']], 'P1')
        del fragment['root']['shorts']
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'case.gcp'
            path.write_text(json.dumps(legacy), encoding='utf-8')
            self.assertEqual(storage.load(path)[0], source)
            pasted = project.apply(source, [{'op': 'selection.paste', 'fragment': fragment, 'offset': [0, 10], 'sheet': 'Return'},
                                           {'op': 'short.add', 'at': [0, 0]}])
            storage.save(path, pasted, expected_stamp=storage.load(path)[1])
            result, status = execute(parser().parse_args(['netlist', str(path), '--objects']))
            self.assertEqual(status, 0)
            self.assertEqual(result['short_aliases'], {'VSS': 'DGND'})
            self.assertEqual(result['objects']['P1']['short'], {'Short1': 'DGND'})
            self.assertEqual(pasted['schematic']['sheets'][1]['tables'][0]['at'], [20, 50])
