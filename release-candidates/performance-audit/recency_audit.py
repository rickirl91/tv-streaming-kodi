"""Read-only cached activity preview, never executes upstream code."""
import sqlite3,time,hashlib
from pathlib import Path
from datetime import datetime
from contextlib import closing

LIMIT=2000
QUERIES=(
("SELECT tmdb_id,title,next_episode_id,last_watched_at FROM simplecache WHERE item_type='show' AND dropped_hidden_at IS NULL AND progress_watched_hidden_at IS NULL AND next_episode_id IS NOT NULL LIMIT 2001"),
("SELECT tmdb_id,title,season_number,episode_number,playback_paused_at FROM simplecache WHERE item_type='episode' AND playback_progress>0 AND playback_progress<100 AND NOT EXISTS (SELECT 1 FROM simplecache AS parent WHERE parent.item_type='show' AND parent.tmdb_id=simplecache.tmdb_id AND (parent.progress_watched_hidden_at IS NOT NULL OR parent.dropped_hidden_at IS NOT NULL)) LIMIT 2001"),
("SELECT tmdb_id,title,playback_paused_at FROM simplecache WHERE item_type='movie' AND playback_progress>0 AND playback_progress<100 LIMIT 2001"))
def read_cache(path):
    if not path.is_file():raise ValueError('Database missing')
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=0.5)) as db:
        db.execute('PRAGMA query_only=ON')
        db.row_factory=sqlite3.Row
        deadline=time.monotonic()+3
        db.set_progress_handler(lambda:int(time.monotonic()>deadline),1000)
        db.execute('BEGIN')
        result=[]
        for q in QUERIES:
            rows=[dict(x) for x in db.execute(q)]
            if len(rows)>LIMIT:raise ValueError('Preview size exceeded')
            result.append(rows)
        return result

def order(shows,paused,movies):
    # Reproduce original series merge and the proposed timestamp-only correction.
    before={('episode',x['tmdb_id']):dict(x,last_activity_at=x['last_watched_at']) for x in shows}
    after={k:dict(v) for k,v in before.items()}
    for x in sorted(paused,key=lambda x:x['playback_paused_at'] or '',reverse=True):
        k=('episode',x['tmdb_id']);t=x['playback_paused_at']
        before.setdefault(k,dict(x,last_activity_at=t))
        if k not in after:after[k]=dict(x,last_activity_at=t)
        elif (t or '')>(after[k]['last_activity_at'] or ''):after[k]['last_activity_at']=t
    for x in movies:
        k=('movie',x['tmdb_id']);v=dict(x,last_activity_at=x['playback_paused_at'])
        before[k]=v;after[k]=dict(v)
    def sorted_keys(data):return sorted(data,key=lambda k:data[k]['last_activity_at'] or '',reverse=True)
    return before,after,sorted_keys(before),sorted_keys(after)
def summarize(shows,paused,movies,target=''):
    before,after,old,new=order(shows,paused,movies)
    def display(x):return str(x.get('title') or 'Untitled').replace('\n',' ')[:90]
    changed=[k for k in old if before[k]['last_activity_at']!=after[k]['last_activity_at']]
    out=['Cached show records: '+str(len(shows)),'Cached partial episodes: '+str(len(paused)),'Cached partial movies: '+str(len(movies)),'Series timestamps corrected: '+str(len(changed)),'Original first 3: '+' | '.join(display(before[k]) for k in old[:3]),'Proposed first 3: '+' | '.join(display(after[k]) for k in new[:3])]
    matches=[k for k in old if target and target.strip().casefold() in display(before[k]).casefold()]
    if target and len(matches)==1:
        k=matches[0]
        out.extend(['Selected: '+display(before[k]),'Original rank: '+str(old.index(k)+1),'Proposed rank: '+str(new.index(k)+1),'Original activity: '+str(before[k]['last_activity_at']),'Proposed activity: '+str(after[k]['last_activity_at'])])
    elif target:out.append('Selected title not uniquely matched in cache')
    out.append('Local cache preview only; not a new Trakt request or proof of current server state.')
    return out
