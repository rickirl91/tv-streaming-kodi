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
import ross_media_source_proof as sourceproof
import ross_episode_browser as episodes
import core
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
    def test_episode_identity_uses_exact_show_season_episode_and_id(self):
        show=item('tv',456);d={'season_number':2,'episodes':[{'show_id':456,'season_number':2,'episode_number':3,'id':999,'name':'Test episode','air_date':'2010-03-04'}]}
        identity=sourceproof.identity(show,2,3,d)
        self.assertEqual((identity['key'],identity['season'],identity['episode'],identity['episode_id']),('tv:456',2,3,999))
        self.assertEqual(sourceproof.identity(item())['kind'],'movie')
        for patch in ({'show_id':999},{'season_number':1},{'episode_number':4},{'id':False},{'air_date':'2099-01-01'},{'name':None}):
            bad=copy.deepcopy(d);bad['episodes'][0].update(patch)
            with self.subTest(patch=patch),self.assertRaises(sourceproof.ProofError):sourceproof.identity(show,2,3,bad)
        bad=copy.deepcopy(d);bad['episodes'].append(dict(bad['episodes'][0]))
        with self.assertRaises(sourceproof.ProofError):sourceproof.identity(show,2,3,bad)
        with self.assertRaises(sourceproof.ProofError):sourceproof.identity(item(),2,3,d)
    def test_source_fixture_and_exact_dispatch_state_machine(self):
        from queue import SimpleQueue
        fixture=build.HERE/'fixture'/'source-test.mp4';sourceproof.fingerprint_fixture(fixture)
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'wrong.mp4';p.write_bytes(fixture.read_bytes()+b'x')
            with self.assertRaises(sourceproof.ProofError):sourceproof.fingerprint_fixture(p)
        path='/test/source.mp4'
        def run(fault=None):
            events=SimpleQueue();t=[0];context=[True];current=[True];stamp=[(123,456)];playlist=[0]
            class Player:
                playing=False;url=path;stops=0
                def isPlaying(self):return self.playing
                def isPlayingVideo(self):return self.playing
                def getPlayingFile(self):return self.url
                def stop(self):
                    self.stops+=1;self.playing=False
                    if fault!='no_stop_event':events.put('stopped')
            p=Player()
            class Monitor:
                def abortRequested(self):return False
                def waitForAbort(self,n):
                    t[0]+=n
                    if t[0]>=.2:
                        if fault=='policy':current[0]=False
                        if fault=='profile':context[0]=current[0]=False
                        if fault=='source':p.url='/test/unrelated.mp4'
                        if fault=='multi':playlist[0]=2
                        if fault=='file':stamp[0]=(123,999)
                        if fault=='duplicate':events.put('start')
                    return False
            def launch():
                p.playing=True
                if fault!='no_event':events.put('start')
            result=sourceproof.run_session(source=path,guard=lambda:None,current=lambda:current[0],context=lambda:context[0],stamp=lambda:stamp[0],initial_stamp=stamp[0],player=p,events=events,monitor=Monitor(),playlist_size=lambda:playlist[0],launch=launch,clock=lambda:t[0],stable_seconds=.4,start_timeout=.4)
            return result,p
        report,player=run();self.assertTrue(report['passed']);self.assertTrue(report['stop_confirmed']);self.assertEqual(report['av_started'],1);self.assertEqual(player.stops,1)
        # Actual Xbox fixture test: stop() succeeded, but no stopped callback was delivered.
        report,player=run('no_stop_event')
        self.assertTrue(report['passed']);self.assertTrue(report['stop_confirmed'])
        self.assertFalse(report['stop_event']);self.assertEqual(player.stops,1)
        for fault in ('policy','profile','source','multi','file','duplicate','no_event'):
            with self.subTest(fault=fault):
                report,player=run(fault);self.assertFalse(report['passed'])
                self.assertEqual(player.stops,0 if fault in ('profile','source') else 1)
    def test_source_proof_preflight_denies_untrusted_or_busy_source(self):
        from queue import SimpleQueue
        class Player:
            def isPlaying(self):return True
        options=dict(source='/test/example.mp4',guard=lambda:None,current=lambda:True,context=lambda:True,stamp=lambda:(1,1),initial_stamp=(1,1),player=Player(),events=SimpleQueue(),monitor=None,playlist_size=lambda:0,launch=lambda:self.fail('Unexpected launch'))
        for source in ('https://example.invalid/video.mp4','plugin://other/video','smb://user:password@host/share/video.mp4','/test/example.mp4'):
            with self.assertRaises(sourceproof.ProofError):sourceproof.run_session(**dict(options,source=source))
    def test_episode_browser_cache_and_selection(self):
        import time
        now=int(time.time())
        tv=item('tv',456);tv['ratings']=['GB:U'];tv.pop('checked_at')
        # GB:U is a TV rating in the actual validator.
        snap=cat.seed(None,['IE'],now=now)
        snap['items']=[tv];snap['checked']={tv['key']:now}
        cat.validate_snapshot(snap)
        show={'id':456,'adult':False,'name':tv['title'],'first_air_date':tv['date']}
        details={'season_number':1,'episodes':[
            {'show_id':456,'season_number':1,'episode_number':2,'id':901,'name':'Second','air_date':'2010-03-05'},
            {'show_id':456,'season_number':1,'episode_number':1,'id':900,'name':'First','air_date':'2010-03-04'},
            {'show_id':456,'season_number':1,'episode_number':3,'id':902,'name':'Future','air_date':'2099-01-01'}]}
        cache=episodes.normalize(tv,show,1,details,now)
        self.assertEqual([x['id'] for x in cache['seasons'][0]['episodes']],[900,901])
        self.assertNotIn('url',str(cache).lower())
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();core.tx.write(core.path(root,core.SNAP),core.dump(snap))
            episodes.save(root,cache,lambda:None,tv)
            selected=episodes.selection(root,'tv:456',1,1,900,lambda:None,now)
            self.assertEqual((selected['key'],selected['season'],selected['episode'],selected['episode_id']),('tv:456',1,1,900))
            for args in [(1,1,901),(2,1,900),(1,3,902),(True,1,900)]:
                with self.assertRaises(ValueError):episodes.selection(root,'tv:456',*args,lambda:None,now)
            # Execute the actual directory renderer and confirm that the only
            # returned destinations are exact local, nonplayable episode routes.
            from unittest.mock import Mock
            gui=Mock();plugin=Mock()
            self.assertTrue(episodes.render(7,'?episodes=tv%3A456&season=1',root,lambda:None,gui,plugin))
            calls=plugin.addDirectoryItem.call_args_list
            self.assertEqual(len(calls),2)
            for call,episode_id in zip(calls,(900,901)):
                self.assertEqual(episodes.route(call.args[1].split('?',1)[1])[-1],episode_id)
                self.assertFalse(call.kwargs['isFolder'])
                self.assertTrue(call.args[1].startswith(core.URL))
            gui.ListItem.return_value.setProperty.assert_called_with('IsPlayable','false')
            self.assertIsNone(episodes.read(root,now+episodes.TTL))
            # Revocation must hide even a previously prepared exact episode.
            snap['blocked']=['tv:456'];core.tx.write(core.path(root,core.SNAP),core.dump(snap))
            with self.assertRaises(ValueError):episodes.selection(root,'tv:456',1,1,900,lambda:None,now)
    def test_episode_browser_rejects_mismatched_metadata(self):
        tv=item('tv',456)
        show={'id':456,'adult':False,'name':tv['title'],'first_air_date':tv['date']}
        details={'season_number':1,'episodes':[{'show_id':456,'season_number':1,'episode_number':1,'id':900,'name':'First','air_date':'2010-03-04'}]}
        for patch in [{'show_id':789},{'season_number':2},{'id':False},{'episode_number':True},{'name':'[B]Injected'}]:
            x=copy.deepcopy(details);x['episodes'][0].update(patch)
            with self.assertRaises(ValueError):episodes.normalize(tv,show,1,x)
        for patch in [{'adult':True},{'id':789},{'name':'Other show'}]:
            with self.assertRaises(ValueError):episodes.normalize(tv,dict(show,**patch),1,details)
        x=copy.deepcopy(details);x['episodes'].append(x['episodes'][0])
        with self.assertRaises(ValueError):episodes.normalize(tv,show,1,x)
    def test_episode_routes_have_no_arbitrary_actions(self):
        self.assertEqual(episodes.route('?episodes=tv%3A456&season=1&episode=2&id=900'),('tv:456',1,2,900))
        for q in ['?episodes=movie:1','?episodes=tv:456&season=1&source=https://example.invalid','?episodes=tv:456&season=1&episode=2','?episodes=tv:456&season=01','?episodes=tv:456&episodes=tv:789','?episodes=tv:456&season=1&episode=2&id=900&play=1']:
            with self.assertRaises(ValueError):episodes.route(q)
    def test_build_exact_recovery(self):
        with tempfile.TemporaryDirectory() as td:
            out=build.build(BASE,Path(td)/build.OUTPUT.name)
            with zipfile.ZipFile(out) as z,zipfile.ZipFile(BASE) as old:
                for name in ('ross_watchdog.py','playback_pilot.py','catalogue_recovery.py','catalogue.py','synopses.py','youtube_miami.py'):
                    self.assertEqual(z.read(build.PREFIX+name),old.read(build.PREFIX+name))
                self.assertIn(b'Compare cloud catalogue (read-only)',z.read(build.PREFIX+'default.py'))
                self.assertIn(b'Supervised local media source proof',z.read(build.PREFIX+'default.py'))
                self.assertIn(b'Import full cloud catalogue (parent review)',z.read(build.PREFIX+'default.py'))
                self.assertIn(build.PREFIX+'ross_media_adopt.py',z.namelist())
                self.assertIn(build.PREFIX+'ross_episode_browser.py',z.namelist())
                self.assertIn(b'Prepare Ross TV episodes',z.read(build.PREFIX+'default.py'))
                self.assertIn(b'episodes.render',z.read(build.PREFIX+'directory.py'))
                self.assertIn(b'episodes.matches',z.read(build.PREFIX+'wall.py'))
                self.assertEqual(z.read(build.PREFIX+'resources/media/source-test.mp4'),(build.HERE/'fixture'/'source-test.mp4').read_bytes())
                self.assertIn(b'0.5.46~rc1',z.read(build.PREFIX+'addon.xml'))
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
