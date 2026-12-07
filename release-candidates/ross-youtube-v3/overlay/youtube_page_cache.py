"""Profile-local persistent metadata pages. Never grants playback or replaces a live policy check."""
import hashlib
import json
import time
try:
    import sqlite3
except ImportError:
    sqlite3=None

MAX_PAGES=5000
MAX_BYTES=96*1024*1024
MAX_PAGE=65536
MAX_AGE=28*86400
HEAD_TTL=300
PAGE_TTL=86400
PARTIAL_TTL=30

def key_for(identity,args):
    if not isinstance(identity,str) or len(identity)!=64:raise ValueError('Missing cache identity')
    return hashlib.sha256(json.dumps([identity,args],sort_keys=True,separators=(',',':')).encode()).hexdigest()

class PageCache:
    def __init__(self,path,clock=time.time,max_pages=MAX_PAGES,max_bytes=MAX_BYTES):
        self.path=str(path);self.clock=clock;self.max_pages=max_pages;self.max_bytes=max_bytes
    def connect(self):
        if sqlite3 is None:raise OSError('SQLite unavailable')
        db=sqlite3.connect(self.path,timeout=0.5)
        try:
            db.execute('PRAGMA busy_timeout=500')
            db.execute('PRAGMA secure_delete=ON')
            db.execute('CREATE TABLE IF NOT EXISTS pages(k TEXT PRIMARY KEY,identity TEXT NOT NULL,version INTEGER NOT NULL,expires REAL NOT NULL,used REAL NOT NULL,size INTEGER NOT NULL,body TEXT NOT NULL)')
            db.execute('CREATE INDEX IF NOT EXISTS page_expiry ON pages(expires)')
            db.execute('CREATE INDEX IF NOT EXISTS page_used ON pages(used)')
            db.execute('CREATE INDEX IF NOT EXISTS page_identity_version ON pages(identity,version)')
            return db
        except Exception:
            db.close();raise
    def prune(self,db,identity,version,now):
        db.execute('DELETE FROM pages WHERE expires<=? OR used>?',(now,now))
        # Never retain old policy versions or a previous reader's pages.
        db.execute('DELETE FROM pages WHERE identity<>? OR version<>?',(identity,version))
    def get(self,identity,version,args):
        now=self.clock();key=key_for(identity,args);db=self.connect()
        try:
            with db:
                self.prune(db,identity,version,now)
                row=db.execute('SELECT body,expires,size FROM pages WHERE k=? AND identity=? AND version=?',(key,identity,version)).fetchone()
                if not row:return None
                if row[1]<=now or row[2]>MAX_PAGE:return None
                try:value=json.loads(row[0])
                except (ValueError,TypeError):
                    db.execute('DELETE FROM pages WHERE k=?',(key,));return None
                db.execute('UPDATE pages SET used=? WHERE k=?',(now,key))
                return value
        finally:db.close()
    def put(self,identity,version,args,response):
        now=self.clock()
        provider_expiry=response.get('metadataExpiresAt')
        # Older servers lack a reliable original metadata expiry. Never persist those pages.
        if type(provider_expiry) is not int or not now*1000<provider_expiry<=(now+MAX_AGE+60)*1000:return False
        ttl=PAGE_TTL if 'before' in args else HEAD_TTL
        if response.get('complete') is not True:ttl=min(ttl,PARTIAL_TTL)
        expires=min(now+ttl,provider_expiry/1000)
        raw=json.dumps(response,separators=(',',':'),ensure_ascii=False)
        size=len(raw.encode('utf-8'))
        if size>MAX_PAGE or size>self.max_bytes:return False
        key=key_for(identity,args);db=self.connect()
        try:
            with db:
                self.prune(db,identity,version,now)
                db.execute('INSERT OR REPLACE INTO pages VALUES(?,?,?,?,?,?,?)',(key,identity,version,expires,now,size,raw))
                count,total=db.execute('SELECT count(*),coalesce(sum(size),0) FROM pages').fetchone()
                while count>self.max_pages or total>self.max_bytes:
                    rows=db.execute('SELECT k,size FROM pages ORDER BY used,k LIMIT 64').fetchall()
                    if not rows:break
                    for old,n in rows:
                        db.execute('DELETE FROM pages WHERE k=?',(old,));count-=1;total-=n
                        if count<=self.max_pages and total<=self.max_bytes:break
            return True
        finally:db.close()
    def clear(self):
        db=self.connect()
        try:
            with db:db.execute('DELETE FROM pages')
        finally:db.close()

def available(root,guard,request):
    # Existing core.path enforces the profile-relative path. No credential bytes stored.
    if sqlite3 is None or getattr(request,'schema_version',2)!=3 or guard()!=root:return None
    identity=getattr(request,'cache_identity',None)
    if not isinstance(identity,str) or len(identity)!=64:return None
    import core as c
    path=c.path(root,'addon_data/'+c.ID+'/youtube-pages-v3.sqlite')
    path.parent.mkdir(parents=True,exist_ok=True)
    return PageCache(path)

def load(cache,identity,version,args):
    if cache is None:return None
    try:return cache.get(identity,version,args)
    except (sqlite3.Error,OSError,ValueError,TypeError):return None

def save(cache,identity,version,args,response):
    if cache is None:return
    try:cache.put(identity,version,args,response)
    except (sqlite3.Error,OSError,ValueError,TypeError):pass

def purge(root):
    # Purge even when policy is paused/unavailable. No stale fallback.
    if sqlite3 is None:return
    try:
        import core as c
        path=c.path(root,'addon_data/'+c.ID+'/youtube-pages-v3.sqlite')
        if path.exists():PageCache(path).clear()
    except (sqlite3.Error,OSError,ValueError,TypeError):pass
