"""Build the manual PETFLIX Embuary trace candidate from the exact public ZIP."""
import hashlib
import pathlib
import sys
import zipfile
import xml.etree.ElementTree as ET

from petflix_shutdown_trace import patch

addon = 'script.embuary.helper'
source = addon + '/service.py'
original, license_file, dest = map(pathlib.Path, sys.argv[1:])
sha = lambda b: hashlib.sha256(b).hexdigest()

def require(ok, message):
    if not ok:
        raise ValueError(message)

require(sha(original.read_bytes()) == 'a4e542ce0c5e1d032fd9d195512d43b034218381b42bb41b9e49f3397ea32aa4', 'Public ZIP fingerprint differs')
with zipfile.ZipFile(original) as z:
    require(z.testzip() is None, 'Public ZIP CRC failure')
    names = z.namelist()
    require(len(names) == len(set(names)) == 34, 'Public inventory differs')
    files = {n:z.read(n) for n in names}
manifest = ET.fromstring(files[addon + '/addon.xml'])
require((manifest.get('id'), manifest.get('version'), manifest.findtext('./extension/license')) == (addon, '2.0.8', 'GPL-2.0-only'), 'Manifest differs')
traced = patch(source, files[source])
require(sha(traced) == '4bc936af26b9047b1afa6441a82344b0c0cebebb8de035da46be8ab42fbc7f94', 'Trace differs')
first, rest = traced.split(b'\n', 1)
candidate = dict(files)
candidate[source] = first + b'\n# Modified for PETFLIX on 2026-12-13: temporary fixed-text service phase logging only.\n' + rest
require(sha(candidate[source]) == 'ecdd96d3e2f3dd20ff72569b7f1219674427451017cbbef0b7c1e9a8c71affb5', 'Not the reviewed source')
candidate[addon+'/COPYING'] = license_file.read_bytes()
require(sha(candidate[addon+'/COPYING']) == 'edaef632cbb643e4e7a221717a6c441a4c1a7c918e6e4d56debc3d8739b233f6', 'GPL text differs')
candidate[addon+'/PETFLIX-TRACE-NOTICE.txt'] = b'''PETFLIX temporary shutdown diagnostic, 13 December 2026

Based on Embuary Helper 2.0.8 by sualfred.
Upstream: https://github.com/sualfred/script.embuary.helper/tree/2.0.8
Public original: https://mirrors.mit.edu/kodi/addons/omega/script.embuary.helper/script.embuary.helper-2.0.8.zip
Original ZIP SHA-256: a4e542ce0c5e1d032fd9d195512d43b034218381b42bb41b9e49f3397ea32aa4

Modified service.py only: fixed-text phase begin/returned logging around
sync_library_tags(), addon_data_cleanup(), and Service(). No intentional
change to service calls, their order, exception handling, settings or dependencies.
The original add-on manifest declares GPL-2.0-only. See COPYING for the full
license. All original files and notices are retained; complete corresponding
modified Python source is included in this archive. Distributed WITHOUT WARRANTY.
This is an unofficial manual diagnostic, not an upstream release or update.
Do not install until current affected-file checkpoint and native rollback are
verified. Restore official Kodi repository version 2.0.8 after the rehearsal.
'''
for name, raw in candidate.items():
    if name.endswith('.py'):
        compile(raw, name, 'exec')
with zipfile.ZipFile(dest, 'x') as out:
    for name, raw in sorted(candidate.items()):
        info = zipfile.ZipInfo(name)
        info.external_attr = 0o100644 << 16
        out.writestr(info, raw, compress_type=zipfile.ZIP_STORED)
with zipfile.ZipFile(dest) as out:
    require(out.testzip() is None and set(out.namelist()) == set(candidate), 'Package integrity failure')
    require(all(out.read(n) == raw for n,raw in candidate.items()), 'Package readback failed')
require(sha(dest.read_bytes()) == '53dadbe3dde8d9769d02bb1bb52b64256c9477fa56d8f69fbead032e59d39580', 'Not the exact locally reviewed ZIP')
print('Exact reviewed ZIP verified')
