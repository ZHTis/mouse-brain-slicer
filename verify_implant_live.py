"""Deterministic checks in the existing window, keeping original brain geometry."""
from pathlib import Path
import hashlib
import json
import traceback
import numpy as np
import bpy
from mathutils import Vector
import mouse_brain_slicer as m
from mouse_brain_slicer import implant as i

HERE = Path(__file__).resolve().parent
report = {'tests': [], 'blender': bpy.app.version_string}


def mesh_hash(obj):
    xyz = np.empty(len(obj.data.vertices)*3, np.float32)
    obj.data.vertices.foreach_get('co', xyz)
    return hashlib.sha256(xyz.tobytes()).hexdigest()


try:
    scene, s = bpy.context.scene, bpy.context.scene.mbs_settings
    original_hash, original_matrix = mesh_hash(s.source), s.source.matrix_world.copy()
    m._SUSPEND = True
    s.ap_on, s.ml_on, s.dv_on = True, False, False
    s.ap_mm, s.ap_keep, s.export_axis = 6.6, 'HIGH', 'AP'
    s.output_folder = str(HERE / 'slices')
    m.refresh_scene(scene)
    data = m.atlas(s)
    # Pick nearby valid tissue, not a ventricle or transparent background.
    target_index = np.array((264,100,160))
    if data.annotation[tuple(target_index)] == 0:
        valid = np.argwhere(data.annotation[264] > 0)
        target_index[1:] = valid[np.argmin(np.sum((valid-target_index[1:])**2,axis=1))]
    target = i.geom.atlas_to_world(target_index*.025)
    count_before = len(bpy.data.objects)
    try:
        i.set_target(scene, (-1,0,0), 'AP')
        raise AssertionError('Out-of-brain click accepted')
    except ValueError:
        pass
    assert len(bpy.data.objects) == count_before
    report['tests'].append('outside tissue rejected before asset creation')
    i.set_target(scene, target, 'AP')
    p = scene.mbs_implant
    contacts = [o for o in p.root.children if o.get(i.TAG) == 'CONTACT']
    shafts = [o for o in p.root.children if o.get(i.TAG) == 'SHANK']
    assert len(contacts) == 64 and len(shafts) == 4
    report['tests'].append('4 shanks and 64 independent contacts in brain scene')
    anchor = Vector(json.loads(p.root['anchors_local_mm'])[p.anchor]) * .1
    assert ((p.root.matrix_world @ anchor) - Vector(target)).length < 1e-6
    report['tests'].append('recording centre aligned to section target')
    p.tilt_ap, p.tilt_ml, p.roll, p.depth = 20, -15, 35, .4
    matrix = p.root.matrix_world.copy()
    direction = matrix.to_3x3() @ Vector((0,0,-1))
    assert ((matrix @ anchor) - Vector(target) - direction*.04).length < 1e-6
    report['tests'].append('angle, roll and depth callbacks update the rig')
    s.ap_mm = 6.8
    m.refresh_scene(scene)
    assert p.root.matrix_world == matrix
    report['tests'].append('section moves while electrode stays fixed')
    counts = (len(bpy.data.objects),len(bpy.data.meshes),len(bpy.data.materials))
    i.update_pose(scene)
    m.refresh_scene(scene)
    assert counts == (len(bpy.data.objects),len(bpy.data.meshes),len(bpy.data.materials))
    report['tests'].append('pose and section refresh do not grow datablocks')
    p.visible = False
    assert all(o.hide_render for o in p.root.children)
    p.visible = True
    assert all(not o.hide_render for o in p.root.children)
    report['tests'].append('electrode visibility updates all children')
    s.ap_mm = 6.6
    m.refresh_scene(scene)
    i.set_target(scene, target, 'AP')
    points = i.contact_report(scene)
    assert len(points) == 64
    assert len({c['id'] for c in points}) == 64
    assert all(len(c['atlas_ap_dv_ml_mm']) == 3 for c in points)
    assert bpy.ops.mbs.export_contacts() == {'FINISHED'}
    report['tests'].append('64 world/atlas coordinates and atlas region labels exported')
    assert mesh_hash(s.source) == original_hash and s.source.matrix_world == original_matrix
    report['tests'].append('original brain mesh and transform preserved')
    report.update(ok=True, target_ap_dv_ml_mm=list(target_index*.025),
        contacts_in_tissue=sum(bool(c['region_id']) for c in points), source_sha256=original_hash,
        brain_scene=scene.name, model_root=p.root.name)
except Exception:
    report['ok'], report['traceback'] = False, traceback.format_exc()
    traceback.print_exc()
finally:
    m._SUSPEND = False
    m._DIRTY.clear()
    (HERE / 'implant-live-verification.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print('IMPLANT_LIVE_TEST', report.get('ok'), len(report['tests']), 'checks')
