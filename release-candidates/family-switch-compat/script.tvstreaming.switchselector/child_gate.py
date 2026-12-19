"""Read-only native child profile preflight. Never reads lockcode or prints XML.
A successful guard is not an assertion that Kodi/skin routes are fully secured.
"""
import re
from pathlib import Path
from xml.etree import ElementTree as ET

CHILDREN = ('Ross', 'Ria')
ADULTS = ('Cricky', 'Ricky', 'Christine', 'Guest')
LOCKS = {'lockmode': '0', 'locksettings': '1', 'lockfiles': 'true',
         'lockaddonmanager': 'true', 'lockprograms': 'true',
         'hasdatabases': 'true', 'hassources': 'true',
         'canwritesources': 'false', 'canwritedatabases': 'false'}

def value(node, name):
    fields = node.findall(name)
    if len(fields) != 1 or len(fields[0]):
        raise ValueError('Ambiguous native profile field')
    return (fields[0].text or '').strip()

def eligible(raw, master, modes):
    """Return only child names with reviewed locks and separate directories.
    Reject ambiguous registries as a whole; never return raw paths or lock codes.
    """
    if not isinstance(raw, bytes) or len(raw)>262144 or b'<!' in raw:
        raise ValueError('Unexpected native profile registry')
    root = ET.fromstring(raw)
    if root.tag != 'profiles':
        raise ValueError('Unexpected native profile registry')
    profiles = {}; ids = set(); dirs = set()
    for p in root.findall('profile'):
        name = value(p, 'name'); identifier = value(p, 'id')
        base = value(p, 'directory').replace('\\', '/').rstrip('/')
        key = name.casefold()
        if (key in profiles or not re.fullmatch(r'[0-9]{1,8}', identifier)
                or int(identifier) in ids or base.casefold() in dirs):
            raise ValueError('Ambiguous native profile registry')
        profiles[key] = (name, p, int(identifier), base)
        ids.add(int(identifier)); dirs.add(base.casefold())
    if set(profiles) != {n.casefold() for n in modes}:
        raise ValueError('Native inventory and registry differ')
    for name in ADULTS:
        actual,p,identifier,base = profiles[name.casefold()]
        if actual != name or value(p,'lockmode') != str(modes[name]):
            raise ValueError('Adult native lock differs')
        if name == 'Cricky' and (identifier != 0 or base != 'special://masterprofile'):
            raise ValueError('Unexpected master profile')
    safe=[]
    for name in CHILDREN:
        actual,p,identifier,base=profiles[name.casefold()]
        if (actual != name or identifier == 0 or base.casefold() != 'profiles/'+name.casefold()
                or modes[name] != 0):
            continue
        try:
            if any(value(p,k)!=v for k,v in LOCKS.items()):
                continue
            folder=master.joinpath(*base.split('/'))
            if any(x.is_symlink() for x in (folder,folder.parent,folder/'Database')):
                continue
            if not folder.is_dir() or not (folder/'Database').is_dir():
                continue
            if folder.resolve().parent != (master/'profiles').resolve():
                continue
        except (ValueError,OSError):
            continue
        safe.append(name)
    return tuple(safe)

def inspect(master, modes):
    path=master/'profiles.xml'
    if path.is_symlink() or not path.is_file() or path.stat().st_size>262144:
        raise ValueError('Native profile registry unavailable')
    return eligible(path.read_bytes(),master,modes)
