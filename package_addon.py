"""Package the add-on and the shared, parameterised electrode geometry."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

root = Path(__file__).resolve().parent
with ZipFile(root / "mouse_brain_slicer.zip", "w", ZIP_DEFLATED) as archive:
    for name in ("__init__.py", "core.py", "implant.py", "implant_math.py"):
        path = root / "mouse_brain_slicer" / name
        compile(path.read_text(), str(path), "exec")
        archive.write(path, "mouse_brain_slicer/" + name)
    geometry = root / 'electrode' / 'electrode_geometry.py'
    compile(geometry.read_text(), str(geometry), 'exec')
    archive.write(geometry, 'mouse_brain_slicer/electrode_geometry.py')
    archive.write(root / 'electrode' / 'parameters.json', 'mouse_brain_slicer/electrode_parameters.json')
    vendor = root / 'mouse_brain_slicer' / '_vendor'
    if vendor.is_dir():
        for path in sorted(vendor.rglob('*')):
            if path.is_file() and not {'__pycache__','bin'}.intersection(path.relative_to(vendor).parts) and path.suffix not in {'.pyc','.pyo'}:
                archive.write(path, 'mouse_brain_slicer/_vendor/' + str(path.relative_to(vendor)))
print(root / "mouse_brain_slicer.zip")
