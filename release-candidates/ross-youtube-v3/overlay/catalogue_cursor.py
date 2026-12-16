"""Private maintenance cursor; catalogue commit must precede cursor advancement."""
import json
import os
import tempfile

def validate(value):
    if not isinstance(value,dict) or set(value)!={'scope','page','phase'}:
        raise ValueError('Invalid maintenance cursor')
    if any(type(v) is not int for v in value.values()) or not (0<=value['scope']<10000 and 1<=value['page']<=50 and 0<=value['phase']<5):
        raise ValueError('Invalid maintenance cursor')
    return dict(value)

def load(path):
    try:
        with open(path,'rb') as f: raw=f.read(4097)
    except FileNotFoundError:
        return {'scope':0,'page':1,'phase':0}
    if len(raw)>4096:raise ValueError('Oversized maintenance cursor')
    return validate(json.loads(raw))

def advance(path,old,new,guard,save_catalogue):
    old=validate(old);new=validate(new)
    guard()
    if load(path)!=old:raise ValueError('Maintenance cursor changed')
    save_catalogue()
    guard()
    if load(path)!=old:raise ValueError('Maintenance cursor changed after catalogue commit')
    directory=os.path.dirname(path)
    fd,tmp=tempfile.mkstemp(prefix='.maintenance-',dir=directory)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(json.dumps(new,separators=(',',':')).encode('ascii'))
            f.flush()
            os.fsync(f.fileno())
        guard()
        if load(path)!=old:raise ValueError('Maintenance cursor changed before replacement')
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
