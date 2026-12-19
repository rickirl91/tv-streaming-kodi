from pathlib import Path
import ast,hashlib,zipfile,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
VERSION='0.1.11'
SOURCES={
 'script.tvstreaming.switchselector':('family-switch-security','0.1.9','43c1491c1313794ccbd32097ac63f3d1e257b0b362fa11405e6889ab9834cfa3'),
 'script.tvstreaming.switchroute':('family-switch-menu-recovery','0.1.10','4ddf38c8aab6dc3887ce18a9a04b33be27973397f940693a26f965822ed3c3f2'),
}
def build():
    out=HERE/'build';out.mkdir(exist_ok=True)
    for aid,(candidate,version,sha) in SOURCES.items():
        old=HERE.parent/candidate/'installers'/(aid+'-'+version+'.zip')
        assert hashlib.sha256(old.read_bytes()).hexdigest()==sha
        files={str(p.relative_to(HERE)):p.read_bytes() for p in (HERE/aid).rglob('*') if p.is_file() and p.suffix in ('.xml','.py')}
        with zipfile.ZipFile(old) as z:prev={n:z.read(n) for n in z.namelist() if not n.endswith('/')}
        assert set(prev)==set(files)
        assert all(files[n]==b for n,b in prev.items() if not n.endswith(('/default.py','/addon.xml','/child_menu.py','/child_repair.py','/compat_preview.py')))
        for n,b in files.items():
            if n.endswith('.py'):ast.parse(b,filename=n)
            else:ET.fromstring(b)
        assert ET.fromstring(files[aid+'/addon.xml']).get('version')==VERSION
        dest=out/(aid+'-'+VERSION+'.zip')
        with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED) as z:
            for n,b in sorted(files.items()):
                info=zipfile.ZipInfo(n,date_time=(2026,12,19,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,b)
        with zipfile.ZipFile(dest) as z:assert z.testzip() is None
        print(dest.name,hashlib.sha256(dest.read_bytes()).hexdigest())
if __name__=='__main__':build()
