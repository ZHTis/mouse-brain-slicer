"""Interactive slice picking, a separate rig in the brain scene, and PNG render."""
from pathlib import Path
import json
import math
import traceback
import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector
from bpy.props import BoolProperty, EnumProperty, FloatProperty, PointerProperty, StringProperty
from bpy_extras import view3d_utils
from . import implant_math as geom
from .electrode_geometry import ForkSpec, contacts_mm, shank_prism_mm, shank_centres_mm, anchors_mm

TAG = 'mbs_implant_v1'
_UPDATING = False
_LOADING = False
ANCHORS = [('RecordingCenter', '记录区中心', '点击点对应64触点的中心'),
           ('TipCenter', '针尖中心', '点击点对应四个针尖的中点'),
           ('EntryAnchor', '针杆根部', '点击点对应四根针杆根部的中点')]


def _mbs():
    from . import atlas, cuts, core
    return atlas, cuts, core


def _changed(self, context):
    if _LOADING or _UPDATING or not self.placed:
        return
    try:
        update_pose(self.id_data)
    except Exception as exc:
        self.status = '电极更新失败：' + str(exc)[:90]
        traceback.print_exc()


class MBSImplantSettings(bpy.types.PropertyGroup):
    root: PointerProperty(type=bpy.types.Object)
    placed: BoolProperty(default=False)
    visible: BoolProperty(name='显示电极', default=True, update=_changed)
    in_front: BoolProperty(name='视窗透视电极', default=False, update=_changed,
        description='视窗中透过脑体查看电极；最终渲染遵循真实遮挡')
    anchor: EnumProperty(name='点击位置对应', items=ANCHORS, default='RecordingCenter', update=_changed)
    ap: FloatProperty(name='目标 AP (mm)', min=0, max=13.175, default=6.6, precision=3, update=_changed)
    dv: FloatProperty(name='目标 DV (mm)', min=0, max=7.975, default=3.5, precision=3, update=_changed)
    ml: FloatProperty(name='目标 ML (mm)', min=0, max=11.375, default=5.7, precision=3, update=_changed)
    tilt_ap: FloatProperty(name='向后倾斜 (°)', min=-85, max=85, default=0, precision=1, update=_changed)
    tilt_ml: FloatProperty(name='向左倾斜 (°)', min=-85, max=85, default=0, precision=1, update=_changed)
    roll: FloatProperty(name='绕针轴旋转 (°)', min=-180, max=180, default=0, precision=1, update=_changed)
    depth: FloatProperty(name='沿针方向位移 (mm)', min=-10, max=10, default=0, precision=3, update=_changed)
    pick_axis: StringProperty(default='AP')
    base: StringProperty(default='[[1,0,0],[0,1,0],[0,0,1]]')
    status: StringProperty(default='先选切面，再点击“截面选点放电极”')
    inside: StringProperty(default='')
    last_render: StringProperty(subtype='FILE_PATH')


def _material(name, color, metallic=0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    p = mat.node_tree.nodes.get('Principled BSDF')
    rgb = [int(color[i:i+2], 16) / 255 for i in (0, 2, 4)]
    linear = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in rgb]
    p.inputs['Base Color'].default_value = (*linear, 1)
    p.inputs['Metallic'].default_value = metallic
    p.inputs['Roughness'].default_value = .35
    mat.diffuse_color = (*linear, 1)
    return mat


def _mesh(col, root, name, vertices, faces, material, role):
    data = bpy.data.meshes.new(name + ' mesh')
    data.from_pydata([tuple(v * .1 for v in p) for p in vertices], [], faces)
    bm = bmesh.new()
    try:
        bm.from_mesh(data)
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.to_mesh(data)
    finally:
        bm.free()
    data.update()
    obj = bpy.data.objects.new(name, data)
    obj.parent = root
    obj[TAG] = role
    col.objects.link(obj)
    data.materials.append(material)
    return obj


def ensure_model(scene):
    s = scene.mbs_implant
    if s.root and s.root.name in scene.objects and s.root.get(TAG) == 'ROOT':
        return s.root
    config = json.loads((Path(__file__).parent / 'electrode_parameters.json').read_text())
    spec = ForkSpec(**config['geometry']).validate()
    col = bpy.data.collections.new('Brain Slicer | implanted electrode')
    col[TAG] = True
    scene.collection.children.link(col)
    root = bpy.data.objects.new('Implant Rig | move with Brain Slicer', None)
    root[TAG] = 'ROOT'
    root.empty_display_type, root.empty_display_size = 'PLAIN_AXES', .015
    root['parameters_json'] = json.dumps(config, ensure_ascii=False)
    root['anchors_local_mm'] = json.dumps(anchors_mm(spec))
    root['world_units_per_mm'] = .1
    col.objects.link(root)
    substrate = _material('Implant | illustrative amber', 'A98742', .4)
    metal = _material('Implant | contacts', 'E8ECEE', .7)
    for i, x in enumerate(shank_centres_mm(spec), 1):
        v, f = shank_prism_mm(spec, x)
        _mesh(col, root, f'Implant shank {i}', v, f, substrate, 'SHANK')
    width = ((spec.shanks - 1) * spec.shank_pitch_um + spec.shank_width_um) / 1000
    h, t = spec.bridge_height_um / 1000, spec.shank_thickness_um / 1000
    v = [(x, y, z) for z in (0, h) for y in (-t/2, t/2) for x in (-width/2, width/2)]
    f = [(0,1,3,2), (4,6,7,5), (0,4,5,1), (2,3,7,6), (0,2,6,4), (1,5,7,3)]
    _mesh(col, root, 'Implant crossbar', v, f, substrate, 'CROSSBAR')
    n, radius, half = 32, spec.contact_diameter_um / 2000, spec.contact_height_um / 2000
    for c in contacts_mm(spec):
        x, y, z = c['local_mm']
        v = [(x + radius * math.cos(2*math.pi*i/n), y+yy, z+radius*math.sin(2*math.pi*i/n))
             for yy in (-half, half) for i in range(n)]
        f = [tuple(reversed(range(n))), tuple(range(n,2*n))]
        f += [(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)]
        obj = _mesh(col, root, 'Implant ' + c['id'], v, f, metal, 'CONTACT')
        obj['spatial_id'], obj['centre_local_mm'] = c['id'], c['local_mm']
    s.root = root
    return root


def contact_report(scene):
    atlas_fn, cuts_fn, core = _mbs()
    s = scene.mbs_implant
    if not s.root:
        return []
    atlas = atlas_fn(scene.mbs_settings)
    matrix = s.root.matrix_world
    result = []
    for obj in sorted(s.root.children, key=lambda o: o.name):
        if obj.get(TAG) != 'CONTACT':
            continue
        p = matrix @ (Vector(obj['centre_local_mm']) * .1)
        mm = geom.world_to_atlas(p)
        idx = geom.voxel_at_world(p)
        region = int(atlas.annotation[idx]) if idx is not None else 0
        result.append({'id': obj['spatial_id'], 'atlas_ap_dv_ml_mm': mm.tolist(),
            'world_xyz': list(p), 'voxel_ap_dv_ml': idx, 'region_id': region,
            'region': atlas.names.get(region, 'outside atlas tissue') if region else 'outside atlas tissue'})
    return result


def update_pose(scene):
    global _UPDATING
    s = scene.mbs_implant
    if not s.placed or not s.root:
        return
    _UPDATING = True
    try:
        anchors = json.loads(s.root['anchors_local_mm'])
        matrix = geom.pose((s.ap, s.dv, s.ml), anchors[s.anchor], json.loads(s.base),
            s.tilt_ap, s.tilt_ml, s.roll, s.depth)
        s.root.matrix_world = Matrix(matrix.tolist())
        for obj in (s.root, *s.root.children):
            obj.hide_set(not s.visible)
            obj.hide_render = not s.visible
            obj.show_in_front = s.in_front
        report = contact_report(scene)
        counts = {}
        for c in report:
            if c['region_id']:
                counts[c['region']] = counts.get(c['region'], 0) + 1
        total = sum(counts.values())
        s.inside = f'组织内触点 {total}/{len(report)} · ' + ' / '.join(f'{k}:{v}' for k,v in sorted(counts.items(), key=lambda kv:-kv[1])[:2])
        s.status = f'已定位 · {s.pick_axis}选点 · 电极固定在三维空间'
        for screen in bpy.data.screens:
            for area in screen.areas:
                if area.type == 'VIEW_3D':
                    area.tag_redraw()
    finally:
        _UPDATING = False


def set_target(scene, point_world, axis):
    global _LOADING
    atlas_fn, cuts_fn, core = _mbs()
    enabled = cuts_fn(scene.mbs_settings)
    if axis not in enabled:
        raise ValueError('请先勾选对应切面')
    idx = geom.voxel_at_world(point_world)
    if idx is None or atlas_fn(scene.mbs_settings).annotation[idx] == 0:
        raise ValueError('该点在脑组织外，请在有组织的切片区域点击')
    for other, (cut, high) in enabled.items():
        value = idx[core.AXES[other][0]]
        if (high and value < cut) or (not high and value > cut):
            raise ValueError('该点在其他切面已隐藏的区域')
    ensure_model(scene)
    s = scene.mbs_implant
    _LOADING = True
    try:
        s.ap, s.dv, s.ml = geom.world_to_atlas(point_world)
        s.pick_axis = axis
        s.base = json.dumps(geom.base_rotation(axis, enabled[axis][1]).tolist())
        s.depth = s.tilt_ap = s.tilt_ml = s.roll = 0
        s.visible = s.placed = True
    finally:
        _LOADING = False
    update_pose(scene)


class MBS_OT_pick_implant(bpy.types.Operator):
    bl_idname = 'mbs.pick_implant'
    bl_label = '截面选点放电极 / 重新选点'
    bl_description = '在已选择的切面上点击脑组织；Esc或右键取消。重新选点重置角度和位移'
    bl_options = {'REGISTER', 'UNDO'}

    def invoke(self, context, event):
        if not context.scene.mbs_settings.ready:
            self.report({'ERROR'}, '请先切换到脑场景并初始化切面工具')
            return {'CANCELLED'}
        axis = context.scene.mbs_settings.export_axis
        if axis not in _mbs()[1](context.scene.mbs_settings):
            self.report({'ERROR'}, '请勾选“查看/导出切面”对应的切面')
            return {'CANCELLED'}
        self.area = context.area
        self.region = next(r for r in self.area.regions if r.type == 'WINDOW')
        self.axis = axis
        context.window.cursor_modal_set('CROSSHAIR')
        context.workspace.status_text_set(f'在{axis}截面点击脑组织放置电极；Esc/右键取消，中键可转动视图')
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _finish(self, context):
        context.window.cursor_modal_restore()
        context.workspace.status_text_set(None)

    def modal(self, context, event):
        if event.type in {'ESC', 'RIGHTMOUSE'}:
            self._finish(context)
            return {'CANCELLED'}
        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            xy = (event.mouse_x - self.region.x, event.mouse_y - self.region.y)
            if not (0 <= xy[0] < self.region.width and 0 <= xy[1] < self.region.height):
                return {'RUNNING_MODAL'}
            try:
                r3d = self.area.spaces.active.region_3d
                origin = view3d_utils.region_2d_to_origin_3d(self.region, r3d, xy, clamp=100)
                direction = view3d_utils.region_2d_to_vector_3d(self.region, r3d, xy)
                index = _mbs()[1](context.scene.mbs_settings)[self.axis][0]
                point = geom.ray_slice(origin, direction, self.axis, index)
                if point is None:
                    raise ValueError('没有命中切片，请正对切面后再点击')
                set_target(context.scene, point, self.axis)
            except (ValueError, KeyError) as exc:
                self.report({'WARNING'}, str(exc))
                return {'RUNNING_MODAL'}
            except Exception as exc:
                traceback.print_exc()
                self._finish(context)
                self.report({'ERROR'}, str(exc))
                return {'CANCELLED'}
            self._finish(context)
            return {'FINISHED'}
        return {'PASS_THROUGH'}


class MBS_OT_reset_implant(bpy.types.Operator):
    bl_idname = 'mbs.reset_implant'
    bl_label = '恢复垂直 / 零位移'
    bl_options = {'REGISTER', 'UNDO'}
    def execute(self, context):
        global _LOADING
        s = context.scene.mbs_implant
        _LOADING = True
        try:
            s.tilt_ap = s.tilt_ml = s.roll = s.depth = 0
        finally:
            _LOADING = False
        update_pose(context.scene)
        return {'FINISHED'}


def _unused(folder, stem, ext):
    folder.mkdir(parents=True, exist_ok=True)
    for i in range(10000):
        p = folder / (stem + ('' if i == 0 else '-' + str(i+1)) + ext)
        if not p.exists() and not p.with_suffix('.json').exists():
            return p
    raise RuntimeError('输出文件过多')


def metadata(scene):
    atlas_fn, cuts_fn, core = _mbs()
    s = scene.mbs_implant
    return {'atlas': 'allen_mouse_25um_v1.2', 'coordinate_system': 'Atlas corner asr, mm; AP/DV/ML',
        'target_ap_dv_ml_mm': [s.ap, s.dv, s.ml], 'anchor': s.anchor, 'pick_axis': s.pick_axis,
        'tilt_posterior_deg': s.tilt_ap, 'tilt_left_deg': s.tilt_ml, 'roll_deg': s.roll,
        'axial_offset_mm': s.depth, 'matrix_world': [list(row) for row in s.root.matrix_world],
        'cuts': cuts_fn(scene.mbs_settings), 'world_units_per_mm': .1,
        'parameters_and_evidence': json.loads(s.root['parameters_json']),
        'contacts': contact_report(scene)}


class MBS_OT_export_contacts(bpy.types.Operator):
    bl_idname = 'mbs.export_contacts'
    bl_label = '导出64触点坐标 JSON'
    def execute(self, context):
        try:
            scene = context.scene
            if not scene.mbs_implant.placed:
                raise ValueError('请先放置电极')
            update_pose(scene)
            folder = Path(bpy.path.abspath(scene.mbs_settings.output_folder)).expanduser()
            path = _unused(folder, 'implant-contacts', '.json')
            path.write_text(json.dumps(metadata(scene), ensure_ascii=False, indent=2))
            self.report({'INFO'}, str(path))
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


def render_implant(context, path):
    """Render the current view direction, framing brain+rig, and restore scene settings."""
    from . import refresh_scene
    scene, s = context.scene, context.scene.mbs_implant
    if not s.placed or not s.visible:
        raise ValueError('请先放置并显示电极')
    refresh_scene(scene)
    update_pose(scene)
    context.view_layer.update()
    col = next((c for c in scene.collection.children if c.get(TAG) == 'RENDER'), None)
    if col is None:
        col = bpy.data.collections.new('Brain Slicer | render setup')
        col[TAG] = 'RENDER'
        scene.collection.children.link(col)
    cam = next((o for o in col.objects if o.type == 'CAMERA'), None)
    if cam is None:
        cam = bpy.data.objects.new('Brain Slicer | implant render camera', bpy.data.cameras.new('MBS implant camera'))
        col.objects.link(cam)
    rotation = context.space_data.region_3d.view_rotation.copy()
    objs = [scene.mbs_settings.preview] if scene.mbs_settings.show_body else []
    objs += list(s.root.children)
    if not scene.mbs_settings.show_body:
        objs += [o for o in scene.objects if o.get('mouse_brain_slicer_v1') in {'AP','ML','DV'} and not o.hide_get()]
    points = [o.matrix_world @ Vector(c) for o in objs if o and o.type == 'MESH' for c in o.bound_box]
    inverse = rotation.inverted()
    projected = [inverse @ p for p in points]
    lo = Vector(tuple(min(p[i] for p in projected) for i in range(3)))
    hi = Vector(tuple(max(p[i] for p in projected) for i in range(3)))
    centre = rotation @ ((lo + hi) / 2)
    cam.rotation_euler = rotation.to_euler()
    cam.location = centre + rotation @ Vector((0,0,5))
    cam.data.type, cam.data.clip_start, cam.data.clip_end = 'ORTHO', .001, 100
    cam.data.ortho_scale = max(hi.x-lo.x, (hi.y-lo.y)*1.2, .1) * 1.18
    for i, (offset, power) in enumerate([((1,-2,2),40),((-2,-1,1),25),((1,2,1),30)]):
        name = f'MBS implant render light {i}'
        obj = next((o for o in col.objects if o.name == name), None)
        if obj is None:
            data = bpy.data.lights.new(name, 'AREA')
            obj = bpy.data.objects.new(name, data)
            col.objects.link(obj)
        obj.location = centre + rotation @ Vector(offset)
        obj.rotation_euler = (centre - obj.location).to_track_quat('-Z','Y').to_euler()
        obj.data.energy, obj.data.size = power, 2
        obj.hide_set(True)
    cam.hide_set(True)
    old_cam, old_world = scene.camera, scene.world
    r = scene.render
    saved = {k: getattr(r,k) for k in ('engine','resolution_x','resolution_y','resolution_percentage','filepath','film_transparent')}
    old_format, old_transform = r.image_settings.file_format, scene.view_settings.view_transform
    world = bpy.data.worlds.get('MBS implant white world') or bpy.data.worlds.new('MBS implant white world')
    world.use_nodes = True
    world.node_tree.nodes.get('Background').inputs['Color'].default_value = (1,1,1,1)
    world.node_tree.nodes.get('Background').inputs['Strength'].default_value = 1
    try:
        scene.camera, scene.world = cam, world
        for engine in ('BLENDER_EEVEE','BLENDER_EEVEE_NEXT'):
            try:
                r.engine = engine
                break
            except TypeError:
                continue
        r.resolution_x, r.resolution_y, r.resolution_percentage = 1200, 1000, 100
        r.filepath, r.film_transparent, r.image_settings.file_format = str(path), False, 'PNG'
        scene.view_settings.view_transform = 'Standard'
        bpy.ops.render.render(write_still=True, scene=scene.name)
        path.with_suffix('.json').write_text(json.dumps(metadata(scene), ensure_ascii=False, indent=2))
        s.last_render = str(path)
    finally:
        scene.camera, scene.world = old_cam, old_world
        for k, value in saved.items():
            setattr(r,k,value)
        r.image_settings.file_format = old_format
        scene.view_settings.view_transform = old_transform
    return path


class MBS_OT_render_implant(bpy.types.Operator):
    bl_idname = 'mbs.render_implant'
    bl_label = '渲染脑 + 电极 PNG'
    bl_description = '按当前视图方向输出脑、切片和电极，1200×1000白底PNG；附64触点坐标JSON'
    def execute(self, context):
        try:
            folder = Path(bpy.path.abspath(context.scene.mbs_settings.output_folder)).expanduser()
            path = _unused(folder, 'implant-render', '.png')
            render_implant(context, path)
            self.report({'INFO'}, str(path))
        except Exception as exc:
            traceback.print_exc()
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class MBS_PT_implant(bpy.types.Panel):
    bl_label = '电极放置 · 4 × 16'
    bl_idname = 'MBS_PT_implant'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Brain Slicer'
    def draw(self, context):
        lay, s = self.layout, context.scene.mbs_implant
        if not context.scene.mbs_settings.ready:
            lay.label(text='请先在脑场景中初始化切面工具', icon='INFO')
            return
        lay.prop(context.scene.mbs_settings, 'export_axis', text='选点切面')
        lay.operator('mbs.face', text='正对选点切面', icon='VIEW_ORTHO')
        lay.prop(s, 'anchor')
        lay.operator('mbs.pick_implant', icon='PIVOT_CURSOR')
        if s.placed:
            row = lay.row(align=True)
            row.prop(s, 'visible')
            row.prop(s, 'in_front')
            col = lay.column(align=True)
            for prop in ('ap','dv','ml'):
                col.prop(s, prop)
            lay.label(text='正值：向后 / 向左；0°为向腹侧')
            for prop in ('tilt_ap','tilt_ml','roll','depth'):
                lay.prop(s, prop, slider=True)
            lay.operator('mbs.reset_implant')
            lay.label(text=s.inside[:65])
            lay.operator('mbs.render_implant', icon='RENDER_STILL')
            lay.operator('mbs.export_contacts', icon='EXPORT')
            if s.last_render:
                lay.label(text=Path(s.last_render).name, icon='IMAGE_DATA')
        lay.label(text=s.status[:65])
        lay.label(text='30µm触点 · 45µm中心距暂定', icon='INFO')
        lay.label(text='针杆尺寸为预览参数；坐标为图谱角点')


CLASSES = (MBSImplantSettings, MBS_OT_pick_implant, MBS_OT_reset_implant,
           MBS_OT_export_contacts, MBS_OT_render_implant, MBS_PT_implant)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.mbs_implant = PointerProperty(type=MBSImplantSettings)


def unregister():
    del bpy.types.Scene.mbs_implant
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
