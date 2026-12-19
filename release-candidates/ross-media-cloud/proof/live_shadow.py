"""Run the candidate Worker and exact recovery validator on one real, read-only D1 snapshot.
Only counts and safe software inventory are printed. No cloud deployment, grants, or playback.
"""
import argparse,hashlib,io,json,os,re,subprocess,sys,tarfile,tempfile,time,zipfile
from pathlib import Path
from source_inventory import inspect_backup

HERE=Path(__file__).resolve().parent
BASE=HERE.parents[2]/'plugin.video.tvstreaming.curated-0.5.41~rc1.zip'
RECOVERY_SHA='7afe8dbc8a73016c8bbb9f9b41d6e85b24f6f3b9929a50183ecf22515f7c82b4'
WORKER_COMMIT='d0988cacb01392ba37dc963a6efb5f9844ac7ae0'
WORKER_FILES=('ross-media-reader.mjs','ross-media-delivery.mjs','ross-media-revision-reader.mjs','ross-media-publication.mjs','ross-media-eligibility.mjs','ross-media-rating.mjs')

def read_worker(repo,root):
    names=['candidate/'+f for f in WORKER_FILES]
    p=subprocess.run(['git','-C',str(repo),'archive',WORKER_COMMIT,*names],capture_output=True,timeout=30)
    if p.returncode!=0:raise ValueError('PINNED_WORKER_SOURCE_UNAVAILABLE')
    with tarfile.open(fileobj=io.BytesIO(p.stdout),mode='r:') as archive:
        for name in names:
            m=archive.getmember(name)
            if not m.isfile() or not 0<m.size<1000000:raise ValueError('INVALID_WORKER_ARCHIVE')
            (root/Path(name).name).write_bytes(archive.extractfile(m).read())

def verify_wire(raw,base,now=None):
    if hashlib.sha256(base.read_bytes()).hexdigest()!=RECOVERY_SHA:raise ValueError('RECOVERY_DIGEST_MISMATCH')
    if len(raw)>12_000_000:raise ValueError('WIRE_TOO_LARGE')
    with tempfile.TemporaryDirectory() as td:
        with zipfile.ZipFile(base) as z:
            p=Path(td)/'catalogue.py';p.write_bytes(z.read('plugin.video.tvstreaming.curated/catalogue.py'))
        sys.path[:0]=[td,str(HERE.parent/'overlay')]
        import catalogue as cat
        import ross_media_cloud as reader
        wire=reader.strict_json(raw)
        if not isinstance(wire,dict) or set(wire)!={'body','headers','coverage'}:raise ValueError('INVALID_WIRE_ENVELOPE')
        coverage=wire['coverage']
        expected={'total','reassessed','assessed_items','fresh_assessed_items','blocked_decisions','approved_decisions','revision'}
        if not isinstance(coverage,dict) or set(coverage)!=expected or any(type(v)is not int or v<0 for v in coverage.values()) or not coverage['fresh_assessed_items']<=coverage['assessed_items']<=coverage['total'] or coverage['reassessed']>coverage['total']:raise ValueError('INVALID_COVERAGE')
        t=int(time.time()) if now is None else now
        snap=reader.validate_catalogue(wire['body'],t,wire['headers'])
        visible=cat.visible(snap,now=t)
        if wire['body']['revision']!=coverage['revision'] or len(visible)!=len(snap['items']) or len(visible)>coverage['fresh_assessed_items']:raise ValueError('WIRE_COVERAGE_MISMATCH')
        return dict(coverage,cloud_visible=len(visible),movies=sum(x['kind']=='movie' for x in visible),tv=sum(x['kind']=='tv' for x in visible),unrated_visible=sum(x['grade']=='unrated' for x in visible))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cloud-repo',required=True,type=Path)
    parser.add_argument('--backup',type=Path)
    parser.add_argument('--recovery',default=BASE,type=Path)
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as td:
        stage='PINNED_WORKER'
        try:
            read_worker(args.cloud_repo,Path(td))
            if hashlib.sha256(args.recovery.read_bytes()).hexdigest()!=RECOVERY_SHA:raise ValueError('RECOVERY_DIGEST_MISMATCH')
            stage='D1_WIRE_PROBE'
            config=args.cloud_repo/'wrangler.ross-content.toml'
            result=subprocess.run(['node',str(HERE/'live_shadow.mjs'),td,str(config.resolve())],capture_output=True,timeout=145)
            if result.returncode:
                code=result.stderr.decode('ascii','ignore').strip()
                raise ValueError(code if re.fullmatch(r'[A-Z_]{3,48}',code) else 'D1_WIRE_PROBE_FAILED')
            stage='KODI_VALIDATION'
            counts=verify_wire(result.stdout,args.recovery)
            print('PASS: actual D1 snapshot -> candidate Worker reader -> exact Kodi recovery validator')
            for k,v in counts.items():print(k+': '+str(v))
            print('Production endpoint, profile sync and playback not tested. No data or flags changed.')
        except Exception as e:
            code=str(e) if isinstance(e,ValueError) and re.fullmatch(r'[A-Z_]{3,48}',str(e)) else stage+'_FAILED'
            print('HOLD: '+code)
            return 1
        if args.backup:
            print('\n=== MOVIE / TV PLAYER SOURCE INVENTORY (backup only) ===')
            try:
                with zipfile.ZipFile(args.backup) as z:
                    for line in inspect_backup(z):print(line)
            except Exception:
                print('HOLD: BACKUP_SOURCE_INVENTORY_FAILED')
                return 1
    return 0

if __name__=='__main__':raise SystemExit(main())
