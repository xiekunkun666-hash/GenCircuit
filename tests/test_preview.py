from array import array
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PySide6.QtGui import QImage
from shapely.geometry import Point, Polygon

from gencircuit import library, preview, project, storage
from gencircuit.preview_mesh import board_mesh
from tests.test_assembly import BATCH, sample_project


class BoardPreviewTests(unittest.TestCase):
    def test_surfaces_use_placement_side_and_manufacturing_geometry(self):
        document = sample_project()
        model = preview.make_board(document['pcb'], library.Catalog(document['library']))
        top, bottom = model.surfaces
        self.assertEqual(model.limits, (10, 20, 60, 50))
        self.assertEqual(model.center, (35, 35))
        self.assertAlmostEqual(model.thickness, 1.6)
        self.assertEqual(len(model.inner_copper), 2)
        self.assertTrue(top.pads.contains(Point(21, 31)))
        self.assertFalse(bottom.pads.contains(Point(21, 31)))
        self.assertTrue(bottom.pads.contains(Point(43, 36)))
        self.assertFalse(top.pads.contains(Point(43, 36)))
        self.assertTrue(top.copper.contains(Point(26, 31)))
        self.assertTrue(bottom.copper.contains(Point(40, 37)))
        self.assertTrue(top.legend.contains(Point(16, 24)))
        self.assertFalse(bottom.legend.contains(Point(16, 24)))
        self.assertTrue(bottom.legend.contains(Point(45, 46)))
        self.assertFalse(top.legend.contains(Point(45, 46)))
        for surface in (top, bottom):
            self.assertFalse(surface.substrate.contains(Point(54.25, 39)))
            self.assertFalse(surface.substrate.contains(Point(30, 31)))
            self.assertTrue(surface.pads.contains(Point(54.75, 39)))

    def test_notches_cutouts_drill_spans_and_tessellation(self):
        operations = json.loads(BATCH.with_name('four-layer-profile.json').read_text(encoding='utf-8'))['ops']
        document = project.apply(project.blank(), operations)
        model = preview.make_board(document['pcb'])
        top, bottom = model.surfaces
        for surface in (top, bottom):
            for point in ((18, 1), (19, 7), (6, 18), (22, 15)):
                self.assertFalse(surface.substrate.contains(Point(point)), point)
            self.assertTrue(surface.substrate.contains(Point(16, 15)))
        self.assertFalse(top.substrate.contains(Point(10, 11)))
        self.assertTrue(bottom.substrate.contains(Point(10, 11)))
        self.assertEqual(set(model.drills), {(0, 1), (0, 3), (1, 2)})
        for spread in (False, True):
            mesh = board_mesh(model, spread)
            vertices = array('f')
            vertices.frombytes(mesh.vertices)
            self.assertTrue(any(entry.material == 'barrel' for entry in mesh.ranges))
            self.assertEqual(any(entry.material == 'foil' for entry in mesh.ranges), spread)
            top_level = len(model.copper_planes) - 1
            triangles = []
            center_x, center_y = model.center
            for entry in mesh.ranges:
                if entry.material != 'substrate' or entry.level != top_level:
                    continue
                for index in range(entry.first * 6, (entry.first + entry.count) * 6, 18):
                    if vertices[index + 5] > 0:
                        triangles.append(Polygon([(center_x + vertices[offset], center_y - vertices[offset + 1])
                                                  for offset in (index, index + 6, index + 12)]))
            self.assertAlmostEqual(sum(triangle.area for triangle in triangles), top.substrate.area, places=4)
            self.assertTrue(all(not triangle.covers(Point(19, 7)) and not triangle.covers(Point(10, 11)) for triangle in triangles))

    def test_cli_png_orientation_options_and_read_only_source(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            design, target = directory / 'board.gcp', directory / 'bottom.png'
            original, _ = storage.save(design, sample_project())
            payload = design.read_bytes()
            args = [sys.executable, '-m', 'gencircuit', 'preview', str(design), '--side', 'bottom', '--width', '500',
                    '--height', '320', '--finish', 'silver', '--hide-silk', '--out']
            result = subprocess.run([*args, str(target)], encoding='utf-8', capture_output=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)
            metadata = json.loads(result.stdout)
            self.assertEqual((metadata['revision'], metadata['width'], metadata['height'], metadata['side'], metadata['thickness_mm']),
                             (original['revision'], 500, 320, 'bottom', 1.6))
            image = QImage(str(target))
            self.assertEqual(image.pixelColor(0, 0).alpha(), 0)
            self.assertEqual(image.pixelColor(186, 168).name(), preview.FINISHES['silver'])
            self.assertEqual(image.pixelColor(314, 168).name(), preview.view_colors({})['copper'].name())
            self.assertEqual(image.pixelColor(96, 192).alpha(), 0)
            self.assertEqual(image.pixelColor(170, 248).name(), preview.DEFAULT_BOARD_COLOR)
            rejected = subprocess.run([*args, str(design)], encoding='utf-8', capture_output=True, timeout=20)
            self.assertEqual(rejected.returncode, 2, rejected.stdout)
            self.assertEqual(design.read_bytes(), payload)
