"""Cricky-only inactive child Power menu repair; no profile lock writes.
Two-file rollback covers saved menu and the child skin's rebuild timestamp.
The active Kodi generator remains responsible for creating its own includes.
"""
import base64
import hashlib
import json
from datetime import datetime,timedelta
from pathlib import Path
from xml.etree import ElementTree as ET
import child_menu
import child_gate

SKIN_REL='addon_data/skin.arctic.fuse.3/settings.xml'
CP_REL='addon_data/script.tvstreaming.switchroute/child-menu-v1/'
DEFAULT_SHA='7310d7d5e8b03f96f0bb24eb4c2cbe1e7fe624157a2185adea82a2c16112e82b'
LIMIT=524288

def safe_file(path,missing=False,limit=LIMIT):
    if any(p.is_symlink() for p in (path,*path.parents)):raise ValueError('Unsafe file path')
    if not path.exists():
        if missing:return None
        raise ValueError('Required file not found')
    if not path.is_file() or path.stat().st_size>limit:raise ValueError('Unexpected file')
    return path.read_bytes()

def digest(raw):return hashlib.sha256(raw).hexdigest() if raw is not None else None

def rebuild_settings(raw,stamp):
    if not isinstance(raw,bytes) or b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():
        raise ValueError('Unreviewed skin settings')
    parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
    root=ET.fromstring(raw,parser=parser)
    if root.tag!='settings':raise ValueError('Unexpected skin settings')
    settings={}
    for node in root.findall('setting'):
        key=(node.get('id') or '').casefold()
        if not key or key in settings or len(node):raise ValueError('Ambiguous skin setting')
        settings[key]=node
    node=settings.get('shortcuts.rebuilddatetime')
    if node is None:node=ET.SubElement(root,'setting',id='shortcuts.rebuilddatetime',type='string')
    if node.get('type') not in (None,'string'):raise ValueError('Unexpected rebuild setting')
    node.attrib.pop('default',None)
    if node.text==stamp:raise ValueError('Rebuild timestamp collision; retry.')
    node.text=stamp
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)

def get_state(master,child,modes):
    if child not in child_gate.CHILDREN:raise ValueError('Unknown child')
    raw=child_gate.read_registry(master)
    review=child_gate.audit(raw,master,modes)[child]
    folder=review['folder']
    if folder is None or 'Prior native login: not confirmed' in review['review']:
        raise ValueError('Initialize this child profile under parent supervision first.')
    if not (folder/'Database').is_dir():raise ValueError('Separate child Database folder not found.')
    return raw,folder,review['review']

def make_plan(master,child,modes,default_file,stamp=None,replace_menu=False):
    raw,folder,review=get_state(master,child,modes)
    menu=folder/child_menu.REL;skin=folder/SKIN_REL
    old=safe_file(menu,missing=True);oldskin=safe_file(skin)
    allow=False
    if old is None or replace_menu:
        allow=digest(safe_file(default_file))==DEFAULT_SHA
        if not allow:raise ValueError('Installed AF3 Power menu defaults not verified.')
    # The explicitly selected reset never interprets or executes unknown saved rows.
    # It writes only the fixed two reviewed actions, with exact original bytes saved.
    new=child_menu.plan(None if replace_menu else old,allow_default=allow)
    if replace_menu and child_menu.decode(new)!=[child_menu.SWITCH_ROW,child_menu.QUIT_ROW]:
        raise ValueError('Minimal Power menu verification failed.')
    if new==old:return None
    if stamp is None:stamp=(datetime.now()+timedelta(seconds=1)).strftime('%Y-%m-%d_%H:%M:%S')
    newskin=rebuild_settings(oldskin,stamp)
    if max(len(new),len(newskin))>LIMIT:raise ValueError('Candidate exceeds file size bounds.')
    return {'child':child,'registry':digest(raw),'folder':folder,'menu':menu,'skin':skin,
            'old':(old,oldskin),'new':(new,newskin),'stamp':stamp,'review':review,'replace_menu':replace_menu}

def record(plan):
    return {'version':1,'child':plan['child'],'files':[
        {'before':base64.b64encode(old).decode('ascii') if old is not None else None,
         'before_sha':digest(old),'after_sha':digest(new)}
        for old,new in zip(plan['old'],plan['new'])]}

def checkpoint(master,child):return master/CP_REL/(child.lower()+'.json')

def read_checkpoint(master,child):
    raw=safe_file(checkpoint(master,child),limit=2_000_000)
    try:
        data=json.loads(raw)
        if set(data)!={'version','child','files'} or data['version']!=1 or data['child']!=child or len(data['files'])!=2:raise ValueError()
        old=[];after=[]
        for item in data['files']:
            if set(item)!={'before','before_sha','after_sha'}:raise ValueError()
            value=base64.b64decode(item['before'],validate=True) if item['before'] is not None else None
            if (value is not None and len(value)>LIMIT) or digest(value)!=item['before_sha']:raise ValueError()
            if not isinstance(item['after_sha'],str) or len(item['after_sha'])!=64 or any(c not in '0123456789abcdef' for c in item['after_sha']):raise ValueError()
            old.append(value);after.append(item['after_sha'])
        if old[1] is None:raise ValueError()
        return tuple(old),tuple(after)
    except Exception:raise ValueError('Child menu checkpoint invalid') from None

def live_pair(paths):
    return tuple(safe_file(path,missing=(i==0)) for i,path in enumerate(paths))

def replace(path,value,atomic):
    if value is None:
        if any(p.is_symlink() for p in (path,*path.parents)):raise ValueError('Unsafe rollback path')
        if path.exists():path.unlink()
    else:atomic(path,value)

def restore_pair(paths,old,after,atomic,guard):
    live=live_pair(paths)
    if any(digest(now) not in (digest(before),expected) for now,before,expected in zip(live,old,after)):
        raise ValueError('Child files changed independently; rollback refused.')
    guard()
    for path,before,now in zip(paths,old,live):
        if now!=before:
            guard()
            if safe_file(path,missing=(path==paths[0]))!=now:raise ValueError('Child file changed during rollback.')
            replace(path,before,atomic)
    if live_pair(paths)!=old:raise ValueError('Child rollback not verified.')

def apply(master,child,modes,default_file,atomic,guard,replace_menu=False,expected=None):
    guard()
    if replace_menu and expected is None:raise ValueError('Explicit replacement preview required.')
    plan=make_plan(master,child,modes,default_file,expected['stamp'] if expected else None,replace_menu)
    if expected is not None and plan!=expected:raise ValueError('Child configuration changed since preview.')
    if plan is None:return False
    cp=checkpoint(master,child);paths=(plan['menu'],plan['skin'])
    if safe_file(cp,missing=True,limit=2_000_000) is not None:
        previous,_=read_checkpoint(master,child)
        if previous!=plan['old']:raise ValueError('Existing recovery checkpoint; restore or review first.')
    if make_plan(master,child,modes,default_file,plan['stamp'],replace_menu)!=plan:raise ValueError('Child configuration changed.')
    guard();atomic(cp,(json.dumps(record(plan),separators=(',',':'))+'\n').encode())
    if read_checkpoint(master,child)!=(plan['old'],tuple(digest(v) for v in plan['new'])):raise ValueError('Checkpoint verification failed.')
    try:
        guard()
        if live_pair(paths)!=plan['old']:raise ValueError('Child files changed before write.')
        for path,value,previous in zip(paths,plan['new'],plan['old']):
            guard()
            if safe_file(path,missing=(path==paths[0]))!=previous:raise ValueError('Child file changed during repair.')
            replace(path,value,atomic)
        if live_pair(paths)!=plan['new']:raise ValueError('Child menu write verification failed.')
    except Exception:
        restore_pair(paths,plan['old'],tuple(digest(v) for v in plan['new']),atomic,guard)
        raise
    return True

def restore(master,child,modes,atomic,guard):
    guard();_,folder,_=get_state(master,child,modes)
    old,after=read_checkpoint(master,child)
    restore_pair((folder/child_menu.REL,folder/SKIN_REL),old,after,atomic,guard)
