"""Run after opening project/brain-implant.blend in the existing Blender."""
from pathlib import Path
import importlib
import json
import sys
import bpy
import mouse_brain_slicer as m

ROOT=Path(__file__).resolve().parents[1]
scene=bpy.context.scene
assert Path(bpy.data.filepath).resolve()==(ROOT/'project'/'brain-implant.blend').resolve()
assert scene.mbs_settings.ready and scene.mbs_implant.placed
for name in list(sys.modules):
    if name=='tifffile' or name.startswith('tifffile.'):
        del sys.modules[name]
importlib.invalidate_caches()
m._ATLAS.clear()
tiff=m._tifffile()
assert Path(tiff.__file__).resolve().is_relative_to(Path(m.__file__).parent/'_vendor')
data=m.atlas(scene.mbs_settings)
assert data.folder==(ROOT/'data'/'allen_mouse_25um_v1.2').resolve()
m.refresh_scene(scene)
m.implant.update_pose(scene)
contacts=m.implant.contact_report(scene)
assert len(contacts)==64
assert data.reference.shape==(528,320,456)
assert data.annotation.shape==(528,320,456)
result={'ok':True,'addon_version':list(m.bl_info['version']),
    'blender':bpy.app.version_string,'python':sys.version.split()[0],
    'tifffile':tiff.__version__,'tifffile_from_bundled_vendor':True,
    'atlas_from_repository':True,'atlas_shape':list(data.annotation.shape),
    'contacts':len(contacts),'brain_scene':scene.name,
    'portable_atlas_setting':scene.mbs_settings.atlas_folder,
    'portable_output_setting':scene.mbs_settings.output_folder}
(ROOT/'docs'/'portable-validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print('PORTABLE_VALIDATION_OK',result)
