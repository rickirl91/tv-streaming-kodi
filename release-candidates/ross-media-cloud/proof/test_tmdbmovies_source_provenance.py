import ast
from dataclasses import replace
import unittest

import tmdbmovies_identity_lock as identity
import tmdbmovies_source_provenance as p
from test_tmdbmovies_identity_lock import ROUTES, lock

class Tests(unittest.TestCase):
    def test_all_movie_episode_fixture_controls(self):
        for kind in ROUTES:
            self.assertEqual(p.fixture_checks(ROUTES[kind],kind),15)

    def test_source_response_echo_cannot_authorize(self):
        g=lock('movie')
        def verify(*a):return None
        r={'provider_id':'fixture','asset_id':'asset-1','url':'https://example.invalid/fixture',
           'tmdb_id':920,'imdb_id':'tt0317219','binding':{'trusted':True}}
        gate=p.SourceGate(g,'fixture',frozenset({'example.invalid'}),verify)
        with self.assertRaisesRegex(identity.Hold,'INDEPENDENT_SOURCE_BINDING_MISMATCH'):
            gate.inspect(r)
        with self.assertRaisesRegex(identity.Hold,'SOURCE_GATE_ALREADY_USED'):gate.inspect(r)

    def test_sensitive_uri_never_leaves_candidate(self):
        values=[]
        def verify(provider,asset,digest,nonce):
            values.append((provider,asset,digest,nonce))
            return p.synthetic_binding('movie',provider,asset,digest,nonce)
        gate=p.SourceGate(lock('movie'),'fixture',frozenset({'example.invalid'}),verify)
        r={'provider_id':'fixture','asset_id':'asset-1',
           'url':'https://example.invalid/file?secret=private-token'}
        report=gate.inspect(r)
        self.assertEqual(report,{'independent_identity_match':True,'playback_authorized':False})
        self.assertNotIn('private-token',str(values))
        self.assertEqual(values[0][2],p.hashlib.sha256(r['url'].encode()).hexdigest())

    def test_bad_transports_prevent_verifier(self):
        for uri in ('http://example.invalid/f','https://user:pass@example.invalid/f',
                    'https://example.invalid:444/f','https://example.invalid/f#fragment',
                    'https://example.invalid/f|Authorization=x','https://example.invalid/f\n',
                    'https://example.invalid\\@other.invalid/f','https://other.invalid/f',
                    'https://example.invalid./f'):
            called=[]
            gate=p.SourceGate(lock('movie'),'fixture',frozenset({'example.invalid'}),
                              lambda *a:called.append(1))
            with self.subTest(uri=uri),self.assertRaises(identity.Hold):
                gate.inspect({'provider_id':'fixture','asset_id':'asset-1','url':uri})
            self.assertEqual(called,[])

    def test_verifier_exception_message_not_exposed(self):
        def bad(*a):raise RuntimeError('private token')
        gate=p.SourceGate(lock('movie'),'fixture',frozenset({'example.invalid'}),bad)
        with self.assertRaisesRegex(identity.Hold,'^INDEPENDENT_VERIFICATION_UNAVAILABLE$'):
            gate.inspect({'provider_id':'fixture','asset_id':'asset-1','url':'https://example.invalid/f'})

    def test_response_report_is_bounded_and_redacted(self):
        fn=ast.parse("""def provider(payload):
    streams=payload.get('streams', [])
    rows=[]
    for stream in streams:
        rows.append({'url':stream.get('url'), 'asset_id':stream.get('asset_id'),
                     'title':'https://private.invalid/private-token'})
    return rows
""").body[0]
        rows=p.provider_rows(fn)
        s=str(rows)
        self.assertIn('asset_id',s)
        self.assertIn('record fields',s)
        self.assertNotIn('private-token',s)
        self.assertLessEqual(len(rows),60)

if __name__=='__main__':unittest.main(verbosity=2)
