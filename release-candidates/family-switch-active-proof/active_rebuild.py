#!/usr/bin/env python3
"""Parent-operated, authenticated LAN proof of the existing Skin Variables rebuild.
No Kodi addon install, PIN changes, menu edits, source URL or credentials logged.
"""
import argparse
import getpass
import ipaddress
import json
import urllib.error
import urllib.request

SV='script.skinvariables'
SKIN='skin.arctic.fuse.3'
TARGET='Ross'
BOOLS=['System.HasLocks','System.HasLoginScreen','System.IsMaster','Player.Playing']
LABELS=['System.ProfileName','Skin.String(SkinVariables.SkinUser)']
REBUILD={'addonid':SV,'params':['action=buildtemplate','force','background=false'],'wait':False}
MAX_RESPONSE=262144

class Refusal(Exception):pass

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise Refusal('Unexpected HTTP redirect; no further requests.')

def endpoint(host,port):
    try:
        addr=ipaddress.IPv4Address(host)
        if not any(addr in ipaddress.IPv4Network(network) for network in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')) or not 1<=port<=65535:
            raise ValueError()
    except Exception:raise Refusal('Use a trusted private IPv4 LAN endpoint.') from None
    return f'http://{addr}:{port}/jsonrpc'

class RPC:
    def __init__(self,url,user,password):
        self.url=url;self.counter=0
        mgr=urllib.request.HTTPPasswordMgrWithDefaultRealm()
        mgr.add_password(None,url,user,password)
        self.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),
            urllib.request.HTTPBasicAuthHandler(mgr),urllib.request.HTTPDigestAuthHandler(mgr))
    def __call__(self,method,params=None):
        self.counter+=1
        data={'jsonrpc':'2.0','id':self.counter,'method':method}
        if params is not None:data['params']=params
        request=urllib.request.Request(self.url,data=json.dumps(data).encode(),headers={'Content-Type':'application/json','Accept':'application/json'},method='POST')
        try:
            with self.opener.open(request,timeout=12) as response:
                raw=response.read(MAX_RESPONSE+1)
            if len(raw)>MAX_RESPONSE:raise Refusal('Oversized Kodi response.')
            result=json.loads(raw)
        except urllib.error.HTTPError as error:
            if error.code in (401,403):raise Refusal('Kodi authentication rejected. Check local credentials.') from None
            raise Refusal('Kodi HTTP request failed; no automatic retry.') from None
        except Refusal:raise
        except Exception:raise Refusal('Kodi transport or response failed; no automatic retry.') from None
        if not isinstance(result,dict) or result.get('id')!=self.counter or 'error' in result or 'result' not in result:
            raise Refusal('Kodi JSON-RPC method unavailable or rejected: '+method)
        return result['result']

def boolvalue(v):
    if type(v) is bool:return v
    if isinstance(v,str) and v.casefold() in ('true','false'):return v.casefold()=='true'
    raise Refusal('Native boolean state unavailable.')

def inspect(rpc):
    profile=rpc('Profiles.GetCurrentProfile')
    gui=rpc('GUI.GetProperties',{'properties':['skin','currentwindow']})
    sv=rpc('Addons.GetAddonDetails',{'addonid':SV,'properties':['version','enabled']})['addon']
    skin=rpc('Addons.GetAddonDetails',{'addonid':SKIN,'properties':['version','enabled']})['addon']
    booleans=rpc('XBMC.GetInfoBooleans',{'booleans':BOOLS})
    labels=rpc('XBMC.GetInfoLabels',{'labels':LABELS})
    if not isinstance(labels.get(LABELS[1]),str):raise Refusal('Skin user context unavailable.')
    return {'ross':profile.get('label')==TARGET and labels.get(LABELS[0])==TARGET,
            'home':gui.get('currentwindow',{}).get('id')==10000,
            'skin':gui.get('skin',{}).get('id')==SKIN and skin.get('enabled') is True and skin.get('version')=='3.7.3',
            'sv':sv.get('enabled') is True and sv.get('version')=='2.3.21',
            'alt_skin_user':bool(labels[LABELS[1]]),
            'locked':boolvalue(booleans.get(BOOLS[0])) and boolvalue(booleans.get(BOOLS[1])) and not boolvalue(booleans.get(BOOLS[2])),
            'idle':not boolvalue(booleans.get(BOOLS[3]))}

def require(state):
    if not state['ross']:raise Refusal('Active native Ross profile required.')
    if not state['home']:raise Refusal('Return to Ross Home before rebuilding.')
    if not state['skin']:raise Refusal('Reviewed active Arctic Fuse 3.7.3 required.')
    if not state['sv']:raise Refusal('Skin Variables 2.3.21 must be enabled in Ross.')
    if state['alt_skin_user']:raise Refusal('Alternate Skin Variables skin-user selected; inspect the actual saved menu namespace first.')
    if not state['locked']:raise Refusal('Native locks enabled and master mode locked required.')
    if not state['idle']:raise Refusal('Stop playback first.')

def run(rpc,rebuild,emit=print):
    state=inspect(rpc)
    for label,key in [('Native Ross active','ross'),('Home','home'),('Reviewed AF3 active','skin'),('Reviewed Skin Variables enabled','sv'),('Native locks active / master mode locked','locked'),('No playback','idle')]:
        emit(label+': '+('PASS' if state[key] else 'REVIEW'))
    emit('Alternate skin-user: '+('PRESENT — REVIEW' if state['alt_skin_user'] else 'none'))
    if not rebuild:
        emit('Read-only. No settings or menus changed.')
        return
    require(state)
    # Check profile, home, lock state and all startup requirements again immediately before dispatch.
    if inspect(rpc)!=state:raise Refusal('Kodi state changed since preflight.')
    result=rpc('Addons.ExecuteAddon',REBUILD)
    if result!='OK':raise Refusal('Rebuild dispatch not acknowledged; inspect Xbox before retry.')
    emit('REBUILD REQUEST ACCEPTED (completion not proven).')
    emit('Wait for the foreground build and skin reload, then test Ross Power > Switch User again.')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host',default='192.168.0.32')
    parser.add_argument('--port',type=int,default=8081)
    parser.add_argument('--rebuild',action='store_true',help='Explicitly request the reviewed existing generator while Ross Home is active.')
    args=parser.parse_args()
    try:
        url=endpoint(args.host,args.port)
        print('Trusted home LAN only. Credentials are used locally and not saved.')
        user=input('Kodi HTTP username: ')
        password=getpass.getpass('Kodi HTTP password: ')
        if not user or not password:raise Refusal('Kodi credentials required.')
        run(RPC(url,user,password),args.rebuild)
    except Refusal as error:
        print('STOP: '+str(error));return 1
    except (KeyboardInterrupt,EOFError):
        print('Cancelled.');return 1
    except Exception:
        print('STOP: Unverified Kodi response. Do not retry automatically.');return 1
    return 0
if __name__=='__main__':raise SystemExit(main())
