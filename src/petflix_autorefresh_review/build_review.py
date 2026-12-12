"""Reproducibly package the reviewed 0.1.1~rc1 files; do not install or publish."""
import argparse
import hashlib
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parent
ADDON = 'script.tvstreaming.autorefresh'
VERSION = '0.1.1~rc1'
BLOBS = {
    'addon.xml': '3c3848a37a5fa82f3875cd99e9c7152e5ceea88d',
    'default.py': '6956399dbee4806990444266b6858482c31239f9',
    'scheduler.py': 'f8f920b8a5ddd864e73e6f9228b084742ae5497c',
    'service.py': 'fca65128cdc42aca8a7942ddd4894550c931683b',
}


def build(output):
    output = Path(output)
    files = {}
    for name, blob in sorted(BLOBS.items()):
        data = (ROOT / name).read_bytes()
        actual = hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()
        if actual != blob:
            raise ValueError(f'Unreviewed source: {name}')
        if name.endswith('.py'):
            compile(data, name, 'exec')
        files[ADDON + '/' + name] = data
    manifest = ET.fromstring(files[ADDON + '/addon.xml'])
    if (manifest.attrib['id'], manifest.attrib['version']) != (ADDON, VERSION):
        raise ValueError('Unexpected manifest')
    # Stored entries, fixed metadata and sorted paths avoid zlib/version drift.
    with zipfile.ZipFile(output, 'x', compression=zipfile.ZIP_STORED) as archive:
        for name, data in files.items():
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)
    with zipfile.ZipFile(output) as archive:
        if archive.testzip() is not None or archive.namelist() != list(files):
            raise ValueError('ZIP verification failed')
        if any(archive.read(name) != data for name, data in files.items()):
            raise ValueError('ZIP readback mismatch')
    return hashlib.sha256(output.read_bytes()).hexdigest()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='New ZIP path (must not exist)')
    args = parser.parse_args()
    print(build(args.output))
