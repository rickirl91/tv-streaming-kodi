"""Offline integration fixtures on exact base plus staged overlay."""
import sys, tempfile, types, unittest, zipfile
from pathlib import Path
from build import build, PREFIX
tmp=tempfile.TemporaryDirectory()
with zipfile.ZipFile(build()) as z:
    assert not any('__pycache__' in Path(n).parts or Path(n).suffix in ('.pyc','.pyo')
                   for n in z.namelist()), 'Unexpected compiled Python in candidate'
    z.extractall(tmp.name)
sys.path.insert(0,str(Path(tmp.name)/PREFIX))
core=types.ModuleType('core')
core.ID='plugin.video.tvstreaming.curated';core.URL='plugin://'+core.ID+'/'
core.node=lambda x:x
core.row=lambda label,path:{'label':label,'path':path}
core.read=lambda *a:None
sys.modules['core']=core
import youtube_miami as y
import youtube_dynamic as d
import youtube_channel_pilot as transport
from youtube_scope import scope_for
A='UC'+'a'*22;B='UC'+'b'*22;V='v'*11
def channel(i,placement):return {'channelId':i,'title':i,'placement':placement}
class Fake:
    schema_version=3
    def __init__(self):self.calls=[];self.version=7;self.inject=False
    def __call__(self,action,params=None):
        params=params or {};self.calls.append((action,dict(params)))
        scope=params.get('scope','home')
        if action=='channels':
            rows=[channel(A,'subscribed')]
            if scope=='discover' or self.inject:rows.append(channel(B,'discover'))
            return {'policyVersion':self.version,'scope':scope,'paused':False,'channels':rows}
        fmt=params.get('format','all');kind=fmt if fmt!='all' else 'long';duration={'long':600,'short_candidate':60,'unknown':None}[kind]
        return {'policyVersion':self.version,'scope':scope,'format':fmt,'videos':[{'id':V,'channel':B if scope=='discover' else A,'format':kind,'durationSeconds':duration}],'next':{'before':'2026-12-07T10:00:00.000Z','after':V},'complete':False}
class Test(unittest.TestCase):
    def test_scopes_and_rows(self):
        r=Fake();h=y.current_channels(r,'ross',lambda:'ross')
        self.assertEqual(list(h),[A]);self.assertEqual(list(y.current_channels(r,'ross',lambda:'ross','discover')),[A,B])
        rows=d.rows(h,schema=3);self.assertEqual([x['label'] for x in rows],['Your Channels','Latest Videos','Discover','Shorts & short videos','Other uploads',A])
        self.assertTrue(d.valid_rows(rows))
        self.assertTrue(all(x['widget_style']=='Board' for x in rows))
        self.assertTrue(d.valid_rows([{**x,'widget_style':'Landscape'} for x in rows]))
        self.assertFalse(d.valid_rows([rows[0],{**rows[1],'widget_style':'Landscape'},*rows[2:]]))
        self.assertTrue(d.valid_rows(d.rows({})))
        self.assertTrue(all(x['widget_style']=='Landscape' for x in d.rows({})))
        r.inject=True
        with self.assertRaises(ValueError):y.current_channels(r,'ross',lambda:'ross')
    def test_versioned_pagination_and_scope(self):
        r=Fake();videos,cursor,_,_=y.fetch_page(r,'ross',lambda:'ross','discover')
        self.assertEqual(videos[0]['channel'],B);self.assertEqual(cursor['version'],'7')
        self.assertEqual(r.calls[-1][1]['scope'],'discover')
        self.assertEqual(r.calls[-1][1]['version'],'7')
        r.version=8
        with self.assertRaises(ValueError):y.fetch_page(r,'ross',lambda:'ross','discover',cursor=cursor)
    def test_home_and_legacy(self):
        r=Fake();videos,_,_,_=y.fetch_page(r,'ross',lambda:'ross','latest')
        self.assertEqual(videos[0]['channel'],A)
        self.assertRaises(ValueError,scope_for,'discover',2)
        legacy={'channels':[{'channelId':A,'title':'old'}]}
        self.assertEqual(list(y.validate_channels(legacy,'ross',lambda:'ross')),[A])
        self.assertRaises(ValueError,y.validate_channels,{'scope':'home','channels':[]},'ross',lambda:'ross')
        self.assertRaises(ValueError,y.validate_channels,{'scope':'home','channels':[]},'ross',lambda:'ross',3,'home')
    def test_100_channels(self):
        ids=['UC'+str(i).zfill(22) for i in range(100)]
        r={'policyVersion':9,'scope':'home','paused':False,'channels':[channel(i,'subscribed') for i in ids]}
        ch=y.validate_channels(r,'ross',lambda:'ross',3,'home')
        self.assertEqual(len(ch),100);self.assertTrue(d.valid_rows(d.rows(ch,schema=3)))
        self.assertRaises(ValueError,y.validate_channels,{'channels':[{'channelId':i} for i in ids]},'ross',lambda:'ross')
    def test_no_v3_playback(self):
        r=Fake()
        self.assertFalse(transport.verify_selection(r,A,V));self.assertEqual(r.calls,[])
        c=transport.client('https://example.invalid','a'*43,opener=object(),schema_version=3)
        self.assertRaises(transport.ReaderDiagnostic,c,'check',{'channel':A,'video':V})
        self.assertRaises(transport.ReaderDiagnostic,c,'uploads',{'channel':A})
        self.assertEqual(y.grid_route('?youtube=discover&view=grid'),('discover',))

class CacheTests(unittest.TestCase):
    def test_persistent_hit_expiry_policy_and_budget(self):
        from youtube_page_cache import PageCache
        now=[1800000000.0];clock=lambda:now[0]
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'pages.db';identity='a'*64
            args={'scope':'home','version':'7','channel':A}
            response={'policyVersion':7,'scope':'home','videos':[{'id':V,'channel':A}],'complete':True,'metadataExpiresAt':int((now[0]+200)*1000)}
            c=PageCache(path,clock,max_pages=2,max_bytes=100000)
            self.assertTrue(c.put(identity,7,args,response))
            self.assertEqual(PageCache(path,clock).get(identity,7,args),response)
            self.assertIsNone(c.get(identity,8,{**args,'version':'8'}))
            self.assertIsNone(c.get(identity,7,args))
            self.assertTrue(c.put(identity,7,args,response))
            now[0]+=201
            self.assertIsNone(c.get(identity,7,args))
            self.assertFalse(c.put(identity,7,args,response))
            self.assertFalse(c.put(identity,7,args,{'complete':True}))
            response['metadataExpiresAt']=int((now[0]+900)*1000)
            for i in range(3):
                now[0]+=1;c.put(identity,7,{**args,'channel':str(i)},response)
            self.assertIsNone(c.get(identity,7,{**args,'channel':'0'}))
            self.assertEqual(c.get(identity,7,{**args,'channel':'2'}),response)
    def test_real_fetch_reuses_page_but_rechecks_policy_and_never_uses_cache_on_error(self):
        from youtube_page_cache import PageCache
        import time
        with tempfile.TemporaryDirectory() as d:
            core.path=lambda root,rel:Path(d)/rel
            class Reader(Fake):
                cache_identity='b'*64
                paused=False
                def __call__(self,action,params=None):
                    if self.paused:raise ValueError('Paused')
                    data=super().__call__(action,params)
                    if action=='wall':
                        data['complete']=True;data['metadataExpiresAt']=int((time.time()+900)*1000)
                    return data
            r=Reader()
            first=y.fetch_page(r,'ross',lambda:'ross','latest')
            second=y.fetch_page(r,'ross',lambda:'ross','latest')
            self.assertEqual(first[0],second[0])
            self.assertEqual([x[0] for x in r.calls],['channels','wall','channels'])
            y.fetch_page(r,'ross',lambda:'ross','latest',force_refresh=True)
            self.assertEqual([x[0] for x in r.calls].count('wall'),2)
            r.version=8;y.fetch_page(r,'ross',lambda:'ross','latest')
            self.assertEqual([x[0] for x in r.calls].count('wall'),3)
            r.paused=True
            with self.assertRaises(ValueError):y.fetch_page(r,'ross',lambda:'ross','latest')
    def test_visible_refresh_revalidates_once_without_redownloading_pages(self):
        import time
        with tempfile.TemporaryDirectory() as d:
            core.path=lambda root,rel:Path(d)/rel
            class Reader(Fake):
                cache_identity='d'*64
                def __call__(self,action,params=None):
                    result=super().__call__(action,params)
                    if action=='wall':
                        result['complete']=True
                        result['metadataExpiresAt']=int((time.time()+900)*1000)
                        if (params or {}).get('before'):
                            result['videos']=[{'id':'w'*11,'channel':A,'format':'long','durationSeconds':600}]
                            result['next']=None
                    return result
            r=Reader()
            first,cursor,_,_=y.fetch_page(r,'ross',lambda:'ross','latest')
            second,_,_,_=y.fetch_page(r,'ross',lambda:'ross','latest',cursor=cursor)
            r.calls.clear()
            pages,_=y.refresh_visible_pages(r,'ross',lambda:'ross','latest',None,[None,cursor])
            self.assertEqual([x[0] for x in r.calls],['channels'])
            self.assertEqual(pages[0][0],first);self.assertEqual(pages[1][0],second)
            r.version=8
            with self.assertRaises(ValueError):y.refresh_visible_pages(r,'ross',lambda:'ross','latest',None,[None,cursor])
    def test_large_persistent_cache(self):
        from youtube_page_cache import PageCache
        import sqlite3
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'pages.db';now=1800000000.0
            c=PageCache(path,lambda:now);identity='c'*64
            # 1000 pages / 24000 synthetic metadata entries across 100 channels.
            for page in range(1000):
                channel='UC'+str(page%100).zfill(22)
                args={'scope':'home','version':'7','channel':channel,'before':str(page)}
                rows=[{'channel':channel,'id':str(page*24+i).zfill(11),'title':'Video '+str(i)} for i in range(24)]
                self.assertTrue(c.put(identity,7,args,{'videos':rows,'complete':True,'metadataExpiresAt':int((now+100000)*1000)}))
            with sqlite3.connect(path) as db:self.assertEqual(db.execute('SELECT count(*) FROM pages').fetchone()[0],1000)
            self.assertEqual(len(PageCache(path,lambda:now).get(identity,7,{'scope':'home','version':'7','channel':'UC'+str(99).zfill(22),'before':'999'})['videos']),24)

class VisualTests(unittest.TestCase):
    def setUp(self):
        self.old=y.local_art
        y.local_art=lambda name:'local/'+name
    def tearDown(self):
        y.local_art=self.old
    def test_artwork_selection(self):
        channel={'channelId':A,'title':'Creator','thumbnailUrl':'https://yt3.ggpht.com/logo'}
        v={'thumb':'https://i.ytimg.com/vi/abcdefghijk/mqdefault.jpg'}
        self.assertEqual(y.hero_art(v,channel,True),v['thumb'])
        self.assertEqual(y.hero_art(v,channel),'local/youtube_hero_neutral.png')
        self.assertEqual(y.hero_art({'thumb':'https://evil.invalid/image'},channel,True),'local/youtube_v3_background.png')
        art=y.channel_tile_art(channel,v)
        self.assertEqual(art['landscape'],v['thumb']);self.assertEqual(art['channellogo'],channel['thumbnailUrl'])
        self.assertNotEqual(y.channel_tile_art(channel)['landscape'],channel['thumbnailUrl'])
        self.assertEqual(y.channel_tile_art(channel)['icon'],channel['thumbnailUrl'])
        self.assertTrue(y.channel_tile_art(channel)['channelcard'].startswith('local/youtube_v3_card_'))
    def test_visual_helpers_and_route(self):
        from youtube_visuals import card_asset,duration_label
        self.assertEqual(card_asset(A),card_asset(A));self.assertEqual(card_asset('bad'),'youtube_v3_card_index.png')
        self.assertEqual(duration_label('PT1H2M3S'),'1:02:03')
        self.assertEqual(duration_label(75),'1:15')
        self.assertEqual(duration_label(None),'')
        self.assertEqual(y.grid_route('?youtube=channels&view=grid'),('channels',))
    def test_packaged_visual_layouts(self):
        import xml.etree.ElementTree as ET
        import struct
        root=Path(tmp.name)/PREFIX/'resources'
        for name,height in [('RossYouTubeWallV3.xml',390),('RossYouTubeChannels.xml',260)]:
            xml=ET.parse(root/'skins/default/1080i'/name)
            panel=xml.find(".//control[@id='50']")
            self.assertEqual(int(panel.findtext('width'))//int(panel.find('itemlayout').get('width')),3)
            self.assertEqual(int(panel.find('focusedlayout').get('height')),height)
            self.assertIsNotNone(xml.find(".//control[@id='12']"))
        for name in ['youtube_v3_background.png','youtube_v3_card_index.png','youtube_v3_scrim.png']:
            raw=(root/'skins/default/media'/name).read_bytes()
            self.assertEqual(raw[:8],b'\x89PNG\r\n\x1a\n')
            self.assertGreater(struct.unpack('>I',raw[16:20])[0],0)

class FormatTests(unittest.TestCase):
    def test_scoped_formats_and_cursor(self):
        r=Fake()
        rows,cursor,_,_=y.fetch_page(r,'ross',lambda:'ross','shorts')
        self.assertEqual(rows[0]['format'],'short_candidate')
        self.assertEqual(cursor['format'],'short_candidate')
        self.assertEqual(r.calls[-1][1]['scope'],'discover')
        with self.assertRaises(ValueError):y.fetch_page(r,'ross',lambda:'ross','latest',cursor=cursor)
        rows,_,_,_=y.fetch_page(r,'ross',lambda:'ross','wallshorts',A)
        self.assertEqual(rows[0]['channel'],A)
        self.assertEqual(r.calls[-1][1]['format'],'short_candidate')
        rows,_,_,_=y.fetch_page(r,'ross',lambda:'ross','unknown')
        self.assertIsNone(rows[0]['durationSeconds'])
        from youtube_scope import validate_format
        with self.assertRaises(ValueError):validate_format({'format':'long','videos':[{'format':'long','durationSeconds':60}]},'long')
        with self.assertRaises(ValueError):validate_format({'format':'all','videos':[]},'long')
        self.assertEqual(y.grid_route('?youtube=wallshorts&view=grid&channel='+A),('wallshorts',A))
    def test_short_layout(self):
        import xml.etree.ElementTree as ET
        root=Path(tmp.name)/PREFIX/'resources/skins/default/1080i'
        xml=ET.parse(root/'RossYouTubeShortsV3.xml')
        panel=xml.find(".//control[@id='50']")
        self.assertEqual(int(panel.findtext('width'))//int(panel.find('itemlayout').get('width')),4)
        self.assertIn('keep',[x.text for x in panel.findall('.//aspectratio')])

class PlaybackProbeTests(unittest.TestCase):
    def test_probe_matches_identity_nonce_and_expiry(self):
        from youtube_channel_pilot import probe_selection
        class Reader:
            schema_version=3
            patch={}
            def __call__(self,action,params,nonce=None):
                return {'probeOnly':True,'authorized':True,'channelId':params['channel'],'videoId':params['video'],'nonce':nonce,'policyVersion':7,'issuedAt':1000,'expiresAt':16000,**self.patch}
        reader=Reader()
        self.assertTrue(probe_selection(reader,A,V,lambda:0))
        for patch in [{'probeOnly':False},{'authorized':False},{'channelId':B},{'nonce':'wrong'},{'expiresAt':16001},{'policyVersion':0}]:
            reader.patch=patch
            self.assertFalse(probe_selection(reader,A,V,lambda:0))
        reader.patch={}
        ticks=iter([0,15])
        self.assertFalse(probe_selection(reader,A,V,lambda:next(ticks)))
        self.assertFalse(transport.verify_selection(reader,A,V))
    def test_next_prompt_natural_end_only_and_fresh_authorization(self):
        from youtube_next import NextPrompt
        cur={'channel':A,'id':V,'format':'long'}
        items=[{'channel':B,'id':'w'*11,'format':'long'},{'channel':A,'id':'x'*11,'format':'short_candidate'},{'channel':A,'id':'y'*11,'format':'long'}]
        p=NextPrompt()
        for event in ('stop','error','profile_change'):
            p.begin('s',cur)
            self.assertIsNone(p.end('s',event,'ross',items,{A,B}))
        p.begin('s',cur);self.assertIsNone(p.end('old','natural_end','ross',items,{A,B}))
        self.assertEqual(p.end('s','natural_end','ross',items,{A,B})['id'],'y'*11)
        self.assertEqual(p.choose('play_next','ross'),{'channel':A,'video':'y'*11,'requires_fresh_authorization':True})
        self.assertIsNone(p.choose('play_next','ross'))
        p.begin('s',cur);self.assertIsNone(p.end('s','natural_end','ross',items,{A},seen=['y'*11]))
        p.begin('s',cur);self.assertIsNotNone(p.end('s','natural_end','ross',items,{A,B}));p.cancel()
        self.assertIsNone(p.choose('play_next','ross'))

class PlayerObservationTests(unittest.TestCase):
    def test_exact_identity_not_substring_and_no_secrets(self):
        from youtube_player_observer import classify_source,Observation
        self.assertEqual(classify_source('plugin://plugin.video.youtube/play/?video_id='+V,V),'plugin_id_match')
        self.assertEqual(classify_source('plugin://plugin.video.youtube/play/?video_id='+'x'*11+'&other='+V,V),'plugin_id_mismatch')
        self.assertEqual(classify_source('http://127.0.0.1:1234/mpd/'+V+'.mpd?secret=hidden',V),'loopback_manifest_match')
        self.assertEqual(classify_source('https://example.invalid/mpd/'+V+'.mpd?secret=hidden',V),'opaque_http')
        o=Observation(V);o.event('av_started','https://example.invalid/?secret=hidden');o.event('ended')
        self.assertNotIn('secret',str(o.report()));self.assertFalse(o.report()['identity_proven'])
        self.assertEqual(o.report()['terminal'],'ended')
    def test_manual_stop_error_and_playlist_distinguished(self):
        from youtube_player_observer import Observation
        for event in ('stopped','error','profile_changed','timeout'):
            o=Observation(V);o.event('av_started','opaque',True);o.event(event);o.event('ended')
            self.assertEqual(o.report()['terminal'],event);self.assertTrue(o.report()['playlist_multiple'])
            self.assertFalse(o.report()['child_playback_enabled'])

class SupervisedPackageTests(unittest.TestCase):
    def test_existing_parent_gate_and_observer_wiring(self):
        root=Path(tmp.name)/PREFIX
        helper=(root/'youtube_parent_playback.py').read_text()
        self.assertIn('if not y.verify_selection(request,channel,video):',helper)
        self.assertIn("return observe(video,guard,dialog,lambda:launch(target))",helper)
        self.assertLess(helper.index('if not y.verify_selection'),helper.index('return observe('))
        self.assertIn('Supervised playback only',helper)
        obs=(root/'youtube_parent_observe.py').read_text()
        self.assertLess(obs.index('player=Listener()'),obs.index('launch_one()'))
        self.assertIn("active()=='cricky'",obs)
        self.assertIn("if same_parent() and not monitor.abortRequested()",obs)
        watchdog=(root/'ross_watchdog.py').read_text()
        self.assertIn('Never create a ticket',watchdog)
        self.assertIn('approved_local_file(source)',watchdog)
        self.assertIn('self.started = min(2, self.started + 1)',watchdog)
        self.assertIn('return bool(self.consume_starts())',watchdog)
        self.assertNotIn('youtube_parent_observe',watchdog)
class PlaybackGrantTests(unittest.TestCase):
    def test_single_use_and_fail_closed(self):
        from youtube_playback_grant import PlaybackGrant
        for failure in (None,'probe','nonce','video','channel','expired','profile','version','malformed'):
            profile=['ross'];clock=[100.]
            grant=PlaybackGrant(lambda:profile[0],lambda:clock[0])
            request=grant.begin(A,V)
            response={'probeOnly':False,'authorized':True,'channelId':A,'videoId':V,'nonce':request['nonce'],'policyVersion':7,'issuedAt':1000,'expiresAt':16000}
            if failure=='probe':response['probeOnly']=True
            if failure=='nonce':response['nonce']='wrong'
            if failure=='video':response['videoId']='x'*11
            if failure=='channel':response['channelId']=B
            if failure=='expired':clock[0]+=15
            if failure=='profile':profile[0]='cricky'
            if failure=='version':response['policyVersion']=True
            if failure=='malformed':response=None
            self.assertEqual(grant.consume(response),failure is None,failure)
            self.assertFalse(grant.consume(response))
    def test_cancel_and_wrong_profile(self):
        from youtube_playback_grant import PlaybackGrant
        grant=PlaybackGrant(lambda:'cricky')
        self.assertIsNone(grant.begin(A,V))
        grant=PlaybackGrant(lambda:'ross')
        self.assertIsNotNone(grant.begin(A,V))
        grant.cancel()
        self.assertFalse(grant.consume({}))
class ResolverIdentityTests(unittest.TestCase):
    def test_provider_identity(self):
        from youtube_identity import verified_response
        from copy import deepcopy
        valid = {'videoDetails': {'videoId': V, 'channelId': A},
                 'playabilityStatus': {'status': 'OK'},
                 'streamingData': {'formats': [{}]}}
        self.assertTrue(verified_response(valid, V, A))
        for section, key, value in (
            ('videoDetails', 'videoId', B),
            ('videoDetails', 'videoId', None),
            ('videoDetails', 'channelId', B),
            ('videoDetails', 'channelId', None),
            ('videoDetails', 'isLive', True),
            ('videoDetails', 'isLiveContent', True),
            ('videoDetails', 'isPrivate', True),
            ('playabilityStatus', 'status', 'ERROR'),
            ('playabilityStatus', 'desktopLegacyAgeGateReason', 'restricted'),
        ):
            response = deepcopy(valid)
            response[section][key] = value
            self.assertFalse(verified_response(response, V, A), key)
        for section in valid:
            response = deepcopy(valid)
            response.pop(section)
            self.assertFalse(verified_response(response, V, A), section)
        self.assertFalse(verified_response(None, V, A))
        self.assertFalse(verified_response(valid, V+'x', A))
        self.assertFalse(verified_response(valid, V, A+'x'))

class ProtectedPreparationTests(unittest.TestCase):
    def test_preparation(self):
        from youtube_protected_prepare import prepare
        for failure in (None, 'denied', 'changed', 'expired', 'profile', 'resolver', 'second_denied'):
            now = [100.]
            profile = ['ross']
            calls = []
            resolved = []
            def request(action, params, nonce):
                calls.append(action)
                self.assertEqual(params, {'channel': A, 'video': V})
                if failure == 'expired' and len(calls) == 2:
                    now[0] += 15
                return {'probeOnly': False, 'authorized': failure != 'denied' and not (failure == 'second_denied' and len(calls) == 2),
                        'channelId': A, 'videoId': V, 'nonce': nonce,
                        'policyVersion': 8 if failure == 'changed' and len(calls) == 2 else 7,
                        'issuedAt': 1000, 'expiresAt': 16000}
            request.schema_version = 3
            def resolve(channel, video):
                resolved.append((channel, video))
                if failure == 'profile':
                    profile[0] = 'cricky'
                if failure == 'resolver':
                    raise ValueError('unavailable')
                return 'opaque-test-source'
            result = prepare(A, V, lambda: profile[0], request, resolve, lambda: now[0])
            self.assertEqual(result is not None, failure is None, failure)
            if failure == 'denied':
                self.assertFalse(resolved)
            if result:
                self.assertEqual(calls, ['playback-grant', 'playback-grant'])
                self.assertEqual(result['deadline'], 115.)
                self.assertEqual(result['version'], 7)

class VerifiedStreamTests(unittest.TestCase):
    def test_adapter(self):
        from youtube_resolver_adapter import resolve_client
        url = 'https://rr1.googlevideo.com/videoplayback?test=1'
        for failure in (None, 'identity', 'host', 'manifest', 'auth', 'request_auth', 'missing_auth', 'profile', 'error'):
            response = {'videoDetails': {'videoId': V, 'channelId': A},
                        'playabilityStatus': {'status': 'OK'},
                        'streamingData': {'formats': [{'itag':18,'mimeType':'video/mp4; codecs="avc1, mp4a"','url':url}]}}
            if failure == 'identity':
                response['videoDetails']['channelId'] = B
            if failure == 'host':
                response['streamingData']['formats'][0]['url'] = 'https://googlevideo.com.example.invalid/videoplayback?test=1'
            if failure == 'manifest':
                response['streamingData'] = {'hlsManifestUrl':url}
            class Client:
                logged_in = failure == 'auth'
                def request(self, **kwargs):
                    return response
                def load_stream_info(self, **kwargs):
                    auth = {} if failure == 'missing_auth' else {'has_auth': failure == 'request_auth'}
                    self.request(error_title='Player request failed', **auth)
                    if failure == 'error':
                        raise RuntimeError()
                    return [], {}
            client = Client()
            original = client.request
            checks = []
            def guard():
                checks.append(True)
                if failure == 'profile' and len(checks) > 2:
                    raise RuntimeError()
            self.assertEqual(resolve_client(client,A,V,guard),url if failure is None else None,failure)
            self.assertEqual(client.request,original)

class SessionTests(unittest.TestCase):
    def test_expiry_and_source(self):
        from youtube_session import Session
        for failure in ('expiry','source','playlist','profile'):
            now=[100.]
            profile=['ross']
            stopped=[]
            session=Session(lambda:profile[0],lambda:stopped.append(True),lambda:now[0])
            self.assertTrue(session.arm({'channel':A,'video':V,'source':'test','version':7,'deadline':115.}))
            self.assertTrue(session.poll('test'))
            if failure=='expiry': now[0]=115.
            if failure=='profile': profile[0]='cricky'
            self.assertFalse(session.poll('other' if failure=='source' else 'test',failure=='playlist'))
            self.assertEqual(stopped,[True])
            self.assertIsNone(session.ticket)
    def test_late_renewal(self):
        from youtube_session import Session
        from threading import Event
        now=[100.]
        stopped=[]
        release=Event()
        session=Session(lambda:'ross',lambda:stopped.append(True),lambda:now[0])
        self.assertTrue(session.arm({'channel':A,'video':V,'source':'test','version':7,'deadline':115.}))
        def request(action,params,nonce):
            release.wait(2)
            return {'probeOnly':False,'authorized':True,'channelId':A,'videoId':V,'nonce':nonce,'policyVersion':7,'issuedAt':1000,'expiresAt':16000}
        try:
            now[0]=110.
            self.assertTrue(session.renew(request))
            self.assertFalse(session.renew(request))
            now[0]=115.
            self.assertFalse(session.poll('test'))
            release.set()
            self.assertFalse(session.poll('test'))
            self.assertIsNone(session.ticket)
            self.assertEqual(stopped,[True])
        finally:
            release.set()

class PlaybackOwnerTests(unittest.TestCase):
    def test_dispatch_and_cleanup(self):
        from youtube_playback_owner import play_one
        for failure in (None,'denied','wrong_source','playlist','abort','handover'):
            now=[100.]
            active=['ross']
            calls=[]
            class Player:
                playing=False
                def is_playing(self): return self.playing
                def dispatch(self,source):
                    calls.append('dispatch')
                    self.playing=True
                def source(self): return 'wrong' if failure=='wrong_source' else 'test'
                def multiple(self): return failure=='playlist'
                def stop(self):
                    calls.append('stop')
                    self.playing=False
            player=Player()
            class Monitor:
                def abortRequested(self): return failure=='abort'
                def waitForAbort(self,seconds):
                    now[0]+=seconds
                    if failure=='handover':
                        active[0]='cricky'
                        return False
                    player.playing=False
                    return False
            def request(action,params,nonce):
                calls.append('grant')
                return {'probeOnly':False,'authorized':failure!='denied','channelId':A,'videoId':V,'nonce':nonce,'policyVersion':7,'issuedAt':1000,'expiresAt':16000}
            request.schema_version=3
            result=play_one(A,V,lambda:active[0],request,lambda c,v:'test',player,Monitor(),lambda:now[0])
            self.assertEqual(result,failure is None,failure)
            if failure in ('denied','abort'):
                self.assertNotIn('dispatch',calls)
            else:
                self.assertEqual(calls[:3],['grant','grant','dispatch'])
                if failure=='handover':
                    self.assertNotIn('stop',calls)
                else:
                    self.assertIn('stop',calls)

class SelectionReadinessTests(unittest.TestCase):
    def test_readiness_and_one_use(self):
        from youtube_selection import heartbeat, submit, Mailbox, READY
        class Window:
            def __init__(self):self.props={}
            def setProperty(self,k,v):self.props[k]=v
            def getProperty(self,k):return self.props.get(k,'')
            def clearProperty(self,k):self.props.pop(k,None)
        w=Window()
        now=[100.]
        clock=lambda:now[0]
        profile=lambda:'ross'
        root=object()
        guard=lambda:root
        channel='UC'+'a'*22
        video='b'*11
        mailbox=Mailbox(w,profile,clock)
        self.assertFalse(submit(w,channel,video,guard,root,clock))
        heartbeat(w,clock)
        self.assertFalse(submit(w,channel,video,lambda:None,root,clock))
        self.assertTrue(submit(w,channel,video,guard,root,clock))
        self.assertEqual(mailbox.take(),(channel,video))
        self.assertIsNone(mailbox.take())
        now[0]+=3
        self.assertFalse(submit(w,channel,video,guard,root,clock))
        heartbeat(w,clock)
        w.clearProperty(READY)
        self.assertFalse(submit(w,channel,video,guard,root,clock))

if __name__=='__main__':unittest.main()




