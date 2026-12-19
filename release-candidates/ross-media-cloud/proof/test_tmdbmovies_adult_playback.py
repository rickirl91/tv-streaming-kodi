import contextlib
import hashlib
import io
import json
import unittest
import zipfile
from unittest.mock import patch
from urllib.parse import parse_qs,urlsplit

import tmdbmovies_adult_playback as p
from tmdbmovies_direct_contract import contract,render

BASE='plugin://plugin.video.tmdbmovies/'
MOV=BASE+'?mode=play&type=movie&tmdb_id={tmdb}&imdb_id={imdb}&title={title_url}&year={year}'
EP=BASE+'?mode=play&type=episode&tmdb_id={tmdb}&imdb_id={imdb}&season={season}&episode={episode}&title={title_url}&show_title={showname_url}'
ENTRY=b"""def run_plugin():
    mode=params.get('mode')
    if mode=='play':
        tmdb=params.get('tmdb_id')
        title=params.get('show_title')
        play_movie(tmdb)
    elif mode=='private_token':
        secret='DO_NOT_PRINT'
"""
def mock_backup(movie=MOV,episode=EP,entry=ENTRY):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:
        z.writestr('userdata/addon_data/plugin.video.themoviedb.helper/players/fixture.json',
                   json.dumps({'plugin':p.ADDON,'play_movie':movie,'play_episode':episode}))
        z.writestr('addons/plugin.video.tmdbmovies/resources/lib/entry.py',entry)
        z.writestr('userdata/settings.xml','PRIVATE_SETTINGS_NOT_READ')
    b.seek(0)
    return zipfile.ZipFile(b)

class RPC:
    def __init__(self,profile='Cricky',version=p.VERSION,active=None):
        self.profile=profile; self.version=version;self.active=[] if active is None else active;self.calls=[];self.profile_checks=0
    def call(self,method,params=None):
        self.calls.append(method)
        if method=='Profiles.GetCurrentProfile':
            self.profile_checks+=1;return {'label':self.profile}
        if method=='Addons.GetAddonDetails':
            return {'addon':{'addonid':p.ADDON,'version':self.version,'enabled':True}}
        if method=='Player.GetActivePlayers':return self.active
        if method=='Player.Open':
            self.sent=params['item']['file'];return 'OK'
        if method=='Player.GetItem':
            return {'item':{'title':'Cars','year':2006,'file':'https://example.test/PRIVATE_SOURCE?secret=TOKEN'}}
        if method=='Playlist.GetProperties':return {'size':1}
        raise AssertionError(method)

class Tests(unittest.TestCase):
    def test_exact_episode_show_title(self):
        for field in ('show_title','tvshow_title','tvshow_name','showname','series_title','tv_show_title'):
            c,status=contract(EP.replace('show_title=',field+'='),'episode')
            self.assertEqual(status,'DIRECT_ID_CANDIDATE',field)
            q=parse_qs(urlsplit(render(c,p.FIXTURES['episode'])).query)
            self.assertEqual(q[field],['Bluey'])
            self.assertEqual((q['tmdb_id'],q['season'],q['episode']),(['82728'],['1'],['1']))
        for raw in (EP.replace('show_title=','unknown_secret='),EP.replace('{showname_url}','{poster_url}'),EP.replace('{showname_url}','{title_url}')):
            self.assertIsNone(contract(raw,'episode')[0])

    def test_actual_backup_shape_dispatch_and_redaction(self):
        with mock_backup() as z, patch.object(p,'EXPECTED_ENTRY',hashlib.sha256(ENTRY).hexdigest()), contextlib.redirect_stdout(io.StringIO()) as out:
            routes=p.load(z)
        self.assertEqual(set(routes),{'movie','episode'})
        self.assertIn('mode branch line 3',out.getvalue())
        self.assertIn('show_title=showname:percent',out.getvalue())
        for secret in ('DO_NOT_PRINT','PRIVATE_SETTINGS_NOT_READ','private_token','plugin://'):
            self.assertNotIn(secret,out.getvalue())

    def test_wrong_fingerprint_and_dispatch_fail_closed(self):
        with mock_backup() as z:
            with self.assertRaises(p.Hold):p.load(z)
        bad=b"def run_plugin():\n    if different=='play':\n        pass\n"
        with mock_backup(entry=bad) as z,patch.object(p,'EXPECTED_ENTRY',hashlib.sha256(bad).hexdigest()),contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(p.load(z),{})
        c,_=contract(MOV,'movie')
        self.assertIsNone(p.dispatcher(b"def run_plugin():\n if mode=='play': pass\n if mode=='play': pass",c))

    def test_wrong_profile_busy_wrong_version_never_dispatch(self):
        c,_=contract(MOV,'movie')
        routes={'movie':render(c,p.FIXTURES['movie'])}
        for rpc in (RPC(profile='Ross'),RPC(profile='Ria'),RPC(version='1.1.999'),RPC(active=[{'playerid':1,'type':'video'}])):
            with self.assertRaises(p.Hold):p.launch(rpc,routes,'movie',lambda *_:None)
            self.assertNotIn('Player.Open',rpc.calls)

    def test_profile_changes_before_dispatch(self):
        rpc=RPC()
        original=rpc.call
        def call(method,params=None):
            result=original(method,params)
            if method=='Player.GetActivePlayers':rpc.profile='Ross'
            return result
        rpc.call=call
        c,_=contract(MOV,'movie')
        with self.assertRaises(p.Hold):p.launch(rpc,{'movie':render(c,p.FIXTURES['movie'])},'movie',lambda *_:None)
        self.assertNotIn('Player.Open',rpc.calls)

    def test_exact_single_request_no_stop_or_fallback(self):
        rpc=RPC();c,_=contract(MOV,'movie')
        route=render(c,p.FIXTURES['movie']);observed=[]
        with contextlib.redirect_stdout(io.StringIO()):
            p.launch(rpc,{'movie':route},'movie',lambda _,k:observed.append(k))
        self.assertEqual(rpc.sent,route)
        self.assertEqual(rpc.calls.count('Player.Open'),1)
        self.assertEqual(observed,['movie'])
        self.assertNotIn('Player.Stop',rpc.calls)

    def test_playing_source_report_is_not_provenance(self):
        rpc=RPC(active=[{'playerid':1,'type':'video'}])
        with contextlib.redirect_stdout(io.StringIO()) as out:p.observe(rpc,'movie')
        data=out.getvalue()
        self.assertIn('metadata: MATCH (metadata only)',data)
        self.assertIn('source classification: opaque HTTP',data)
        self.assertIn('provenance: NOT PROVEN',data)
        self.assertNotIn('PRIVATE_SOURCE',data);self.assertNotIn('TOKEN',data)
        self.assertEqual(p.metadata_status({'title':'Other','year':2006},'movie'),'MISMATCH')
        self.assertEqual(p.metadata_status({'title':'Cars'},'movie'),'INCOMPLETE')

    def test_observe_on_profile_switch_or_unexpected_players_holds(self):
        for rpc in (RPC(profile='Ross'),RPC(active=[{'type':'audio','playerid':0}]),RPC(active=[{'type':'video','playerid':1},{'type':'audio','playerid':0}])):
            with self.assertRaises(p.Hold):p.observe(rpc,'movie')
            self.assertNotIn('Player.Stop',rpc.calls)
            
    def test_network_method_and_fixed_lan_route(self):
        k=p.Kodi('kodi','secret')
        with self.assertRaises(p.Hold):k.call('Profiles.LoadProfile')
        with patch.object(p.http.client,'HTTPConnection') as conn:
            c=conn.return_value
            response=c.getresponse.return_value
            response.status=200
            response.read.return_value=b'{"jsonrpc":"2.0","id":1,"result":"pong"}'
            self.assertEqual(k.call('JSONRPC.Ping'),'pong')
            conn.assert_called_once_with('192.168.0.32',8081,timeout=5)
            self.assertEqual(c.request.call_args.args,('POST','/jsonrpc'))
            self.assertNotIn('secret',c.request.call_args.kwargs['body'].decode())
            self.assertTrue(c.request.call_args.kwargs['headers']['Authorization'].startswith('Basic '))
    
if __name__=='__main__':unittest.main(verbosity=2)
