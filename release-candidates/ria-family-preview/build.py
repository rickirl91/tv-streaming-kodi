from pathlib import Path
import ast,zipfile,hashlib
from xml.etree import ElementTree as ET
HERE=Path(__file__).parent
ADDON='plugin.video.tvstreaming.ria'
VERSION='0.1.1'
def build():
    dest=HERE/'build'/(ADDON+'-'+VERSION+'.zip');dest.parent.mkdir(exist_ok=True)
    src=HERE/ADDON
    files=[p for p in src.iterdir() if p.is_file() and p.suffix in ('.py','.xml')] + sorted((src/'resources'/'media').glob('*.png'))
    assert ET.parse(src/'addon.xml').getroot().get('id')==ADDON
    assert ET.parse(src/'addon.xml').getroot().get('version')==VERSION
    with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED) as z:
        for p in sorted(files):
            b=p.read_bytes()
            if p.suffix=='.py':ast.parse(b,filename=p.name)
            elif p.suffix=='.xml':ET.fromstring(b)
            elif p.suffix=='.png':assert b.startswith(b'\x89PNG\r\n\x1a\n')
            info=zipfile.ZipInfo(ADDON+'/'+p.relative_to(src).as_posix(),date_time=(2026,12,19,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(info,b)
    with zipfile.ZipFile(dest) as z:assert z.testzip() is None
    print(dest.name,hashlib.sha256(dest.read_bytes()).hexdigest())
    return dest
if __name__=='__main__':build()
