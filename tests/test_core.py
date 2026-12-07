import importlib.util
from pathlib import Path
import unittest
import numpy as np

spec = importlib.util.spec_from_file_location("mbs_core",
    Path(__file__).resolve().parents[1] / "mouse_brain_slicer" / "core.py")
core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)


class Coordinates(unittest.TestCase):
    def test_voxel_snap_and_limits(self):
        self.assertEqual(core.voxel_index("AP", 6.6), 264)
        self.assertEqual(core.voxel_index("ML", 5.7), 228)
        self.assertEqual(core.voxel_index("DV", 3.5), 140)
        self.assertEqual(core.voxel_index("AP", 1e4), 527)
        self.assertEqual(core.voxel_index("ML", -100), 0)
        with self.assertRaises(ValueError):
            core.voxel_index("AP", float("nan"))

    def test_axis_order_and_no_mirroring(self):
        v = np.arange(4 * 3 * 5).reshape(4, 3, 5)
        for axis, p, shape in (("AP", 2, (3, 5)), ("ML", 2, (3, 4)), ("DV", 1, (4, 5))):
            im = core.section(v, axis, p)
            self.assertEqual(im.shape, shape)
            va, ra, ca = core.AXES[axis]
            for row in range(shape[0]):
                for col in range(shape[1]):
                    coords = [0, 0, 0]
                    coords[va], coords[ra], coords[ca] = p, row, col
                    self.assertEqual(im[row, col], v[tuple(coords)])

    def test_pixel_centres_match_world_voxels(self):
        for axis in core.AXES:
            corners = np.asarray(core.plane_corners(axis, 12))
            va, ra, ca = core.AXES[axis]
            for row, col in ((0, 0), (5, 7), (core.SHAPE[ra] - 1, core.SHAPE[ca] - 1)):
                u, v = (col + .5) / core.SHAPE[ca], (row + .5) / core.SHAPE[ra]
                p = corners[0] + u * (corners[1] - corners[0]) + v * (corners[3] - corners[0])
                coords = [0, 0, 0]
                coords[va], coords[ra], coords[ca] = 12, row, col
                expected = core.atlas_to_world(*(x * .025 for x in coords))
                np.testing.assert_allclose(p, expected, atol=1e-12)

    def test_cut_masks_all_axes_and_sides(self):
        shape = (4, 3, 5)
        volume = np.ones(shape, dtype=np.uint32)
        for axis in core.AXES:
            for high in (True, False):
                cuts = {a: (1, high) for a in core.AXES}
                labels = core.section(volume, axis, 1)
                mask = core.clipped_mask(labels, axis, cuts, shape)
                _, ra, ca = core.AXES[axis]
                for row in range(shape[ra]):
                    for col in range(shape[ca]):
                        expected = row >= 1 and col >= 1 if high else row <= 1 and col <= 1
                        self.assertEqual(bool(mask[row, col]), expected)

    def test_sparse_labels_and_transparency(self):
        labels = np.array([[0, 526157196], [2, 2]], dtype=np.uint32)
        raw = np.array([[100, 200], [300, 400]], dtype=np.uint16)
        rgba = core.make_rgba(raw, labels, {526157196: (0, 255, 0), 2: (255, 0, 0)},
                              (0, 400), "REGIONS", boundaries=False)
        self.assertEqual(rgba.dtype, np.float32)
        self.assertEqual(rgba[0, 0, 3], 0)
        np.testing.assert_array_equal(rgba[0, 1], [0, 1, 0, 1])
        self.assertTrue(np.all(np.isfinite(rgba)))


if __name__ == "__main__":
    unittest.main()
