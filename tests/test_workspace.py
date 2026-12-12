import unittest

from gencircuit import schematic
from gencircuit.canvas import bend
from gencircuit.demo import led_demo


class WorkspaceTests(unittest.TestCase):
    def test_schematic_highlight_uses_the_same_connectivity_as_netlist(self):
        diagram = led_demo()['schematic']
        membership = {}
        nets, errors, junctions = schematic.analyze(diagram, membership)
        self.assertEqual((nets, errors, junctions), schematic.analyze(diagram))
        sheet = diagram['sheets'][0]
        entries = membership[sheet['id']]
        self.assertEqual(set(entries['wire'].values()), {net['name'] for net in nets})
        for label in sheet['labels']:
            self.assertEqual(entries['label'][label['id']], label['name'])

    def test_routing_corner_styles(self):
        self.assertEqual(bend((2, 2), (10, 5), 45), [[7.0, 2]])
        self.assertEqual(bend((2, 2), (10, 5), 90), [[10, 2]])
        self.assertEqual(bend((2, 2), (10, 5), 0), [])
        self.assertEqual(bend((8, 2), (6, 7), 45), [[8, 5.0]])
        self.assertEqual(bend((2, 2), (10, 10), 45), [])
        self.assertEqual(bend((2, 2), (2, 10), 90), [])


if __name__ == '__main__':
    unittest.main()
