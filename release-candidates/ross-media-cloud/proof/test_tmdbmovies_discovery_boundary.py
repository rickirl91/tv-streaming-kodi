import ast
import unittest

import tmdbmovies_identity_lock as identity
import tmdbmovies_discovery_boundary as p
from test_tmdbmovies_identity_lock import lock, function


BODY = """tmdb_id=params['tmdb_id']
pack=_continue_pack_source(tmdb_id, None, None, [])
cached=cache_db.get_source_cache(tmdb_id)
if pack or cached:
    return cached
if deny:
    xbmcplugin.setResolvedUrl(1, False, ListItem())
if enabled:
    scan_result=scan(tmdb_id)
    result=scan_result.get('private', ([], [], [], True))
    new_streams,new_error,new_empty,was_canceled=result
    cache_db.set_source_cache(tmdb_id, new_streams)
    ResultsWindow()
    _pick_autoplay_index(new_streams, 0)
    return new_streams
play()
"""
ANCHORS = p.Anchors(pack=3,cache=4,extraction=11,capture=12)


def build(body=BODY, anchors=ANCHORS):
    return p.adapt(function(body), None, anchors)


class Tests(unittest.TestCase):
    def execute(self, body=BODY, records=None, canceled=False, *, deny=False, enabled=True,
                active=None, scan_hook=None):
        def forbidden(*args,**kwargs):
            self.fail('unexpected cache, pack, UI, or playback call')
        class Cache:
            get_source_cache=forbidden
            set_source_cache=forbidden
        class Plugin:
            setResolvedUrl=forbidden
        def scan(*args):
            if scan_hook:scan_hook()
            return {'private': (records, [], [], canceled)}
        env={'_continue_pack_source':forbidden,'cache_db':Cache(),
             'xbmcplugin':Plugin(),'ListItem':forbidden,'ResultsWindow':forbidden,
             '_pick_autoplay_index':forbidden,'play':forbidden,'scan':scan,
             'deny':deny,'enabled':enabled}
        tree, detail=build(body)
        guard=lock(authorized=lambda:active[0] if active is not None else True)
        boundary=p.DiscoveryBoundary(guard)
        exec(compile(tree, '<synthetic fixture only>', 'exec'),env)
        return env['list_sources_discovery'](guard.params(),guard,boundary),detail

    def test_runs_actual_transformed_fixture_only(self):
        record={'provider_id':'private provider','tmdb_id':82728,
                'url':'https://example.invalid/private-token'}
        report,detail=self.execute(records=[record])
        self.assertEqual(report['records'],1)
        self.assertEqual(report['field_presence']['provider_id'],1)
        self.assertEqual(report['field_presence']['tmdb_id'],1)
        self.assertIs(report['playback_authorized'],False)
        self.assertIs(report['provider_identity_proven'],False)
        self.assertNotIn('private',repr(report))
        self.assertNotIn('82728',repr(report))
        self.assertEqual(detail['cache_pack_misses'],2)
        self.assertEqual(detail['denied_negative_dispatch_sites'],1)

    def test_cutoff_removes_normal_selection_and_cache_write(self):
        tree,_=build()
        names={n.func.attr if isinstance(n.func,ast.Attribute) else n.func.id
               for n in ast.walk(tree) if isinstance(n,ast.Call)
               and isinstance(n.func,(ast.Name,ast.Attribute))}
        self.assertFalse(names&{'play','ResultsWindow','set_source_cache','get_source_cache',
                                '_continue_pack_source','_pick_autoplay_index','setResolvedUrl'})
        self.assertEqual(sum(isinstance(n,ast.Return) for n in ast.walk(tree)),1)

    def test_guard_and_early_failure_paths_closed(self):
        for kwargs in ({'deny':True},{'enabled':False}):
            with self.assertRaisesRegex(identity.Hold,'DISCOVERY_UNAVAILABLE'):
                self.execute(records=[{}],**kwargs)
        active=[True]
        with self.assertRaisesRegex(identity.Hold,'AUTHORIZATION_UNAVAILABLE'):
            self.execute(records=[{}],active=active,scan_hook=lambda:active.__setitem__(0,False))

    def test_cancellation_and_malformed_bounded_records_fail(self):
        for records,canceled,reason in (
            ([{}],True,'SCAN_CANCELED_OR_UNKNOWN'),
            ([{}],None,'SCAN_CANCELED_OR_UNKNOWN'),
            ([],False,'SOURCE_LIST_UNAVAILABLE_OR_OVERSIZED'),
            ([{}]*1001,False,'SOURCE_LIST_UNAVAILABLE_OR_OVERSIZED'),
            ('private-url',False,'SOURCE_LIST_UNAVAILABLE_OR_OVERSIZED'),
            (['private-url'],False,'UNREVIEWED_SOURCE_RECORD')):
            with self.subTest(reason=reason),self.assertRaisesRegex(identity.Hold,reason):
                self.execute(records=records,canceled=canceled)

    def test_capture_is_single_use_even_after_failure(self):
        for records in ([{}],[]):
            boundary=p.DiscoveryBoundary(lock())
            try:boundary.capture(records,False)
            except identity.Hold:pass
            with self.assertRaisesRegex(identity.Hold,'DISCOVERY_CLOSED'):
                boundary.capture([{}],False)

    def test_actual_source_unchanged(self):
        original=function(BODY)
        before=ast.dump(original,include_attributes=True)
        p.adapt(original,None,ANCHORS)
        self.assertEqual(before,ast.dump(original,include_attributes=True))

    def test_anchors_and_positive_dispatch_fail_closed(self):
        for old,new,reason in (
            ('_continue_pack_source(tmdb_id','other_pack(tmdb_id','PACK_ANCHOR_UNAVAILABLE'),
            ('cache_db.get_source_cache','cache_db.other','CACHE_ANCHOR_UNAVAILABLE'),
            ('scan_result.get','other.get','SCAN_EXTRACTION_UNAVAILABLE'),
            ('was_canceled=result','was_canceled=other','SCAN_HANDOFF_UNAVAILABLE'),
            ('1, False,','1, True,','UNREVIEWED_NATIVE_DISPATCH'),
            ('pack=_continue_pack_source','play(); pack=_continue_pack_source','UNREVIEWED_DIRECT_CALL')):
            with self.subTest(reason=reason),self.assertRaisesRegex(identity.Hold,reason):
                build(BODY.replace(old,new))

    def test_unsupported_loop_or_context_cutoff(self):
        for replacement in ('while enabled:', 'with enabled:'):
            with self.assertRaisesRegex(identity.Hold,'UNREVIEWED_CAPTURE_CONTROL_FLOW'):
                build(BODY.replace('if enabled:',replacement))

    def test_capture_must_follow_raw_extraction(self):
        body=BODY.replace("    result=scan_result.get('private', ([], [], [], True))",
                          "    result=scan_result.get('private', ([], [], [], True))\n    side_effect()")
        with self.assertRaisesRegex(identity.Hold,'UNREVIEWED_SCAN_HANDOFF_ORDER'):
            build(body,p.Anchors(3,4,11,13))

    def test_ordinary_handler_cannot_swallow_denial(self):
        body=BODY.replace('if deny:\n    xbmcplugin.setResolvedUrl(1, False, ListItem())',
                          'try:\n    xbmcplugin.setResolvedUrl(1, False, ListItem())\nexcept Exception:\n    pass')
        tree,_=build(body,p.Anchors(3,4,13,14))
        guard=lock();boundary=p.DiscoveryBoundary(guard)
        env={'enabled':True}
        exec(compile(tree,'<synthetic only>','exec'),env)
        with self.assertRaisesRegex(identity.Hold,'DISCOVERY_UNAVAILABLE'):
            env['list_sources_discovery'](guard.params(),guard,boundary)


if __name__ == '__main__':unittest.main(verbosity=2)
