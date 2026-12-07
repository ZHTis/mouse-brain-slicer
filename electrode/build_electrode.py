"""Run in the existing Blender window; add a separate electrode scene.

Source geometry is configured by parameters.json. This script preserves all
existing objects, scenes and slice settings, and writes uniquely named outputs.
"""
from pathlib import Path
import sys
import json
import math
import bpy
import bmesh
from mathutils import Vector, Matrix

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from electrode_geometry import ForkSpec, WORLD_PER_MM, shank_centres_mm, contacts_mm, shank_prism_mm, anchors_mm

TAG = "mbs_electrode_asset"


def unused(stem, suffix):
    for i in range(10000):
        p = HERE / (stem + ("" if i == 0 else "-" + str(i + 1)) + suffix)
        if not p.exists():
            return p
    raise RuntimeError("Output naming limit reached")


def rgba(hex_value):
    values = [int(hex_value[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in values) + (1,)


def material(name, color, metal, rough):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.diffuse_color = rgba(color)
    p = mat.node_tree.nodes.get("Principled BSDF")
    p.inputs["Base Color"].default_value = rgba(color)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    return mat


def mesh_object(col, name, vertices_mm, faces, mat, parent):
    mesh = bpy.data.meshes.new(name + " mesh")
    mesh.from_pydata([tuple(v * WORLD_PER_MM for v in p) for p in vertices_mm], [], faces)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj[TAG] = True
    obj.parent = parent
    col.objects.link(obj)
    if mat:
        mesh.materials.append(mat)
    return obj


def box(col, name, size_mm, centre_mm, mat, parent):
    verts = [(centre_mm[0] + dx * size_mm[0] / 2,
              centre_mm[1] + dy * size_mm[1] / 2,
              centre_mm[2] + dz * size_mm[2] / 2)
             for dz in (-1, 1) for dy in (-1, 1) for dx in (-1, 1)]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1),
             (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return mesh_object(col, name, verts, faces, mat, parent)


def contact_disk(col, name, centre_mm, diameter_um, height_um, mat, parent):
    n = 32
    r, half = diameter_um / 2000, height_um / 2000
    x, y, z = centre_mm
    verts = [(x + r * math.cos(2 * math.pi * i / n), y + yy,
              z + r * math.sin(2 * math.pi * i / n))
             for yy in (-half, half) for i in range(n)]
    faces = [tuple(reversed(range(n))), tuple(range(n, 2 * n))]
    faces += [(i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n)]
    return mesh_object(col, name, verts, faces, mat, parent)


def place(root, target_world, direction_world=(0, 0, -1), anchor="EntryAnchor"):
    """Future slice-click adapter: rigid placement in the brain's world scale."""
    direction = Vector(direction_world)
    if direction.length < 1e-9:
        raise ValueError("Insertion direction must be nonzero")
    anchors = json.loads(root["anchors_local_mm"])
    if anchor not in anchors:
        raise ValueError("Unknown electrode anchor")
    rotation = direction.normalized().to_track_quat("-Z", "Y")
    offset = rotation @ (Vector(anchors[anchor]) * WORLD_PER_MM)
    root.matrix_world = Matrix.Translation(Vector(target_world) - offset) @ rotation.to_matrix().to_4x4()


def create_asset(spec, config):
    spec.validate()
    scene = bpy.data.scenes.new("Electrode | 4x16 standalone")
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = .01  # 1 Blender unit = 10 mm.
    scene.unit_settings.length_unit = "MILLIMETERS"
    col = bpy.data.collections.new("Electrode | 4 shanks x 16 contacts")
    col[TAG] = True
    scene.collection.children.link(col)
    root = bpy.data.objects.new("ElectrodeRig | entry anchor | 4x16", None)
    root.empty_display_type = "PLAIN_AXES"
    root.empty_display_size = .015
    root[TAG] = True
    root["world_units_per_mm"] = WORLD_PER_MM
    root["insertion_axis_local"] = [0.0, 0.0, -1.0]
    root["parameters_json"] = json.dumps(config, ensure_ascii=False)
    root["anchors_local_mm"] = json.dumps(anchors_mm(spec))
    root["geometry_status"] = "Illustrative shaft dimensions; 4x16 / 30um / 45um from user"
    col.objects.link(root)
    shaft_mat = material("Electrode | illustrative amber substrate", "A98742", .4, .38)
    pad_mat = material("Electrode | illustrative pale contacts", "E8ECEE", .72, .24)
    for i, x in enumerate(shank_centres_mm(spec), 1):
        verts, faces = shank_prism_mm(spec, x)
        obj = mesh_object(col, f"Shank {i:02d}", verts, faces, shaft_mat, root)
        obj["role"] = "shank"
        obj["shank_id"] = i
    width = ((spec.shanks - 1) * spec.shank_pitch_um + spec.shank_width_um) / 1000
    bridge = box(col, "Fork crossbar | no PCB", (width, spec.shank_thickness_um / 1000,
        spec.bridge_height_um / 1000), (0, 0, spec.bridge_height_um / 2000), shaft_mat, root)
    bridge["role"] = "illustrative_crossbar"
    for c in contacts_mm(spec):
        obj = contact_disk(col, c["id"], c["local_mm"], spec.contact_diameter_um,
                           spec.contact_height_um, pad_mat, root)
        obj["role"] = "contact"
        obj["shank_id"] = c["shank"]
        obj["contact_id"] = c["contact"]
        obj["centre_local_mm"] = c["local_mm"]
    for name, pos in anchors_mm(spec).items():
        obj = bpy.data.objects.new(name, None)
        obj.parent = root
        obj.location = Vector(pos) * WORLD_PER_MM
        obj.empty_display_type = "SPHERE"
        obj.empty_display_size = .003
        obj.hide_viewport = True
        obj["role"] = "anchor"
        col.objects.link(obj)
    return scene, col, root


def stage(scene):
    target = Vector((0, 0, -.19))
    cam_data = bpy.data.cameras.new("Electrode preview camera")
    cam = bpy.data.objects.new("Electrode preview camera", cam_data)
    scene.collection.objects.link(cam)
    cam.location = (.085, -.75, -.09)
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = .47
    cam_data.clip_start = .001
    scene.camera = cam
    for name, pos, power, size in (("Key", (.15, -.4, .25), 5, .3),
                                   ("Fill", (-.25, -.25, -.2), 3, .25),
                                   ("Rim", (.2, .15, -.1), 7, .2)):
        light_data = bpy.data.lights.new("Electrode " + name, "AREA")
        light_data.energy, light_data.shape, light_data.size = power, "DISK", size
        obj = bpy.data.objects.new(light_data.name, light_data)
        obj.location = pos
        obj.rotation_euler = (target - obj.location).to_track_quat("-Z", "Y").to_euler()
        scene.collection.objects.link(obj)
    scene.world = bpy.data.worlds.new("Electrode white background")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes.get("Background").inputs["Color"].default_value = (1, 1, 1, 1)
    scene.world.node_tree.nodes.get("Background").inputs["Strength"].default_value = 1
    for engine in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            scene.render.engine = engine
            break
        except TypeError:
            continue
    else:
        raise RuntimeError("An EEVEE renderer is required for this preview")
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 1000, 1400, 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "Standard"
    scene.render.film_transparent = False


def verify(spec, scene, col, root):
    contacts = [o for o in col.objects if o.get("role") == "contact"]
    shafts = [o for o in col.objects if o.get("role") == "shank"]
    assert len(contacts) == spec.shanks * spec.contacts_per_shank
    assert len(shafts) == spec.shanks
    for shank in range(1, spec.shanks + 1):
        objs = sorted((o for o in contacts if o["shank_id"] == shank), key=lambda o:o["contact_id"])
        assert len(objs) == spec.contacts_per_shank
        centres = [Vector(o["centre_local_mm"]) for o in objs]
        # Blender/mathutils stores mesh positions as float32; 0.001 um is a
        # display-geometry tolerance, independent of manufacturing accuracy.
        assert all(abs((b - a).length * 1000 - spec.pitch_um) < 1e-3 for a, b in zip(centres, centres[1:]))
        for obj in objs:
            coords = [v.co for v in obj.data.vertices]
            span_x = max(v.x for v in coords) - min(v.x for v in coords)
            assert abs(span_x / WORLD_PER_MM * 1000 - spec.contact_diameter_um) < 1e-3
    identity = root.matrix_world.copy()
    test_point, direction = Vector((.66, .44, -.3)), Vector((.1, .2, -1)).normalized()
    for anchor in ("EntryAnchor", "TipCenter", "RecordingCenter"):
        place(root, test_point, direction, anchor)
        local = Vector(anchors_mm(spec)[anchor]) * WORLD_PER_MM
        assert ((root.matrix_world @ local) - test_point).length < 1e-6
        assert ((root.matrix_world.to_3x3() @ Vector((0,0,-1))) - direction).length < 1e-6
    root.matrix_world = identity
    return {"ok": True, "shanks": len(shafts), "contacts": len(contacts),
        "contacts_per_shank": spec.contacts_per_shank, "contact_diameter_um": spec.contact_diameter_um,
        "contact_pitch_um": spec.pitch_um, "recording_span_um": spec.recording_span_um,
        "anchor_transform_tests": 3, "world_units_per_mm": WORLD_PER_MM}


def finish_asset(previous_scene, previous_file, config, spec, scene, col, root):
    report = verify(spec, scene, col, root)
    for name in ("electrode_geometry.py", "build_electrode.py", "parameters.json"):
        text = bpy.data.texts.new("Electrode source | " + name)
        text.from_string((HERE / name).read_text())
    # The asset library contains only its scene and dependent model/lighting IDs.
    asset_path = unused("electrode-4x16-asset", ".blend")
    bpy.data.libraries.write(str(asset_path), {scene}, fake_user=True, compress=True)
    points = {**config, "derived": report, "contacts": contacts_mm(spec), "anchors_mm": anchors_mm(spec)}
    manifest_path = unused("electrode-4x16-manifest", ".json")
    manifest_path.write_text(json.dumps(points, ensure_ascii=False, indent=2))
    bpy.context.window.scene = scene
    for obj in bpy.context.selected_objects:
        obj.select_set(False)
    root.select_set(True)
    bpy.context.view_layer.objects.active = root
    area = bpy.context.area
    if area:
        area.type = "VIEW_3D"
        sp = area.spaces.active
        sp.show_region_ui = False
        sp.shading.type = "MATERIAL"
        sp.overlay.show_floor = False
        sp.overlay.show_axis_x = sp.overlay.show_axis_y = False
        sp.region_3d.view_location = (0, 0, -.19)
        sp.region_3d.view_rotation = Vector((.085, -.75, .10)).to_track_quat("Z", "Y")
        sp.region_3d.view_distance = .65
        sp.region_3d.view_perspective = "ORTHO"
    project_path = unused("mouse-brain-slicer-with-electrode", ".blend")
    bpy.ops.wm.save_as_mainfile(filepath=str(project_path))
    report.update({"asset_blend": str(asset_path), "combined_blend": str(project_path),
        "previous_scene_preserved": previous_scene.name, "previous_file_preserved": previous_file,
        "manifest": str(manifest_path), "scope": "Model asset; slice-click placement UI is a next step"})
    (HERE / "model-verification.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print("ELECTRODE_ASSET_OK", report)


def main():
    previous_scene = bpy.context.scene
    previous_file = bpy.data.filepath
    config = json.loads((HERE / "parameters.json").read_text())
    spec = ForkSpec(**config["geometry"]).validate()
    scene, col, root = create_asset(spec, config)
    stage(scene)
    finish_asset(previous_scene, previous_file, config, spec, scene, col, root)


if __name__ == "__main__":
    main()
