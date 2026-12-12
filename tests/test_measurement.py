import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from gencircuit import library, measurement, project, storage
from gencircuit.demo import led_demo


class MeasurementTests(unittest.TestCase):
    def test_direction_units_and_coincident_points(self):
        info = measurement.report((2, 6), (5, 2))
        self.assertEqual((info['distance'], info['dx'], info['dy'], info['angle_deg']), (5, 3, -4, -53.130102))
        self.assertEqual(measurement.report((0, 0), (-2.54, 0), 'mil')['distance'], 100)
        self.assertEqual(measurement.display(measurement.report((0, 0), (0, 0)))['angle'], '—')
        self.assertEqual(measurement.format_value(0.000001, 'mm'), '0 mm')

    def test_visible_layers_and_object_anchors(self):
        document = project.apply(led_demo(), [
            {'op': 'pcb.stackup', 'count': 4},
            {'op': 'cutout.add', 'shape': {'type': 'circle', 'center': [24, 23], 'radius': 1}},
            {'op': 'via.add', 'at': [18, 9], 'net': 'VCC', 'span': ['F.Cu', 'In1.Cu']},
        ])
        index = measurement.SnapIndex(document['pcb'], library.BUILTIN)
        shown = dict.fromkeys(('F.Cu', 'In1.Cu', 'In2.Cu', 'B.Cu', 'Pads', 'Edge.Cuts'), True)

        def pick(at, layer='F.Cu'):
            return index.candidates(at, at, 0.4, shown, layer)

        choices = pick((7.2, 11.73))
        self.assertEqual(choices[0], measurement.Candidate((7, 11.73), '焊盘 J1.1 · 中心 · F.Cu'))
        self.assertEqual(choices[1].at, (7.9, 11.73))
        self.assertEqual(choices[2].at, (7.5, 11.73))
        self.assertEqual(pick((18, 9), 'In1.Cu')[0].label, '过孔 V1 · 中心 · In1.Cu')
        self.assertEqual(pick((24, 23.9))[0].at, (24, 24))
        self.assertEqual(pick((0.15, 0.2))[0].at, (0, 0))
        shown['Pads'] = False
        self.assertTrue(pick((7.2, 11.73))[0].label.startswith('走线'))
        shown['F.Cu'] = shown['Edge.Cuts'] = False
        self.assertEqual(pick((0.15, 0.2))[0].label, '网格点')
        self.assertEqual(pick((7.2, 11.73))[0].label, '网格点')

    def test_retained_measurements_and_endpoint_choices(self):
        session = measurement.Session()
        first = measurement.Candidate((0, 0), 'first')
        second = measurement.Candidate((1, 0), 'second')
        session.options['retain'] = True
        session.pick((first, second))
        self.assertTrue(session.choose(0, 1))
        session.pick((first,))
        session.pick((second,))
        self.assertEqual(session.history, [((1, 0), (0, 0))])
        for _ in range(measurement.HISTORY_LIMIT + 2):
            session.pick((first,))
            session.pick((second,))
        self.assertEqual(len(session.history), measurement.HISTORY_LIMIT)
        session.clear()
        self.assertEqual((session.points(), session.history), ((), []))

    def test_cli_reads_existing_project_without_rewriting_it(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'board.gcp'
            saved, _ = storage.save(target, led_demo())
            before = target.read_bytes(), target.stat().st_mtime_ns
            command = [sys.executable, '-m', 'gencircuit', 'measure', str(target), '--from', '0', '0', '--to']
            output = subprocess.run([*command, '0', '2.54', '--unit', 'mil'], capture_output=True, encoding='utf-8', check=True)
            info = json.loads(output.stdout)
            self.assertEqual((info['revision'], info['distance'], info['angle_deg']), (saved['revision'], 100, 90))
            invalid = subprocess.run([*command, 'nan', '8'], capture_output=True, encoding='utf-8')
            self.assertEqual(invalid.returncode, 2)
            self.assertEqual(json.loads(invalid.stderr)['error'], 'invalid_request')
            self.assertEqual((target.read_bytes(), target.stat().st_mtime_ns), before)
