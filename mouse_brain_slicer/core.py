"""Atlas coordinates and reslicing, independent of Blender.

Allen/BrainGlobe asr: volume axes AP, DV, right-to-left ML.
Positions use voxel centres, in mm from the atlas corner, not bregma.
"""
from pathlib import Path
import json
import numpy as np

SHAPE = (528, 320, 456)
SPACING_MM = 0.025
WORLD_PER_MM = 0.1  # Matches the already imported BlenderBrain mesh.
AXES = {"AP": (0, 1, 2), "ML": (2, 1, 0), "DV": (1, 0, 2)}
NORMALS = {"AP": (1, 0, 0), "ML": (0, 1, 0), "DV": (0, 0, -1)}


def voxel_index(axis, mm):
    if axis not in AXES or not np.isfinite(mm):
        raise ValueError("Expected AP/ML/DV and a finite position")
    n = SHAPE[AXES[axis][0]]
    return min(n - 1, max(0, int(np.floor(mm / SPACING_MM + 0.5))))


def atlas_to_world(ap, dv, ml):
    return (ap * WORLD_PER_MM, ml * WORLD_PER_MM, -dv * WORLD_PER_MM)


def section(volume, axis, index):
    """Return image rows top-to-bottom, columns left-to-right."""
    va, ra, ca = AXES[axis]
    if volume.ndim != 3 or not 0 <= index < volume.shape[va]:
        raise ValueError("Slice index outside volume")
    image = np.take(volume, index, axis=va)
    remaining = [a for a in range(3) if a != va]
    return np.transpose(image, (remaining.index(ra), remaining.index(ca)))


def plane_corners(axis, index, shape=SHAPE):
    """Pixel-edge quad; texture pixel centres match mesh voxel coordinates."""
    va, ra, ca = AXES[axis]
    result = []
    for col, row in ((-0.5, -0.5), (shape[ca] - 0.5, -0.5),
                     (shape[ca] - 0.5, shape[ra] - 0.5), (-0.5, shape[ra] - 0.5)):
        p = [0.0, 0.0, 0.0]
        p[va], p[ra], p[ca] = index, row, col
        result.append(atlas_to_world(*(x * SPACING_MM for x in p)))
    return result


def clipped_mask(labels, axis, cuts, shape=SHAPE):
    """cuts maps enabled axes to (index, keep_high)."""
    mask = labels > 0
    _, ra, ca = AXES[axis]
    for other, (idx, high) in cuts.items():
        if other == axis:
            continue
        va = AXES[other][0]
        coords = (np.arange(shape[ra])[:, None] if va == ra
                  else np.arange(shape[ca])[None, :])
        mask &= (coords >= idx) if high else (coords <= idx)
    return mask


def region_rgb(labels, colors):
    """Sparse IDs (including >500 million) never allocate a max-ID LUT."""
    ids, inv = np.unique(labels, return_inverse=True)
    palette = np.asarray([colors.get(int(i), (150, 150, 150)) for i in ids],
                         dtype=np.float32) / 255.0
    return palette[inv].reshape(labels.shape + (3,))


def make_rgba(raw, labels, colors, contrast, mode="OVERLAY", mix=0.35,
              mask=None, boundaries=True):
    if raw.shape != labels.shape or mode not in {"REFERENCE", "REGIONS", "OVERLAY"}:
        raise ValueError("Invalid image/label shape or display mode")
    lo, hi = contrast
    grey = np.clip((raw.astype(np.float32) - lo) / max(hi - lo, 1), 0, 1)
    grey3 = np.repeat(grey[..., None], 3, axis=-1)
    rgb = grey3 if mode == "REFERENCE" else region_rgb(labels, colors)
    if mode == "OVERLAY":
        rgb = (1 - mix) * grey3 + mix * rgb
    visible = labels > 0 if mask is None else mask
    if boundaries and mode != "REGIONS":
        edge = np.zeros(labels.shape, dtype=bool)
        edge[1:, :] |= labels[1:, :] != labels[:-1, :]
        edge[:, 1:] |= labels[:, 1:] != labels[:, :-1]
        rgb[edge & visible] = (0.0, 0.447, 0.698)  # Scientific blue.
    rgba = np.empty(labels.shape + (4,), dtype=np.float32)
    rgba[..., :3], rgba[..., 3] = rgb, visible.astype(np.float32)
    return rgba


class AtlasData:
    def __init__(self, folder, tifffile):
        self.folder = Path(folder).expanduser().resolve()
        self.metadata = json.loads((self.folder / "metadata.json").read_text())
        if (self.metadata["orientation"] != "asr"
                or tuple(self.metadata["shape"]) != SHAPE
                or list(self.metadata["resolution"]) != [25.0] * 3):
            raise ValueError("This version requires Allen mouse 25 um, asr, 528x320x456")
        def read(name):
            try:
                return tifffile.memmap(self.folder / name, mode="r")
            except ValueError:
                return tifffile.imread(self.folder / name)
        self.reference = read("reference.tiff")
        self.annotation = read("annotation.tiff")
        if self.reference.shape != SHAPE or self.annotation.shape != SHAPE:
            raise ValueError("Atlas TIFF shape differs from metadata")
        structures = json.loads((self.folder / "structures.json").read_text())
        self.colors = {s["id"]: s["rgb_triplet"] for s in structures}
        self.names = {s['id']: s.get('acronym', s.get('name', str(s['id']))) for s in structures}
        sample = self.reference[::8, ::8, ::8]
        sample_mask = self.annotation[::8, ::8, ::8] > 0
        self.contrast = tuple(float(x) for x in np.percentile(sample[sample_mask], [1, 99.5]))

    def rgba(self, axis, index, cuts, mode, mix, boundaries):
        raw = section(self.reference, axis, index)
        labels = section(self.annotation, axis, index)
        mask = clipped_mask(labels, axis, cuts)
        return make_rgba(raw, labels, self.colors, self.contrast, mode, mix, mask, boundaries)
