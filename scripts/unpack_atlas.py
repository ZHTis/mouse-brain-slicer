"""Unpack the bundled atlas using Python standard library; verify every hash."""
from pathlib import Path
import hashlib
import json
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def digest(stream):
    value = hashlib.sha256()
    for block in iter(lambda:stream.read(1024*1024),b''):
        value.update(block)
    return value.hexdigest()


def main():
    folder = ROOT/'data'
    manifest = json.loads((folder/'atlas-manifest.json').read_text())
    archive = folder/manifest['archive']
    with archive.open('rb') as stream:
        if digest(stream) != manifest['archive_sha256']:
            raise ValueError('Atlas archive SHA256 mismatch; download it again')
    dest = folder/manifest['atlas']
    dest.mkdir(exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        expected = {e['name'] for e in manifest['files']}
        if set(z.namelist()) != expected or any(Path(n).name!=n for n in expected):
            raise ValueError('Unexpected archive layout')
        for entry in manifest['files']:
            path = dest/entry['name']
            if path.exists():
                with path.open('rb') as stream:
                    if digest(stream) == entry['sha256']:
                        print('Verified existing',entry['name'])
                        continue
                raise FileExistsError('Existing file differs; preserve it before retrying: '+str(path))
            with z.open(entry['name']) as source:
                if digest(source) != entry['sha256']:
                    raise ValueError('Archive member SHA256 mismatch: '+entry['name'])
            with z.open(entry['name']) as source, path.open('xb') as target:
                for block in iter(lambda:source.read(1024*1024),b''):
                    target.write(block)
            with path.open('rb') as stream:
                if path.stat().st_size != entry['bytes'] or digest(stream) != entry['sha256']:
                    raise ValueError('Extracted file verification failed: '+entry['name'])
            print('Extracted and verified',entry['name'])
    print('Atlas ready:',dest)


if __name__=='__main__':
    main()
