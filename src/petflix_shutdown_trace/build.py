"""Build the manual PETFLIX Shutdown Trace review ZIP."""
from pathlib import Path
import sys
import xml.etree.ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

root = Path(__file__).resolve().parent
destination = Path(sys.argv[1])
destination.mkdir(parents=True, exist_ok=True)
manifest = ET.parse(root / 'addon.xml').getroot()
addon, version = manifest.attrib['id'], manifest.attrib['version']
target = destination / (addon + '-' + version + '.zip')
names = ('addon.xml', 'default.py', 'fingerprints.json', 'petflix_log.py',
         'petflix_shutdown_trace.py', 'transaction.py')
with ZipFile(target, 'x') as out:
    for name in names:
        raw = (root / name).read_bytes()
        if name.endswith('.py'):
            compile(raw, name, 'exec')
        info = ZipInfo(f'{addon}/{name}')
        info.external_attr = 0o644 << 16
        out.writestr(info, raw, compress_type=ZIP_DEFLATED)
with ZipFile(target) as check:
    if check.testzip() is not None or len(check.namelist()) != len(names):
        raise SystemExit('ZIP integrity failure')
print(target)
