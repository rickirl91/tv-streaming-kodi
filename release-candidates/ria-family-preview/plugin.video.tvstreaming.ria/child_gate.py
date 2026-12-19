"""Read-only native child profile preflight. Never reads lockcode or prints XML.
A successful guard is not an assertion that Kodi/skin routes are fully secured.
"""
import re
from xml.etree import ElementTree as ET

CHILDREN=('Ross','Ria')
ADULTS=('Cricky','Ricky','Christine','Guest')
LOCKS={'lockmode':'0','locksettings':'1','lockfiles':'true',
       'lockaddonmanager':'true','lockprograms':'true',
       'hasdatabases':'true','hassources':'true',
       'canwritesources':'false','canwritedatabases':'false'}
LABELS={'lockmode':'PIN-free child login','locksettings':'All Settings locked',
        'lockfiles':'File Manager locked','lockaddonmanager':'Add-on Manager locked',
        'lockprograms':'Programs locked','hasdatabases':'Separate media info',
        'hassources':'Separate media sources','canwritesources':'Source editing locked',
        'canwritedatabases':'Media info editing locked'}

def value(node,name):
    fields=node.findall(name)
    if len(fields)!=1 or len(fields[0]):raise ValueError('Ambiguous native profile field')
    return (fields[0].text or '').strip()

def registry(raw,modes):
    if not isinstance(raw,bytes) or len(raw)>262144 or b'<!' in raw:raise ValueError('Unexpected native profile registry')
    root=ET.fromstring(raw)
    if root.tag!='profiles':raise ValueError('Unexpected native profile registry')
    profiles={};ids=set();dirs=set()
    for p in root.findall('profile'):
        name=value(p,'name');identifier=value(p,'id');base=value(p,'directory').replace('\\','/').rstrip('/')
        key=name.casefold()
        if key in profiles or not re.fullmatch(r'[0-9]{1,8}',identifier) or int(identifier) in ids or base.casefold() in dirs:
            raise ValueError('Ambiguous native profile registry')
        profiles[key]=(name,p,int(identifier),base);ids.add(int(identifier));dirs.add(base.casefold())
    if set(profiles)!={n.casefold() for n in modes}:raise ValueError('Native inventory and registry differ')
    for name in ADULTS:
        actual,p,identifier,base=profiles[name.casefold()]
        if actual!=name or value(p,'lockmode')!=str(modes[name]) or type(modes[name]) is not int or modes[name] not in (1,2,3):
            raise ValueError('Adult native lock differs')
        if name=='Cricky' and (identifier!=0 or base!='special://masterprofile'):raise ValueError('Unexpected master profile')
    return profiles

def audit(raw,master,modes):
    """Fixed diagnostic labels only, plus internal validated folder. No PIN/date values."""
    profiles=registry(raw,modes);result={}
    for name in CHILDREN:
        actual,p,identifier,base=profiles[name.casefold()]
        review=[];folder=None
        if actual!=name or identifier==0 or base.casefold()!='profiles/'+name.casefold():
            review.append('Profile directory: unverified')
        else:
            try:
                candidate=master.joinpath(*base.split('/'))
                if any(x.is_symlink() for x in (candidate,candidate.parent,candidate/'Database')) or not candidate.is_dir() or candidate.resolve().parent!=(master/'profiles').resolve():
                    raise ValueError()
                folder=candidate
                if not (folder/'Database').is_dir():review.append('Separate Database folder: missing')
            except (ValueError,OSError):review.append('Profile directory: unverified')
        for k,expected in LOCKS.items():
            try:actual_val=value(p,k)
            except ValueError:actual_val='missing'
            if actual_val!=expected or (k=='lockmode' and (type(modes[name]) is not int or modes[name]!=0)):
                shown=actual_val if actual_val in ('0','1','2','3','4','true','false') else 'unknown'
                review.append(LABELS[k]+': '+shown+' (required '+expected+')')
        # Kodi's prompted first login can open profile setup for PIN-free unused profiles.
        try:
            if not value(p,'lastdate'):review.append('Prior native login: not confirmed')
        except ValueError:review.append('Prior native login: not confirmed')
        result[name]={'review':tuple(review),'folder':folder}
    return result

def eligible(raw,master,modes):
    return tuple(name for name,info in audit(raw,master,modes).items() if not info['review'])

def read_registry(master):
    path=master/'profiles.xml'
    if any(p.is_symlink() for p in (path,*path.parents)) or not path.is_file() or path.stat().st_size>262144:
        raise ValueError('Native profile registry unavailable')
    return path.read_bytes()

def inspect(master,modes):return eligible(read_registry(master),master,modes)
