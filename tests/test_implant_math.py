import sys
import unittest
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'mouse_brain_slicer'))
import implant_math as m


class ImplantMath(unittest.TestCase):
    def test_world_roundtrip(self):
        point = (6.6, 3.5, 5.7)
        np.testing.assert_allclose(m.world_to_atlas(m.atlas_to_world(point)), point)
        self.assertEqual(m.voxel_at_world(m.atlas_to_world(point)), (264, 140, 228))

    def test_ray_each_axis(self):
        target = np.array((.66, .57, -.35))
        for axis, component, idx in [('AP', 0, 264), ('ML', 1, 228), ('DV', 2, 140)]:
            direction = np.zeros(3)
            direction[component] = 1
            np.testing.assert_allclose(m.ray_slice(target - direction, direction, axis, idx), target)
            self.assertIsNone(m.ray_slice(target + direction, direction, axis, idx))
        self.assertIsNone(m.ray_slice((0, 0, 0), (0, 0, -1), 'AP', 264))

    def test_ray_bounds_and_half_voxel(self):
        self.assertIsNone(m.voxel_at_world((-1, 0, 0)))
        self.assertIsNotNone(m.voxel_at_world((-.00124, 0, 0)))
        self.assertIsNone(m.voxel_at_world((-.00126, 0, 0)))

    def test_anchor_orientation_and_depth(self):
        anchor = np.array((0, 0, -3.4625))
        target = (6.6, 3.5, 5.7)
        for axis in ('AP', 'ML', 'DV'):
            for high in (False, True):
                for ap, ml, roll, depth in [(0, 0, 0, 0), (20, -30, 65, .7)]:
                    matrix = m.pose(target, anchor, m.base_rotation(axis, high), ap, ml, roll, depth)
                    rot = matrix[:3, :3]
                    np.testing.assert_allclose(rot.T @ rot, np.eye(3), atol=1e-12)
                    self.assertAlmostEqual(np.linalg.det(rot), 1)
                    actual = matrix @ np.append(anchor * .1, 1)
                    np.testing.assert_allclose(actual[:3], m.atlas_to_world(target) - rot[:, 2] * depth * .1)

    def test_tilt_semantics_and_roll(self):
        base = m.base_rotation('ML', True)
        ap = m.pose((6, 3, 5), (0, 0, 0), base, tilt_ap=20)
        ml = m.pose((6, 3, 5), (0, 0, 0), base, tilt_ml=20)
        self.assertGreater(-ap[0, 2], 0)
        self.assertGreater(-ml[1, 2], 0)
        rolled = m.pose((6, 3, 5), (0, 0, 0), base, tilt_ap=20, roll=90)
        np.testing.assert_allclose(ap[:3, 2], rolled[:3, 2])

    def test_finite_pose(self):
        with self.assertRaises(ValueError):
            m.pose((6, float('nan'), 5), (0, 0, 0), np.eye(3))


if __name__ == '__main__':
    unittest.main()
