import copy,io,json,os,sqlite3,subprocess,sys,tempfile,time,unittest,zipfile
from pathlib import Path
import live_shadow as proof
from source_inventory import inspect_backup

HERE=Path(__file__).resolve().parent
BASE=Path(os.environ.get('PETFLIX_RECOVERY_ZIP',proof.BASE))
NOW=1800000000
FIXTURE=json.loads((HERE.parent/'wire-fixture.json').read_text())
ITEM=dict(FIXTURE['catalogue']['items'][0]);ITEM.pop('checked_at')

def node(code,input=None,*args):
    p=subprocess.run(['node','--input-type=module','-e',code,*map(str,args)],input=input,capture_output=True,timeout=30)
    if p.returncode:raise AssertionError(p.stderr.decode('utf-8','replace')[:1000])
    return p.stdout

def module():return json.dumps((HERE/'live_shadow.mjs').as_uri())

def query_rows():
    sql=node(f'import {{SQL}} from {module()};process.stdout.write(SQL)').decode()
    with sqlite3.connect(':memory:') as db:
        db.row_factory=sqlite3.Row
        db.create_function('unixepoch',0,lambda:NOW)
        db.executescript('''CREATE TABLE ross_media_assessment(key TEXT PRIMARY KEY,checked_at INTEGER,item_json TEXT);
CREATE TABLE ross_media_parent(key TEXT PRIMARY KEY,approved INTEGER,blocked INTEGER);
CREATE TABLE ross_media_revision(id INTEGER PRIMARY KEY,revision INTEGER);
INSERT INTO ross_media_revision VALUES(1,6044);''')
        db.executemany('INSERT INTO ross_media_assessment VALUES(?,?,?)',[(ITEM['key'],NOW-100,json.dumps(ITEM)),('tv:456',1,None),('movie:789',NOW-604801,json.dumps(dict(ITEM,key='movie:789')))])
        db.execute('INSERT INTO ross_media_parent VALUES(?,0,1)',('movie:789',))
        return [{'success':True,'results':[dict(r) for r in db.execute(sql)]}]

class LiveShadow(unittest.TestCase):
    def test_exact_sql_and_bounded_snapshot(self):
        rows=query_rows()
        code=f'''import {{snapshot}} from {module()};import {{readFileSync}} from 'node:fs';const rows=JSON.parse(readFileSync(0,'utf8'));const s=snapshot(rows,{NOW});process.stdout.write(JSON.stringify(s.coverage));'''
        out=json.loads(node(code,json.dumps(rows).encode()))
        self.assertEqual(out,{'total':3,'reassessed':2,'assessed_items':2,'fresh_assessed_items':1,'blocked_decisions':1,'approved_decisions':0,'revision':6044})
    def test_reject_bad_revision_duplicate_clock_and_decisions(self):
        rows=query_rows()
        meta=next(r for r in rows[0]['results'] if r['record_type']=='meta')
        code=f'''import {{snapshot}} from {module()};import {{readFileSync}} from 'node:fs';const rows=JSON.parse(readFileSync(0,'utf8'));try{{snapshot(rows,{NOW});process.exitCode=2}}catch(e){{process.stdout.write(e.message)}}'''
        variants=[]
        for change in ({'revision':-1},{'observed_at':NOW-1000}):
            rs=copy.deepcopy(rows);rs[0]['results'][0].update(change);variants.append(rs)
        rs=copy.deepcopy(rows);rs[0]['results'].append(meta);variants.append(rs)
        rs=copy.deepcopy(rows);rs[0]['results'][-1].update(approved=1,blocked=1);variants.append(rs)
        rs=copy.deepcopy(rows);rs[0]['results'].append(rs[0]['results'][1]);variants.append(rs)
        for rs in variants:self.assertTrue(node(code,json.dumps(rs).encode()).startswith(b'D1_'))
    def test_actual_wire_fixture_and_coverage(self):
        wire={'body':FIXTURE['catalogue'],'headers':FIXTURE['headers'],'coverage':{'total':3,'reassessed':2,'assessed_items':2,'fresh_assessed_items':1,'blocked_decisions':1,'approved_decisions':0,'revision':1}}
        self.assertEqual(proof.verify_wire(json.dumps(wire).encode(),BASE,NOW)['cloud_visible'],1)
        for patch in ({'revision':2},{'fresh_assessed_items':0},{'total':False}):
            bad=copy.deepcopy(wire);bad['coverage'].update(patch)
            with self.assertRaises(ValueError):proof.verify_wire(json.dumps(bad).encode(),BASE,NOW)
    @unittest.skipUnless(os.environ.get('PETFLIX_WORKER_SOURCE'),'Local pinned Worker source not supplied; CI uses actual wire fixture')
    def test_actual_candidate_worker_with_real_sqlite_results(self):
        src=(Path(os.environ['PETFLIX_WORKER_SOURCE']).resolve()/'ross-media-reader.mjs').as_uri()
        code=f'''import {{replay}} from {module()};import {{mediaReader}} from {json.dumps(src)};import {{readFileSync}} from 'node:fs';const r=await replay(JSON.parse(readFileSync(0,'utf8')),mediaReader,{NOW});process.stdout.write(JSON.stringify(r));'''
        wire=node(code,json.dumps(query_rows()).encode())
        counts=proof.verify_wire(wire,BASE,NOW)
        self.assertEqual(counts['cloud_visible'],1);self.assertEqual(counts['revision'],6044)
    def test_source_inventory_never_outputs_urls_or_settings(self):
        data=io.BytesIO()
        with zipfile.ZipFile(data,'w') as z:
            z.writestr('userdata/addon_data/plugin.video.themoviedb.helper/players/example.json',json.dumps({'plugin':['plugin.video.example'],'play_movie':'plugin://plugin.video.example/?password=PRIVATE_TOKEN','play_episode':['plugin://plugin.video.example/?api_key=SECRET_VALUE']}))
            z.writestr('addons/plugin.video.example/addon.xml','<addon id="plugin.video.example" version="1.2.3"/>')
            z.writestr('addons/plugin.video.example/resolver.py','import xbmcplugin\n# PRIVATE_KEY\nxbmcplugin.setResolvedUrl(1,True,item)\n')
            z.writestr('userdata/addon_data/plugin.video.example/settings.xml','PRIVATE_SETTINGS')
        with zipfile.ZipFile(data) as z:report='\n'.join(inspect_backup(z))
        self.assertIn('plugin.video.example 1.2.3: play_episode, play_movie',report)
        self.assertIn('resolver.py [setResolvedUrl]',report)
        for S in ('PRIVATE_TOKEN','SECRET_VALUE','PRIVATE_KEY','PRIVATE_SETTINGS','password=','plugin://'):self.assertNotIn(S,report)

    def test_exact_tmdbmovies_boundary_redacts_literals_and_checks_hash(self):
        import hashlib
        from tmdbmovies_boundary import inspect
        source=b"""import xbmcplugin
def play_movie(tmdb_id):
    private = 'https://PRIVATE.example/?secret=TOKEN'
    item = make_item(private, 'tmdb_id', 987654321)
    item.setProperty('IsPlayable', 'private-value')
    xbmcplugin.setResolvedUrl(1, True, item)
"""
        rel='resources/lib/entry.py';b=io.BytesIO()
        with zipfile.ZipFile(b,'w') as z:z.writestr('addons/plugin.video.tmdbmovies/'+rel,source)
        with zipfile.ZipFile(b) as z:
            report='\n'.join(inspect(z,{rel:hashlib.sha256(source).hexdigest()[:16]}))
            self.assertIn('setResolvedUrl',report);self.assertIn('play_movie(tmdb_id)',report);self.assertIn('tmdb_id',report)
            for secret in ('PRIVATE.example','TOKEN','private-value','987654321'):self.assertNotIn(secret,report)
            self.assertIn('fingerprint mismatch','\n'.join(inspect(z,{rel:'00000000'})))
 
if __name__=='__main__':unittest.main(verbosity=2)
