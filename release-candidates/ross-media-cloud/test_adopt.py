"""Actual recovery transaction/rollback tests in disposable synthetic profiles."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_candidate import build, cat, m, sync, NOW
import core as c
import synopses
import stability as st
import ross_media_adopt as adopt


class Reader:
    def __init__(self,body,headers):
        self.body=body;self.headers=headers;self.calls=0;self.on_read=None
    def sync_preview(self):
        self.calls+=1
        if self.on_read:self.on_read()
        return copy.deepcopy(self.body),dict(self.headers)


class Adoption(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name).resolve()
        fixture=json.loads((build.HERE/'sync-wire-fixture.json').read_text())
        self.body=fixture['body'];self.headers=fixture['headers']
        self.local=sync.validate(self.body,NOW,self.headers)
        # Existing local catalogue has one older timestamp, only matching
        # synopsis data and parent/favourite/pending state.
        self.local['checked']['movie:123']=NOW-200
        self.local['favourites']=['movie:123'];self.local['pending']=['tv:999'];self.local['page']=3
        self.description={x['key']:{'title':x['title'],'date':x['date'],'plot':'A matching synopsis'}
                          for x in self.local['items']}
        self.raw=m.compact(self.local);self.syn=m.compact(self.description)
        c.tx.write(c.path(self.root,c.SNAP),self.raw)
        c.tx.write(c.path(self.root,synopses.REL),self.syn)
        self.reader=Reader(self.body,self.headers)
        self.now=NOW
        self.allowed=True
    def tearDown(self):self.tmp.cleanup()
    def clock(self):return self.now
    def guard(self):
        if not self.allowed:raise ValueError('Parent context changed')
    def preview(self):
        report,p=adopt.preview(self.root,self.reader,self.guard,self.clock)
        self.assertTrue(report['ready_for_parent_review']);self.assertIsNotNone(p)
        return p
    def assert_original(self):
        self.assertEqual(c.read(self.root,c.SNAP),self.raw)
        self.assertEqual(c._read(self.root,synopses.REL,limit=16_000_000),self.syn)
    def test_preview_no_writes_apply_verified_checkpoint_and_rollback(self):
        proposal=self.preview();self.assert_original()
        self.assertFalse(c.path(self.root,c.CHECKPOINT).exists())
        self.assertEqual(adopt.apply(self.root,self.reader,self.guard,proposal,self.clock),
                         {'changed':True,'backup_verified':True})
        self.assertEqual(self.reader.calls,2)
        new=c.read_snapshot(self.root)
        self.assertEqual(new['checked']['movie:123'],self.body['checked'][0][1])
        for k in ('approved','blocked','favourites','pending','page','regions'):
            self.assertEqual(new[k],self.local[k])
        self.assertEqual(c._read(self.root,synopses.REL,limit=16_000_000),self.syn)
        self.assertIsNone(st.inspect(self.root)[0])
        cps=list(c.path(self.root,c.CHECKPOINT).glob('*.json'))
        self.assertEqual(len(cps),1)
        payload=json.loads(cps[0].read_bytes())
        self.assertEqual([e['path'] for e in payload['entries']],[c.SNAP])
        self.assertEqual(c.tx.decode(payload['entries'][0]['bytes']),self.raw)
        c.tx.restore(self.root,cps[0],self.guard)
        self.assert_original()
    def test_partial_coverage_and_parent_mismatch_hold(self):
        bad=copy.deepcopy(self.body)
        bad['coverage']['fresh']-=1
        bad['version']=sync.checksum(bad)
        reader=Reader(bad,{**self.headers,'ETag':'"'+bad['version']+'"'})
        with self.assertRaises(m.CloudError):adopt.preview(self.root,reader,self.guard,self.clock)
        self.assert_original()
        # A local parental block which has not been reconciled with cloud
        # must not be overwritten by the import.
        changed=dict(self.local,blocked=['movie:123'],approved=[])
        c.tx.write(c.path(self.root,c.SNAP),m.compact(changed))
        report,p=adopt.preview(self.root,self.reader,self.guard,self.clock)
        self.assertIsNone(p);self.assertFalse(report['ready_for_parent_review'])
        self.assertEqual(c.read_snapshot(self.root),changed)
    def test_new_cloud_revision_requires_new_parent_review(self):
        proposal=self.preview()
        self.reader.body['revision']+=1
        self.reader.body['version']=sync.checksum(self.reader.body)
        self.reader.headers.update({'ETag':'"'+self.reader.body['version']+'"',
                                    'X-Catalogue-Revision':str(self.reader.body['revision'])})
        with self.assertRaisesRegex(m.CloudError,'Cloud evidence changed'):
            adopt.apply(self.root,self.reader,self.guard,proposal,self.clock)
        self.assert_original()
    def test_local_snapshot_or_synopsis_race_no_write(self):
        for rel,raw in ((c.SNAP,m.compact(dict(self.local,page=4))),
                        (synopses.REL,m.compact({}))):
            with self.subTest(rel=rel):
                proposal=self.preview()
                c.tx.write(c.path(self.root,rel),raw)
                with self.assertRaisesRegex(m.CloudError,'Local catalogue or synopsis cache changed'):
                    adopt.apply(self.root,self.reader,self.guard,proposal,self.clock)
                self.assertEqual(c.tx.read(c.path(self.root,rel)),raw)
                c.tx.write(c.path(self.root,rel),self.raw if rel==c.SNAP else self.syn)
    def test_race_during_second_fetch_and_revocation(self):
        proposal=self.preview()
        changed=m.compact(dict(self.local,page=4))
        self.reader.on_read=lambda:c.tx.write(c.path(self.root,c.SNAP),changed)
        with self.assertRaisesRegex(m.CloudError,'Local catalogue or synopsis cache changed'):
            adopt.apply(self.root,self.reader,self.guard,proposal,self.clock)
        self.assertEqual(c.read(self.root,c.SNAP),changed)
        self.reader.on_read=None
        c.tx.write(c.path(self.root,c.SNAP),self.raw)
        proposal=self.preview()
        self.reader.on_read=lambda:setattr(self,'allowed',False)
        with self.assertRaisesRegex(ValueError,'Parent context changed'):
            adopt.apply(self.root,self.reader,self.guard,proposal,self.clock)
        self.assert_original()
    def test_expired_manifest_no_write(self):
        proposal=self.preview();self.now=NOW+301
        with self.assertRaises(m.CloudError):adopt.apply(self.root,self.reader,self.guard,proposal,self.clock)
        self.assert_original()
    def test_same_evidence_no_new_checkpoint(self):
        p=self.preview();adopt.apply(self.root,self.reader,self.guard,p,self.clock)
        p=self.preview()
        self.assertEqual(adopt.apply(self.root,self.reader,self.guard,p,self.clock),
                         {'changed':False,'backup_verified':False})
        self.assertEqual(len(list(c.path(self.root,c.CHECKPOINT).glob('*.json'))),1)
    def test_failed_write_leaves_original_and_recoverable_marker(self):
        p=self.preview()
        writer=c.tx.write
        def fail(path,data):
            if path==c.path(self.root,c.SNAP) and data!=self.raw:raise OSError('synthetic write failure')
            return writer(path,data)
        with patch.object(c.tx,'write',side_effect=fail),self.assertRaises(OSError):
            adopt.apply(self.root,self.reader,self.guard,p,self.clock)
        self.assert_original()
        self.assertEqual(st.inspect(self.root)[0],'unchanged')
        st.resolve(self.root,self.guard)
        self.assertIsNone(st.inspect(self.root)[0])
    def test_conflicting_policy_holds(self):
        c.tx.write(c.path(self.root,c.POLICY),b'{}')
        with self.assertRaisesRegex(m.CloudError,'Conflicting child policy'):
            adopt.preview(self.root,self.reader,self.guard,self.clock)
        self.assert_original()

if __name__=='__main__':unittest.main(verbosity=2)
