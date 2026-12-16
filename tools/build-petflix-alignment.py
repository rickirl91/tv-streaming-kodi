#!/usr/bin/env python3
"""Build the two manual PETFLIX configuration and Guest diagnostics packages."""
import argparse
import hashlib
from pathlib import Path
import xml.etree.ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = {
    'petflix_config_manager': ('addon.xml', 'default.py', 'runtime.py', 'power_route.py'),
    'petflix_guest_startup_diagnostic': ('addon.xml', 'default.py', 'petflix_log.py', 'cold.py'),
}


def build(output):
    output.mkdir(parents=True, exist_ok=True)
    for component, files in PACKAGES.items():
        source = ROOT / 'src' / component
        addon = ET.parse(source / 'addon.xml').getroot()
        addon_id = addon.attrib['id']
        filename = '%s-%s.zip' % (addon_id, addon.attrib['version'])
        path = output / filename
        with ZipFile(path, 'w') as package:
            for name in sorted(files):
                content = (source / name).read_bytes()
                if name.endswith('.py'):
                    compile(content, name, 'exec')
                info = ZipInfo(addon_id + '/' + name, (1980, 1, 1, 0, 0, 0))
                info.external_attr = 0o100644 << 16
                package.writestr(info, content, compress_type=ZIP_DEFLATED, compresslevel=9)
        with ZipFile(path) as package:
            assert package.testzip() is None
            assert set(package.namelist()) == {addon_id + '/' + name for name in files}
        print('%s  %s' % (hashlib.sha256(path.read_bytes()).hexdigest(), filename))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    build(parser.parse_args().output)
