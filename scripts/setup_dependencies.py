"""Run with Blender's Python, then rebuild the self-contained add-on ZIP."""
from pathlib import Path
import subprocess
import sys
import runpy

ROOT=Path(__file__).resolve().parents[1]


def main():
    import numpy
    print('Python:',sys.version)
    print('Bundled NumPy:',numpy.__version__)
    target=ROOT/'mouse_brain_slicer'/'_vendor'
    subprocess.run([sys.executable,'-m','pip','install','--disable-pip-version-check',
        '--no-deps','--target',str(target),'-r',str(ROOT/'requirements-blender.txt')],check=True)
    runpy.run_path(str(ROOT/'package_addon.py'),run_name='__main__')


if __name__=='__main__':
    main()
