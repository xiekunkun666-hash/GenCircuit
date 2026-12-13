from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from gencircuit import cli, project, specctra, storage
from tests.test_route_batch import four_layer
from tests.test_route_edit import track, via


class SpecctraTests(unittest.TestCase):
    def session(self, document, base_design=None):
        return f'''(session {specctra.quote(document['name'])}
 (base_design {specctra.quote(base_design or document['name'] + '.dsn')})
 (routes
  (resolution um 10)
  (library_out
   (padstack "Via[0-1]_800:350_um"
    (shape (circle F.Cu 800))
    (shape (circle In1.Cu 800))
    (freerouting_drill_diameter 350)
   )
  )
  (network_out
   (net DATA_P
    (wire (path F.Cu 360 80000 -100000 93000 -100000))
    (via "Via[0-1]_800:350_um" 93000 -100000)
   )
  )
 )
)'''

    def test_dsn_export_contains_board_geometry_nets_and_existing_copper(self):
        document = project.apply(four_layer(), [track('Existing', [[8, 10], [10, 10]], 'DATA_P'),
                                                 via('RouteVia', [10, 10], 'DATA_P'),
                                                 {'op': 'pad.add', 'id': 'Solo', 'at': [15, 17], 'net': 'DATA_P'}])
        text = specctra.dsn_text(document)
        tree = specctra.parse_sexpressions(text)
        self.assertEqual(len(tree), 1)
        self.assertEqual(tree[0][0], 'pcb')
        self.assertIn('(resolution um 10)', text)
        self.assertIn('(layer In1.Cu (type signal)', text)
        self.assertIn('(boundary (path pcb 0', text)
        self.assertIn('(net DATA_P (pins', text)
        self.assertIn('GC_PAD_Solo-1', text)
        self.assertIn('(padstack', text)
        self.assertIn('(wire (path F.Cu', text)
        self.assertIn('(via "Via[', text)

    def test_ses_import_adds_routes_atomically_and_rejects_drc(self):
        document = four_layer()
        before = project.check(document, 'pcb')['pcb']
        updated, operations = specctra.apply_session(document, self.session(document), document['name'])
        self.assertEqual([item['op'] for item in operations], ['track.add', 'via.add'])
        self.assertEqual(updated['pcb']['tracks'][-1]['points'], [[8.0, 10.0], [9.3, 10.0]])
        self.assertEqual(updated['pcb']['vias'][-1]['span'], ['F.Cu', 'In1.Cu'])
        self.assertEqual(project.check(updated, 'pcb')['pcb'], before)
        with self.assertRaisesRegex(project.ProjectError, '没有新增'):
            specctra.apply_session(updated, self.session(updated))

    def test_ses_cli_import_saves_project_and_dsn_cli_export(self):
        document = four_layer()
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'board.gcp'
            session = Path(folder) / 'board.ses'
            dsn = Path(folder) / 'board.dsn'
            storage.save(path, document)
            session.write_text(self.session(document, 'board.dsn'), encoding='utf-8')
            parser = cli.parser()
            result, code = cli.execute(parser.parse_args(('export', str(path), '--format', 'dsn', '--out', str(dsn))))
            self.assertEqual(code, 0)
            self.assertEqual(result['format'], 'dsn')
            self.assertTrue(dsn.read_text(encoding='utf-8').startswith('(pcb '))
            self.assertTrue(dsn.read_text(encoding='utf-8').startswith('(pcb board\n'))
            result, code = cli.execute(parser.parse_args(('import-ses', str(path), str(session), '--dsn', str(dsn))))
            self.assertEqual(code, 0)
            self.assertEqual((result['tracks'], result['vias']), (1, 1))
            reopened, _ = storage.load(path)
            self.assertEqual(len(reopened['pcb']['tracks']), 1)
            self.assertEqual(len(reopened['pcb']['vias']), 1)

    def test_bad_ses_data_and_unknown_network_are_rejected(self):
        document = four_layer()
        with self.assertRaisesRegex(project.ProjectError, '括号不匹配'):
            specctra.parse_sexpressions('(session')
        unknown = self.session(document).replace('DATA_P', 'UNKNOWN')
        with self.assertRaisesRegex(project.ProjectError, '没有的网络'):
            specctra.apply_session(document, unknown)
        with self.assertRaisesRegex(project.ProjectError, '当前匹配的 DSN'):
            specctra.apply_session(document, self.session(document, 'other-board.dsn'), 'board')

    def test_ses_route_introducing_a_new_keepout_drc_error_is_rejected(self):
        document = project.apply(four_layer(), [{'op': 'keepout.add', 'id': 'RouteFence',
                                                 'shape': {'type': 'rect', 'bounds': [8.6, 9.8, 8.8, 10.2]},
                                                 'blocks': ['track'], 'layers': ['F.Cu']}])
        with self.assertRaisesRegex(project.ProjectError, '产生 DRC 错误'):
            specctra.apply_session(document, self.session(document), document['name'])


if __name__ == '__main__':
    unittest.main()
