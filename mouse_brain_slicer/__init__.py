bl_info = {
    "name": "Mouse Brain Slicer",
    "author": "heting / Codex",
    "version": (0, 2, 1),
    "blender": (4, 2, 0),
    "location": "3D View > N sidebar > Brain Slicer",
    "description": "Three-axis Allen mouse atlas section sliders",
    "category": "3D View",
}

from pathlib import Path
import importlib
import json
import sys
import time
import traceback
import bpy
import bmesh
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, EnumProperty, FloatProperty, PointerProperty, StringProperty
from mathutils import Vector
from . import core
from . import implant

TAG = "mouse_brain_slicer_v1"
_ATLAS = {}
_DIRTY = set()
_BUSY = False
_SUSPEND = False
AXIS_LABEL = {"AP": "AP 冠状面", "ML": "ML 矢状面", "DV": "DV 水平面"}


def _tifffile():
    vendor = Path(__file__).parent / '_vendor'
    if vendor.is_dir() and str(vendor) not in sys.path:
        sys.path.insert(0,str(vendor))
    try:
        return importlib.import_module("tifffile")
    except ImportError:
        deps = (Path(bpy.utils.user_resource("CONFIG")).parent / "extensions" /
                "user_default" / "BlenderBrain" / "_deps")
        if not deps.is_dir():
            raise RuntimeError("tifffile unavailable; install BlenderBrain dependencies first")
        if str(deps) not in sys.path:
            sys.path.append(str(deps))
        return importlib.import_module("tifffile")


def atlas(settings):
    configured = Path(bpy.path.abspath(settings.atlas_folder)).expanduser().resolve()
    candidates = [configured]
    if bpy.data.filepath:
        base = Path(bpy.data.filepath).parent
        candidates += [base / 'data' / 'allen_mouse_25um_v1.2',
                       base.parent / 'data' / 'allen_mouse_25um_v1.2']
    candidates += [Path.home() / '.brainglobe' / 'allen_mouse_25um_v1.2']
    found = next((p for p in candidates if (p / 'metadata.json').is_file()), None)
    if found is None:
        raise RuntimeError('图谱数据未解压：请运行 scripts/unpack_atlas.py，或在面板选择图谱目录')
    path = str(found.resolve())
    if path not in _ATLAS:
        _ATLAS[path] = core.AtlasData(path, _tifffile())
    return _ATLAS[path]


def cuts(settings):
    return {a: (core.voxel_index(a, getattr(settings, a.lower() + "_mm")),
                getattr(settings, a.lower() + "_keep") == "HIGH")
            for a in core.AXES if getattr(settings, a.lower() + "_on")}


def _changed(self, context):
    if _SUSPEND or not self.ready:
        return
    scene = self.id_data
    _DIRTY.add(scene.name)
    if not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=0.12)


def _tick():
    if _BUSY:
        return 0.12
    names = list(_DIRTY)
    _DIRTY.clear()
    for name in names:
        scene = bpy.data.scenes.get(name)
        if scene and scene.mbs_settings.ready:
            try:
                refresh_scene(scene)
            except Exception as exc:
                scene.mbs_settings.status = "更新失败：" + str(exc)[:160]
                traceback.print_exc()
    return 0.12 if _DIRTY else None


class MBSSettings(bpy.types.PropertyGroup):
    atlas_folder: StringProperty(name="图谱目录", subtype="DIR_PATH",
        default=str(Path.home() / ".brainglobe" / "allen_mouse_25um_v1.2"))
    source: PointerProperty(name="原始脑模型", type=bpy.types.Object,
        poll=lambda self, obj: obj.type == "MESH" and not obj.get(TAG))
    preview: PointerProperty(type=bpy.types.Object)
    ready: BoolProperty(default=False)
    status: StringProperty(default="点击初始化")
    ap_on: BoolProperty(name="AP 冠状面", default=True, update=_changed)
    ml_on: BoolProperty(name="ML 矢状面", default=False, update=_changed)
    dv_on: BoolProperty(name="DV 水平面", default=False, update=_changed)
    ap_mm: FloatProperty(name="AP (mm)", min=0, max=13.175, default=6.6,
        precision=3, step=2, update=_changed)
    ml_mm: FloatProperty(name="ML (mm)", min=0, max=11.375, default=5.7,
        precision=3, step=2, update=_changed)
    dv_mm: FloatProperty(name="DV (mm)", min=0, max=7.975, default=3.5,
        precision=3, step=2, update=_changed)
    ap_keep: EnumProperty(name="保留方向", items=[("HIGH", "后侧", "Posterior"),
        ("LOW", "前侧", "Anterior")], default="HIGH", update=_changed)
    ml_keep: EnumProperty(name="保留方向", items=[("HIGH", "左侧", "Anatomical left"),
        ("LOW", "右侧", "Anatomical right")], default="HIGH", update=_changed)
    dv_keep: EnumProperty(name="保留方向", items=[("HIGH", "腹侧", "Ventral"),
        ("LOW", "背侧", "Dorsal")], default="HIGH", update=_changed)
    mode: EnumProperty(name="切片显示", items=[("REFERENCE", "原始切片", "Allen reference"),
        ("REGIONS", "脑区颜色", "Allen atlas label colors"),
        ("OVERLAY", "叠加", "Reference with atlas colors")], default="OVERLAY", update=_changed)
    mix: FloatProperty(name="分区叠加强度", min=0, max=1, default=0.30, update=_changed)
    boundaries: BoolProperty(name="脑区边界", default=False, update=_changed)
    show_body: BoolProperty(name="显示保留脑体", default=True, update=_changed)
    export_axis: EnumProperty(name="查看 / 导出切面", items=[(a, AXIS_LABEL[a], a)
        for a in core.AXES], default="AP")
    output_folder: StringProperty(name="PNG 输出目录", subtype="DIR_PATH", default="//slices/")
    last_ms: FloatProperty(default=0)
    hidden_state: StringProperty(default="{}")


def _collection(scene):
    col = next((c for c in scene.collection.children if c.get(TAG)), None)
    if col is None:
        col = bpy.data.collections.new("Brain Slicer | interactive")
        col[TAG] = True
        scene.collection.children.link(col)
    return col


def _object(col, role):
    return next((o for o in col.objects if o.get(TAG) == role), None)


def _material(name, slice_image=None):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    if slice_image is None:
        p = nodes.get("Principled BSDF")
        p.inputs["Base Color"].default_value = (0.64, 0.66, 0.67, 1)
        p.inputs["Roughness"].default_value = 0.78
        return mat
    mat.surface_render_method = "DITHERED"
    nodes.clear()
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = slice_image
    tex.interpolation = "Closest"
    emit = nodes.new("ShaderNodeEmission")
    emit.inputs["Strength"].default_value = 1.0
    transparent = nodes.new("ShaderNodeBsdfTransparent")
    mix = nodes.new("ShaderNodeMixShader")
    out = nodes.new("ShaderNodeOutputMaterial")
    links = mat.node_tree.links
    links.new(tex.outputs["Color"], emit.inputs["Color"])
    links.new(tex.outputs["Alpha"], mix.inputs[0])
    links.new(transparent.outputs[0], mix.inputs[1])
    links.new(emit.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], out.inputs["Surface"])
    return mat


def _ensure_plane(col, axis, rgba):
    obj = _object(col, axis)
    h, w = rgba.shape[:2]
    if obj is None:
        img = bpy.data.images.new("MBS " + axis, width=w, height=h, alpha=True, float_buffer=True)
        img.colorspace_settings.name = "Non-Color"
        mesh = bpy.data.meshes.new("MBS " + axis + " plane")
        mesh.from_pydata([(0, 0, 0)] * 4, [], [(0, 1, 2, 3)])
        uv = mesh.uv_layers.new(name="Atlas UV")
        for item, value in zip(uv.data, ((0, 1), (1, 1), (1, 0), (0, 0))):
            item.uv = value
        obj = bpy.data.objects.new("Slice " + AXIS_LABEL[axis], mesh)
        obj[TAG] = axis
        obj.hide_select = True
        col.objects.link(obj)
        mesh.materials.append(_material("MBS " + axis + " image", img))
    tex = next(n for n in obj.data.materials[0].node_tree.nodes if n.type == "TEX_IMAGE")
    img = tex.image
    if not img.is_float:
        # Upgrade only this tool's image if a pre-release byte buffer exists.
        old = img
        img = bpy.data.images.new("MBS " + axis + " float", width=w, height=h,
                                  alpha=True, float_buffer=True)
        img.colorspace_settings.name = "Non-Color"
        tex.image = img
        if old.users == 0:
            bpy.data.images.remove(old)
    img.pixels.foreach_set(rgba[::-1].ravel())
    img.update()
    return obj, img


def refresh_scene(scene):
    global _BUSY
    s = scene.mbs_settings
    if s.source is None or s.source.type != "MESH":
        raise ValueError("请选择完整的原始脑模型")
    if s.source.mode != "OBJECT":
        raise ValueError("请先退出原模型的编辑模式")
    started = time.perf_counter()
    _BUSY = True
    try:
        data = atlas(s)
        enabled = cuts(s)
        col = _collection(scene)
        brain = _object(col, "BODY")
        if brain is None:
            mesh = bpy.data.meshes.new("MBS clipped mesh")
            brain = bpy.data.objects.new("Brain | interactive clipped copy", mesh)
            brain[TAG] = "BODY"
            brain.hide_select = True
            col.objects.link(brain)
            mesh.materials.append(_material("MBS brain tissue"))
        bm = bmesh.new()
        try:
            bm.from_mesh(s.source.data)
            bm.transform(s.source.matrix_world)
            for axis, (index, high) in enabled.items():
                normal = Vector(core.NORMALS[axis])
                point = normal * (index * core.SPACING_MM * core.WORLD_PER_MM)
                bmesh.ops.bisect_plane(bm, geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
                    dist=1e-7, plane_co=point, plane_no=normal,
                    clear_inner=high, clear_outer=not high)
            bm.to_mesh(brain.data)
        finally:
            bm.free()
        for poly in brain.data.polygons:
            poly.use_smooth = True
        brain.data.update()
        brain.hide_set(not s.show_body)
        brain.hide_render = not s.show_body
        s.preview = brain
        for axis in core.AXES:
            if axis not in enabled:
                obj = _object(col, axis)
                if obj:
                    obj.hide_set(True)
                    obj.hide_render = True
                continue
            index, high = enabled[axis]
            rgba = data.rgba(axis, index, enabled, s.mode, s.mix, s.boundaries)
            obj, img = _ensure_plane(col, axis, rgba)
            offset = Vector(core.NORMALS[axis]) * (-1e-5 if high else 1e-5)
            for vertex, pos in zip(obj.data.vertices, core.plane_corners(axis, index)):
                vertex.co = Vector(pos) + offset
            obj.data.update()
            obj["atlas"] = "allen_mouse_25um_v1.2"
            obj["index_zero_based"] = index
            obj["position_atlas_mm"] = index * core.SPACING_MM
            obj["coordinate_system"] = "Atlas corner, asr; not bregma"
            obj.hide_set(False)
            obj.hide_render = False
        s.last_ms = (time.perf_counter() - started) * 1000
        s.status = "已更新 · " + " / ".join(f"{a}:{i}" for a, (i, h) in enabled.items())
        for screen in bpy.data.screens:
            for area in screen.areas:
                if area.type == "VIEW_3D":
                    area.tag_redraw()
    finally:
        _BUSY = False


def initialize(scene):
    global _SUSPEND
    s = scene.mbs_settings
    if s.ready:
        raise ValueError("已经初始化；可直接调整滑块")
    source = s.source or bpy.data.objects.get("root")
    if source is None or source.type != "MESH":
        raise ValueError("请选择完整脑模型后初始化")
    data = atlas(s)  # Validate all inputs before changing visibility.
    bounds = [source.matrix_world @ Vector(v) for v in source.bound_box]
    expected = (1.32, 1.14, 0.80)
    extent = [max(v[a] for v in bounds) - min(v[a] for v in bounds) for a in range(3)]
    if any(not 0.6 * target < span < 1.15 * target for span, target in zip(extent, expected)):
        raise ValueError("模型尺度与现有图谱不符；需要 BlenderBrain 1e-4 导入尺度")
    if min(v.x for v in bounds) < -0.05 or min(v.y for v in bounds) < -0.05 or max(v.z for v in bounds) > 0.05:
        raise ValueError("模型原点或旋转与图谱坐标不符")
    s.source = source
    # Preserve visibility of source and the earlier fixed preview, not unrelated geometry.
    originals = [source]
    for col in scene.collection.children:
        if col.name.startswith("Section Preview |"):
            originals.extend(o for o in col.all_objects if o.type == "MESH")
    saved = {o.name: [o.hide_get(), o.hide_render] for o in originals}
    s.hidden_state = json.dumps(saved)
    try:
        for obj in originals:
            obj.hide_set(True)
            obj.hide_render = True
        s.ready = True
        refresh_scene(scene)
    except Exception:
        restore(scene)
        raise
    return data


def restore(scene):
    s = scene.mbs_settings
    s.ready = False
    for name, states in json.loads(s.hidden_state).items():
        obj = bpy.data.objects.get(name)
        if obj:
            obj.hide_set(states[0])
            obj.hide_render = states[1]
    col = next((c for c in scene.collection.children if c.get(TAG)), None)
    if col:
        for obj in col.objects:
            obj.hide_set(True)
            obj.hide_render = True
    s.status = "已恢复初始化前的显示"


class MBS_OT_initialize(bpy.types.Operator):
    bl_idname = "mbs.initialize"
    bl_label = "初始化切面工具"
    bl_options = {"REGISTER", "UNDO"}
    def execute(self, context):
        try:
            initialize(context.scene)
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class MBS_OT_refresh(bpy.types.Operator):
    bl_idname = "mbs.refresh"
    bl_label = "立即更新"
    def execute(self, context):
        try:
            refresh_scene(context.scene)
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class MBS_OT_restore(bpy.types.Operator):
    bl_idname = "mbs.restore"
    bl_label = "恢复原显示"
    bl_options = {"REGISTER", "UNDO"}
    def execute(self, context):
        restore(context.scene)
        return {"FINISHED"}


class MBS_OT_face(bpy.types.Operator):
    bl_idname = "mbs.face"
    bl_label = "正对所选切面"
    def execute(self, context):
        s = context.scene.mbs_settings
        axis = s.export_axis
        if axis not in cuts(s):
            self.report({"WARNING"}, "请先勾选对应切面")
            return {"CANCELLED"}
        high = getattr(s, axis.lower() + "_keep") == "HIGH"
        direction = Vector(core.NORMALS[axis]) * (-1 if high else 1)
        target = Vector((0.66, 0.57, -0.40))
        index = cuts(s)[axis][0]
        world_axis = {"AP": 0, "ML": 1, "DV": 2}[axis]
        target[world_axis] = index * .0025 * (-1 if axis == "DV" else 1)
        r = context.space_data.region_3d
        r.view_rotation = direction.to_track_quat("Z", "Y")
        r.view_location = target
        r.view_distance = 1.75
        r.view_perspective = "ORTHO"
        return {"FINISHED"}


def _unused_path(folder, stem, ext):
    for i in range(10000):
        path = folder / (stem + ("" if i == 0 else "-" + str(i + 1)) + ext)
        if not path.exists() and not path.with_suffix(".json").exists():
            return path
    raise RuntimeError("Too many existing output names")


class MBS_OT_export(bpy.types.Operator):
    bl_idname = "mbs.export"
    bl_label = "导出所选切片 PNG"
    def execute(self, context):
        s = context.scene.mbs_settings
        axis = s.export_axis
        try:
            if axis not in cuts(s):
                raise ValueError("请先勾选对应切面")
            refresh_scene(context.scene)
            obj = _object(_collection(context.scene), axis)
            img = next(n.image for n in obj.data.materials[0].node_tree.nodes if n.type == "TEX_IMAGE")
            folder = Path(bpy.path.abspath(s.output_folder)).expanduser()
            folder.mkdir(parents=True, exist_ok=True)
            index = cuts(s)[axis][0]
            path = _unused_path(folder, f"{axis}_{index:03d}_{s.mode.lower()}", ".png")
            img.filepath_raw = str(path)
            img.file_format = "PNG"
            img.save()
            meta = {"atlas": "allen_mouse_25um_v1.2", "orientation": "asr",
                "coordinate_system": "mm from atlas corner; not bregma", "axis": axis,
                "index_zero_based": index, "position_mm": index * core.SPACING_MM,
                "cuts": cuts(s), "mode": s.mode, "mix": s.mix, "boundaries": s.boundaries,
                "citation": atlas(s).metadata["citation"], "image_size_px": list(img.size)}
            path.with_suffix(".json").write_text(json.dumps(meta, ensure_ascii=False, indent=2))
            s.status = "已导出 " + path.name
            self.report({"INFO"}, str(path))
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class MBS_PT_panel(bpy.types.Panel):
    bl_label = "Mouse Brain Slicer"
    bl_idname = "MBS_PT_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Brain Slicer"
    def draw(self, context):
        lay = self.layout
        s = context.scene.mbs_settings
        lay.label(text="Allen mouse · 25 µm · v1.2")
        lay.label(text="坐标：图谱角点 mm（非 bregma）", icon="INFO")
        if not s.ready:
            lay.prop(s, "atlas_folder")
            lay.prop(s, "source")
            lay.operator("mbs.initialize", icon="MOD_BOOLEAN")
            return
        for axis in core.AXES:
            prefix = axis.lower()
            box = lay.box()
            box.prop(s, prefix + "_on", text=AXIS_LABEL[axis])
            row = box.row()
            row.enabled = getattr(s, prefix + "_on")
            row.prop(s, prefix + "_mm", slider=True)
            if getattr(s, prefix + "_on"):
                idx = core.voxel_index(axis, getattr(s, prefix + "_mm"))
                box.label(text=f"实际位置 {idx * .025:.3f} mm · 切片 {idx}")
                box.prop(s, prefix + "_keep", text="保留")
        lay.prop(s, "mode", expand=True)
        if s.mode == "OVERLAY":
            lay.prop(s, "mix", slider=True)
        lay.prop(s, "boundaries")
        lay.prop(s, "show_body")
        lay.separator()
        lay.prop(s, "export_axis", text="切面")
        lay.operator("mbs.face", icon="VIEW_ORTHO")
        lay.prop(s, "output_folder")
        lay.operator("mbs.export", icon="IMAGE_DATA")
        row = lay.row(align=True)
        row.operator("mbs.refresh", icon="FILE_REFRESH")
        row.operator("mbs.restore", icon="LOOP_BACK")
        lay.label(text=s.status[:55])
        lay.label(text=f"上次更新 {s.last_ms:.0f} ms · 网格副本")


@persistent
def _load(_):
    _ATLAS.clear()
    _DIRTY.clear()
    for scene in bpy.data.scenes:
        if scene.mbs_settings.ready:
            _changed(scene.mbs_settings, None)
        if scene.mbs_implant.placed:
            implant.update_pose(scene)


@persistent
def _undo(_):
    for scene in bpy.data.scenes:
        if scene.mbs_settings.ready:
            _changed(scene.mbs_settings, None)
        if scene.mbs_implant.placed:
            implant.update_pose(scene)


@persistent
def _pack(_):
    for obj in bpy.data.objects:
        if obj.get(TAG) in core.AXES:
            for mat in obj.data.materials:
                for node in mat.node_tree.nodes:
                    if node.type == "TEX_IMAGE" and node.image:
                        node.image.pack()


CLASSES = (MBSSettings, MBS_OT_initialize, MBS_OT_refresh, MBS_OT_restore,
           MBS_OT_face, MBS_OT_export, MBS_PT_panel)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.mbs_settings = PointerProperty(type=MBSSettings)
    implant.register()
    bpy.app.handlers.load_post.append(_load)
    bpy.app.handlers.undo_post.append(_undo)
    bpy.app.handlers.save_pre.append(_pack)


def unregister():
    implant.unregister()
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)
    _DIRTY.clear()
    for handlers, fn in ((bpy.app.handlers.load_post, _load),
                         (bpy.app.handlers.undo_post, _undo),
                         (bpy.app.handlers.save_pre, _pack)):
        if fn in handlers:
            handlers.remove(fn)
    if hasattr(bpy.types.Scene, "mbs_settings"):
        del bpy.types.Scene.mbs_settings
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
    _ATLAS.clear()
