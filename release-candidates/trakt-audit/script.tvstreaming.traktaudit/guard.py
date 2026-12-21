import os,re,xml.etree.ElementTree as ET
from pathlib import Path

TITLE='PETFLIX Configuration Audit 0.1.1'
NAMES=('Ricky','Christine','Guest','Ross','Ria')
SAFE_ID=re.compile(r'^[A-Za-z][A-Za-z0-9_.-]{0,119}$')
PRIVATE=re.compile(r'pass|pin|token|key|secret|auth|credential|cookie|email|user|account|session|bearer|login|trakt|api|url|uri|path|host|server|source|provider|device|list.?id|lock|parental|profile|history|watch|resume|playlist|channel|network|proxy|address|ipaddress|debrid|scrap|resolver',re.I)
# Only known generic UI settings may be displayed by name; never show values.
CORE_SAFE={'filelists.showparentdiritems','filelists.ignorethewhensorting','filelists.showextensions','filelists.showhidden','lookandfeel.skin','lookandfeel.skincolors','lookandfeel.skintheme','lookandfeel.font','lookandfeel.soundskin','lookandfeel.enablerssfeeds','locale.language','locale.country','locale.timezone','locale.timezonecountry','locale.temperatureunit','locale.speedunit','videoscreen.resolution','videoscreen.screenmode','videoplayer.adjustrefreshrate','videoplayer.syncplayback','videoplayer.useamcodec','videoplayer.usedxva2','videoplayer.usevaapi','videoplayer.usevdpau','audioplayer.replaygaintype','audiooutput.channels','audiooutput.passthrough','subtitles.font','subtitles.height','subtitles.color','subtitles.align','subtitles.languages','subtitles.preferredlanguage','subtitles.preferdefaultflag','subtitles.preferforcedflag'}
HELPER_SAFE={'default_player_movies','default_player_episodes','default_player_kodi','default_player_provider','player_episode_groups','combined_players','bundled_players'}
KNOWN={'plugin.video.themoviedb.helper','skin.arctic.fuse.3','skin.arctic.fuse','script.skinvariables','script.embuary.helper','script.trakt','plugin.video.youtube','plugin.video.tmdbmovies'}
LIMIT=4_000_000
class Hold(Exception): pass
def need(ok,msg):
    if not ok: raise Hold(msg)
def canonical(p): return os.path.normcase(os.path.realpath(str(p)))
def safe(root,p):
    need(os.path.commonpath([canonical(root),canonical(p)])==canonical(root),'path outside profile')
    need(canonical(p)==os.path.normcase(os.path.abspath(str(p))),'aliased path')
    return p
def read(p,limit=LIMIT):
    need(p.is_file() and not p.is_symlink() and p.stat().st_size<=limit,'missing or unsupported file')
    with p.open('rb') as f: b=f.read(limit+1)
    need(len(b)<=limit,'file too large')
    return b
def xml(b):
    need(b'<!DOCTYPE' not in b.upper() and b'<!ENTITY' not in b.upper(),'unsupported XML')
    return ET.fromstring(b)
def registry(master,b,active):
    r=xml(b);need(r.tag=='profiles','unsupported profile registry')
    result={};seen=set();paths=set()
    for node in r.findall('profile'):
        name=(node.findtext('name') or '').strip();d=(node.findtext('directory') or '').strip().replace('\\','/').rstrip('/')
        need(name and name.casefold() not in seen,'ambiguous profile names');seen.add(name.casefold())
        if not d or d=='special://masterprofile': p=master
        else:
            prefix='special://masterprofile/'
            if d.startswith(prefix): d=d[len(prefix):]
            need(re.fullmatch(r'profiles/[^/.:]+(?:[^/]*[^/.:])?',d) and '..' not in d and ':' not in d,'unsupported profile directory')
            p=safe(master,master/d)
        need(canonical(p) not in paths,'shared profile directory');paths.add(canonical(p));result[name]=p
    need(active in ('Cricky','Standard') and active in result and canonical(result[active])==canonical(master),'Cricky master profile required')
    need(all(n in result and canonical(result[n])!=canonical(master) for n in NAMES),'expected independent family profiles missing')
    return {n:result[n] for n in (active,)+NAMES}
def settings(b, core=False):
    r=xml(b);need(r.tag=='settings','unsupported settings XML');out={}
    # Kodi GUI XML may contain other sections (skin settings, view state, etc.).
    # Compare only direct scalar setting nodes; never flatten unrelated sections.
    skipped=0
    for e in r:
        if e.tag!='setting':
            need(core,'unrecognised add-on settings layout');skipped+=1;continue
        k=e.get('id');need(k and k not in out,'missing or duplicate setting ID')
        need(not list(e),'nested setting format unsupported')
        value=e.get('value') if e.get('value') is not None else (e.text or '')
        # Preserve default-marker differences separately from stored values.
        out[k]=(value,tuple(sorted((a,v) for a,v in e.attrib.items() if a not in ('id','value'))))
    need(not core or bool(out),'no supported core settings')
    return out,skipped

def load_settings(root,p,core=False):
    try:
        safe(root,p)
        if not p.exists(): return ('absent',{})
        values,skipped=settings(read(p),core)
        return ('read',values) if not skipped else ('read',values,skipped)
    except Hold: return ('unsupported',{})
    except ET.ParseError: return ('invalid XML',{})
    except OSError: return ('I/O unavailable',{})
    except Exception: return ('unreadable',{})

