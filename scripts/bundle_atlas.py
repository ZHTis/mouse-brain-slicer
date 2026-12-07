"""Losslessly bundle the exact runtime atlas files and record their hashes."""
from pathlib import Path
import argparse
import hashlib
import json
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FILES = ('annotation.tiff', 'reference.tiff', 'metadata.json', 'structures.json', 'README.txt')


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''):
            digest.update(block)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, required=True)
    args = parser.parse_args()
    source = args.source.expanduser().resolve()
    meta = json.loads((source/'metadata.json').read_text())
    if meta['version'] != '1.2' or meta['orientation'] != 'asr' or meta['shape'] != [528,320,456]:
        raise ValueError('Expected Allen mouse 25um v1.2, asr, 528x320x456')
    dest = ROOT/'data'
    dest.mkdir(exist_ok=True)
    archive = dest/'allen_mouse_25um_v1.2.zip'
    if archive.exists():
        raise FileExistsError(archive)
    entries = []
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for name in FILES:
            path = source/name
            entries.append({'name':name,'bytes':path.stat().st_size,'sha256':sha256(path)})
            z.write(path,name)
            print('Bundled',name,flush=True)
    manifest = {'atlas':'allen_mouse_25um_v1.2','metadata':meta,'files':entries,
        'archive':archive.name,'archive_bytes':archive.stat().st_size,'archive_sha256':sha256(archive),
        'source':'BrainGlobe atlas package; Allen Institute CCFv3',
        'terms':'https://alleninstitute.org/legal/terms-of-use',
        'citation_policy':'https://alleninstitute.org/legal/citation-policy',
        'scope':'Runtime volumes and ontology; brain mesh is embedded in project/brain-implant.blend'}
    (dest/'atlas-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    print('Archive MiB:',round(archive.stat().st_size/1024**2,2))
    if archive.stat().st_size >= 100*1024**2:
        raise RuntimeError('Archive exceeds GitHub regular Git limit; use LFS or release assets')


if __name__=='__main__':
    main()
