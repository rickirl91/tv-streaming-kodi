"""Private rehearsal regressions; no live data or remote requests."""
import copy,json,os,tempfile,time,unittest,zipfile
from pathlib import Path
import full_adoption_rehearsal as f
NOW=1800000000
BASE=Path(os.environ.get('PETFLIX_RECOVERY_ZIP',f.BASE))
FIXTURE=json.loads((f.HERE.parent/'sync-wire-fixture.json').read_text())
WIRE={'status':200,**FIXTURE}

class Rehearsal(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name).resolve()
        src=self.root/'src';src.mkdir()
        self.c,self.syn,self.st,self.sync,self.adopt=f.modules(BASE,src)
        self.local=self.sync.validate(WIRE['body'],NOW,WIRE['headers'])
        self.local['checked']['movie:123']=NOW-200
        self.desc={x['key']:{'title':x['title'],'date':x['date'],'plot':'A matching synopsis'} for x in self.local['items']}
        self.profile=self.root/'profile';self.profile.mkdir()
        self.backup=self.root/'backup.zip'
        self.prefix='userdata/profiles/Ross/'
        with zipfile.ZipFile(self.backup,'w') as z:
            z.writestr(self.prefix+self.c.SNAP,self.c.dump(self.local))
            z.writestr(self.prefix+self.syn.REL,self.c.dump(self.desc))
            z.writestr('userdata/profiles/Ricky/'+self.c.SNAP,b'NOT_ROSS')
            z.writestr(self.prefix+'settings.xml',b'NOT_REQUIRED')
    def tearDown(self):
        self.temp.cleanup()
    def prepare(self):
        f.backup_copy(self.backup,self.profile,self.c,self.syn,self.st)
    def run_rehearsal(self,second):
        return f.rehearsal(self.profile,WIRE,second,self.c,self.syn,self.st,self.sync,self.adopt,clock=lambda:NOW)
    def test_exact_rollback_and_unrelated_files_not_extracted(self):
        self.prepare()
        self.assertEqual(len([x for x in self.profile.rglob('*') if x.is_file()]),2)
        calls=[]
        def again():calls.append(1);return WIRE
        report,status=self.run_rehearsal(again)
        self.assertEqual(calls,[1])
        self.assertTrue(report['ready_for_parent_review'])
        self.assertEqual(status,'ROLLBACK_PASS')
        self.assertEqual(self.c.read_snapshot(self.profile),self.local)
        self.assertEqual(self.syn.checked_cache(self.profile)[0],self.desc)
    def test_changed_revision_and_partial_second_response_hold(self):
        self.prepare()
        changed=copy.deepcopy(WIRE);changed['body']['revision']+=1
        changed['body']['version']=self.sync.checksum(changed['body'])
        changed['headers'].update({'ETag':'"'+changed['body']['version']+'"','X-Catalogue-Revision':str(changed['body']['revision'])})
        for response in (changed,{'status':409}):
            with self.assertRaises((ValueError,RuntimeError)):
                self.run_rehearsal(lambda:response)
            self.assertEqual(self.c.read_snapshot(self.profile),self.local)
    def test_duplicate_or_conflicting_backup_holds(self):
        with zipfile.ZipFile(self.backup,'a') as z:
            z.writestr(self.prefix+self.c.POLICY,b'{}')
        with self.assertRaisesRegex(ValueError,'ROSS_BACKUP_POLICY_OR_RECOVERY_HOLD'):self.prepare()
        self.assertEqual(list(self.profile.rglob('*')),[])
    def test_missing_coverage_holds_before_second_request(self):
        self.prepare()
        changed=copy.deepcopy(self.local);changed['checked']['movie:999']=NOW-200
        self.c.tx.write(self.c.path(self.profile,self.c.SNAP),self.c.dump(changed))
        report,status=self.run_rehearsal(lambda:self.fail('Unexpected second request'))
        self.assertEqual(status,'BACKUP_REVIEW_HOLD')
        self.assertEqual(report['missing_local_assessment'],1)
        self.assertEqual(self.c.read_snapshot(self.profile),changed)
    @unittest.skipUnless(os.environ.get('PETFLIX_FULL_WORKER_SOURCE'),'Local pinned Worker source not supplied')
    def test_actual_worker_complete_and_partial(self):
        worker=Path(os.environ['PETFLIX_FULL_WORKER_SOURCE']).resolve()
        now=int(time.time())
        item=WIRE['body']['items'][0]
        def rows(t):
            return json.dumps([{'success':True,'results':[{'record_type':'meta','revision':7,'observed_at':now},{'record_type':'assessment','key':item['key'],'checked_at':now-100,'item_json':json.dumps(item)},{'record_type':'assessment','key':'tv:999','checked_at':t,'item_json':None}]}]).encode()
        partial=f.wire(worker,'--fixture',rows(1));self.assertEqual(partial['status'],409)
        self.assertEqual(partial['body']['coverage'],{'total':2,'reassessed':1,'fresh':1})
        full=f.wire(worker,'--fixture',rows(now-100));self.assertEqual(full['status'],200)
        result=self.sync.validate(full['body'],now,full['headers'])
        self.assertEqual(len(result['checked']),2)
if __name__=='__main__':unittest.main(verbosity=2)
