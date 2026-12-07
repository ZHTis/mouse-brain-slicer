"""Update the add-on in the user's current Blender, preserving scene state."""
from pathlib import Path
import json
import sys
import importlib
import zipfile
import bpy

HERE = Path(__file__).resolve().parent


def unused(stem, suffix):
    for i in range(10000):
        path = HERE / (stem + ('' if not i else '-' + str(i+1)) + suffix)
        if not path.exists():
            return path
    raise RuntimeError('No unused output name')


states = {}
implant_states = {}
for scene in bpy.data.scenes:
    if hasattr(scene, 'mbs_settings'):
        s = scene.mbs_settings
        states[scene.name] = {p.identifier: getattr(s,p.identifier) for p in s.bl_rna.properties if p.identifier != 'rna_type'}
    if hasattr(scene,'mbs_implant'):
        p = scene.mbs_implant
        implant_states[scene.name] = {f.identifier:getattr(p,f.identifier) for f in p.bl_rna.properties if f.identifier!='rna_type'}
backup = unused('before-implant-integration', '.blend')
bpy.ops.wm.save_as_mainfile(filepath=str(backup), copy=True)
old = sys.modules.get('mouse_brain_slicer')
if old:
    folder = Path(old.__file__).parent
    addon_backup = unused('before-implant-addon', '.zip')
    with zipfile.ZipFile(addon_backup, 'w', zipfile.ZIP_DEFLATED) as z:
        for path in folder.rglob('*'):
            if path.is_file() and path.suffix in {'.py','.json'}:
                z.write(path, 'mouse_brain_slicer/' + str(path.relative_to(folder)))
if 'mouse_brain_slicer' in bpy.context.preferences.addons:
    bpy.ops.preferences.addon_disable(module='mouse_brain_slicer')
for name in list(sys.modules):
    if name == 'mouse_brain_slicer' or name.startswith('mouse_brain_slicer.'):
        del sys.modules[name]
importlib.invalidate_caches()
bpy.ops.preferences.addon_install(filepath=str(HERE / 'mouse_brain_slicer.zip'), overwrite=True)
bpy.ops.preferences.addon_enable(module='mouse_brain_slicer')
import mouse_brain_slicer as mbs
mbs._SUSPEND = True
mbs.implant._LOADING = True
try:
    for name, values in states.items():
        scene = bpy.data.scenes.get(name)
        if scene:
            for key, value in values.items():
                setattr(scene.mbs_settings, key, value)
    for name,values in implant_states.items():
        scene=bpy.data.scenes.get(name)
        if scene:
            for key,value in values.items():
                setattr(scene.mbs_implant,key,value)
finally:
    mbs._SUSPEND = False
    mbs.implant._LOADING = False
brain_scene = next(s for s in bpy.data.scenes if s.mbs_settings.ready)
bpy.context.window.scene = brain_scene
mbs.refresh_scene(brain_scene)
mbs.implant.update_pose(brain_scene)
bpy.ops.wm.save_userpref()
(HERE / 'integration-install.json').write_text(json.dumps({
    'ok': True, 'version': list(mbs.bl_info['version']), 'backup_blend': str(backup),
    'restored_scenes': list(states), 'active_brain_scene': brain_scene.name}, indent=2))
print('IMPLANT_INTEGRATION_INSTALLED', mbs.bl_info['version'], brain_scene.name)
