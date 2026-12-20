import copy,sys,tempfile,unittest,zipfile,json,os
from pathlib import Path
import build
BASE=Path(os.environ.get('PETFLIX_RECOVERY_ZIP',build.BASE))
TMP=tempfile.TemporaryDirectory()
with zipfile.ZipFile(BASE) as z:z.extractall(TMP.name)
sys.path[:0]=[str(build.HERE/'overlay'),str(build.HERE/'proof'),str(Path(TMP.name)/build.PREFIX)]
import catalogue as cat
import ross_media_cloud as m
import ross_media_sync as sync
import ross_media_source_proof as sourceproof
import ross_episode_browser as episodes
import ross_local_media as local
import ross_supervised_media as sm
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
                for name in ('lease_guard.py','playback_pilot.py','catalogue_recovery.py','catalogue.py','synopses.py','youtube_miami.py'):
                    self.assertEqual(z.read(build.PREFIX+name),old.read(build.PREFIX+name))
                self.assertIn(b'Compare cloud catalogue (read-only)',z.read(build.PREFIX+'default.py'))
                self.assertIn(b'Supervised local media source proof',z.read(build.PREFIX+'default.py'))
                self.assertIn(b'Import full cloud catalogue (parent review)',z.read(build.PREFIX+'default.py'))
                self.assertIn(build.PREFIX+'ross_media_adopt.py',z.namelist())
                self.assertIn(build.PREFIX+'ross_episode_browser.py',z.namelist())
                self.assertIn(build.PREFIX+'ross_local_media.py',z.namelist())
                self.assertIn(build.PREFIX+'ross_supervised_media.py',z.namelist())
                self.assertIn(b'supervised.before()',z.read(build.PREFIX+'ross_watchdog.py'))
                self.assertIn(b'local.playing_allowed',z.read(build.PREFIX+'ross_watchdog.py'))
                self.assertIn(b'pilot.match',z.read(build.PREFIX+'ross_watchdog.py'))
                self.assertIn(b'Prepare Ross TV episodes',z.read(build.PREFIX+'default.py'))
                self.assertIn(b'episodes.render',z.read(build.PREFIX+'directory.py'))
                self.assertIn(b'episodes.matches',z.read(build.PREFIX+'wall.py'))
                self.assertEqual(z.read(build.PREFIX+'resources/media/source-test.mp4'),(build.HERE/'fixture'/'source-test.mp4').read_bytes())
                self.assertIn(b'0.5.50~rc1',z.read(build.PREFIX+'addon.xml'))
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

class LocalMedia(unittest.TestCase):
    def setUp(self):
        import time
        self.now=int(time.time())
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.master=Path(self.tmp.name).resolve()
        self.root=self.master/'profiles'/'Ross';self.root.mkdir(parents=True)
        (self.root/'Database').mkdir()
        self.movie=item();self.movie.pop('checked_at')
        self.tv=item('tv',456);self.tv.pop('checked_at')
        self.snap=cat.seed(None,['IE'],now=self.now)
        self.snap['items']=[self.movie,self.tv]
        self.snap['checked']={x['key']:self.now for x in self.snap['items']}
        self.write_snapshot()
        details={'season_number':1,'episodes':[{'show_id':456,'season_number':1,'episode_number':1,'id':900,'name':'First','air_date':'2010-03-04'},{'show_id':456,'season_number':1,'episode_number':2,'id':901,'name':'Second','air_date':'2010-03-05'}]}
        show={'id':456,'adult':False,'name':self.tv['title'],'first_air_date':self.tv['date']}
        self.cache=episodes.normalize(self.tv,show,1,details,self.now)
        episodes.save(self.root,self.cache,lambda:None,self.tv)
        self.movie_sel=('movie:123',None,None,None);self.ep_sel=('tv:456',1,1,900)
        self.movie_path=self.master/'movie-fixture.mp4';self.ep_path=self.master/'episode-fixture.mp4'
        for path in (self.movie_path,self.ep_path):path.write_bytes((build.HERE/'fixture'/'source-test.mp4').read_bytes())
        class VFS:
            @staticmethod
            def exists(source):return Path(source).is_file()
            @staticmethod
            def Stat(source):
                info=Path(source).stat()
                return type('Stat',(),{'st_size':lambda self:info.st_size,'st_mtime':lambda self:info.st_mtime})()
        self.vfs=VFS();self.guard=lambda:None
        self.movie_row=self.binding(self.movie_sel,self.movie_path)
        self.ep_row=self.binding(self.ep_sel,self.ep_path)
        self.data={'version':1,'profile':'ross','bindings':[self.movie_row,self.ep_row]}
    def write_snapshot(self):
        core.tx.write(core.path(self.root,core.SNAP),core.dump(self.snap))
    def binding(self,selection,path):
        return {'identity':local.current_identity(self.root,selection,self.guard,self.now),'source':str(path),'stamp':list(sourceproof.source_stamp(self.vfs,str(path)))}
    def install(self):
        local.save(self.master,self.root,local.read(self.master),self.data,self.vfs,self.guard)
    def allowed(self,sel):
        return local.permitted(self.root,self.master,sel,self.vfs,self.guard,self.now)
    def check_playing(self,path):
        return local.playing_allowed(self.root,self.master,str(path),self.vfs,self.guard,self.now)
    def test_exact_native_source_and_episode_permission(self):
        self.assertIsNone(self.allowed(self.movie_sel))
        self.install()
        self.assertEqual(self.allowed(self.movie_sel),self.movie_row)
        self.assertEqual(self.allowed(self.ep_sel),self.ep_row)
        self.assertTrue(self.check_playing(self.movie_path))
        self.assertTrue(self.check_playing(self.ep_path))
        self.assertIsNone(self.allowed(('tv:456',1,2,901)))
        self.assertIsNone(self.allowed(('tv:456',1,1,901)))
        self.assertFalse(self.check_playing('/not-approved.mp4'))
        self.assertFalse(self.check_playing('https://example.invalid/video.mp4'))
        self.assertTrue(local.eligible_movie(local.display_rows(self.master),self.movie))
    def test_episode_metadata_and_rating_revocation(self):
        self.install()
        self.snap['blocked']=['tv:456'];self.write_snapshot()
        self.assertIsNone(self.allowed(self.ep_sel));self.assertFalse(self.check_playing(self.ep_path))
        self.assertEqual(self.allowed(self.movie_sel),self.movie_row)
        self.snap['blocked']=[];self.write_snapshot()
        cache=copy.deepcopy(self.cache);cache['seasons'][0]['episodes'][0]['title']='Changed'
        core.tx.write(core.path(self.root,episodes.REL),core.dump(cache))
        self.assertIsNone(self.allowed(self.ep_sel));self.assertFalse(self.check_playing(self.ep_path))
        self.assertIsNone(local.permitted(self.root,self.master,self.movie_sel,self.vfs,self.guard,self.now+cat.TTL+1))
    def test_revoke_binding_and_changed_file(self):
        self.install()
        self.movie_path.write_bytes(b'changed source')
        self.assertIsNone(self.allowed(self.movie_sel));self.assertFalse(self.check_playing(self.movie_path))
        local.save(self.master,self.root,local.read(self.master),dict(self.data,bindings=[]),self.vfs,self.guard)
        self.assertIsNone(self.allowed(self.ep_sel));self.assertFalse(self.check_playing(self.ep_path))
    def test_binding_validation_and_context(self):
        self.install()
        for source in ('https://example.invalid/file.mp4','smb://host/share/x.mp4','plugin://other/video','/a/../b.mp4','/a/playlist.m3u','/path/video.mp4|Cookie=x'):
            bad=copy.deepcopy(self.data);bad['bindings'][0]['source']=source
            with self.subTest(source=source),self.assertRaises(ValueError):local.validate(bad)
        for modify in (lambda x:x['bindings'].append(x['bindings'][0]),lambda x:x['bindings'][1].update(source=x['bindings'][0]['source']),lambda x:x['bindings'][1]['identity'].update(episode=True),lambda x:x['bindings'][0].update(stamp=[True,1]),lambda x:x.update(profile='ria')):
            bad=copy.deepcopy(self.data);modify(bad)
            with self.assertRaises(ValueError):local.validate(bad)
        for sel in (self.ep_sel,self.movie_sel):
            self.assertEqual(local.route(local.url(sel).split('?',1)[1]),sel)
        for q in ('?local=movie:123&source=/foo.mp4','?local=tv:456','?local=tv:456&season=1&episode=1&id=900&url=abc','?local=movie:123&local=movie:456'):
            with self.assertRaises(ValueError):local.route(q)
        self.guard=lambda:(_ for _ in ()).throw(ValueError('Wrong profile'))
        self.assertIsNone(self.allowed(self.ep_sel));self.assertFalse(self.check_playing(self.ep_path))
    def test_disguised_playlist_denied(self):
        self.movie_path.write_text('#EXTM3U\nhttps://example.invalid/a.mp4\n')
        self.assertFalse(local.container_ok(str(self.movie_path)))
        self.movie_row['stamp']=list(sourceproof.source_stamp(self.vfs,str(self.movie_path)))
        with self.assertRaises(ValueError):self.install()
        # Even a tampered parent registry with a matching file stamp must
        # not cause a disguised playlist to be resolved by the native route.
        core.tx.write(core.path(self.master,local.REL),core.dump(self.data))
        self.assertIsNone(self.allowed(self.movie_sel));self.assertFalse(self.check_playing(self.movie_path))
    def test_only_bound_episode_is_rendered_playable(self):
        from unittest.mock import Mock
        self.install();gui=Mock();plugin=Mock()
        self.assertTrue(episodes.render(7,'?episodes=tv%3A456&season=1',self.root,self.guard,gui,plugin,local.display_rows(self.master),local.url))
        calls=plugin.addDirectoryItem.call_args_list
        self.assertEqual(calls[0].args[1],local.url(self.ep_sel))
        self.assertNotIn('?local=',calls[1].args[1])
        self.assertEqual([x.args for x in gui.ListItem.return_value.setProperty.call_args_list],[('IsPlayable','true'),('IsPlayable','false')])
    def test_actual_packaged_native_dispatch_and_watchdog(self):
        import ast
        from unittest.mock import Mock,patch
        from lease_guard import PlaybackWatchdog
        from types import SimpleNamespace
        self.install()
        output=build.build(BASE,self.master/'candidate.zip')
        def extract(name,functions,globals_):
            with zipfile.ZipFile(output) as z:tree=ast.parse(z.read(build.PREFIX+name))
            tree.body=[node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name in functions]
            exec(compile(tree,name,'exec'),globals_);return globals_
        gui=Mock();plugin=Mock();profile=['ross'];playing=[''];stops=[]
        self.vfs.translatePath=lambda key:{'special://profile/':str(self.root),'special://database/':str(self.root/'Database')}[key]
        player=SimpleNamespace(isPlaying=lambda:bool(playing[0]),isPlayingVideo=lambda:bool(playing[0]),getPlayingFile=lambda:playing[0],consume_start=lambda:False,stop=lambda:stops.append(playing[0]))
        xbmc=SimpleNamespace(PLAYLIST_VIDEO=1,PLAYLIST_MUSIC=0,PlayList=lambda _:SimpleNamespace(size=lambda:1))
        def context():
            if profile[0]!='ross':raise ValueError('Wrong profile')
            return self.root
        env=dict(ross_context=context,roots=lambda:(self.master.parent,self.master),xbmcgui=gui,xbmcplugin=plugin,xbmcvfs=self.vfs)
        dispatch=extract('directory.py',{'main'},env)['main']
        dispatch(7,local.url(self.ep_sel).split('/',3)[-1])
        self.assertTrue(plugin.setResolvedUrl.call_args.args[1])
        self.assertEqual(gui.ListItem.call_args.kwargs['path'],str(self.ep_path))
        profile[0]='cricky';dispatch(7,local.url(self.ep_sel).split('/',3)[-1])
        self.assertFalse(plugin.setResolvedUrl.call_args.args[1])
        profile[0]='ross'
        import playback_pilot as pilot, stability
        env.update(Path=Path,active=lambda:profile[0],core=core,pilot=pilot,stability=stability,xbmc=xbmc)
        svc=extract('ross_watchdog.py',{'approved_local_file','active_status'},env)['active_status']
        watchdog=PlaybackWatchdog(player.stop,lambda _req,reply:reply(503,{}))
        with patch.object(core,'registry',return_value=({'ross':self.root},b'fixture')):
            playing[0]=str(self.ep_path);svc(player,watchdog);self.assertEqual(stops,[])
            # Not a real grant: removing the local binding causes the actual legacy watchdog to stop.
            local.save(self.master,self.root,local.read(self.master),dict(self.data,bindings=[self.movie_row]),self.vfs,self.guard)
            svc(player,watchdog);self.assertEqual(stops,[str(self.ep_path)])
            playing[0]=str(self.movie_path);svc(player,watchdog);self.assertEqual(len(stops),1)
            playing[0]='https://example.invalid/video.mp4';svc(player,watchdog);self.assertEqual(len(stops),2)
            profile[0]='cricky';svc(player,watchdog);self.assertEqual(len(stops),2)

class SupervisedStreaming(unittest.TestCase):
    def setUp(self):
        import time
        self.now=int(time.time())
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.master=Path(self.temp.name).resolve();self.root=self.master/'ross';self.root.mkdir()
        self.movie=item('movie',920);self.movie.update(title='Cars',date='2006-06-09');self.movie.pop('checked_at')
        self.tv=item('tv',82728);self.tv.update(title='Bluey',date='2018-10-01');self.tv.pop('checked_at')
        self.snap=cat.seed(None,['IE'],now=self.now);self.snap['items']=[self.movie,self.tv]
        self.snap['checked']={x['key']:self.now for x in self.snap['items']}
        self.write_snapshot()
        self.guard=lambda:None
        show={'id':82728,'adult':False,'name':'Bluey','first_air_date':'2018-10-01'}
        d={'season_number':1,'episodes':[{'show_id':82728,'season_number':1,'episode_number':1,'id':900,'name':'Magic Xylophone','air_date':'2018-10-01'}]}
        episodes.save(self.root,episodes.normalize(self.tv,show,1,d,self.now),self.guard,self.tv)
    def write_snapshot(self):core.tx.write(core.path(self.root,core.SNAP),core.dump(self.snap))
    def arm(self,kind='movie'):
        d=sm.arm_record(kind,sm.fixture_identity(self.root,kind,self.guard,self.now),self.now)
        core.tx.write(core.path(self.master,sm.REL),core.dump(d));return d
    def source_fixture(self,mode_test='mode == "synthetic"'):
        from unittest.mock import patch
        import hashlib
        home=self.master/'home';home.mkdir()
        lib=home/'addons'/sm.contract.ADDON/'resources'/'lib'
        (lib/'playback').mkdir(parents=True)
        files={'entry.py':('\n'*1804+'def run_plugin():\n    if '+mode_test+':\n        pass\n        list_sources(params)\n').encode(),'playback/player.py':b'# synthetic player\n','playback/scraper.py':b'# synthetic scraper\n'}
        for name,value in files.items():(lib/name).write_bytes(value)
        def sha(n):return hashlib.sha256(files[n]).hexdigest()
        self.addCleanup(patch.stopall)
        patch.object(sm.contract,'EXPECTED_ENTRY',sha('entry.py')).start()
        patch.object(sm,'PLAYER_SHA',sha('playback/player.py')).start()
        patch.object(sm,'SCRAPER_SHA',sha('playback/scraper.py')).start()
        return home,lib
    def saved_template(self,home,relative,route,master=False,**extra):
        base=self.master if master else home
        prefix=('addon_data/'+sm.contract.HELPER+'/players/' if master else 'addons/'+sm.contract.HELPER+'/resources/players/')
        path=base/(prefix+relative);path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps({'play_movie':route,**extra}))
    def test_read_reviewed_source_and_equivalent_nested_player_templates(self):
        from urllib.parse import urlsplit, parse_qs
        home,lib=self.source_fixture()
        first='plugin://'+sm.contract.ADDON+'/?mode=synthetic&type=movie&tmdb_id={tmdb}&imdb_id={imdb}&title={title_url}&year={year}'
        second='plugin://'+sm.contract.ADDON+'/?year={year}&title={title_url}&imdb_id={imdb}&tmdb_id={tmdb}&type=movie&mode=synthetic'
        self.saved_template(home,'one.json',first,master=True)
        self.saved_template(home,'nested/two.json',second)
        route=sm.route_for(home,self.master,'movie')
        self.assertEqual(parse_qs(urlsplit(route).query),{'mode':['synthetic'],'type':['movie'],'tmdb_id':['920'],'imdb_id':['tt0317219'],'title':['Cars'],'year':['2006']})
        self.saved_template(home,'mismatch.json',first.replace('mode=synthetic','mode=other'))
        with self.assertRaises(sm.Hold) as e:sm.route_for(home,self.master,'movie')
        self.assertEqual(e.exception.code,'TEMPLATE_DISPATCH_MISMATCH')
    def test_reviewed_movie_no_saved_template_only_when_source_matches(self):
        from urllib.parse import urlsplit,parse_qs
        home,lib=self.source_fixture()
        params=parse_qs(urlsplit(sm.route_for(home,self.master,'movie')).query)
        self.assertEqual(params['tmdb_id'],['920']);self.assertEqual(params['mode'],['synthetic'])
        with self.assertRaises(sm.Hold) as e:sm.route_for(home,self.master,'episode')
        self.assertEqual(e.exception.code,'PLAYER_DEFINITION_MISSING')
        (lib/'playback/scraper.py').write_bytes(b'changed')
        with self.assertRaises(sm.Hold) as e:sm.route_for(home,self.master,'movie')
        self.assertEqual(e.exception.code,'SCRAPER_SOURCE_CHANGED')
    def test_ambiguous_dispatch_without_saved_template_holds(self):
        home,lib=self.source_fixture('mode in ("synthetic", "other")')
        with self.assertRaises(sm.Hold) as e:sm.route_for(home,self.master,'movie')
        self.assertEqual(e.exception.code,'NO_SAVED_MOVIE_TEMPLATE')
    def test_unreviewed_template_never_falls_back_to_recovered_movie(self):
        home,lib=self.source_fixture()
        self.saved_template(home,'wrong.json','plugin://'+sm.contract.ADDON+'/?mode=synthetic&type=movie&tmdb_id={tmdb}&imdb_id={imdb}&title={title_url}&year={year}',substitute=['unsafe'])
        with self.assertRaises(sm.Hold) as e:sm.route_for(home,self.master,'movie')
        self.assertEqual(e.exception.code,'PLAYER_DEFINITION_UNREVIEWED')
    def test_parent_fixed_hold_diagnostics_do_not_write_arm(self):
        from unittest.mock import Mock,patch
        guard=Mock();D=Mock();D.select.return_value=0
        with patch.object(sm,'route_for',side_effect=sm.Hold('PLAYER_SOURCE_CHANGED')):
            sm.parent_arm(self.master.parent,self.master,self.root,guard,D)
        D.ok.assert_called_once_with('Supervised test HOLD','Parent compatibility check: PLAYER_SOURCE_CHANGED. No playback or permission changed.')
        D.yesno.assert_not_called();self.assertEqual(sm.read(self.master),(None,None))
        self.assertNotIn('PLAYER_SOURCE_CHANGED',str(sm.Hold('PLAYER_SOURCE_CHANGED')))
    def test_exact_one_use_claim_and_revocation(self):
        from unittest.mock import patch
        for kind in ('movie','episode'):
            d=self.arm(kind)
            with patch.object(sm,'route_for',return_value='plugin://fixture.invalid/?exact=1') as route:
                used,payload,uri=sm.claim(self.master.parent,self.master,self.root,d['nonce'],self.guard,lambda:self.now)
                self.assertTrue(used['used']);self.assertEqual(sm.read(self.master),(used,payload))
                self.assertIsNone(sm.available(self.master,self.now))
                with self.assertRaises(sm.Hold):sm.claim(self.master.parent,self.master,self.root,d['nonce'],self.guard,lambda:self.now)
                self.assertEqual(route.call_count,1)
        d=self.arm()
        self.snap['blocked']=['movie:920'];self.write_snapshot()
        with self.assertRaises(ValueError):sm.claim(self.master.parent,self.master,self.root,d['nonce'],self.guard,lambda:self.now)
    def test_no_arm_wrong_nonce_and_timeout(self):
        from unittest.mock import patch
        with patch.object(sm,'route_for') as route:
            with self.assertRaises(sm.Hold):sm.claim(self.master.parent,self.master,self.root,'0'*32,self.guard,lambda:self.now)
            d=self.arm()
            with self.assertRaises(sm.Hold):sm.claim(self.master.parent,self.master,self.root,'1'*32,self.guard,lambda:self.now)
            with self.assertRaises(sm.Hold):sm.claim(self.master.parent,self.master,self.root,d['nonce'],self.guard,lambda:self.now+sm.ARM_TTL)
            route.assert_not_called()
    def test_metadata_compatible_session_no_independent_provenance(self):
        d=self.arm();self.clock=[0.0];self.allowed=True
        def new():return sm.Session(d,b'fixture',lambda:self.allowed,lambda:self.clock[0])
        source='https://media.example.invalid/fixture.mp4';item={'title':'Cars','year':2006}
        s=new();self.assertTrue(s.observe(0,True,source,False,item));self.assertIsNone(s.source)
        self.clock[0]=.25;self.assertTrue(s.observe(1,True,source,False,item))
        self.assertTrue(s.observe(0,True,source,False,item))
        self.assertNotEqual(s.source,source)
        self.assertFalse(s.observe(1,True,source,False,item))
        self.assertFalse(s.observe(0,True,source,False,item))
        for bad in ('http://media.example.invalid/file.mp4','plugin://other/video','https://user:pw@example.invalid/file.mp4','https://example.invalid/x.m3u','https://example.invalid/file.mp4|Cookie=x'):
            self.assertFalse(new().observe(1,True,bad,False,item))
        for bad in (dict(item,title='Another title'),dict(item,year=2007),dict(item,year=True),{'title':'Cars'},dict(item,uniqueid={'tmdb':'999'})):
            self.assertFalse(new().observe(1,True,source,False,bad))
        self.assertFalse(new().observe(1,True,source,True,item))
        self.assertFalse(new().observe(2,True,source,False,item))
        s=new();self.assertTrue(s.observe(1,True,source,False,item));self.assertFalse(s.observe(0,True,source+'?other=1',False,item))
        s=new();self.assertTrue(s.observe(0,True,source,False,item));self.clock[0]+=1
        self.assertFalse(s.observe(1,True,source,False,item))
        s=new();self.assertTrue(s.observe(1,True,source,False,item));self.allowed=False
        self.assertFalse(s.observe(0,True,source,False,item))
    def test_selection_mailbox_requires_current_parent_arm_and_service(self):
        from unittest.mock import Mock
        d=self.arm()
        window=Mock()
        window.getProperty.return_value=str(self.now-10)
        with self.assertRaises(sm.Hold):sm.select(self.master,self.root,'?supervised='+d['nonce'],self.guard,window)
        window.setProperty.assert_not_called()
        window.getProperty.return_value=str(self.now)
        with self.assertRaises(sm.Hold):sm.select(self.master,self.root,'?supervised='+'0'*32,self.guard,window)
        sm.select(self.master,self.root,'?supervised='+d['nonce'],self.guard,window)
        window.setProperty.assert_called_once_with(sm.MAILBOX,d['nonce'])
        self.assertFalse(sm.read(self.master)[0]['used'])
    def test_exact_episode_metadata(self):
        d=self.arm('episode')
        i={'title':'Magic Xylophone','showtitle':'Bluey','season':1,'episode':1}
        self.assertTrue(sm.metadata_ok(i,d['identity']))
        for bad in (dict(i,episode=2),dict(i,season=True),dict(i,showtitle='Different'),dict(i,uniqueid={'tmdb':'999'})):
            self.assertFalse(sm.metadata_ok(bad,d['identity']))
    def test_packaged_watchdog_only_allows_explicit_session(self):
        import ast
        from lease_guard import PlaybackWatchdog
        from types import SimpleNamespace
        from unittest.mock import Mock
        out=build.build(BASE,self.master/'candidate.zip')
        with zipfile.ZipFile(out) as z:tree=ast.parse(z.read(build.PREFIX+'ross_watchdog.py'))
        tree.body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='active_status']
        profile=['ross'];stops=[];source='https://example.invalid/fixture.mp4';starts=[1]
        player=SimpleNamespace(isPlaying=lambda:True,isPlayingVideo=lambda:True,getPlayingFile=lambda:source,consume_start=lambda:starts.pop(0) if starts else 0,stop=lambda:stops.append(True))
        xbmc=SimpleNamespace(PLAYLIST_VIDEO=1,PLAYLIST_MUSIC=0,PlayList=lambda _:SimpleNamespace(size=lambda:1))
        env=dict(active=lambda:profile[0],approved_local_file=lambda _:False,xbmc=xbmc)
        exec(compile(tree,'watchdog','exec'),env)
        watchdog=PlaybackWatchdog(player.stop,lambda _req,reply:reply(503,{}))
        active_status=env['active_status']
        active_status(player,watchdog);self.assertEqual(len(stops),1)
        d=self.arm();session=sm.Session(d,b'fixture',lambda:True)
        monitor=SimpleNamespace(observe=lambda n,v,s,p:session.observe(n,v,s,p,{'title':'Cars','year':2006}))
        starts[:]=[1];active_status(player,watchdog,monitor);self.assertEqual(len(stops),1)
        active_status(player,watchdog,monitor);self.assertEqual(len(stops),1)
        starts[:]=[1];active_status(player,watchdog,monitor);self.assertEqual(len(stops),2)
        profile[0]='cricky';active_status(player,watchdog,monitor);self.assertEqual(len(stops),2)
    def test_runtime_launches_only_one_claim_from_ross(self):
        from unittest.mock import Mock,patch
        from types import SimpleNamespace
        import json
        d=self.arm();props={sm.MAILBOX:d['nonce']};profile=['ross'];launch=[]
        class Window:
            def getProperty(self,key):return props.get(key,'')
            def setProperty(self,key,value):props[key]=value
            def clearProperty(self,key):props.pop(key,None)
        def rpc(raw):
            r=json.loads(raw)
            return json.dumps({'jsonrpc':'2.0','id':1,'result':{'addon':{'addonid':sm.contract.ADDON,'version':sm.VERSION,'enabled':True}}})
        xbmc=SimpleNamespace(PLAYLIST_VIDEO=1,PLAYLIST_MUSIC=0,PlayList=lambda _:SimpleNamespace(size=lambda:0),executeJSONRPC=rpc,executebuiltin=launch.append)
        player=SimpleNamespace(isPlaying=lambda:False,consume_start=lambda:0)
        rt=sm.Runtime(player,Window(),lambda:profile[0],lambda:(self.master.parent,self.master),xbmc,Mock())
        rt.context=lambda:(self.master.parent,self.master,self.root,b'registry')
        with patch.object(sm,'route_for',return_value='plugin://fixture.invalid/?exact=1'):
            rt.before();self.assertEqual(launch,['PlayMedia(plugin://fixture.invalid/?exact=1)'])
            self.assertTrue(sm.read(self.master)[0]['used'])
            props[sm.MAILBOX]=d['nonce'];rt.before();self.assertEqual(len(launch),1)
            profile[0]='cricky';rt.before();self.assertIsNone(rt.session)
            profile[0]='ross';props[sm.MAILBOX]=d['nonce'];rt.before();self.assertEqual(len(launch),1)

if __name__=='__main__':unittest.main(verbosity=2)
