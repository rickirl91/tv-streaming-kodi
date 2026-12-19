import copy,sys,tempfile,unittest,zipfile,json,os
from pathlib import Path
import build
BASE=Path(os.environ.get('PETFLIX_RECOVERY_ZIP',build.BASE))
TMP=tempfile.TemporaryDirectory()
with zipfile.ZipFile(BASE) as z:z.extractall(TMP.name)
sys.path[:0]=[str(build.HERE/'overlay'),str(Path(TMP.name)/build.PREFIX)]
import catalogue as cat
import ross_media_cloud as m
import ross_media_sync as sync
NOW=1800000000

def item(kind='movie',ident=123):
    return {'key':kind+':'+str(ident),'kind':kind,'title':'Café – test 🚗','date':'2006-06-09','genres':[16],'grade':'base','ratings':['GB:U'],'providers':['netflix'],'provider_regions':{'netflix':['IE']},'poster':'/poster.jpg','backdrop':'/backdrop.jpg','checked_at':NOW-100}

def body(items=None):
    b={'profile':'ross','regions':list(cat.REGIONS),'generated_at':NOW,'revision':1,'epoch':NOW//300,'expires_at':NOW+300,'items':[item()] if items is None else items}
    b['version']=m.catalogue_hash(b);return b

def signs(b):b['version']=m.catalogue_hash(b);return b

def headers(b):return {'ETag':'"'+b['version']+'"','X-Catalogue-Revision':str(b['revision']),'X-Catalogue-Epoch':str(b['epoch']),'X-Catalogue-Expires':str(b['expires_at'])}

class Candidate(unittest.TestCase):
    def test_real_worker_wire_fixture(self):
        fixture=json.loads((build.HERE/'wire-fixture.json').read_text())
        snapshot=m.validate_catalogue(fixture['catalogue'],NOW,fixture['headers'])
        self.assertEqual(len(cat.visible(snapshot,now=NOW)),1)
        self.assertEqual(snapshot['items'][0]['title'],item()['title'])
        grant=fixture['grant'];lease=m.MovieLease(snapshot['items'][0],lambda:0)
        from unittest.mock import patch
        with patch.object(m.secrets,'token_urlsafe',return_value=grant['nonce']):
            self.assertEqual(lease.begin()['key'],grant['key'])
        self.assertTrue(lease.accept(grant));self.assertTrue(lease.valid())
    def test_actual_worker_full_sync_wire_and_parent_reconciliation(self):
        wire=json.loads((build.HERE/'sync-wire-fixture.json').read_text())
        local=sync.validate(wire['body'],NOW,wire['headers'])
        local['favourites']=['movie:123'];local['pending']=['tv:999'];local['page']=3
        desc={x['key']:{'title':x['title'],'date':x['date'],'plot':'A matching synopsis'} for x in local['items']}
        original=copy.deepcopy(local)
        report,candidate=sync.plan(local,wire['body'],desc,NOW,wire['headers'])
        self.assertTrue(report['ready_for_parent_review']);self.assertEqual(candidate,local);self.assertEqual(local,original)
        # Missing local assessment, older cloud assessment, approvals, blocks,
        # exact identity and description coverage must all hold independently.
        variants=[]
        x=copy.deepcopy(local);x['checked']['movie:999']=NOW-1;variants.append(x)
        x=copy.deepcopy(local);x['checked']['movie:123']=NOW-1;variants.append(x)
        x=copy.deepcopy(local);x['approved']=[];variants.append(x)
        x=copy.deepcopy(local);x['blocked']=['movie:123'];variants.append(x)
        x=copy.deepcopy(local);x['items'][0]['title']='Different';variants.append(x)
        for x in variants:
            r,c=sync.plan(x,wire['body'],desc,NOW,wire['headers'])
            self.assertFalse(r['ready_for_parent_review']);self.assertIsNone(c)
        # Newly visible title without a matching synopsis cannot lower coverage.
        b=copy.deepcopy(wire['body']);b['checked'].append(['movie:555',NOW-100]);b['coverage']={'total':4,'fresh':4,'reassessed':4};b['items'].append(dict(item('movie',555),grade='base'));b['items'][-1].pop('checked_at');b['version']=sync.checksum(b)
        r,c=sync.plan(local,b,desc,NOW)
        self.assertFalse(r['synopsis_coverage_preserved']);self.assertIsNone(c)
    def test_sync_manifest_rejects_partial_or_stale_even_with_valid_digest(self):
        fixture=json.loads((build.HERE/'sync-wire-fixture.json').read_text())['body']
        variants=[{'coverage':{'total':4,'fresh':3,'reassessed':3}},{'checked':fixture['checked'][:-1]},{'checked':fixture['checked']+[fixture['checked'][0]]},{'parent':{'approved':['movie:123'],'blocked':[]}},{'parent':{'approved':['movie:789'],'blocked':['movie:789']}},{'expires_at':NOW-1},{'revision':True}]
        for patch in variants:
            b=dict(copy.deepcopy(fixture),**patch);b['version']=sync.checksum(b)
            with self.subTest(patch=list(patch)),self.assertRaises(m.CloudError):sync.validate(b,NOW)
    def test_build_exact_recovery(self):
        with tempfile.TemporaryDirectory() as td:
            out=build.build(BASE,Path(td)/build.OUTPUT.name)
            with zipfile.ZipFile(out) as z,zipfile.ZipFile(BASE) as old:
                for name in ('ross_watchdog.py','playback_pilot.py','catalogue_recovery.py','directory.py','catalogue.py','synopses.py','youtube_miami.py'):
                    self.assertEqual(z.read(build.PREFIX+name),old.read(build.PREFIX+name))
                self.assertIn(b'Compare cloud catalogue (read-only)',z.read(build.PREFIX+'default.py'))
                self.assertIn(b'0.5.43~rc1',z.read(build.PREFIX+'addon.xml'))
    def test_catalogue_schema_and_headers(self):
        b=body([item(),item('tv',456)]);s=m.validate_catalogue(b,NOW,headers(b));self.assertEqual(len(cat.visible(s,now=NOW)),2)
        self.assertEqual(s['items'][0]['title'],item()['title']);self.assertNotIn('checked_at',s['items'][0]);h=headers(b);h['ETag']='"wrong"'
        with self.assertRaises(m.CloudError):m.validate_catalogue(b,NOW,h)
        with self.assertRaises(m.CloudError):m.validate_catalogue(b,NOW+300)
    def test_schema_even_when_digest_matches(self):
        bad=[{'profile':'ricky'},{'regions':['IE']},{'revision':True},{'epoch':0},{'expires_at':NOW+301},{'items':[item(),item()]},{'items':[dict(item(),kind='tv')]},{'items':[dict(item(),ratings=['US:R'])]},{'items':[dict(item(),checked_at=NOW-cat.TTL)]},{'items':[dict(item(),provider_regions={'netflix':['FR']})]},{'items':[dict(item(),poster='https://evil.invalid/foo.jpg')]},{'items':[dict(item(),source='plugin://unsafe')]}]
        for patch in bad:
            with self.subTest(patch=list(patch)),self.assertRaises(m.CloudError):m.validate_catalogue(signs(dict(body(),**patch)),NOW)
        b=body();b['items'][0]['title']='Different';
        with self.assertRaises(m.CloudError):m.validate_catalogue(b,NOW)
        for raw in (b'{"a":1,"a":2}',b'{"a":NaN}',b'\xff'):
            with self.assertRaises(m.CloudError):m.strict_json(raw)
    def test_shadow_reports_without_modifying_local_or_cloud(self):
        local=m.validate_catalogue(body([item(),item('movie',456)]),NOW);local['blocked']=['movie:456'];local['favourites']=['movie:123'];old=copy.deepcopy(local)
        unrated=dict(item('movie',789),grade='unrated',ratings=[]);cloud=m.validate_catalogue(body([item(),item('movie',456),unrated]),NOW);before=copy.deepcopy(cloud)
        stats=m.compare(local,cloud,{'movie:123':{'title':item()['title'],'date':item()['date'],'plot':'A synopsis'}},NOW)
        self.assertEqual(stats,{'local_eligible':1,'cloud_visible':3,'common':1,'cloud_only':2,'local_only':0,'local_blocks_present_in_cloud':1,'cloud_unrated_without_local_approval':1,'identity_conflicts':0,'cloud_without_matching_local_synopsis':2});self.assertEqual(local,old);self.assertEqual(cloud,before)
    def test_reader_scope(self):
        token='a'*43
        for origin in ('http://example.test','https://person@example.test','https://example.test/path','https://example.test?x=1','https://127.0.0.1','https://example.test:443','https://example.test/'):
            with self.assertRaises(m.CloudError):m.Reader(origin,token)
        with self.assertRaises(m.CloudError):m.Reader('https://worker.example.test','secret')
        reader=m.Reader('https://worker.example.test',token)
        with self.assertRaises(m.CloudError):reader._request('/not-approved')
    def test_movie_lease_and_revocation(self):
        t=[0];clock=lambda:t[0];lease=m.MovieLease(item(),clock);p=lease.begin()
        def grant(n,revision=1,**kw):return dict({'key':item()['key'],'title':item()['title'],'date':item()['date'],'nonce':n,'profile':'ross','authorized':True,'revision':revision,'issuedAt':NOW*1000,'expiresAt':NOW*1000+15000},**kw)
        self.assertTrue(lease.accept(grant(p['nonce'])));self.assertTrue(lease.valid());t[0]=10;p=lease.begin();self.assertTrue(lease.accept(grant(p['nonce'],2)));t[0]=11;p=lease.begin();self.assertFalse(lease.accept(grant(p['nonce'],1)));self.assertFalse(lease.valid());
        with self.assertRaises(m.CloudError):lease.begin()
        for patch in ({'key':'movie:789'},{'profile':'ricky'},{'title':'Wrong'},{'date':'2007-01-01'},{'expiresAt':NOW*1000+15001},{'authorized':False},{'revision':True},{'nonce':'wrong'}):
            t[0]=0;lease=m.MovieLease(item(),clock);p=lease.begin();self.assertFalse(lease.accept(grant(p['nonce'],**patch)));self.assertFalse(lease.valid())
        t[0]=0;lease=m.MovieLease(item(),clock);p=lease.begin();self.assertTrue(lease.accept(grant(p['nonce'])));t[0]=14;p=lease.begin();t[0]=15;self.assertFalse(lease.accept(grant(p['nonce'],2)));self.assertFalse(lease.valid())
        with self.assertRaises(m.CloudError):m.MovieLease(item('tv',456))

if __name__=='__main__':unittest.main(verbosity=2)
