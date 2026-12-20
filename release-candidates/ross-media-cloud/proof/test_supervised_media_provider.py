import contextlib, hashlib, io, json, ssl, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch, Mock
import supervised_media_provider as p
MANIFEST='https://provider.example.invalid/private-config/manifest.json'
SOURCE='https://media.example.invalid/opaque?secret=PRIVATE'
OTHER='https://second.example.invalid/opaque'
MOVIE=p.Media('movie','tt0317219')
EP=p.Media('episode','tt7678620',1,1)
META={'resources':['stream'],'types':['movie','series'],'idPrefixes':['tt']}
CLIP=b'\x00\x00\x00\x18ftypisom'+b'\x00'*32

class Fake:
    def __init__(self,body=None,manifest=None,clip=CLIP):
        self.body=body if body is not None else {'streams':[{'url':SOURCE}]}
        self.manifest=manifest if manifest is not None else META
        self.clip=clip;self.calls=[];self.on_fetch=None
    def fetch(self,url,limit,range_request=False):
        self.calls.append((url,range_request))
        if self.on_fetch:self.on_fetch(len(self.calls))
        if range_request:
            if isinstance(self.clip,Exception):raise self.clip
            return self.clip
        return json.dumps(self.manifest if len(self.calls)==1 else self.body).encode()

class Proof(unittest.TestCase):
    def run_proof(self,f,media=MOVIE,allow=lambda _:True,guard=lambda:True,clock=lambda:1):
        return p.prove(MANIFEST,media,f,allow,guard,clock)
    def test_exact_movie_and_episode_and_one_source(self):
        for m,t in ((MOVIE,'movie/tt0317219'),(EP,'series/tt7678620:1:1')):
            f=Fake({'streams':[{'url':SOURCE},{'url':OTHER}]})
            r=self.run_proof(f,m)
            self.assertEqual(f.calls,[(MANIFEST,False),('https://provider.example.invalid/private-config/stream/'+t+'.json',False),(SOURCE,True)])
            self.assertEqual(r,{'direct_candidates':2,'range_verified':True,'exact_request':True,'independent_media_identity':False,'child_playback_authorized':False})
            self.assertNotIn('PRIVATE',str(r))
    def test_invalid_episode_or_identity_no_stream_request(self):
        for media in (p.Media('movie','tt0317219',1,1),p.Media('episode','tt7678620',0,1),p.Media('episode','tt7678620',1,1001),p.Media('movie','tt0000000/evil')):
            f=Fake()
            with self.assertRaises(p.Hold):self.run_proof(f,media)
            self.assertEqual(len(f.calls),0)
    def test_missing_manifest_capability_no_stream_request(self):
        for meta in ({'types':['movie'],'resources':['catalog']},{'types':['series'],'resources':['stream']},{'types':['movie'],'resources':['stream'],'idPrefixes':['nottt']}):
            f=Fake(manifest=meta)
            with self.assertRaises(p.Hold):self.run_proof(f)
            self.assertEqual(len(f.calls),1)
    def test_reject_torrents_headers_manifests_external_and_bad_transport(self):
        for row in ({'url':SOURCE,'infoHash':'x'},{'url':SOURCE,'behaviorHints':{'proxyHeaders':{}}},{'url':SOURCE,'behaviorHints':{'notWebReady':True}},{'externalUrl':SOURCE},{'ytId':'example'},{'url':'http://media.example.invalid/a'},{'url':'https://user:pass@media.example.invalid/a'},{'url':SOURCE+'|Cookie=secret'},{'url':'https://media.example.invalid/a.m3u8'},{'url':'https://media.example.invalid/a.mpd'},{'url':'https://media.example.invalid/%2fsecret'}):
            f=Fake({'streams':[row]})
            with self.assertRaisesRegex(p.Hold,'NO_DIRECT_HTTPS_SOURCE'):self.run_proof(f)
            self.assertEqual(len(f.calls),2)
    def test_no_retry_after_denied_host_or_media_failure(self):
        for approve,clip in ((lambda _:False,CLIP),(lambda _:True,p.Hold('MEDIA_RANGE_UNAVAILABLE'))):
            f=Fake({'streams':[{'url':SOURCE},{'url':OTHER}]},clip=clip)
            with self.assertRaises(p.Hold):self.run_proof(f,allow=approve)
            self.assertNotIn((OTHER,True),f.calls)
    def test_revocation_at_each_boundary(self):
        for at in (0,1,2,3):
            f=Fake();active=[at!=0]
            f.on_fetch=lambda n:active.__setitem__(0,False) if n==at else None
            with self.assertRaisesRegex(p.Hold,'SUPERVISION_ENDED'):self.run_proof(f,guard=lambda:active[0])
            self.assertEqual(len(f.calls),at)
    def test_unrecognized_bytes_not_playback_or_fallback(self):
        f=Fake(clip=b'<html>not a video</html>')
        with self.assertRaisesRegex(p.Hold,'UNREVIEWED_VIDEO_CONTAINER'):self.run_proof(f)
        self.assertEqual(len(f.calls),3)
    def test_expired_before_range(self):
        f=Fake();ticks=iter((0,91))
        with self.assertRaisesRegex(p.Hold,'SUPERVISED_REQUEST_EXPIRED'):self.run_proof(f,clock=lambda:next(ticks))
        self.assertEqual(len(f.calls),2)
    def test_no_duplicate_keys(self):
        with self.assertRaises(p.Hold):p.strict_json(b'{"streams":[],"streams":[]}')
    def test_https_verified_no_proxy_redirect_or_keylog(self):
        c=Mock();r=Mock();r.status=206;r.getheaders.return_value=[('Content-Type','video/mp4'),('Content-Range','bytes 0-43/10000')];r.read.return_value=CLIP;c.getresponse.return_value=r
        with patch.object(p.http.client,'HTTPSConnection',return_value=c) as connect:
            self.assertEqual(p.HTTPS().fetch(SOURCE,4096,True),CLIP)
            args,kw=connect.call_args;ctx=kw['context']
            self.assertEqual(args,('media.example.invalid',443))
            self.assertTrue(ctx.check_hostname);self.assertEqual(ctx.verify_mode,ssl.CERT_REQUIRED);self.assertIsNone(ctx.keylog_filename)
            headers=c.request.call_args.kwargs['headers'];self.assertNotIn('Cookie',headers);self.assertNotIn('Authorization',headers);self.assertEqual(headers['Range'],'bytes=0-4095')
            for status in (301,302,307,403,200):
                r.status=status
                with self.assertRaisesRegex(p.Hold,'MEDIA_RANGE_UNAVAILABLE'):p.HTTPS().fetch(SOURCE,4096,True)
            self.assertEqual(connect.call_count,6)
    def test_range_wrong_type_size_or_lie(self):
        c=Mock();r=Mock();r.status=206;r.read.return_value=CLIP;c.getresponse.return_value=r
        with patch.object(p.http.client,'HTTPSConnection',return_value=c):
            for content,range_ in (('text/html','bytes 0-43/10000'),('video/mp4','bytes 1-44/10000'),('video/mp4','bytes 0-44/10000'),('video/mp4','bytes 0-5000/10000')):
                r.getheaders.return_value=[('Content-Type',content),('Content-Range',range_)]
                with self.assertRaises(p.Hold):p.HTTPS().fetch(SOURCE,4096,True)
    def test_backup_config_scope_and_fingerprint(self):
        with tempfile.TemporaryDirectory() as td:
            backup=Path(td)/'backup.zip'
            src=b"def f(): return getSetting('aiostreams_manifest_url')"
            with zipfile.ZipFile(backup,'w') as z:
                z.writestr('addons/'+p.ADDON+'/resources/lib/playback/scraper.py',src)
                z.writestr('userdata/addon_data/'+p.ADDON+'/settings.xml','<settings><setting id="aiostreams_manifest_url">'+MANIFEST+'</setting></settings>')
                z.writestr('userdata/profiles/Ross/addon_data/'+p.ADDON+'/settings.xml','<settings><setting id="aiostreams_manifest_url">https://child.example.invalid/manifest.json</setting></settings>')
            self.assertIsNone(p.saved_manifest(backup))
            with patch.object(p,'SCRAPER_SHA',hashlib.sha256(src).hexdigest()[:16]):
                self.assertEqual(p.saved_manifest(backup),MANIFEST)
    def config_fixture(self,entries,source=True):
        src=b"def f(): return getSetting('aiostreams_manifest_url'), getSetting('aio_base_url')"
        with tempfile.TemporaryDirectory() as td:
            backup=Path(td)/'backup.zip'
            with zipfile.ZipFile(backup,'w') as z:
                if source:z.writestr('prefix/addons/'+p.ADDON+'/resources/lib/playback/scraper.py',src)
                for path,xml in entries:z.writestr(path,xml)
            with patch.object(p,'SCRAPER_SHA',hashlib.sha256(src).hexdigest()[:16]):
                return p.saved_config(backup)
    def test_masterprofile_and_nested_userdata_are_recognized(self):
        for root in ('archive/masterprofile','archive/userdata',''):
            settings=(root+'/' if root else '')+'addon_data/'+p.ADDON+'/settings.xml'
            config=self.config_fixture([(settings,'<settings><setting id="aiostreams_manifest_url" value="'+MANIFEST+'"/></settings>')])
            self.assertEqual(config.status,'REVIEWED_SAVED_MANIFEST')
            self.assertEqual(config.manifest,MANIFEST)
            self.assertNotIn(MANIFEST,str(config))
            self.assertNotIn('private-config',str(config.report()))
    def test_child_only_and_ambiguous_master_settings_are_held(self):
        xml='<settings><setting id="aiostreams_manifest_url">'+MANIFEST+'</setting></settings>'
        child='archive/userdata/profiles/Ross/userdata/addon_data/'+p.ADDON+'/settings.xml'
        master='archive/userdata/addon_data/'+p.ADDON+'/settings.xml'
        another='archive/masterprofile/addon_data/'+p.ADDON+'/settings.xml'
        for entries in ([(child,xml)],[(master,xml),(another,xml)]):
            c=self.config_fixture(entries);self.assertEqual(c.status,'MASTER_SETTINGS_MISSING_OR_AMBIGUOUS')
            self.assertIsNone(c.manifest)
    def test_explain_base_empty_missing_insecure_and_unknown_values(self):
        path='userdata/addon_data/'+p.ADDON+'/settings.xml'
        for val,status in (('https://provider.example.invalid/private-config','BASE_ENDPOINT_ONLY'),
                           ('https://provider.example.invalid','BASE_ENDPOINT_ONLY'),
                           ('','PROVIDER_SETTING_EMPTY'),
                           ('http://provider.example.invalid/manifest.json','UNSUPPORTED_PROVIDER_CONFIGURATION'),
                           ('https://provider.example.invalid/manifest.json?secret=PRIVATE','UNSUPPORTED_PROVIDER_CONFIGURATION')):
            xml='<settings><setting id="aiostreams_manifest_url">'+val+'</setting></settings>'
            c=self.config_fixture([(path,xml)])
            self.assertEqual(c.status,status);self.assertIsNone(c.manifest)
            self.assertNotIn('PRIVATE',str(c.report()))
        c=self.config_fixture([(path,'<settings><setting id="unknown">'+MANIFEST+'</setting></settings>')])
        self.assertEqual(c.status,'NO_MATCHING_SAVED_PROVIDER_SETTING')
    def test_multiple_settings_and_unreviewed_xml_hold(self):
        path='userdata/addon_data/'+p.ADDON+'/settings.xml'
        a='<setting id="aiostreams_manifest_url">'+MANIFEST+'</setting>'
        for xml,status in (('<settings>'+a+a+'</settings>','DUPLICATE_PROVIDER_SETTING'),
                           ('<settings>'+a+'<setting id="aio_base_url">https://second.example.invalid/manifest.json</setting></settings>','AMBIGUOUS_MANIFEST_SETTINGS'),
                           ('<settings>'+a+'<setting id="aio_base_url">https://second.example.invalid/base</setting></settings>','MULTIPLE_PROVIDER_CONFIG_SHAPES'),
                           ('<settings><setting id="aiostreams_manifest_url" value="'+MANIFEST+'">other</setting></settings>','AMBIGUOUS_PROVIDER_SETTING_VALUE'),
                           ('<!DOCTYPE settings><settings>'+a+'</settings>','UNREVIEWED_SETTINGS_XML')):
            c=self.config_fixture([(path,xml)]);self.assertIsNone(c.manifest);self.assertEqual(c.status,status)
    def test_missing_source_and_configuration_do_not_prompt_or_contact_provider(self):
        c=self.config_fixture([],source=False)
        self.assertEqual(c.status,'INSTALLED_SOURCE_MISSING_OR_AMBIGUOUS')
        output=io.StringIO()
        with patch.object(p,'saved_config',return_value=c),patch.object(p.sys,'argv',['probe']),patch('builtins.input') as prompt,patch.object(p,'HTTPS') as network,contextlib.redirect_stdout(output):
            self.assertEqual(p.main(),1)
        prompt.assert_not_called();network.assert_not_called()
        self.assertIn(c.status,output.getvalue());self.assertNotIn(MANIFEST,output.getvalue())
    def test_declined_saved_configuration_no_request(self):
        output=io.StringIO()
        c=p.SavedConfig('REVIEWED_SAVED_MANIFEST',MANIFEST)
        with patch.object(p,'saved_config',return_value=c),patch.object(p.sys,'argv',['probe']),patch.object(p.sys.stdin,'isatty',return_value=True),patch('builtins.input',return_value='n') as prompt,patch.object(p,'HTTPS') as network,contextlib.redirect_stdout(output):
            self.assertEqual(p.main(),1)
        self.assertEqual(prompt.call_count,1);network.assert_not_called()
        self.assertNotIn(MANIFEST,output.getvalue())
    def test_duplicate_transport_headers_hold(self):
        c=Mock();r=Mock();r.status=206;r.getheaders.return_value=[('Content-Type','video/mp4'),('Content-Type','text/html'),('Content-Range','bytes 0-43/10000')];c.getresponse.return_value=r
        with patch.object(p.http.client,'HTTPSConnection',return_value=c):
            with self.assertRaisesRegex(p.Hold,'AMBIGUOUS_HTTP_RESPONSE'):p.HTTPS().fetch(SOURCE,4096,True)
if __name__=='__main__':unittest.main(verbosity=2)
