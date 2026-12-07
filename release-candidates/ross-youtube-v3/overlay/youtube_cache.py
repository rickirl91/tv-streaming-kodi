"""Bounded in-memory display snapshot shared by Kodi widget invocations.
A local SQLite mutex coalesces overlapping reads; no response or credential is
stored in the database. Playback and individual video pages always use HTTPS.
"""
import json
import time
try:
    import sqlite3
except ImportError:
    sqlite3=None
import hashlib
import core as c

LOCK='addon_data/'+c.ID+'/youtube-display-lock.sqlite'
PROPERTY='TVStreaming.Ross.YouTube.DisplaySnapshot'
TTL=8

def channels(request, root, master, guard, revision):
    import youtube_miami as y
    if sqlite3 is None:return y.validate_channels(request('channels'),root,guard,getattr(request,'schema_version',2),'home')
    try:return _channels(request,root,master,guard,revision)
    except sqlite3.Error:
        # Unsupported or busy storage: fresh HTTPS, never an old snapshot.
        return y.validate_channels(request('channels'),root,guard,getattr(request,'schema_version',2),'home')

def _channels(request, root, master, guard, revision):
    import youtube_miami as y
    raw=c.read(master,y.CONFIG)
    if not raw or guard()!=root:
        return y.validate_channels(request('channels'),root,guard,getattr(request,'schema_version',2),'home')
    import xbmcgui
    win=xbmcgui.Window(10000)
    key=hashlib.sha256(raw+b'\0'+revision.encode('ascii')+b'\0'+str(root).encode('utf-8')).hexdigest()
    path=c.path(root,LOCK);path.parent.mkdir(parents=True,exist_ok=True)
    conn=sqlite3.connect(str(path),timeout=14)
    try:
        conn.execute('BEGIN IMMEDIATE')
        if guard()!=root:raise ValueError('Profile changed')
        now=time.monotonic()
        try:hit=json.loads(win.getProperty(PROPERTY) or '{}')
        except (ValueError,TypeError):hit={}
        if isinstance(hit,dict) and hit.get('key')==key and type(hit.get('expires')) in (int,float) and now<hit['expires']<=now+TTL:
            result=y.validate_channels(hit['value'],root,guard,getattr(request,'schema_version',2),'home')
        else:
            win.clearProperty(PROPERTY)
            value=request('channels');result=y.validate_channels(value,root,guard,getattr(request,'schema_version',2),'home')
            if guard()!=root:raise ValueError('Profile changed')
            win.setProperty(PROPERTY,json.dumps({'key':key,'expires':time.monotonic()+TTL,'value':value},separators=(',',':')))
        conn.commit();return result
    finally:conn.close()

def invalidate():
    import xbmcgui
    xbmcgui.Window(10000).clearProperty(PROPERTY)
