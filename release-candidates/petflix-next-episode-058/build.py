from pathlib import Path
import ast,zipfile,hashlib,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
BASE=HERE.parent/'petflix057/release/build/plugin.video.tvstreaming.curated-0.5.57~rc1.zip'
if not BASE.exists():BASE=HERE.parents[1]/'plugin.video.tvstreaming.curated-0.5.57~rc1.zip'
SHA='9f7df761addd0470a37cf520333e74a45e25d05e865240a2a4a9bfe5e4e29e92'
OUT=HERE/'build'
PREFIX='plugin.video.tvstreaming.curated/'
OUTPUT=OUT/'plugin.video.tvstreaming.curated-0.5.58~rc1.zip'
CHANGES=('ross_catalogue_playback.py','ross_episode_browser.py')
ADDED=('ross_next_offer.py',)
def build():return curated()
def archive(entries,dest):
    for k,v in entries.items():
        if k.endswith('.py'):ast.parse(v,filename=k)
        elif k.endswith('.xml'):ET.fromstring(v)
    dest.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED) as z:
        for n,v in sorted(entries.items()):
            info=zipfile.ZipInfo(n,date_time=(2026,12,21,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,v)
    with zipfile.ZipFile(dest) as z:assert z.testzip() is None
    print(dest.name,hashlib.sha256(dest.read_bytes()).hexdigest())
    return dest
def curated():
    assert hashlib.sha256(BASE.read_bytes()).hexdigest()==SHA
    with zipfile.ZipFile(BASE) as z:e={n:z.read(n) for n in z.namelist()}
    prefix='plugin.video.tvstreaming.curated/'
    old=dict(e)
    for p in (HERE/'curated').glob('*.py'):e[prefix+p.name]=p.read_bytes()
    root=ET.fromstring(e[prefix+'addon.xml']);assert root.get('version')=='0.5.57~rc1'
    root.set('version','0.5.58~rc1');e[prefix+'addon.xml']=ET.tostring(root,encoding='utf-8',xml_declaration=True)
    assert {k for k in old if old[k]!=e[k]}=={prefix+x for x in ('addon.xml','ross_catalogue_playback.py','ross_episode_browser.py')}
    assert set(e)-set(old)=={prefix+'ross_next_offer.py'}
    return archive(e,OUT/(prefix[:-1]+'-0.5.58~rc1.zip'))
def next_episode():
    prefix='service.tvstreaming.nextepisode/'
    entries={prefix+p.relative_to(HERE/'next').as_posix():p.read_bytes() for p in (HERE/'next').rglob('*') if p.is_file() and '__pycache__' not in p.parts}
    return archive(entries,OUT/(prefix[:-1]+'-0.2.7~rc1.zip'))
if __name__=='__main__':curated();next_episode()
