"""Ria-only saved AF3 Home staging; no generated includes or Power menu edits."""
from pathlib import Path
from xml.etree import ElementTree as ET
import datetime,hashlib,json,os,stat,tempfile
import catalogue as cat
ID='plugin.video.tvstreaming.ria'
URL='plugin://'+ID+'/'
SKIN='addon_data/skin.arctic.fuse.3/settings.xml'
NODE='addon_data/script.skinvariables/nodes/skin.arctic.fuse.3/'
POLICY='addon_data/'+ID+'/catalogue.json'
JOURNAL='addon_data/'+ID+'/layout-checkpoint.json'
POLICY_BACKUP='addon_data/'+ID+'/previous-selection.json'
KEYS=('hubs','homewidgets','homesubmenu','searchwidgets')+tuple(str(i)+s for i in (1101,1102,1103,1104,1106,1107,1108,1109) for s in ('widgets','submenu'))
ALLOWED={SKIN,POLICY,*[NODE+'skinvariables-shortcut-'+k+'.json' for k in KEYS]}
LIMIT=524288
def target(root,rel,allowed=ALLOWED):
    if rel not in allowed:raise ValueError('Unexpected destination.')
    p=root
    for bit in rel.split('/'):
        p=p/bit
        if p.exists() or p.is_symlink():
            st=p.lstat()
            if stat.S_ISLNK(st.st_mode) or getattr(st,'st_file_attributes',0)&0x400 or not (stat.S_ISDIR(st.st_mode) or stat.S_ISREG(st.st_mode)):
                raise ValueError('Unreviewed file object.')
    if root.resolve() not in p.resolve().parents:raise ValueError('Outside profile.')
    return p

def read(p,limit=LIMIT):
    if not p.exists():return None
    if not p.is_file() or p.is_symlink() or p.stat().st_size>limit:raise ValueError('Unexpected local file.')
    with p.open('rb') as f:raw=f.read(limit+1)
    if len(raw)>limit:raise ValueError('File exceeds bound.')
    return raw

def digest(raw):return hashlib.sha256(raw).hexdigest() if raw is not None else None
def dump(value):return (json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode()
def atomic(p,raw):
    if raw is None:
        if p.exists():p.unlink()
        return
    p.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix='.ria-',dir=str(p.parent))
    try:
        with os.fdopen(fd,'wb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
        if Path(tmp).read_bytes()!=raw:raise OSError('Temporary verification failed.')
        os.replace(tmp,p)
        if p.read_bytes()!=raw:raise OSError('Write verification failed.')
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def skin_settings(raw,stamp):
    if raw is None or b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():raise ValueError('Initialised AF3 settings required.')
    root=ET.fromstring(raw,parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
    if root.tag!='settings':raise ValueError('Unreviewed skin settings.')
    found={}
    for n in root.findall('setting'):
        k=(n.get('id') or '').casefold()
        if not k or k in found or len(n):raise ValueError('Ambiguous skin setting.')
        found[k]=n
    if 'skinvariables.skinuser' in found and (found['skinvariables.skinuser'].text or '').strip():
        raise ValueError('Alternate skin namespace requires review.')
    changes={
      'generic.style':('miami','string'),
      'homeswitcher.home.name':('Home','string'),
      'home.label':('Home','string'),
      'homeswitcher.home.mode':('Standard','string'),
      'homeswitcher.enableicons':('false','bool'),
      'homeswitcher.disablesearch':('true','bool'),
      'homeswitcher.vertical':('false','bool'),
      'homeswitcher.home.spotlight.path':('','string'),
      'homeswitcher.home.spotlight.label':('','string'),
      'homeswitcher.home.spotlight.target':('','string'),
      'spotlight.enableslide':('false','bool'),
      'tvstreaming.adultnavigation':('false','bool'),
      'tvstreaming.adultcalendar':('false','bool'),
      'skinvariables.skinuser':('','string'),
      'shortcuts.rebuilddatetime':(stamp,'string'),
    }
    for k,(v,t) in changes.items():
        n=found.get(k)
        if n is None:n=ET.SubElement(root,'setting',id=k)
        n.set('type',t);n.attrib.pop('default',None);n.text=v
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)

def node(key):return NODE+'skinvariables-shortcut-'+key+'.json'
def widgets(data):
    return [dict(label=label,path=URL+'?group='+g+'&view=home',target='videos',widget_style='Poster')
            for g,label in cat.GROUPS.items()]

def plan(root,data,stamp):
    cat.validate(data)
    changes={node(k):dump([]) for k in KEYS}
    changes[node('homewidgets')]=dump(widgets(data))
    changes[SKIN]=skin_settings(read(target(root,SKIN)),stamp)
    changes[POLICY]=cat.encode(data)
    old={rel:read(target(root,rel)) for rel in changes}
    # Layout files must be ordinary JSON list nodes. Existing menu is never silently copied.
    for rel,raw in old.items():
        if rel.startswith(NODE) and raw is not None:
            rows=json.loads(raw.decode('utf-8-sig'),object_pairs_hook=cat.strict_pairs)
            if not isinstance(rows,list) or len(rows)>200 or not all(isinstance(r,dict) for r in rows):
                raise ValueError('Unreviewed existing Home node.')
    if old[POLICY] is not None:cat.decode(old[POLICY])
    return old,changes

def checkpoint_path(root):return target(root,JOURNAL,{JOURNAL})

def pack(root,old,new):
    import base64
    return dump({'version':1,'profile':'Ria','entries':[
      {'rel':k,'before':digest(old[k]),'after':digest(new[k]),'data':base64.b64encode(old[k]).decode('ascii') if old[k] is not None else None}
      for k in sorted(new) if old[k]!=new[k]]})
def unpack(raw):
    import base64
    if not isinstance(raw,bytes) or len(raw)>16*LIMIT:raise ValueError('Unverified rollback checkpoint.')
    d=json.loads(raw.decode(),object_pairs_hook=cat.strict_pairs)
    if not isinstance(d,dict) or set(d)!={'version','profile','entries'} or d['version']!=1 or d['profile']!='Ria' or not isinstance(d['entries'],list):
        raise ValueError('Unverified rollback checkpoint.')
    out={}
    for e in d['entries']:
        if not isinstance(e,dict) or set(e)!={'rel','before','after','data'} or e['rel'] not in ALLOWED or e['rel'] in out:
            raise ValueError('Invalid rollback destination.')
        raw=None if e['data'] is None else base64.b64decode(e['data'],validate=True)
        if (raw is not None and len(raw)>LIMIT) or digest(raw)!=e['before'] or not isinstance(e['after'],str) or not __import__('re').fullmatch('[a-f0-9]{64}',e['after']):
            raise ValueError('Invalid rollback data.')
        out[e['rel']]=(raw,e['after'])
    return out

def apply(root,old,new,guard):
    guard()
    if not set(new)==set(old)<=ALLOWED or not new:raise ValueError('Invalid staging plan.')
    p=checkpoint_path(root)
    if p.exists():raise ValueError('Existing rollback checkpoint; use catalogue update or restore, not initial setup.')
    if any(read(target(root,k))!=old[k] for k in new):raise ValueError('Ria changed; stopped.')
    manifest=pack(root,old,new)
    entries=unpack(manifest)
    if not entries:return False
    atomic(p,manifest)
    try:
        for k in entries:
            guard()
            path=target(root,k)
            if read(path)!=old[k]:raise ValueError('Ria changed during setup.')
            atomic(path,new[k])
        if any(read(target(root,k))!=new[k] for k in entries):raise OSError('Stage verification failed.')
    except Exception:
        # Keep checkpoint. Restore only known before/after states, never independently edited files.
        restore(root,guard)
        raise
    return True

def restore(root,guard):
    guard();p=checkpoint_path(root);raw=read(p,16*LIMIT);entries=unpack(raw)
    if any(digest(read(target(root,k))) not in (digest(old),after) for k,(old,after) in entries.items()):
        raise ValueError('Newer local changes; automatic restore refused. Checkpoint retained.')
    for k,(old,after) in reversed(tuple(entries.items())):
        guard();path=target(root,k);current=read(path)
        if digest(current) not in (digest(old),after):raise ValueError('Local data changed.')
        if current!=old:atomic(path,old)
    guard()
    if any(read(target(root,k))!=old for k,(old,_) in entries.items()):raise OSError('Restore incomplete.')
    atomic(p,None)

def stamp():return datetime.datetime.now().strftime('%Y-%m-%d_%H:%M:%S')

def update_policy(root,before,data,guard):
    """Update only display selection; preserve independent previous selection."""
    guard()
    path=target(root,POLICY);backup=target(root,POLICY_BACKUP,{POLICY_BACKUP})
    if not checkpoint_path(root).is_file() or read(path,cat.LIMIT)!=before:
        raise ValueError('Existing Ria setup changed.')
    cat.decode(before);new=cat.encode(data)
    if new==before:return False
    # Backup first; no third-party URL, secret or playback data in this record.
    atomic(backup,before)
    guard()
    if read(path,cat.LIMIT)!=before:raise ValueError('Selection changed; stopped.')
    atomic(path,new)
    return True

def restore_selection(root,guard):
    guard()
    path=target(root,POLICY);backup=target(root,POLICY_BACKUP,{POLICY_BACKUP})
    prior=read(backup,cat.LIMIT);current=read(path,cat.LIMIT)
    cat.decode(prior);cat.decode(current)
    return update_policy(root,current,cat.decode(prior),guard)
