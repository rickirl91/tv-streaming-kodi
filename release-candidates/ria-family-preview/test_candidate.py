import sys,tempfile,unittest,json,zipfile,ast
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).parent/'plugin.video.tvstreaming.ria'))
import catalogue as c,layout as l,directory as d,artwork as a,reviewed_images as ri
class Test(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/'Ria';self.root.mkdir()
        self.power=self.root/l.NODE/'skinvariables-shortcut-powermenu.json'
        self.power.parent.mkdir(parents=True);self.power.write_bytes(b'preserved Power')
        p=self.root/l.SKIN;p.parent.mkdir(parents=True);p.write_text('<settings><setting id="unrelated">keep</setting></settings>')
        self.guard=Mock();self.data=c.selected(['ms-rachel','peppa-pig','puffin-rock'],{'peppa-pig':'/poster.jpg'})
    def test_seed_catalogue(self):
        self.assertIn('ms-rachel',c.DEFAULT);self.assertIn('peppa-pig',c.DEFAULT)
        self.assertEqual(c.decode(c.encode(self.data)),self.data)
        self.assertEqual(c.shown(self.data,'learning'),('ms-rachel',))
        self.assertEqual(c.shown(self.data,'adventures'),('peppa-pig',))
        self.assertEqual(c.shown(self.data,'gentle'),('puffin-rock',))
        with self.assertRaises(ValueError):c.title(self.data,'bluey')
    def test_policy_no_credentials_or_playback(self):
        for extra in ({'token':'abc'},{'playback':True},{'profile':'Ross'},{'visible':['unknown']},{'visible':['ms-rachel','ms-rachel']},{'art':{'peppa-pig':'https://external.test/a.png'}},{'art':{'bluey':'/poster.jpg'}}):
            with self.assertRaises(ValueError):c.validate(dict(self.data,**extra))
    def test_route_strict(self):
        self.assertEqual(d.parse('?group=learning&view=home'),('group','learning'))
        self.assertEqual(d.parse('?title=peppa-pig'),('title','peppa-pig'))
        for v in ('?play=1','?setup=1','?group=all&url=abc','?group=all&group=learning','?title=peppa-pig&view=home','?title=unknown','?group=all&view=adult','?q=peppa'):
            with self.assertRaises(ValueError):d.parse(v)
    def test_artwork_exact_nonadult_identity(self):
        good={'id':1,'name':'Peppa Pig','first_air_date':'2004-01-01','adult':False,'poster_path':'/poster.jpg'}
        res={'page':1,'total_pages':1,'results':[good]}
        self.assertEqual(c.match_art('peppa-pig',res),'/poster.jpg')
        for change in ({'name':'Peppa Pig movie'},{'first_air_date':'2025-01-01'},{'adult':True},{'adult':None},{'poster_path':'/../secret.jpg'}):
            self.assertIsNone(c.match_art('peppa-pig',dict(res,results=[dict(good,**change)])))
        self.assertIsNone(c.match_art('peppa-pig',dict(res,results=[good,dict(good,id=2)])))
        self.assertIsNone(c.match_art('peppa-pig',dict(res,total_pages=2)))
    def test_layout_only_ria_files(self):
        old,new=l.plan(self.root,self.data,'2026-12-19_19:00:00')
        self.assertEqual(set(new),l.ALLOWED)
        self.assertNotIn(l.NODE+'skinvariables-shortcut-powermenu.json',new)
        self.assertIn(b'keep',new[l.SKIN])
        self.assertNotIn(b'plugin.video.tvstreaming.curated',new[l.node('homewidgets')])
        self.assertIn(b'group=learning',new[l.node('homewidgets')])
        self.assertEqual(json.loads(new[l.node('hubs')]),[])
        self.assertTrue(l.apply(self.root,old,new,self.guard))
        self.assertEqual(self.power.read_bytes(),b'preserved Power')
        self.assertEqual(c.decode((self.root/l.POLICY).read_bytes()),self.data)
        l.restore(self.root,self.guard)
        for k,b in old.items():self.assertEqual(l.read(self.root/k),b)
        self.assertEqual(self.power.read_bytes(),b'preserved Power')
    def test_restore_refuses_unrelated_edit(self):
        old,new=l.plan(self.root,self.data,l.stamp());l.apply(self.root,old,new,self.guard)
        (self.root/l.SKIN).write_text('<settings>newer</settings>')
        with self.assertRaises(ValueError):l.restore(self.root,self.guard)
        self.assertTrue(l.checkpoint_path(self.root).exists())
        self.assertEqual((self.root/l.POLICY).read_bytes(),new[l.POLICY])
    def test_stale_plan_no_write(self):
        old,new=l.plan(self.root,self.data,l.stamp());(self.root/l.SKIN).write_text('<settings/>')
        with self.assertRaises(ValueError):l.apply(self.root,old,new,self.guard)
        self.assertFalse(l.checkpoint_path(self.root).exists())
    def test_no_unknown_dest_or_symlink(self):
        with self.assertRaises(ValueError):l.target(self.root,'profiles/Ross/profiles.xml')
        p=self.root/l.node('homewidgets');p.symlink_to(self.power)
        with self.assertRaises(ValueError):l.plan(self.root,self.data,l.stamp())
    def test_alternate_namespace_refused(self):
        (self.root/l.SKIN).write_text('<settings><setting id="skinvariables.skinuser">alternate</setting></settings>')
        with self.assertRaises(ValueError):l.plan(self.root,self.data,l.stamp())
    def test_update_and_restore_selection_is_independent(self):
        old,new=l.plan(self.root,self.data,l.stamp());l.apply(self.root,old,new,self.guard)
        policy=l.read(self.root/l.POLICY);widget=l.read(self.root/l.node('homewidgets'))
        next_data=c.selected(['bluey'])
        self.assertTrue(l.update_policy(self.root,policy,next_data,self.guard))
        self.assertEqual(c.decode(l.read(self.root/l.POLICY)),next_data)
        self.assertEqual(l.read(self.root/l.node('homewidgets')),widget)
        self.assertTrue(l.restore_selection(self.root,self.guard))
        self.assertEqual(c.decode(l.read(self.root/l.POLICY)),self.data)
        l.restore(self.root,self.guard)
        self.assertEqual(self.power.read_bytes(),b'preserved Power')
    def test_routing_runtime(self):
        import types
        old,new=l.plan(self.root,self.data,l.stamp());l.apply(self.root,old,new,self.guard)
        ctx=types.SimpleNamespace(ria=lambda:self.root,parent=Mock(),rpc=lambda *args:{'label':'Ria'})
        gui=Mock();plugin=Mock()
        with patch.dict(sys.modules,{'context':ctx,'xbmcgui':gui,'xbmcplugin':plugin}):
            d.run(1,'?group=learning&view=home')
            self.assertEqual(plugin.addDirectoryItem.call_count,1)
            self.assertEqual(gui.ListItem.call_args.kwargs['label'],'Ms. Rachel')
            gui.ListItem.return_value.setProperty.assert_called_with('IsPlayable','false')
            plugin.endOfDirectory.assert_called_with(1,succeeded=True,cacheToDisc=False)
            d.run(1,'?setup=1')
            plugin.endOfDirectory.assert_called_with(1,succeeded=False,cacheToDisc=False)
            ctx.parent.assert_not_called()
            d.run(1,'?title=bluey')
            gui.Dialog.assert_not_called()
            d.run(1,'?title=peppa-pig')
            gui.Dialog.return_value.textviewer.assert_called_once()
            self.assertFalse(plugin.setResolvedUrl.called)
    def test_source_has_no_playback_dispatch(self):
        root=Path(__file__).parent/'plugin.video.tvstreaming.ria'
        for file in ('directory.py','parent.py','catalogue.py','layout.py','artwork.py','reviewed_images.py'):
            s=(root/file).read_text();ast.parse(s)
            for forbidden in ('setResolvedUrl','Player().play','PlayMedia(','plugin://plugin.video.youtube','plugin://plugin.video.tmdbmovies'):
                self.assertNotIn(forbidden,s)
    def test_missing_art_credential_safely_falls_back(self):
        self.assertEqual(a.collect(self.root,('peppa-pig',),{},self.guard,lambda:False,lambda *args:None),({},{},'Local TMDb key unavailable'))
    def test_artwork_migration_and_backdrop(self):
        old={'version':1,'profile':'Ria','visible':['peppa-pig'],'art':{'peppa-pig':'/poster.jpg'}}
        self.assertEqual(c.decode(c.encode(old)),old)
        self.assertEqual(c.backdrop(old,'peppa-pig'),'')
        new=c.selected(['peppa-pig'],old['art'],{'peppa-pig':'/wide.jpg'})
        self.assertEqual(c.backdrop(new,'peppa-pig'),'https://image.tmdb.org/t/p/w780/wide.jpg')
        for bad in ({'bluey':'/wide.jpg'},{'peppa-pig':'https://example.com/wide.jpg'}):
            with self.assertRaises(ValueError):c.selected(['peppa-pig'],{},bad)
        result={'id':1,'name':'Peppa Pig','first_air_date':'2004-01-01','adult':False,'poster_path':'/poster.jpg','backdrop_path':'/wide.jpg'}
        self.assertEqual(c.match_images('peppa-pig',{'page':1,'total_pages':1,'results':[result]}),{'poster':'/poster.jpg','hero':'/wide.jpg'})
    def test_exact_cache_identity_only(self):
        item={'kind':'tv','key':'tv:1','title':'Peppa Pig','date':'2004-01-01','poster':'/p.jpg','backdrop':'/b.jpg','token':'never copied'}
        raw=lambda items:json.dumps({'profile':'ross','version':4,'items':items,'approved':['tv:1']}).encode()
        self.assertEqual(a.cached_images(raw([item]),['peppa-pig','bluey']),{'peppa-pig':{'poster':'/p.jpg','hero':'/b.jpg'}})
        for items in ([dict(item,date='2024-01-01')],[dict(item,kind='movie')],[item,dict(item,key='tv:2')]):
            self.assertEqual(a.cached_images(raw(items),['peppa-pig']),{})
    def test_collect_cache_and_preserve_existing(self):
        with patch.object(a,'cache',return_value={'peppa-pig':{'poster':'/p.jpg','hero':'/b.jpg'}}):
            actual=a.collect(self.root,['peppa-pig'],{'peppa-pig':'/old.jpg'},self.guard,lambda:False,lambda *args:None, self.root)
        self.assertEqual(actual,({'peppa-pig':'/old.jpg'},{'peppa-pig':'/b.jpg'},'Local TMDb key unavailable'))
    def test_fallback_cards_packaged(self):
        root=Path(__file__).parent/'plugin.video.tvstreaming.ria'/'resources'/'media'
        self.assertEqual({p.stem for p in root.glob('*.png')},set(c.SHOWS))
        for p in root.glob('*.png'):self.assertTrue(p.read_bytes().startswith(b'\x89PNG\r\n\x1a\n'))
    def test_runtime_hero_and_poster(self):
        import types
        data=c.selected(['peppa-pig'],{'peppa-pig':'/p.jpg'},{'peppa-pig':'/b.jpg'})
        old,new=l.plan(self.root,data,l.stamp());l.apply(self.root,old,new,self.guard)
        ctx=types.SimpleNamespace(ria=lambda:self.root,parent=Mock(),rpc=lambda *args:{'label':'Ria'})
        gui=Mock();plugin=Mock()
        with patch.dict(sys.modules,{'context':ctx,'xbmcgui':gui,'xbmcplugin':plugin}):
            d.run(1,'?group=adventures&view=home')
            artwork=gui.ListItem.return_value.setArt.call_args.args[0]
            self.assertTrue(artwork['poster'].endswith('/p.jpg'))
            self.assertTrue(artwork['fanart'].endswith('/b.jpg'))
            self.assertEqual(artwork['landscape'],artwork['fanart'])
            self.assertFalse(plugin.setResolvedUrl.called)
    def test_reviewed_image_links_exact_visible_titles(self):
        from urllib.parse import urlsplit
        data=c.selected(['ms-rachel','teletubbies','clangers'])
        self.assertEqual(ri.coverage(data),(3,3))
        self.assertEqual(set(ri.REVIEWED),set(data['visible']))
        for key in data['visible']:
            poster,hero=ri.images(data,key)
            self.assertEqual((poster,hero),ri.REVIEWED[key])
            for url in (poster,hero):
                p=urlsplit(url)
                self.assertEqual(p.scheme,'https')
                self.assertFalse(p.username or p.password or p.fragment)
                self.assertIn(p.hostname,{'image.tmdb.org','ntvb.tmsimg.com','m.media-amazon.com','media.gqjapan.jp','artworks.thetvdb.com','player.bbc.com'})
                self.assertTrue(p.path.endswith('.jpg'))
            self.assertEqual(ri.list_art(data,key)['fanart'],hero)
        with self.assertRaises(ValueError):ri.images(data,'bluey')
        self.assertEqual(ri.images(c.selected(['bluey']),'bluey'),('',''))
    def test_reviewed_images_prefer_existing_metadata_and_preserve_policy(self):
        data=c.selected(['ms-rachel'],{'ms-rachel':'/verified.jpg'},{'ms-rachel':'/verified-wide.jpg'})
        raw=c.encode(data)
        self.assertEqual(ri.images(data,'ms-rachel'),('https://image.tmdb.org/t/p/w342/verified.jpg','https://image.tmdb.org/t/p/w780/verified-wide.jpg'))
        self.assertEqual(c.encode(data),raw)
        # Legacy schema remains readable and gets the same static missing-hero fallback.
        old={'version':1,'profile':'Ria','visible':['ms-rachel'],'art':{}}
        self.assertEqual(ri.images(old,'ms-rachel'),ri.REVIEWED['ms-rachel'])
    def test_missing_show_runtime_uses_reviewed_art_without_dispatch(self):
        import types
        data=c.selected(['ms-rachel'])
        old,new=l.plan(self.root,data,l.stamp());l.apply(self.root,old,new,self.guard)
        raw=l.read(self.root/l.POLICY)
        ctx=types.SimpleNamespace(ria=lambda:self.root,parent=Mock(),rpc=lambda *args:{'label':'Ria'})
        gui=Mock();plugin=Mock()
        with patch.dict(sys.modules,{'context':ctx,'xbmcgui':gui,'xbmcplugin':plugin}):
            d.run(1,'?group=learning&view=home')
            art=gui.ListItem.return_value.setArt.call_args.args[0]
            self.assertEqual(art['poster'],ri.REVIEWED['ms-rachel'][0])
            self.assertEqual(art['fanart'],ri.REVIEWED['ms-rachel'][1])
            gui.ListItem.return_value.setProperty.assert_called_with('IsPlayable','false')
            self.assertFalse(plugin.setResolvedUrl.called)
        self.assertEqual(l.read(self.root/l.POLICY),raw)
    def test_rollback_after_write_failure(self):
        old,new=l.plan(self.root,self.data,l.stamp());orig=l.atomic
        failures=[]
        def atomic(p,b):
            if p==self.root/l.node('homewidgets') and not failures:
                failures.append(True);raise OSError('fixture')
            orig(p,b)
        with patch.object(l,'atomic',side_effect=atomic):
            with self.assertRaises(OSError):l.apply(self.root,old,new,self.guard)
        for k,b in old.items():self.assertEqual(l.read(self.root/k),b)
        self.assertEqual(self.power.read_bytes(),b'preserved Power')
if __name__=='__main__':unittest.main(verbosity=2)
