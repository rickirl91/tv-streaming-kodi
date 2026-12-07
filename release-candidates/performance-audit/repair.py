"""Explicit version/hash-locked repair. No DB, setting or account writes."""
import hashlib,os,stat,tempfile
from pathlib import Path
from recency_patch import preview

def digest(data):return hashlib.sha256(data).hexdigest()
def load(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size>65536:raise ValueError('Unsafe or missing file')
    return path.read_bytes()
def expected_pair(original,expected):
    if digest(original)!=expected:raise ValueError('Original source hash mismatch')
    return original,preview(original.decode('utf-8')).encode('utf-8')
def inspect(source,backup,expected):
    current=load(source)
    if digest(current)==expected:
        original,patched=expected_pair(current,expected)
        if backup.exists() and load(backup)!=original:raise ValueError('Backup mismatch')
        return 'original',original,patched
    if not backup.exists():raise ValueError('Unknown source and no verified backup')
    original,patched=expected_pair(load(backup),expected)
    if current!=patched:raise ValueError('Unknown source; refuse overwrite')
    return 'patched',original,patched

def atomic_write(path,data,mode,check):
    fd,name=tempfile.mkstemp(prefix='.cw-repair-',suffix='.tmp',dir=str(path.parent))
    try:
        with os.fdopen(fd,'wb') as out:
            out.write(data);out.flush();os.fsync(out.fileno())
        os.chmod(name,mode)
        check()
        os.replace(name,str(path))
    finally:
        if os.path.exists(name):os.unlink(name)

def change(source,backup,expected,action,guard):
    if action not in ('apply','restore'):raise ValueError('Unknown action')
    guard()
    state,original,patched=inspect(source,backup,expected)
    if (action=='apply' and state=='patched') or (action=='restore' and state=='original'):return 'already '+state
    mode=stat.S_IMODE(source.stat().st_mode)
    current=original if action=='apply' else patched
    target=patched if action=='apply' else original
    def check():
        guard()
        if load(source)!=current:raise ValueError('Source changed during operation')
        if load(backup)!=original:raise ValueError('Backup changed during operation')
    if action=='apply':
        backup.parent.mkdir(parents=True,exist_ok=True)
        if not backup.exists():
            # Exclusive create, never overwrite a previous backup.
            with backup.open('xb') as out:
                out.write(original);out.flush();os.fsync(out.fileno())
        if load(backup)!=original:raise ValueError('Backup verification failed')
    check()
    atomic_write(source,target,mode,check)
    if load(source)!=target:raise ValueError('Read-back failed; inspect before retry')
    return 'applied' if action=='apply' else 'restored'
