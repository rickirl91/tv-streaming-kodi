import ast
import hashlib
import io
import unittest
import zipfile
from unittest.mock import patch

import tmdbmovies_source_chain as p

# The real source is private and only inspected on the iMac. Pad synthetic
# entry.py to the observed line number, without copying proprietary source.
ENTRY = ('from resources.lib.sources import list_sources\n'
         'from resources.lib.resolver import play_choice\n'
         'def run_plugin():\n'
         '    mode=params.get("mode")\n'
         + '\n' * 1801
         + '    if mode=="list":\n'
         '        list_sources(params)\n'
         '    elif mode=="private_callback_literal":\n'
         '        play_choice(params)\n').encode()
SRC = b'''
from .resolver import get_sources as lookup_sources
def list_sources(params):
    tmdb_id = params.get("tmdb_id")
    sources = lookup_sources(tmdb_id,params.get("season"),params.get("episode"))
    for source in sources:
        callback = {"mode":"private_callback_literal","source_id":source["source_id"]}
        addDirectoryItem(callback)
    return sources
'''
RES = b'''
def get_sources(tmdb_id,season,episode):
    secret = "PRIVATE_API_CREDENTIAL"
    records = provider_search(tmdb_id,season,episode,"https://PRIVATE_URL/token=PRIVATE_TOKEN")
    return records
def play_choice(params):
    selected = lookup_source(params.get("source_id"))
    url = selected["url"]
    xbmcplugin.setResolvedUrl(handle,True,ListItem(path=url))
'''
def backup(entry=ENTRY,source=SRC,res=RES,extras=None):
    f=io.BytesIO()
    with zipfile.ZipFile(f,'w') as z:
        prefix='backup/addons/plugin.video.tmdbmovies/'
        z.writestr(prefix+'resources/lib/entry.py',entry)
        z.writestr(prefix+'resources/lib/sources.py',source)
        z.writestr(prefix+'resources/lib/resolver.py',res)
        z.writestr('userdata/addon_data/plugin.video.tmdbmovies/settings.xml','PRIVATE_SETTINGS')
        z.writestr('backup/addons/plugin.video.other/resources/lib/sources.py','PRIVATE_UNRELATED')
        for path,body in (extras or {}).items():z.writestr(prefix+path,body)
    f.seek(0)
    return zipfile.ZipFile(f)

class Tests(unittest.TestCase):
    def trace(self,entry=ENTRY,source=SRC,res=RES,extras=None):
        with backup(entry,source,res,extras) as z,patch.object(p,'EXPECTED_ENTRY',hashlib.sha256(entry).hexdigest()[:16]):
            return '\n'.join(p.trace(z))
    def test_exact_import_relative_alias_callback_and_redaction(self):
        report=self.trace()
        self.assertIn('L1806',report)
        self.assertIn('binding: exact local definition/import',report)
        self.assertIn('list_sources(params)',report)
        self.assertIn('get_sources(tmdb_id, season, episode)',report)
        self.assertIn('static callback mode -> entry branch L1808',report)
        self.assertIn('play_choice(params)',report)
        self.assertIn('setResolvedUrl',report)
        self.assertIn('source_id',report)
        self.assertIn('Functions traced: 3',report)
        for secret in ('PRIVATE_API_CREDENTIAL','PRIVATE_URL','PRIVATE_TOKEN','PRIVATE_SETTINGS','PRIVATE_UNRELATED','private_callback_literal'):
            self.assertNotIn(secret,report)
        self.assertIn('No stream identity, authorization or child playback inferred',report)
    def test_requires_exact_reviewed_branch(self):
        wrong=ENTRY.replace(b'list_sources(params)',b'other_sources(params)')
        with self.assertRaisesRegex(p.Hold,'LIST_SOURCES_CALL_UNAVAILABLE'):self.trace(entry=wrong)
        with backup() as z:
            with self.assertRaisesRegex(p.Hold,'FINGERPRINT_MISMATCH'):p.trace(z)
    def test_missing_import_candidate_never_claims_binding(self):
        entry=ENTRY.replace(b'from resources.lib.sources import list_sources',b'# missing dynamic binding')
        report=self.trace(entry=entry)
        self.assertIn('import binding NOT proven',report)
        with self.assertRaisesRegex(p.Hold,'DEFINITION_NOT_UNIQUE'):
            self.trace(entry=entry,extras={'resources/lib/other.py':b'def list_sources(params): pass'})
    def test_module_alias(self):
        entry=ENTRY.replace(b'from resources.lib.sources import list_sources',b'import resources.lib.sources as src')
        entry=entry.replace(b'list_sources(params)',b'src.list_sources(params)')
        self.assertIn('exact local definition/import',self.trace(entry=entry))
    def test_only_exact_addon_source_opened(self):
        with backup() as z,patch.object(p,'EXPECTED_ENTRY',hashlib.sha256(ENTRY).hexdigest()[:16]):
            original=z.read;read=[]
            def wrap(member,*a,**kw):
                read.append(member.filename);return original(member,*a,**kw)
            with patch.object(z,'read',side_effect=wrap):p.trace(z)
        self.assertTrue(read)
        self.assertTrue(all('/addons/plugin.video.tmdbmovies/resources/lib/' in x for x in read))
    def test_sensitive_literals_in_fstrings_and_numbers(self):
        node=ast.parse('x=f"private-prefix-{token}"; y=872736363; z=b"privatebytes"')
        result=p.render(node,1000)
        for secret in ('private-prefix','872736363','privatebytes'):self.assertNotIn(secret,result)
    def test_ambiguous_callback_is_not_followed(self):
        # A duplicate direct callback comparison must not pick either branch.
        entry=ENTRY+b'    if mode=="private_callback_literal":\n        play_choice(params)\n'
        report=self.trace(entry=entry)
        self.assertNotIn('static callback mode ->',report)
        self.assertNotIn('L5 play_choice',report)
    def test_scope_and_read_budget(self):
        with backup() as z,patch.object(p,'EXPECTED_ENTRY',hashlib.sha256(ENTRY).hexdigest()[:16]),patch.object(p,'MAX_BYTES',len(ENTRY)+1):
            with self.assertRaisesRegex(p.Hold,'SOURCE_READ_BUDGET'):p.trace(z)

if __name__=='__main__':unittest.main(verbosity=2)
