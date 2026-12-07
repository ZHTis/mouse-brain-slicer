"""Run in the current Blender: write a relative-path share copy and restore RAM state."""
from pathlib import Path
import json
import bpy
import mouse_brain_slicer as mbs

ROOT=Path(__file__).resolve().parents[1]
dest=ROOT/'project'/'brain-implant.blend'
if dest.exists():
    raise FileExistsError('Preserve the previous publication before regenerating: '+str(dest))
dest.parent.mkdir(exist_ok=True)

scene_states=[]
for scene in bpy.data.scenes:
    s,p=scene.mbs_settings,scene.mbs_implant
    scene_states.append((scene,s.atlas_folder,s.output_folder,p.last_render))
text_states=[(text,text.as_string(),text.filepath) for text in bpy.data.texts]
image_states=[(img,img.filepath) for img in bpy.data.images]
render_states=[(scene,scene.render.filepath) for scene in bpy.data.scenes]
browser_states=[(sp.params,bytes(sp.params.directory))
    for screen in bpy.data.screens for area in screen.areas for sp in area.spaces
    if sp.type=='FILE_BROWSER' and sp.params]
mbs._SUSPEND=mbs.implant._LOADING=True
try:
    for scene,_,_,_ in scene_states:
        scene.mbs_settings.atlas_folder='//../data/allen_mouse_25um_v1.2'
        scene.mbs_settings.output_folder='//../output/'
        scene.mbs_implant.last_render=''
    for scene,_ in render_states:
        scene.render.filepath='//../output/render'
    for params,_ in browser_states:
        params.directory=b'//'
    for text,body,_ in text_states:
        text.filepath=''
        prefix='Integrated source | '
        if text.name.startswith(prefix) and (ROOT/text.name[len(prefix):]).is_file():
            body=(ROOT/text.name[len(prefix):]).read_text()
        if '/Users/' in body or '/home/' in body or ':\\Users\\' in body:
            body='# Portable project: see source files and README.md in this repository.\n'
        text.clear()
        text.from_string(body)
    for img,path in image_states:
        if path:
            if img.source=='FILE' and img.has_data and not img.packed_file:
                img.pack()
            img.filepath='//textures/'+Path(path).name
    # Audit custom string metadata before exporting the share copy.
    findings=[]
    def walk(value,label):
        if isinstance(value,str):
            if '/Users/' in value or '/home/' in value or ':\\Users\\' in value:
                findings.append(label)
        elif hasattr(value,'items') and not isinstance(value,bpy.types.ID):
            for key,item in value.items():
                walk(item,label+'/'+str(key))
    for collection in (bpy.data.scenes,bpy.data.objects,bpy.data.meshes,bpy.data.materials):
        for block in collection:
            for key,value in block.items():
                walk(value,block.name+'/'+str(key))
    if findings:
        raise ValueError('Local paths remain in custom metadata: '+repr(findings))
    bpy.ops.wm.save_as_mainfile(filepath=str(dest),copy=True,compress=True)
    report={'portable_project':'project/brain-implant.blend',
        'active_scene':bpy.context.scene.name,'scenes':list(bpy.data.scenes.keys()),
        'atlas_path':'//../data/allen_mouse_25um_v1.2','output_path':'//../output/',
        'text_home_paths':False,'custom_metadata_home_paths':False,
        'brain_mesh_vertices':len(bpy.context.scene.mbs_settings.source.data.vertices),
        'electrode_contacts':len(mbs.implant.contact_report(bpy.context.scene))}
    # contact_report needs the restored local path while the original remains active.
except Exception:
    raise
finally:
    for scene,atlas,output,last in scene_states:
        scene.mbs_settings.atlas_folder=atlas
        scene.mbs_settings.output_folder=output
        scene.mbs_implant.last_render=last
    for text,body,path in text_states:
        text.clear()
        text.from_string(body)
        text.filepath=path
    for img,path in image_states:
        img.filepath=path
    for scene,path in render_states:
        scene.render.filepath=path
    for params,directory in browser_states:
        params.directory=directory
    mbs._SUSPEND=mbs.implant._LOADING=False
report['electrode_contacts']=len(mbs.implant.contact_report(bpy.context.scene))
(ROOT/'publication-check.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
print('PUBLIC_BLEND_READY',dest)
