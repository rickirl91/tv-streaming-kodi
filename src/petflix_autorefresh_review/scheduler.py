"""Bounded daily scheduler. No automatic child catalogue changes."""
import datetime, hashlib, importlib.util, json, sqlite3, sys, time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit, parse_qs
import xbmc, xbmcaddon, xbmcgui, xbmcvfs
TITLE='PETFLIX Automatic Catalogue 0.1.1~rc1'
DISC='script.tvstreaming.discovery'
SKIN='skin.arctic.fuse.3'
ADULTS=('Cricky','Ricky','Christine','Guest')
CAP=24; INTERVAL=90; IDLE=300
HASHES={'default.py':'304fa730ef522702d3cd0f66ea3270f7560ded2c8c8f7dce0e4b928cf1e6b4f7','multi.py':'0de0beb26b2faaab9243d14e92aa8557ed79fbb305954a3ba0bf10a4c3ead09b','quality.py':'9d9524b377fe24924a4ac62f5d22752c83cc1bd697146207e13653a816d08dfc','own_tmdb.py':'58503176afa4d63edc2e214b959d03312655b4dd0fc5c6916ff2041d93a8de60'}
def check(ok,msg):
    if not ok:raise ValueError(msg)
def load():
    a=xbmcaddon.Addon(DISC);check(a.getAddonInfo('version')=='0.1.6','Requires Dynamic Catalogue 0.1.6')
    p=Path(xbmcvfs.translatePath(a.getAddonInfo('path')));check(p.resolve()==Path(xbmcvfs.translatePath('special://home/addons/'+DISC)).resolve() and not p.is_symlink(),'Unexpected discovery path')
    for name,digest in HASHES.items():
        f=p/name;check(not f.is_symlink() and hashlib.sha256(f.read_bytes()).hexdigest()==digest,'Unreviewed discovery source')
    sys.path.insert(0,str(p))
    try:
        spec=importlib.util.spec_from_file_location('pf_auto_discovery',str(p/'default.py'));d=importlib.util.module_from_spec(spec);spec.loader.exec_module(d)
        import multi,quality,own_tmdb
        for m in (multi,quality,own_tmdb):check(Path(m.__file__).resolve().parent==p.resolve(),'Unexpected discovery imports')
    finally:sys.path.pop(0)
    return d,multi,quality,own_tmdb

def context():
    saved=list(sys.path)
    try:
        d,m,q,o=load();b=d.load_base();c=b.context();p,live,old,new,orig,trial,db=d.plan(b,c)
    finally:sys.path[:]=saved
    check(live==new and trial.is_file() and db.is_file(),'Apply accepted 0.1.6 refined walls first')
    return d,m,q,o,b,c,db

def idle():
    return (xbmc.getInfoLabel('System.ProfileName')=='Cricky' and not xbmc.Player().isPlaying() and xbmc.getGlobalIdleTime()>=IDLE and xbmcgui.getCurrentWindowId()==10000 and xbmcgui.getCurrentWindowDialogId()==9999 and xbmc.getCondVisibility('Window.IsActive(Home)') and not xbmc.getCondVisibility('System.HasModalDialog'))

def state(db):
    with db:
        db.execute('CREATE TABLE IF NOT EXISTS pf_auto (id INTEGER PRIMARY KEY CHECK(id=1),enabled INTEGER NOT NULL,day TEXT NOT NULL,used INTEGER NOT NULL,last INTEGER NOT NULL,status TEXT NOT NULL,sweep TEXT NOT NULL)')
        db.execute("INSERT OR IGNORE INTO pf_auto VALUES (1,0,'',0,0,'Disabled','')")
    return db.execute('SELECT enabled,day,used,last,status,sweep FROM pf_auto WHERE id=1').fetchone()
def today():return datetime.datetime.now(datetime.timezone.utc).date().isoformat()
def eligible(s,day,now):
    enabled,previous,used,last,status,sweep=s
    return bool(enabled and (previous!=day or used<CAP) and now-last>=INTERVAL)
def reserve(db,day,now):
    # Persist quota BEFORE network; crashes cannot reset the daily allowance.
    db.execute('BEGIN IMMEDIATE')
    try:
        s=db.execute('SELECT enabled,day,used,last,status,sweep FROM pf_auto WHERE id=1').fetchone()
        if not eligible(s,day,now):db.rollback();return False
        used=s[2] if s[1]==day else 0
        db.execute('UPDATE pf_auto SET day=?,used=?,last=?,status=? WHERE id=1',(day,used+1,now,'Request reserved'));db.commit();return True
    except Exception:db.rollback();raise

def choose(db,d,m,day):
    d.jobs(db);m.setup(db)
    # A completed sweep starts again no more than once per UTC day. Pending
    # cursors are retained until complete, regardless of the calendar boundary.
    pending=db.execute('SELECT count(*) FROM jobs WHERE done=0').fetchone()[0]+db.execute('SELECT count(*) FROM multi_jobs WHERE done=0').fetchone()[0]
    if not pending:
        if state(db)[5]==day:return None
        with db:
            db.execute('UPDATE jobs SET done=0,page=1,kid=0')
            db.execute('UPDATE multi_jobs SET done=0,page=1')
            db.execute('UPDATE pf_auto SET sweep=? WHERE id=1',(day,))
    used=state(db)[2];keys=list(d.RULES);k=keys[(used//2)%len(keys)]
    old=db.execute('SELECT collection,keyword,kid,page FROM jobs WHERE done=0 ORDER BY CASE WHEN collection=? THEN 0 ELSE 1 END,page,keyword LIMIT 1',(k,)).fetchone()
    new=m.next_job(db,k)
    if new and (used%2==0 or not old):return 'multi',new
    return ('keyword',old) if old else None


class AutomaticOpener:
    """Reuse the verified transport with a shorter automatic socket timeout."""

    def __init__(self, opener, abort):
        self.opener = opener
        self.abort = abort
        self.timed_out = False

    def open(self, request, *, timeout):
        check(not self.abort(), 'Kodi is stopping')
        try:
            return self.opener.open(request, timeout=min(timeout, 2.0))
        except TimeoutError:
            self.timed_out = True
            raise
        except URLError as error:
            self.timed_out = isinstance(error.reason, TimeoutError)
            raise

def tick(abort=lambda: False):
    if abort() or not idle():return
    # Read consent before loading the verified collector; absent or disabled means no work.
    master=Path(xbmcvfs.translatePath('special://masterprofile/')).resolve()
    if Path(xbmcvfs.translatePath('special://profile/')).resolve()!=master:return
    candidate=master/'addon_data'/DISC/'catalogue.sqlite'
    if any(p.is_symlink() for p in (candidate,candidate.parent,candidate.parent.parent)) or not candidate.is_file():return
    con=sqlite3.connect(candidate.as_uri()+'?mode=ro',uri=True,timeout=1)
    try:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='pf_auto'").fetchone():return
        s=con.execute('SELECT enabled,day,used,last,status,sweep FROM pf_auto WHERE id=1').fetchone()
        if not s or not eligible(s,today(),int(time.time())):return
    finally:con.close()
    if abort():return
    d,m,q,o,b,c,path=context();check(path.resolve()==candidate.resolve(),'Unexpected catalogue path');db=d.open_db(path)
    try:
        s=state(db);day=today();now=int(time.time())
        if not eligible(s,day,now):return
        def guard():
            check(not abort(),'Kodi is stopping');b.active(c);check(idle(),'Idle period ended');check(db.execute('SELECT enabled FROM pf_auto WHERE id=1').fetchone()==(1,),'Refresh disabled')
        guard();job=choose(db,d,m,day)
        if not job:return
        guard();credential=o.read_saved(c[0][1],guard);check(credential is not None,'Saved TMDb credential absent')
        api=o.Client(credential,guard,1)
        api.opener=AutomaticOpener(api.opener,abort)
        if not reserve(db,day,now):return
        try:
            if job[0]=='multi':m.step(db,api,job[1],d.RULES,d.record,d.page_data,guard)
            else:d.step(db,api,*job[1],guard=guard)
            q.rebuild(db,guard)
            with db:db.execute("UPDATE pf_auto SET status='One page saved; snapshot refreshed' WHERE id=1")
        except Exception:
            # Never log credentials, URLs, exception messages or response bodies.
            # Ordinary navigation interruption is not an authentication failure.
            # Never keep retrying a failed request while idle.
            if abort() or xbmc.getInfoLabel('System.ProfileName')!='Cricky':return
            if not idle() and not any('HTTP '+str(x) in api.last for x in (400,401,403,429,500,502,503,504)):
                with db:db.execute("UPDATE pf_auto SET status='Idle period ended; resumes at next eligible interval' WHERE id=1 AND enabled=1")
            elif api.opener.timed_out or api.last.endswith('; TimeoutError'):
                with db:db.execute("UPDATE pf_auto SET status='Automatic request timed out; resumes at next eligible interval' WHERE id=1 AND enabled=1")
            else:
                with db:db.execute("UPDATE pf_auto SET enabled=0,status='Paused after request failure; inspect and re-enable manually' WHERE id=1")
    finally:db.close()

def toggle(enabled):
    d,m,q,o,b,c,path=context();b.active(c)
    if enabled:
        if not xbmcgui.Dialog().yesno(TITLE,'Allow automatic public TMDb metadata requests using the existing saved credential in idle Cricky? Maximum 24 requests per UTC day; no requests in other profiles.'):return
        check(o.read_saved(c[0][1],lambda:b.active(c)) is not None,'Saved TMDb credential absent')
    db=d.open_db(path)
    try:
        state(db);b.active(c)
        with db:db.execute('UPDATE pf_auto SET enabled=?,status=? WHERE id=1',(int(enabled),'Enabled; waiting for idle Home' if enabled else 'Disabled'))
    finally:db.close()

def report():
    d,m,q,o,b,c,path=context();db=d.open_db(path)
    try:
        enabled,day,used,last,status,sweep=state(db)
        return ('Automatic refresh: '+('ENABLED' if enabled else 'DISABLED')+'\nUTC day: '+(day or 'Not started')+'\nRequests reserved: '+str(used if day==today() else 0)+'/'+str(CAP)+'\n'+status+'\nCricky only; five minutes idle on Home.\n\n'+q.report(db)+'\n\n'+m.report(db))
    finally:db.close()

def kind(uri):
    try:
        u=urlsplit(uri);q=parse_qs(u.query);info=q.get('info',[''])[0]
    except (ValueError,TypeError):return 'Other'
    if u.scheme!='plugin':return 'Other'
    if u.netloc=='plugin.video.tvstreaming.realitycollections':return 'Custom collection'
    if u.netloc=='plugin.video.streamrow':return 'StreamRow (review source)'
    if u.netloc=='plugin.video.themoviedb.helper' and info in ('discover','popular','trending','top_rated','upcoming','airing_today','on_the_air'):return 'Public discovery'
    return 'Other / personal or unverified'
def inventory():
    name=xbmc.getInfoLabel('System.ProfileName');check(name in ADULTS and not xbmc.Player().isPlaying(),'Inventory available in idle adult or Guest profile only')
    check(xbmc.getSkinDir()==SKIN,'Unsupported skin')
    root=Path(xbmcvfs.translatePath('special://profile/')).resolve();node=root
    for part in ('addon_data','script.skinvariables','nodes',SKIN):
        node=node/part;check(not node.is_symlink(),'Unsafe node path')
    lines=[name+' – active profile only; no URLs or personal activity displayed.']
    for p in sorted(node.glob('skinvariables-shortcut-*widgets.json')):
        if p.is_symlink() or p.stat().st_size>2000000:continue
        rows=json.loads(p.read_bytes());check(isinstance(rows,list) and len(rows)<=500,'Unexpected node format')
        lines.append(p.stem.replace('skinvariables-shortcut-',''))
        for r in rows:
            if not isinstance(r,dict) or str(r.get('disabled','')).lower() in ('true','1'):continue
            uri=r.get('widget_path') or r.get('path') or '';k=kind(uri)
            if k not in ('Other','Other / personal or unverified'):
                label=str(r.get('label','Unnamed'))[:80]
                # Display only normal label text; no plugin URI or expression.
                if '://' in label or '$' in label:label='Dynamic label'
                lines.append('  '+label+' | '+k)
    check(xbmc.getInfoLabel('System.ProfileName')==name and Path(xbmcvfs.translatePath('special://profile/')).resolve()==root,'Profile changed')
    return '\n'.join(lines)
