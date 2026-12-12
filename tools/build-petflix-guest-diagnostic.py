"""Build the one-shot on-device companion with the maintenance log parser."""
import argparse
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'src/petflix_guest_diagnostic'


def build(destination):
    manifest = ET.parse(SOURCE / 'addon.xml').getroot()
    addon = manifest.attrib['id']
    package = destination / (addon + '-' + manifest.attrib['version'] + '.zip')
    destination.mkdir(parents=True, exist_ok=True)
    with ZipFile(package, 'x') as out:
        for path in (SOURCE / 'addon.xml', SOURCE / 'default.py', ROOT / 'tools/petflix_log.py'):
            data = path.read_bytes()
            if path.suffix == '.py':
                compile(data, path.name, 'exec')
            entry = ZipInfo(addon + '/' + path.name)
            entry.external_attr = 0o644 << 16
            out.writestr(entry, data, compress_type=ZIP_DEFLATED)
    with ZipFile(package) as check:
        if check.testzip() is not None:
            raise OSError('ZIP CRC verification failed')
    return package


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path)
    print(build(parser.parse_args().destination))
