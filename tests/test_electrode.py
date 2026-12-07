import sys
from pathlib import Path
import unittest
from dataclasses import replace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "electrode"))
from electrode_geometry import ForkSpec, contacts_mm, shank_centres_mm, shank_prism_mm, anchors_mm


class ElectrodeGeometry(unittest.TestCase):
    def test_count_and_spatial_ids(self):
        points = contacts_mm(ForkSpec())
        self.assertEqual(len(points), 64)
        self.assertEqual(len({p['id'] for p in points}), 64)
        self.assertEqual([sum(p['shank'] == i for p in points) for i in range(1,5)], [16]*4)

    def test_pitch_and_gap(self):
        spec = ForkSpec()
        self.assertEqual(spec.pitch_um, 45)
        self.assertEqual(spec.recording_span_um, 705)
        edge = replace(spec, spacing_reference="EDGE")
        self.assertEqual(edge.pitch_um, 75)
        self.assertEqual(edge.recording_span_um, 1155)

    def test_symmetric_fork_and_tip(self):
        spec = ForkSpec()
        self.assertAlmostEqual(sum(shank_centres_mm(spec)), 0)
        for x in shank_centres_mm(spec):
            vertices, faces = shank_prism_mm(spec, x)
            self.assertEqual(len(vertices), 10)
            self.assertEqual(len(faces), 7)
            self.assertAlmostEqual(min(v[2] for v in vertices), -4.0)

    def test_invalid_sizes_are_rejected(self):
        for field, value in (("contact_spacing_um", 20), ("shank_width_um", 20),
                             ("shank_pitch_um", 60), ("shank_length_mm", .5),
                             ("first_contact_from_tip_um", 10), ("shank_thickness_um", float('nan'))):
            with self.assertRaises(ValueError):
                replace(ForkSpec(), **{field:value}).validate()

    def test_anchor_direction_contract(self):
        spec = ForkSpec()
        anchors = anchors_mm(spec)
        self.assertEqual(anchors['EntryAnchor'], (0,0,0))
        self.assertEqual(anchors['TipCenter'], (0,0,-4.0))
        self.assertLess(anchors['RecordingCenter'][2], 0)
        self.assertGreater(anchors['RecordingCenter'][2], -4.0)


if __name__ == '__main__':
    unittest.main()
