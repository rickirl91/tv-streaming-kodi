"""Read-only live D1 full-manifest rehearsal, optional private backup rollback.
Never send a real reader credential, mutate the database, or touch live Kodi.
Only fixed statuses and counts leave this process. No raw export is saved.
"""
import argparse, hashlib, io, json, os, re, subprocess, sys, tarfile, tempfile, time, unittest, zipfile
from pathlib import Path

HERE=Path(__file__).resolve().parent
BASE=HERE.parents[2]/'plugin.video.tvstreaming.curated-0.5.41~rc1.zip'
RECOVERY_SHA='7afe8dbc8a73016c8bbb9f9b41d6e85b24f6f3b9929a50183ecf22515f7c82b4'
WORKER_COMMIT='c50d55f99de7d7074ceb9c5eaad2d4d3085fadef'
FILES=('ross-media-sync-preview.mjs','ross-media-reader.mjs','ross-media-delivery.mjs',
       'ross-media-revision-reader.mjs','ross-media-publication.mjs','ross-media-eligibility.mjs','ross-media-rating.mjs')
# The previously reviewed single-statement D1 capture validates every raw row
# before the exact new Worker sync-preview SQL contract is replayed.
JS=r"""
import {SQL,snapshot} from SHADOW;
import {spawnSync} from 'node:child_process';
import {randomBytes} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {dirname,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
try {
 const [worker,config]=process.argv.slice(1);
 const check=(v)=>{if(!v)throw Error('HOLD')};
 let rows;
 if(config==='--fixture')rows=JSON.parse(readFileSync(0,'utf8'));
 else {
  const cfg=readFileSync(config,'utf8');
  for(const [key,value] of Object.entries({name:'petflix-ross-content',binding:'petflix_ross_content',database_name:'petflix-ross-content',database_id:'68903f09-e8fc-42a2-9320-0d1dd42b4356'})){
   const matches=[...cfg.matchAll(new RegExp('^\\s*'+key+'\\s*=\\s*["\\\']([^"\\\']+)["\\\']\\s*(?:#.*)?$','gm'))];
   check(matches.length===1&&matches[0][1]===value);
  }
  const run=spawnSync('npx',['--yes','wrangler@4.175.0','d1','execute','petflix-ross-content','--config',config,'--remote','--json','--command',SQL],{cwd:dirname(config),encoding:'utf8',timeout:120000,maxBuffer:24000000,stdio:['ignore','pipe','pipe']});
  check(run.status===0&&!run.error);rows=JSON.parse(run.stdout);
 }
 const {now,coverage}=snapshot(rows);
 const all=rows[0].results;
 const a=all.filter(r=>r.record_type==='assessment').map(({key,checked_at,item_json})=>({key,checked_at,item_json})).sort((x,y)=>x.key<y.key?-1:x.key>y.key?1:0);
 const p=all.filter(r=>r.record_type==='parent').map(({key,approved,blocked})=>({key,approved,blocked})).sort((x,y)=>x.key<y.key?-1:x.key>y.key?1:0);
 const queries=['SELECT key,checked_at,item_json FROM ross_media_assessment ORDER BY key LIMIT 12001','SELECT key,approved,blocked FROM ross_media_parent ORDER BY key LIMIT 12001','SELECT revision FROM ross_media_revision WHERE id=1'];
 let reads=0;
 const db={prepare(sql){check(queries.includes(sql));return sql},async batch(q){check(JSON.stringify(q)===JSON.stringify(queries));reads++;return [{results:a},{results:p},{results:[{revision:coverage.revision}]}]}};
 const {syncPreview}=await import(pathToFileURL(resolve(worker,'ross-media-sync-preview.mjs')).href);
 const token=randomBytes(32).toString('base64url'),request=t=>new Request('https://example.invalid/v1/sync-preview',{headers:{Authorization:'Bearer '+t}});
 const opts={db,now,readerSecret:token};
 check((await syncPreview(request(randomBytes(32).toString('base64url')),opts)).status===401&&reads===0);
 const response=await syncPreview(request(token),opts);check(reads===1&&response.headers.get('Cache-Control')==='private, no-store');
 const body=await response.json(),fresh=a.filter(r=>r.checked_at>1&&now-r.checked_at<604800).length;
 check(body.revision===coverage.revision&&body.coverage.total===a.length&&body.coverage.reassessed===coverage.reassessed&&body.coverage.fresh===fresh);
 const headers=Object.fromEntries(['ETag','X-Catalogue-Revision','X-Catalogue-Expires'].map(k=>[k,response.headers.get(k)]));
 check((response.status===409&&fresh<a.length&&body.status==='incomplete'&&Object.keys(body).sort().join(',')==='coverage,profile,revision,status')||(response.status===200&&fresh===a.length));
 process.stdout.write(JSON.stringify({status:response.status,body,headers}));
} catch {process.stderr.write('FULL_WIRE_HOLD\n');process.exitCode=1}
"""

def read_worker(repo,root):
    names=['candidate/'+n for n in FILES]
    p=subprocess.run(['git','-C',str(repo),'archive',WORKER_COMMIT,*names],capture_output=True,timeout=30)
    if p.returncode:raise ValueError('PINNED_WORKER_UNAVAILABLE')
    with tarfile.open(fileobj=io.BytesIO(p.stdout),mode='r:') as z:
        for name in names:
            m=z.getmember(name)
            if not m.isfile() or not 0<m.size<1_000_000:raise ValueError('WORKER_ARCHIVE_INVALID')
            (root/Path(name).name).write_bytes(z.extractfile(m).read())

def wire(worker,config,fixture=None):
    code=JS.replace('SHADOW',json.dumps((HERE/'live_shadow.mjs').as_uri()),1)
    p=subprocess.run(['node','--input-type=module','-e',code,str(worker),str(config)],input=fixture,capture_output=True,timeout=145)
    if p.returncode or len(p.stdout)>12_000_000:raise ValueError('FULL_WIRE_HOLD')
    data=json.loads(p.stdout)
    if set(data)!={'status','body','headers'} or data['status'] not in (200,409):raise ValueError('FULL_WIRE_INVALID')
    return data

def modules(recovery,root):
    if hashlib.sha256(recovery.read_bytes()).hexdigest()!=RECOVERY_SHA:raise ValueError('RECOVERY_DIGEST_MISMATCH')
    with zipfile.ZipFile(recovery) as z:
        for m in z.infolist():
            if m.filename.startswith('plugin.video.tvstreaming.curated/') and m.filename.endswith('.py'):
                f=Path(m.filename)
                if len(f.parts)!=2 or m.file_size>2_000_000:raise ValueError('RECOVERY_SOURCE_INVALID')
                (root/f.name).write_bytes(z.read(m))
    sys.path[:0]=[str(HERE.parent/'overlay'),str(root)]
    import core, synopses, stability, ross_media_sync, ross_media_adopt
    return core,synopses,stability,ross_media_sync,ross_media_adopt

def backup_copy(backup,root,c,syn,st):
    # Only Ross catalogue and description bytes, never profile credentials or
    # other settings. Hold on any old conflicting policy or recovery journal.
    with zipfile.ZipFile(backup) as z:
        entries=z.infolist()
        tail='/profiles/ross/'+c.SNAP.lower()
        matches=[m for m in entries if ('/'+m.filename).lower().endswith(tail)]
        if len(matches)!=1:raise ValueError('ROSS_BACKUP_CATALOGUE_NOT_UNIQUE')
        prefix=matches[0].filename[:-len(c.SNAP)]
        if not prefix.lower().endswith('/profiles/ross/'):raise ValueError('ROSS_BACKUP_ROOT_INVALID')
        for rel in (c.POLICY,st.JOURNAL,c.SNAP,syn.REL):
            items=[m for m in entries if m.filename.casefold()==(prefix+rel).casefold()]
            if len(items)>1:raise ValueError('ROSS_BACKUP_MEMBER_AMBIGUOUS')
            if rel in (c.POLICY,st.JOURNAL):
                if items:raise ValueError('ROSS_BACKUP_POLICY_OR_RECOVERY_HOLD')
            elif items:
                m=items[0]
                if not 0<m.file_size<=16_000_000 or m.is_dir():raise ValueError('ROSS_BACKUP_MEMBER_INVALID')
                c.tx.write(c.path(root,rel),z.read(m))

def rehearsal(root,first,second,c,syn,st,sync,adopt,clock=time.time):
    def guard():
        if not root.is_dir():raise ValueError('REHEARSAL_ROOT_LOST')
    initial=c.read(root,c.SNAP)
    desc=c._read(root,syn.REL,limit=16_000_000)
    class Reader:
        def __init__(self):self.current=first
        def sync_preview(self):
            if self.current['status']!=200:raise ValueError('CLOUD_NO_LONGER_COMPLETE')
            return self.current['body'],self.current['headers']
    reader=Reader()
    report,proposal=adopt.preview(root,reader,guard,clock)
    if proposal is None:return report,'BACKUP_REVIEW_HOLD'
    # Pull a second fresh D1 snapshot, not a second copy of the first response.
    reader.current=second()
    result=adopt.apply(root,reader,guard,proposal,clock)
    if result['changed']:
        cp=list(c.path(root,c.CHECKPOINT).glob('*.json'))
        if len(cp)!=1 or st.inspect(root)[0] is not None:raise ValueError('REHEARSAL_CHECKPOINT_HOLD')
        c.tx.restore(root,cp[0],guard)
    if c.read(root,c.SNAP)!=initial or c._read(root,syn.REL,limit=16_000_000)!=desc:raise ValueError('REHEARSAL_ROLLBACK_MISMATCH')
    return report,'ROLLBACK_PASS' if result['changed'] else 'ALREADY_CURRENT'

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cloud-repo',type=Path,required=True)
    p.add_argument('--backup',type=Path)
    p.add_argument('--recovery',type=Path,default=BASE)
    args=p.parse_args()
    stage='WORKER'
    try:
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);worker=root/'worker';worker.mkdir();read_worker(args.cloud_repo,worker)
            config=(args.cloud_repo/'wrangler.ross-content.toml').resolve()
            stage='FULL_WIRE';first=wire(worker,config)
            for k,v in first['body']['coverage'].items():print(k+': '+str(v))
            if first['status']==409:
                print('HOLD: Assessment sweep incomplete. No profile or flags changed.')
                return 0
            stage='RECOVERY_VALIDATION';src=root/'recovery';src.mkdir()
            c,syn,st,sync,adopt=modules(args.recovery,src)
            snapshot=sync.validate(first['body'],int(time.time()),first['headers'])
            print('PASS: Full live D1 snapshot -> actual pinned Worker -> exact Kodi recovery validator')
            print('catalogue_items: '+str(len(snapshot['items'])))
            if args.backup:
                stage='BACKUP_REHEARSAL';profile=root/'profile';profile.mkdir()
                backup_copy(args.backup,profile,c,syn,st)
                report,status=rehearsal(profile,first,lambda:wire(worker,config),c,syn,st,sync,adopt)
                for k,v in report.items():print(k+': '+str(v))
                print(status+': private temporary copy only; not live Xbox acceptance.')
                if status=='BACKUP_REVIEW_HOLD':return 1
            print('No deployed Worker flags, D1 data, backup or Kodi files changed.')
            return 0
    except Exception as e:
        print('HOLD: '+(str(e) if isinstance(e,ValueError) and re.fullmatch(r'[A-Z_]{3,48}',str(e)) else stage+'_FAILED'))
        return 1
if __name__=='__main__':raise SystemExit(main())
