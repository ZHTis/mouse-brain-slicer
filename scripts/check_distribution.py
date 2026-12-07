"""Audit an explicit publication allowlist; optionally verify the Git index."""
from pathlib import Path
import argparse
import ast
import hashlib
import json
import subprocess
import zipfile

ROOT=Path(__file__).resolve().parents[1]
FILES=[
    '.gitignore','README.md','NOTICE.md','requirements-blender.txt','package_addon.py',
    'install_in_current_window.py','verify_live.py','verify_implant_live.py','mouse_brain_slicer.zip',
    'mouse_brain_slicer/__init__.py','mouse_brain_slicer/core.py',
    'mouse_brain_slicer/implant.py','mouse_brain_slicer/implant_math.py',
    'tests/test_core.py','tests/test_electrode.py','tests/test_implant_math.py',
    'electrode/README.md','electrode/parameters.json','electrode/electrode_geometry.py',
    'electrode/build_electrode.py','electrode/electrode-4x16-asset.blend',
    'scripts/bundle_atlas.py','scripts/unpack_atlas.py','scripts/setup_dependencies.py',
    'scripts/prepare_public_blend.py','scripts/verify_portable_live.py','scripts/check_distribution.py',
    'docs/VALIDATION.md','docs/preview.png','docs/portable-validation.json',
    'data/atlas-manifest.json','data/allen_mouse_25um_v1.2.zip','project/brain-implant.blend',
]


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--staged',action='store_true')
    parser.add_argument('--list',action='store_true')
    args=parser.parse_args()
    if args.list:
        print('\n'.join(FILES))
        return
    total=0
    for name in FILES:
        path=ROOT/name
        if not path.is_file():
            raise FileNotFoundError(name)
        size=path.stat().st_size
        if size>=100*1024**2:
            raise ValueError('File exceeds regular GitHub limit: '+name)
        total+=size
        if path.suffix=='.blend':
            try:
                import zstandard
            except ImportError as exc:
                raise RuntimeError('Run this check with Blender bundled Python (zstandard required)') from exc
            with path.open('rb') as stream:
                with zstandard.ZstdDecompressor().stream_reader(stream) as reader:
                    blend=reader.read()
            if any(home in blend for home in (b'/Users/',b'/home/',b':\\Users\\')):
                raise ValueError('Machine-specific home path in compressed Blender file: '+name)
        if path.suffix in {'.py','.md','.json','.txt'}:
            text=path.read_text()
            if path.suffix=='.py':
                ast.parse(text,filename=name)
            # The audit implementation itself contains path-pattern examples.
            if name not in {'scripts/check_distribution.py','scripts/prepare_public_blend.py'}:
                if any(home in text for home in ('/Users/','/home/',':\\Users\\')):
                    raise ValueError('Machine-specific home path in '+name)
    with zipfile.ZipFile(ROOT/'mouse_brain_slicer.zip') as archive:
        names=archive.namelist()
        assert 'mouse_brain_slicer/implant.py' in names
        assert 'mouse_brain_slicer/electrode_parameters.json' in names
        assert any(n.endswith('/tifffile/__init__.py') for n in names)
        assert any('license' in n.lower() and 'dist-info' in n for n in names)
        assert not any('__pycache__' in n or n.endswith('.pyc') for n in names)
        assert not any('/bin/' in n for n in names)
        for name in names:
            if name.endswith(('.py','.json','.txt')):
                body=archive.read(name)
                assert not any(home in body for home in (b'/Users/',b'/home/',b':\\Users\\')), name
        assert archive.testzip() is None
    manifest=json.loads((ROOT/'data/atlas-manifest.json').read_text())
    actual=hashlib.sha256((ROOT/'data'/manifest['archive']).read_bytes()).hexdigest()
    assert actual==manifest['archive_sha256']
    portable=json.loads((ROOT/'docs/portable-validation.json').read_text())
    assert portable['ok'] and portable['tifffile_from_bundled_vendor'] and portable['atlas_from_repository']
    if args.staged:
        staged=subprocess.check_output(['git','diff','--cached','--name-only','--diff-filter=ACM'],cwd=ROOT,text=True).splitlines()
        if set(staged)!=set(FILES):
            raise ValueError('Index differs from publication allowlist: '+str(set(staged)^set(FILES)))
    print(f'Distribution OK: {len(FILES)} files, {total/1024**2:.2f} MiB, no oversized files or local home paths')


if __name__=='__main__':
    main()
