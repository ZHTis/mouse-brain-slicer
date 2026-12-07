"""Run inside the current Blender console after enabling the add-on."""
from pathlib import Path
import hashlib
import json
import time
import traceback
import bpy
import numpy as np
import mouse_brain_slicer as mbs

DEST = Path(__file__).resolve().parent
report = {"blender": bpy.app.version_string, "tests": []}
started = time.perf_counter()


def mesh_hash(obj):
    xyz = np.empty(len(obj.data.vertices) * 3, dtype=np.float32)
    obj.data.vertices.foreach_get("co", xyz)
    return hashlib.sha256(xyz.tobytes()).hexdigest()


try:
    scene = bpy.context.scene
    s = scene.mbs_settings
    s.source = bpy.data.objects["root"]
    source_hash = mesh_hash(s.source)
    source_matrix = s.source.matrix_world.copy()
    if not s.ready:
        mbs.initialize(scene)
    mbs._SUSPEND = True
    for axis in mbs.core.AXES:
        for a in mbs.core.AXES:
            setattr(s, a.lower() + "_on", a == axis)
        for high in (True, False):
            setattr(s, axis.lower() + "_keep", "HIGH" if high else "LOW")
            mbs.refresh_scene(scene)
            normal = np.array(mbs.core.NORMALS[axis])
            idx = mbs.cuts(s)[axis][0]
            plane = idx * .0025
            xyz = np.empty(len(s.preview.data.vertices) * 3, dtype=np.float32)
            s.preview.data.vertices.foreach_get("co", xyz)
            distances = xyz.reshape(-1, 3) @ normal - plane
            assert len(distances) > 0
            assert (distances.min() >= -2e-6) if high else (distances.max() <= 2e-6)
            obj = mbs._object(mbs._collection(scene), axis)
            assert obj["index_zero_based"] == idx
            image = next(n.image for n in obj.data.materials[0].node_tree.nodes if n.type == "TEX_IMAGE")
            expected = mbs.atlas(s).rgba(axis, idx, mbs.cuts(s), s.mode, s.mix, s.boundaries)
            pixels = np.empty(len(image.pixels), dtype=np.float32)
            image.pixels.foreach_get(pixels)
            np.testing.assert_allclose(pixels.reshape(expected.shape), expected[::-1], atol=1e-6)
            report["tests"].append({"name": axis + (" high" if high else " low"),
                "vertices": len(distances), "image_px": list(image.size), "update_ms": s.last_ms})
    # Combined clipping leaves vertices satisfying every enabled halfspace.
    for a in mbs.core.AXES:
        setattr(s, a.lower() + "_on", True)
        setattr(s, a.lower() + "_keep", "HIGH")
    mbs.refresh_scene(scene)
    for axis, (idx, high) in mbs.cuts(s).items():
        assert min(v.co.dot(__import__("mathutils").Vector(mbs.core.NORMALS[axis]))
                   for v in s.preview.data.vertices) >= idx * .0025 - 2e-6
    report["tests"].append({"name": "three-plane intersection", "vertices": len(s.preview.data.vertices)})
    assert mesh_hash(s.source) == source_hash and s.source.matrix_world == source_matrix
    report["tests"].append({"name": "original mesh and transform preserved", "sha256": source_hash})
    # Repeat updates: no accumulation of meshes, materials, or images.
    counts = (len(bpy.data.meshes), len(bpy.data.materials), len(bpy.data.images))
    mbs.refresh_scene(scene)
    mbs.refresh_scene(scene)
    assert counts == (len(bpy.data.meshes), len(bpy.data.materials), len(bpy.data.images))
    report["tests"].append({"name": "repeat update has no datablock growth", "counts": counts})
    # Leave the user with the previously discussed coronal preview.
    s.ml_on = s.dv_on = False
    s.ap_on = True
    s.ap_keep = "HIGH"
    s.mode = "OVERLAY"
    s.export_axis = "AP"
    s.output_folder = str(DEST / "slices")
    mbs.refresh_scene(scene)
    assert bpy.ops.mbs.export() == {"FINISHED"}
    report["tests"].append({"name": "PNG plus coordinate sidecar export"})
    report["ok"] = True
except Exception:
    report["ok"] = False
    report["traceback"] = traceback.format_exc()
    traceback.print_exc()
finally:
    mbs._SUSPEND = False
    mbs._DIRTY.clear()
    report["elapsed_s"] = time.perf_counter() - started
    (DEST / "live-verification.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print("MBS_LIVE_TEST", report["ok"], len(report["tests"]), "checks")
