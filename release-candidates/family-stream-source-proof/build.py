from pathlib import Path
import ast,zipfile,hashlib
from xml.etree import ElementTree as ET
HERE=Path(__file__).parent
ADDON='script.tvstreaming.streamsource'
VERSION='0.1.0'
def build():
    dest=HERE/'build'/(ADDON+'-'+VERSION+'.zip');dest.parent.mkdir(exist_ok=True)
    src=HERE/ADDON
    assert ET.parse(src/'addon.xml').getroot().get('id')==ADDON
    assert ET.parse(src/'addon.xml').getroot().get('version')==VERSION
    with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED) as z:
        for p in sorted(src.iterdir()):
            if p.suffix not in ('.py','.xml') or not p.is_file():continue
            raw=p.read_bytes()
            if p.suffix=='.py':ast.parse(raw,filename=p.name)
            else:ET.fromstring(raw)
            info=zipfile.ZipInfo(ADDON+'/'+p.name,date_time=(2026,12,19,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(info,raw)
    with zipfile.ZipFile(dest) as z:assert z.testzip() is None
    print(dest.name,hashlib.sha256(dest.read_bytes()).hexdigest())
    return dest
if __name__=='__main__':build()
