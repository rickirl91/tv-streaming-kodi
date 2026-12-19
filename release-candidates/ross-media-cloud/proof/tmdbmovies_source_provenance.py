"""One-use independent asset/stream identity gate; no playback dispatch.

A real approved verifier must supply the binding through an independently
authenticated, reviewed channel. A scraper record's title/IMDb/TMDb fields
and a provider label are NOT that proof. No such verifier is configured for
the installed providers. Tests inject synthetic evidence only.
"""
import argparse
import ast
from dataclasses import dataclass
import hashlib
import re
import secrets
import time
from urllib.parse import urlsplit
import zipfile

import tmdbmovies_identity_lock as identity
import tmdbmovies_exact_backend as exact
import tmdbmovies_source_chain as chain
import tmdbmovies_worker_execution as worker
from tmdbmovies_adult_playback import FIXTURES, load

MAX_TTL=15.0
ID=re.compile(r'[A-Za-z0-9._:-]{1,128}\Z')
HOST=re.compile(r'[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?\Z')
FORBIDDEN_TRANSPORT=frozenset(('headers','cookies','http_headers','inputstream','properties',
                               'drm','authorization','cookie','proxy','referer','user_agent'))
FIELD_LABELS=frozenset(('streams','stream','url','link','path','file','fileIdx','file_id',
                        'source_id','stream_id','asset_id','id','videoId','imdb','imdb_id','imdbId',
                        'tmdb','tmdb_id','tmdbId','season','season_number','episode','episode_number',
                        'episode_id','infoHash','behaviorHints','filename','title','name','description',
                        'headers','requestHeaders','proxyHeaders','externalUrl','type','provider_id'))


@dataclass(frozen=True)
class Binding:
    """Trusted verifier's fresh response, never copied from a raw record."""
    nonce:str
    provider:str
    asset_id:str
    source_sha256:str
    kind:str
    tmdb_id:int
    imdb_id:str
    season:int|None
    episode:int|None


class SourceGate:
    def __init__(self,guard,provider,hosts,verifier,clock=time.monotonic):
        identity.need(isinstance(guard,identity.RequestLock)
                      and type(provider) is str and ID.fullmatch(provider)
                      and type(hosts) is frozenset and bool(hosts)
                      and all(type(h) is str and HOST.fullmatch(h) for h in hosts)
                      and callable(clock),'INVALID_SOURCE_GATE_CONFIG')
        self.guard=guard
        self.provider=provider
        self.hosts=hosts
        # A missing independent verifier deliberately fails closed. It must
        # not be constructed from the scraper response itself.
        self.verifier=verifier
        self.clock=clock
        self.closed=False

    def inspect(self,record):
        identity.need(not self.closed,'SOURCE_GATE_ALREADY_USED')
        self.closed=True
        self.guard._guard()
        identity.need(type(record) is dict and type(record.get('provider_id')) is str
                      and record.get('provider_id')==self.provider,
                      'SOURCE_PROVIDER_MISMATCH')
        identity.need(not (set(record)&FORBIDDEN_TRANSPORT),'SOURCE_TRANSPORT_UNREVIEWED')
        asset=record.get('asset_id')
        identity.need(type(asset) is str and ID.fullmatch(asset),'STABLE_ASSET_ID_MISSING')
        url=record.get('url')
        identity.need(type(url) is str and 0<len(url)<=8192 and
                      not any(ord(c)<=32 or ord(c)>=127 or c in '|\\' for c in url),
                      'SOURCE_URI_INVALID')
        try:
            u=urlsplit(url)
            ok=(u.scheme=='https' and u.hostname in self.hosts and u.port in (None,443)
                and u.username is None and u.password is None and not u.fragment
                and bool(u.path) and u.netloc.lower() in (u.hostname,u.hostname+':443'))
        except (TypeError,ValueError):ok=False
        identity.need(ok,'SOURCE_TRANSPORT_UNREVIEWED')
        # The raw URL is never returned, persisted or sent to the verifier.
        # Binding to its exact digest prevents swapping the selected source.
        digest=hashlib.sha256(url.encode('utf-8')).hexdigest()
        identity.need(callable(self.verifier),'INDEPENDENT_VERIFIER_UNAVAILABLE')
        nonce=secrets.token_hex(16)
        try:start=self.clock()
        except Exception:raise identity.Hold('SOURCE_CLOCK_UNAVAILABLE') from None
        try:evidence=self.verifier(self.provider,asset,digest,nonce)
        except Exception:raise identity.Hold('INDEPENDENT_VERIFICATION_UNAVAILABLE') from None
        self.guard._guard()
        try:end=self.clock()
        except Exception:raise identity.Hold('SOURCE_CLOCK_UNAVAILABLE') from None
        identity.need(type(start) in (int,float) and type(end) in (int,float)
                      and start<=end<=start+MAX_TTL,'SOURCE_VERIFICATION_EXPIRED')
        identity.need(type(evidence) is Binding and evidence.nonce==nonce
                      and evidence.provider==self.provider and evidence.asset_id==asset
                      and type(evidence.source_sha256) is str
                      and re.fullmatch(r'[a-f0-9]{64}',evidence.source_sha256)
                      and secrets.compare_digest(evidence.source_sha256,digest),
                      'INDEPENDENT_SOURCE_BINDING_MISMATCH')
        expected=self.guard._identity
        identity.need(evidence.kind==expected['kind'] and type(evidence.tmdb_id) is int
                      and type(evidence.imdb_id) is str
                      and (type(evidence.season) is int if expected['kind']=='episode'
                           else evidence.season is None)
                      and (type(evidence.episode) is int if expected['kind']=='episode'
                           else evidence.episode is None),'INDEPENDENT_MEDIA_IDENTITY_MISMATCH')
        for field in ('tmdb_id','imdb_id','season','episode'):
            self.guard.check(field,getattr(evidence,field))
        self.guard._guard()
        # This is identity evidence only, not a live playback grant.
        return {'independent_identity_match':True,'playback_authorized':False}


def field_reads(node):
    """Fixed safe field names only, never raw values or dynamic expressions."""
    labels=set()
    for n in ast.walk(node):
        k=None
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='get' and n.args:
            k=n.args[0]
        elif isinstance(n,ast.Subscript):
            k=n.slice
        if isinstance(k,ast.Constant) and type(k.value) is str and k.value in FIELD_LABELS:
            labels.add(k.value)
    return labels


def output_fields(node):
    if not isinstance(node,ast.Dict):return {}
    return {k.value:v for k,v in zip(node.keys,node.values)
            if isinstance(k,ast.Constant) and type(k.value) is str and k.value in FIELD_LABELS}


def provider_rows(fn,limit=60):
    """Bounded response-path evidence, not proof of data flow or identity."""
    rows=[]
    for n in chain.local_nodes(fn):
        if isinstance(n, ast.Dict):
            fields=output_fields(n)
            if fields and set(fields)&{'url','link','path','infoHash','file','asset_id','stream_id'}:
                # show only safe output keys and redacted RHS expressions
                details=', '.join(k+'='+chain.render(v,100) for k,v in sorted(fields.items()))
                rows.append((0,n.lineno,'record fields: '+details))
        if isinstance(n,(ast.Assign,ast.AnnAssign)):
            targets=n.targets if isinstance(n,ast.Assign) else [n.target]
            if any(isinstance(t,ast.Subscript) and isinstance(t.slice,ast.Constant)
                   and type(t.slice.value) is str and t.slice.value in FIELD_LABELS for t in targets):
                rows.append((0,n.lineno,'record update: '+chain.render(n,220)))
            labels=field_reads(n)
            if labels:
                rows.append((1,n.lineno,'response-shaped reads ['+', '.join(sorted(labels))+']: '+chain.render(n,240)))
        if isinstance(n,ast.Return):
            rows.append((0,n.lineno,'return: '+(chain.render(n.value,240) if n.value else 'none')))
        if isinstance(n,ast.Call):
            label=chain.dotted(n.func) or ''
            if label.endswith(('.append','.extend','.json')) or any(x in label.lower() for x in ('request','stream','parse','fetch')):
                rows.append((2,n.lineno,'call: '+chain.render(n,220)))
    chosen=sorted(set(rows))[:limit]
    return sorted(chosen,key=lambda r:(r[1],r[0],r[2]))


def report_provider_paths(index,plans):
    for plan in plans:
        print('Provider response path: '+plan.function)
        found=index.functions(worker.SCRAPER,plan.function)
        if len(found)!=1:
            print('  HOLD: local definition not unique');continue
        queue=[(worker.SCRAPER,found[0],0)];seen=set()
        while queue and len(seen)<4:
            path,fn,depth=queue.pop(0)
            key=(path,fn.lineno,fn.name)
            if key in seen:continue
            seen.add(key)
            print(f'  {path} L{fn.lineno} {chain.signature(fn)}')
            for _,line,row in provider_rows(fn,40 if depth==0 else 12):print(f'    L{line} {row}')
            if depth>=1:continue
            for n in chain.local_nodes(fn):
                if not isinstance(n,ast.Call):continue
                name=chain.dotted(n.func) or ''
                if not any(t in name.lower() for t in ('stream','parse','fetch','request','resolve','normalize')):
                    continue
                targets=index.resolve(path,fn,n)
                if len(targets)==1:
                    other,f=targets[0]
                    if (other,f.lineno,f.name) not in seen:queue.append((other,f,depth+1))
        print('  Static field shapes only; no trusted response binding established.')


def synthetic_binding(kind,provider,asset,digest,nonce):
    f=FIXTURES[kind]
    return Binding(nonce,provider,asset,digest,kind,f['tmdb'],f['imdb'],f.get('season'),f.get('episode'))


def fixture_checks(route,kind):
    from dataclasses import replace
    cases=('opaque','unconfigured','eligible','echo_only','wrong_title','wrong_episode',
           'wrong_asset','swapped_source','wrong_provider','replayed','expired','revoked',
           'non_https','foreign_host','header_injection')
    for scenario in cases:
        active=[True];ticks=[0.0]
        g=identity.RequestLock(route,FIXTURES[kind],kind,lambda:active[0])
        calls=[]
        def independent(provider,asset,digest,nonce):
            calls.append(True)
            e=synthetic_binding(kind,provider,asset,digest,nonce)
            if scenario=='echo_only':return {'tmdb_id':FIXTURES[kind]['tmdb']}
            if scenario=='wrong_title':return replace(e,tmdb_id=e.tmdb_id+1)
            if scenario=='wrong_episode':return replace(e,episode=2)
            if scenario=='wrong_asset':return replace(e,asset_id='other')
            if scenario=='swapped_source':return replace(e,source_sha256='0'*64)
            if scenario=='wrong_provider':return replace(e,provider='other')
            if scenario=='replayed':return replace(e,nonce='old')
            if scenario=='expired':ticks[0]=16.0
            if scenario=='revoked':active[0]=False
            return e
        candidate={'provider_id':'fixture','asset_id':'asset-1','url':'https://example.invalid/fixture',
                   'tmdb_id':FIXTURES[kind]['tmdb'],'imdb_id':FIXTURES[kind]['imdb']}
        if scenario=='opaque':candidate.pop('asset_id')
        if scenario=='non_https':candidate['url']='http://example.invalid/fixture'
        if scenario=='foreign_host':candidate['url']='https://other.invalid/fixture'
        if scenario=='header_injection':candidate['headers']={'Authorization':'synthetic'}
        gate=SourceGate(g,'fixture',frozenset({'example.invalid'}),
                        None if scenario=='unconfigured' else independent,clock=lambda:ticks[0])
        try:report=gate.inspect(candidate)
        except identity.Hold:identity.need(scenario!='eligible','SOURCE_FIXTURE_INCORRECTLY_HELD')
        else:
            identity.need(scenario=='eligible' and report=={'independent_identity_match':True,
                          'playback_authorized':False},'UNVERIFIED_SOURCE_ACCEPTED')
        identity.need(len(calls)==(0 if scenario in ('opaque','unconfigured','non_https',
                                                    'foreign_host','header_injection') else 1),
                      'SOURCE_VERIFIER_CALL_UNEXPECTED')
        try:gate.inspect(candidate)
        except identity.Hold:pass
        else:raise identity.Hold('SOURCE_GATE_REPLAY_ACCEPTED')
    return len(cases)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backup',required=True)
    arg=parser.parse_args()
    print('PETFLIX independent source-identity gate')
    try:
        with zipfile.ZipFile(arg.backup) as z:
            fn=identity.actual_source(z)
            index,backend=exact.exact_source(z,fn)
            plans,held=exact.provider_plans(backend)
            print(f'Exact installed provider templates: {len(plans)}; excluded: {held}')
            report_provider_paths(index,plans)
            routes=load(z)
            identity.need(set(routes)==set(FIXTURES),'SAVED_REQUEST_ROUTES_UNAVAILABLE')
            cases=sum(fixture_checks(routes[k],k) for k in ('movie','episode'))
            print(f'PASS: {cases}/{cases} independent-source binding fixture controls')
    except identity.Hold as exc:
        print('HOLD: '+str(exc));return 1
    except Exception:
        print('HOLD: source-binding proof unavailable; no sensitive details exposed');return 1
    print('Actual source verifier: NOT CONFIGURED. Both existing providers remain held.')
    print('No provider call, source URI output, live playback grant or Kodi configuration changed.')
    return 0

if __name__=='__main__':raise SystemExit(main())
