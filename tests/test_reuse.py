from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from gencircuit import board, cli, library, project, reuse, schematic, storage


EXAMPLE = Path(__file__).resolve().parents[1] / 'examples' / 'reuse-module.json'


def source_board():
    return project.apply(project.blank(), json.loads(EXAMPLE.read_text(encoding='utf-8'))['ops'])


def place(module, at=(-40, -85)):
    return {'op': 'module.place', 'module': module, 'at': at}


class ModuleTests(unittest.TestCase):
    def test_module_file_isolates_subtree_and_preserves_connections(self):
        source = project.apply(source_board(), [{'op': 'sheet.add', 'id': 'Notes', 'name': '板外记录'}])
        archive = reuse.capture(source, 'P1', '电源入口', with_pcb=True)
        self.assertEqual([page['id'] for page in archive['project']['schematic']['sheets']], ['P1', 'Caps'])
        self.assertEqual(reuse.info(archive), {'name': '电源入口', 'root': 'P1', 'sheets': 2, 'parts': 2,
                                             'ports': [{'name': 'VIN', 'direction': 'input'}, {'name': 'VOUT', 'direction': 'output'},
                                                       {'name': 'GND', 'direction': 'bidirectional'}], 'with_pcb': True, 'tracks': 3})
        with self.assertRaisesRegex(project.ProjectError, '全部元件'):
            reuse.capture(source, 'Caps', with_pcb=True)
        schematic_only = reuse.capture(source, 'Caps')
        self.assertFalse(schematic_only['project']['pcb']['placements'])

        with tempfile.TemporaryDirectory() as folder:
            filename = Path(folder) / '入口.gcm'
            reuse.save(filename, archive)
            self.assertEqual(reuse.load(filename), archive)
            with self.assertRaisesRegex(project.ProjectError, '已有复用模块'):
                reuse.save(filename, schematic_only)
            reuse.save(filename, schematic_only, force=True)
            self.assertEqual(reuse.info(reuse.load(filename))['sheets'], 1)
            filename.write_text('{broken', encoding='utf-8')
            with self.assertRaisesRegex(project.ProjectError, '无法读取复用模块'):
                reuse.load(filename)

    def test_two_instances_copy_real_copper_and_remap_by_uid(self):
        source = source_board()
        archive = reuse.capture(source, 'P1', with_pcb=True)
        target = project.blank('双通道控制板')
        reports = []
        placed = project.apply(target, [place(archive), place(archive, (270, -85)),
                                       {'op': 'label.add', 'anchor': {'block': ['Block1', 'Vout']}, 'name': 'ADC_A'},
                                       {'op': 'label.add', 'anchor': {'block': ['Block2', 'Vout']}, 'name': 'ADC_B'}], reports=reports)
        root, second = (row['root'] for row in reports)
        self.assertEqual((root, second), ('P2', 'P4'))
        parts = schematic.all_parts(placed['schematic'])
        self.assertEqual({part['ref'] for part in parts}, {'R1', 'C1', 'R2', 'C2'})
        self.assertEqual(len({part['uid'] for part in parts}), 4)
        self.assertEqual([net['pins'] for net in schematic.analyze(placed['schematic'])[0] if net['name'].startswith('ADC_')],
                         [[['C1', '1'], ['R1', '2']], [['C2', '1'], ['R2', '2']]])
        with self.assertRaisesRegex(project.ProjectError, '导入原理图变更'):
            reuse.plan_layout(placed, root, [4, 6])
        synced = project.apply(placed, [{'op': 'designator.rename', 'ref': 'R1', 'new_ref': 'R71'}, {'op': 'pcb.sync'}])
        result, objects = reuse.plan_layout(synced, root, [4, 6])
        self.assertEqual({item['net'] for item in objects['track']}, {'ADC_A', 'N$P2/GND'})
        self.assertEqual({item['ref'] for item in objects['placement']}, {'R71', 'C1'})
        self.assertEqual(len(objects['via']), 1)
        self.assertEqual(objects['pad'][0]['side'], 'B.Cu')
        self.assertEqual(len(synced['pcb']['tracks']), 0)
        reports = []
        finished = project.apply(synced, [{'op': 'module.layout', 'root': root, 'at': [4, 6]},
                                          {'op': 'module.layout', 'root': second, 'at': [27, 6]}], reports=reports)
        self.assertEqual(finished['pcb']['tracks'][:3], result['tracks'])
        first, second_probe = finished['pcb']['pads']
        self.assertEqual((first['net'], second_probe['net']), ('N$P2/GND', 'N$P4/GND'))
        self.assertNotEqual(first['number'], second_probe['number'])
        self.assertEqual({item['side'] for item in finished['pcb']['placements'] if item['ref'].startswith('C')}, {'bottom'})
        self.assertEqual(board.copper_layers(finished['pcb']), ('F.Cu', 'B.Cu'))
        self.assertEqual(project.check(finished, 'all'), {'schematic': [], 'pcb': []})
        self.assertEqual(reports[1]['objects'], {'placement': 2, 'track': 3, 'via': 1, 'pad': 1, 'pour': 0,
                                                 'silkline': 0, 'silktext': 1, 'silkshape': 0})
        self.assertEqual(source, source_board())
        self.assertTrue(all(item['applied'] for item in reuse.layouts(finished)))
        with self.assertRaisesRegex(project.ProjectError, '已放置'):
            reuse.plan_layout(finished, root, [4, 12])

    def test_layout_rejects_drc_keepout_stale_and_copper_attachment(self):
        archive = reuse.capture(source_board(), 'P1', with_pcb=True)
        target = project.apply(project.blank(), [place(archive), {'op': 'pcb.sync'}])
        layout_op = {'op': 'module.layout', 'root': 'P2', 'at': [10, 12]}
        with self.assertRaisesRegex(project.ProjectError, '超出板框'):
            project.apply(target, [{**layout_op, 'at': [46, 31]}])
        banned = project.apply(target, [{'op': 'keepout.add', 'id': 'CopperFence', 'blocks': ['track'], 'layers': 'all',
                                        'shape': {'type': 'rect', 'bounds': [17, 12, 22, 20]}}])
        unchanged = deepcopy(banned)
        with self.assertRaisesRegex(project.ProjectError, 'CopperFence'):
            project.apply(banned, [layout_op])
        self.assertEqual(banned, unchanged)
        detached = project.apply(target, [{'op': 'wire.remove', 'sheet': 'P2', 'id': 'W1'}, {'op': 'pcb.sync'}])
        with self.assertRaisesRegex(project.ProjectError, '已拆分'):
            project.apply(detached, [layout_op])
        routed = project.apply(target, [{'op': 'pcb.place', 'ref': 'R1', 'at': [8, 8]},
                                        {'op': 'track.add', 'net': 'N$P2/VIN', 'layer': 'F.Cu', 'points': [[7.2, 8], [4, 8]]}])
        with self.assertRaisesRegex(project.ProjectError, '移动会断线'):
            project.apply(routed, [layout_op])

    def test_custom_libraries_get_distinct_ids_without_mutating_target_entries(self):
        operations = [
            {'op': 'library.symbol.add', 'id': 'Probe', 'name': '信号探针', 'prefix': 'X',
             'pins': [{'number': '1', 'name': 'I', 'at': [-20, 0]}]},
            {'op': 'library.footprint.add', 'id': 'ProbePad', 'name': '测试焊盘',
             'pads': [{'number': '1', 'at': [0, 0], 'size': [1.5, 1.5], 'shape': 'circle', 'drill': 0}]},
            {'op': 'library.device.add', 'id': 'ProbeDevice', 'name': '探针', 'symbol': 'Probe', 'footprint': 'ProbePad'},
        ]
        source = project.apply(project.blank(), [*operations, {'op': 'part.add', 'symbol': 'ProbeDevice', 'at': [0, 0]},
                                                {'op': 'port.add', 'name': 'DATA', 'anchor': {'pin': ['X1', '1']}}])
        target = project.apply(project.blank(), [{**item, 'name': item['name'] + ' / 接收板定义'} for item in operations])
        archive = reuse.capture(source, 'P1', '自建器件模块')
        result = project.apply(target, [place(archive), place(archive)])
        catalog = library.Catalog(result['library'])
        self.assertEqual([item['id'] for item in result['library']['device']], ['ProbeDevice', 'ProbeDevice_2'])
        self.assertEqual([item['id'] for item in result['library']['symbol']], ['Probe', 'Probe_2'])
        self.assertEqual(catalog.symbols['ProbeDevice_2'].footprint, 'ProbePad_2')
        self.assertEqual(result['library']['device'][0], target['library']['device'][0])
        self.assertEqual([item['symbol'] for item in schematic.all_parts(result['schematic'])], ['ProbeDevice_2'] * 2)

    def test_new_layer_and_cli_revision_roundtrip(self):
        old = project.blank('格式 19 工程')
        old['format'] = 19
        target = project.validate(project.migrate(old))
        with_layer = project.apply(target, [{'op': 'module.new', 'name': '接口', 'at': [5, 10]}])
        self.assertEqual(with_layer['schematic']['sheets'][0]['blocks'][0]['child'], 'P2')
        self.assertEqual(with_layer['schematic']['sheets'][1]['name'], '接口')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            source_path, target_path, module = (path / name for name in ('source.gcp', 'host.gcp', 'sample.gcm'))
            storage.save(source_path, source_board())
            storage.save(target_path, project.blank())
            parser = cli.parser()

            def run(*args):
                return cli.execute(parser.parse_args([str(arg) for arg in args]))[0]

            self.assertTrue(run('module-export', source_path, '--sheet', 'P1', '--with-pcb', '--out', module)['with_pcb'])
            self.assertEqual(run('module-info', module)['tracks'], 3)
            op = ('module-place', target_path, module, '--at', 0, 0, '--base-revision')
            with self.assertRaises(storage.RevisionConflict):
                run(*op, 0)
            placed = run(*op, 1)
            self.assertEqual((placed['revision'], placed['block']), (2, 'Block1'))
            saved, stamp = storage.load(target_path)
            storage.save(target_path, project.apply(saved, [{'op': 'pcb.sync'}]), stamp)
            preview = run('module-preview', target_path, '--root', placed['root'], '--at', 8, 10)
            self.assertEqual(len(preview['objects']['track']), 3)
            self.assertEqual(run('modules', target_path)['templates'][0]['root'], placed['root'])
            self.assertEqual(run('inspect', target_path)['revision'], 3)
