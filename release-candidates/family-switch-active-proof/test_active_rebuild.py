import unittest
from unittest.mock import Mock
import active_rebuild as ar
class Tests(unittest.TestCase):
    def fixture(self,*,profile='Ross',skinuser='',sv_version='2.3.21',enabled=True,master=False,playing=False,home=True,locks=True):
        calls=[]
        def rpc(method,params=None):
            calls.append((method,params))
            if method=='Profiles.GetCurrentProfile':return {'label':profile}
            if method=='GUI.GetProperties':return {'skin':{'id':ar.SKIN},'currentwindow':{'id':10000 if home else 10004}}
            if method=='Addons.GetAddonDetails':
                return {'addon':{'version':sv_version if params['addonid']==ar.SV else '3.7.3','enabled':enabled if params['addonid']==ar.SV else True}}
            if method=='XBMC.GetInfoBooleans':return dict(zip(ar.BOOLS,[locks,True,master,playing]))
            if method=='XBMC.GetInfoLabels':return dict(zip(ar.LABELS,[profile,skinuser]))
            if method=='Addons.ExecuteAddon':return 'OK'
            raise AssertionError(method)
        return rpc,calls
    def test_exact_dispatch(self):
        rpc,calls=self.fixture();out=[];ar.run(rpc,True,out.append)
        self.assertEqual(calls[-1],('Addons.ExecuteAddon',ar.REBUILD))
        self.assertEqual(sum(m=='Addons.ExecuteAddon' for m,_ in calls),1)
        self.assertIn('completion not proven',' '.join(out))
    def test_read_only(self):
        rpc,calls=self.fixture();ar.run(rpc,False,lambda _:None)
        self.assertFalse(any(m=='Addons.ExecuteAddon' for m,_ in calls))
    def test_fail_closed_cases(self):
        for kwargs in ({'profile':'Cricky'},{'skinuser':'private'},{'sv_version':'2.3.23'},{'enabled':False},{'master':True},{'playing':True},{'home':False},{'locks':False}):
            with self.subTest(kwargs=kwargs):
                rpc,calls=self.fixture(**kwargs)
                with self.assertRaises(ar.Refusal):ar.run(rpc,True,lambda _:None)
                self.assertFalse(any(m=='Addons.ExecuteAddon' for m,_ in calls))
    def test_no_skinuser_leak(self):
        rpc,calls=self.fixture(skinuser='secret-fixture');out=[];ar.run(rpc,False,out.append)
        self.assertNotIn('secret-fixture',' '.join(out));self.assertIn('PRESENT',' '.join(out))
    def test_changed_profile_prevents_dispatch(self):
        old,calls=self.fixture();new,_=self.fixture(profile='Cricky')
        n=0
        def rpc(method,params=None):
            nonlocal n
            if method=='Profiles.GetCurrentProfile':n+=1
            return (old if n==1 else new)(method,params)
        with self.assertRaisesRegex(ar.Refusal,'state changed'):ar.run(rpc,True,lambda _:None)
        self.assertTrue(all(m!='Addons.ExecuteAddon' for m,_ in calls))
    def test_endpoint_lan_only(self):
        self.assertEqual(ar.endpoint('192.168.0.32',8081),'http://192.168.0.32:8081/jsonrpc')
        for host in ('8.8.8.8','example.com','127.0.0.1','192.168.0.32@evil.com'):
            with self.assertRaises(ar.Refusal):ar.endpoint(host,8081)
    def test_bool_strict_and_redirect(self):
        self.assertTrue(ar.boolvalue('true'));self.assertFalse(ar.boolvalue(False))
        with self.assertRaises(ar.Refusal):ar.boolvalue(None)
        with self.assertRaises(ar.Refusal):ar.NoRedirect().redirect_request(None,None,None,None,None)
if __name__=='__main__':unittest.main(verbosity=2)
