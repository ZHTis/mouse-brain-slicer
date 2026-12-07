"""Slice picking and electrode rigid transforms; independent of Blender."""
import math
import numpy as np

WORLD_PER_MM = 0.1
SHAPE = (528, 320, 456)  # AP, DV, ML
SPACING_MM = .025


def world_to_atlas(point):
    x, y, z = point
    return np.array((x, -z, y), dtype=float) / WORLD_PER_MM


def atlas_to_world(point):
    ap, dv, ml = point
    return np.array((ap, ml, -dv), dtype=float) * WORLD_PER_MM


def voxel_at_world(point):
    mm = world_to_atlas(point)
    if not np.all(np.isfinite(mm)):
        return None
    idx = np.floor(mm / SPACING_MM + .5).astype(int)
    return tuple(int(x) for x in idx) if np.all((idx >= 0) & (idx < SHAPE)) else None


def ray_slice(origin, direction, axis, index):
    component = {"AP": 0, "ML": 1, "DV": 2}[axis]
    o, d = np.asarray(origin, float), np.asarray(direction, float)
    if not np.all(np.isfinite(o)) or not np.all(np.isfinite(d)):
        raise ValueError("Ray must be finite")
    if abs(d[component]) < 1e-9:
        return None
    plane = index * SPACING_MM * WORLD_PER_MM * (-1 if axis == "DV" else 1)
    t = (plane - o[component]) / d[component]
    if t < 0:
        return None
    point = o + t * d
    return point if voxel_at_world(point) is not None else None


def base_rotation(axis, keep_high):
    """Keep the array in AP/ML plane, with contacts toward the exposed side."""
    normal = {"AP": (1, 0, 0), "ML": (0, 1, 0), "DV": (0, 0, -1)}[axis]
    front = np.array(normal, float) * (-1 if keep_high else 1)
    down = np.array((0., 0., -1.))
    front -= down * np.dot(front, down)
    if np.linalg.norm(front) < 1e-6:
        front = np.array((0., -1., 0.))
    front /= np.linalg.norm(front)
    x, y, z = np.cross(front, down), -front, -down
    return np.column_stack((x, y, z))


def pose(target_mm, anchor_mm, base, tilt_ap=0, tilt_ml=0, roll=0, depth_mm=0):
    numbers = np.concatenate((target_mm, anchor_mm, [tilt_ap, tilt_ml, roll, depth_mm]))
    if not np.all(np.isfinite(numbers)):
        raise ValueError("Pose parameters must be finite")
    a, b, r = map(math.radians, (-tilt_ap, tilt_ml, -roll))
    ry = np.array(((math.cos(a), 0, math.sin(a)), (0, 1, 0), (-math.sin(a), 0, math.cos(a))))
    rx = np.array(((1, 0, 0), (0, math.cos(b), -math.sin(b)), (0, math.sin(b), math.cos(b))))
    rz = np.array(((math.cos(r), -math.sin(r), 0), (math.sin(r), math.cos(r), 0), (0, 0, 1)))
    rot = rx @ ry @ np.asarray(base, float) @ rz
    direction = -rot[:, 2]
    target = atlas_to_world(target_mm) + direction * depth_mm * WORLD_PER_MM
    translation = target - rot @ (np.asarray(anchor_mm) * WORLD_PER_MM)
    result = np.eye(4)
    result[:3, :3], result[:3, 3] = rot, translation
    return result
