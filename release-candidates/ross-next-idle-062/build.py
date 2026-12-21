from pathlib import Path
import ast,zipfile,hashlib,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
BASE=HERE.parent/'petflix061/build/plugin.video.tvstreaming.curated-0.5.61~rc1.zip'
NEXT_BASE=HERE.parent/'petflix061/build/service.tvstreaming.nextepisode-0.2.8~rc1.zip'
if not BASE.exists():BASE=HERE.parents[1]/'plugin.video.tvstreaming.curated-0.5.61~rc1.zip'
if not NEXT_BASE.exists():NEXT_BASE=HERE.parents[1]/'service.tvstreaming.nextepisode-0.2.8~rc1.zip'
PREFIX='plugin.video.tvstreaming.curated/'
OUTPUT=HERE/'build'/'plugin.video.tvstreaming.curated-0.5.62~rc1.zip'
CHANGES=('ross_catalogue_playback.py','directory.py')
ADDED=('ross_player_prompt_report.py',)
def package(base,sha,prefix,source,version,newversion,changes,added,output):
    assert hashlib.sha256(base.read_bytes()).hexdigest()==sha
    with zipfile.ZipFile(base) as z:e={n:z.read(n) for n in z.namelist()}
    old=dict(e)
    for p in (HERE/source).glob('*.py'):e[prefix+p.name]=p.read_bytes()
    root=ET.fromstring(e[prefix+'addon.xml']);assert root.get('version')==version
    root.set('version',newversion);e[prefix+'addon.xml']=ET.tostring(root,encoding='utf-8',xml_declaration=True)
    assert {k for k in old if old[k]!=e[k]}=={prefix+x for x in (*changes,'addon.xml')}
    assert set(e)-set(old)=={prefix+x for x in added}
    for k,v in e.items():
        if k.endswith('.py'):ast.parse(v,filename=k)
        elif k.endswith('.xml'):ET.fromstring(v)
    output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as z:
        for n,v in sorted(e.items()):
            info=zipfile.ZipInfo(n,date_time=(2026,12,21,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,v)
    with zipfile.ZipFile(output) as z:assert z.testzip() is None
    print(output.name,hashlib.sha256(output.read_bytes()).hexdigest())
    return output
def build():return package(BASE,'6b0dcc6a428ebbc5b694097e70bc6b78e373345a3b43ecaa3a1e1c81719417ee',PREFIX,'curated','0.5.61~rc1','0.5.62~rc1',CHANGES,ADDED,OUTPUT)
def next_episode():return package(NEXT_BASE,'f46d38f846845d089366cc4049f506961253a6b9b922f30a958b5d651c297be8','service.tvstreaming.nextepisode/','next','0.2.8~rc1','0.2.9~rc1',('service.py',),('ross_idle.py',),HERE/'build'/'service.tvstreaming.nextepisode-0.2.9~rc1.zip')
if __name__=='__main__':build();next_episode()
