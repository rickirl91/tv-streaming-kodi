"""Read-only native/skin profile route inspection. No log text or profile secrets returned."""
from pathlib import Path
import hashlib,re,xml.etree.ElementTree as ET

MAX_XML=2*1024*1024
MAX_SCAN=32*1024*1024
LOG_TAIL=512*1024
def bounded(path,limit):
    if path.is_symlink() or not path.is_file() or path.stat().st_size>limit:raise ValueError('File unavailable or oversized')
    with path.open('rb') as stream:data=stream.read(limit+1)
    if len(data)>limit:raise ValueError('File too large')
    return data
def xml(data):
    if b'<!DOCTYPE' in data.upper() or b'<!ENTITY' in data.upper():raise ValueError('Unexpected XML declaration')
    return ET.fromstring(data)
def commands(node):
    return [(x.text or '').strip().casefold() for x in node.iter('onclick')]
def profile_route(data,disabled):
    root=xml(data)
    blocks=[n for n in root.iter('include') if n.get('name')=='ButtonMenu_Profile']
    if len(blocks)!=1:return 'unconfirmed'
    clicks=[x for x in blocks[0].iter('onclick') if (x.text or '').strip().casefold() in ('system.logoff','system.logoff()','activatewindow(1195)')]
    native=[x for x in clicks if (x.text or '').strip().casefold().startswith('system.logoff')]
    skin=[x for x in clicks if (x.text or '').strip().casefold()=='activatewindow(1195)']
    c=lambda x: ''.join(x.get('condition','').split()).casefold()
    if len(native)==1 and len(skin)==1 and c(native[0])=='skin.hassetting(skinuserlogin.disabled)' and c(skin[0])=='!skin.hassetting(skinuserlogin.disabled)':
        return 'native Kodi logoff' if disabled else 'AF3 skin-user window 1195'
    if len(native)==1 and not skin and not c(native[0]):return 'native Kodi logoff'
    return 'unconfirmed'
def skin_report(folder,disabled):
    folder=folder.resolve()
    lines=['Skin-user login disabled: '+str(disabled)]
    login=bounded(folder/'LoginScreen.xml',MAX_XML)
    doc=xml(login)
    lines.append('Native login default control: '+str(doc.findtext('defaultcontrol') or 'unconfirmed')[:12])
    lines.append('LoginScreen SHA256: '+hashlib.sha256(login).hexdigest())
    try:lines.append('Power profile route: '+profile_route(bounded(folder/'Includes_ButtonMenu.xml',MAX_XML),disabled))
    except (OSError,ValueError,ET.ParseError):lines.append('Power profile route: unavailable')
    try:
        custom=xml(bounded(folder/'Custom_1195_SkinUserLoginScreen.xml',MAX_XML))
        flag=any('info=get_skin_user' in (x.text or '') for x in custom.iter('content'))
        lines.append('Window 1195 uses skin-user directory: '+str(flag))
    except (OSError,ValueError,ET.ParseError):lines.append('Window 1195: unavailable')
    # Only inspect local skin XML, never read profile settings or copy source contents.
    remaining=MAX_SCAN
    found=[]
    candidates=[folder/'LoginScreen.xml']+sorted(folder.glob('Includes*.xml'))
    for p in candidates[:250]:
        if remaining<=0:break
        try:data=bounded(p,min(MAX_XML,remaining))
        except (OSError,ValueError):continue
        remaining-=len(data)
        if b'Object_StartUp_Selector' not in data and p.name!='LoginScreen.xml':continue
        try:root=xml(data)
        except (ValueError,ET.ParseError):continue
        nodes=[root] if p.name=='LoginScreen.xml' else [n for n in root.iter('include') if n.get('name')=='Object_StartUp_Selector']
        for node in nodes:
            for ctl in node.iter('control'):
                if ctl.get('id')=='52':
                    typ=ctl.get('type','unknown')
                    if typ not in ('list','fixedlist','panel','wraplist'):typ='other'
                    dynamic=ctl.find('content') is not None
                    found.append((p.name,typ,dynamic,hashlib.sha256(data).hexdigest()))
    if len(found)==1:
        name,typ,dynamic,h=found[0]
        lines.extend(['Native selector file: '+name,'Control 52 type: '+typ,'Explicit dynamic content: '+str(dynamic),'Selector source SHA256: '+h])
    else:lines.append('Native selector control 52: '+('unconfirmed' if not found else 'multiple definitions'))
    return lines

PATTERNS=(
    ('Native profile load/logoff',r'(?i)(?:CProfilesManager::LoadProfile|CApplication::LoadProfile|CApplication::Logout|System\.LogOff|CGUIWindowLoginScreen)'),
    ('Skin-user login',r'(?i)(?:SkinUserLogin|SkinUser\.LoggingIn|info=get_skin_user|Custom_1195_SkinUserLoginScreen)'),
    ('Python shutdown/abort warning',r'(?i)(?:python.*(?:abort|did not stop|failed to stop)|(?:abort|failed to stop).*python)'),
    ('Skin load failure',r'(?i)(?:error|failed|unable).{0,120}(?:load skin|loading skin|skin\.arctic\.fuse\.3)'),
    ('Memory allocation failure',r'(?i)(?:out of memory|bad_alloc|failed to allocate|memory allocation failed)'),
    ('Python error/traceback',r'(?i)(?:EXCEPTION Thrown \(PythonToCppException\)|Traceback \(most recent call last\)|Python callback/script returned the following error)'),
)
def log_counts(data):
    # Return only fixed labels and integer counts. Never return lines, paths or URL values.
    lines=data.decode('utf-8',errors='replace').splitlines()
    return [(label,sum(bool(re.search(pattern,line)) for line in lines)) for label,pattern in PATTERNS]
def read_log(path):
    if path.is_symlink() or not path.is_file():return ['Log unavailable']
    with path.open('rb') as stream:
        size=stream.seek(0,2);stream.seek(max(0,size-LOG_TAIL));data=stream.read(LOG_TAIL)
    return ['Last '+str(len(data))+' log bytes (counts only)']+[label+': '+str(count) for label,count in log_counts(data)]
