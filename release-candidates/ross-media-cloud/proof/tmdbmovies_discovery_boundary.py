"""Private, compile-only adaptation stopping at the raw source-scan handoff.

Only synthetic code is executed by this proof. Real add-on dependencies,
provider authentication, network calls and side effects are not isolated yet.
No real source is resolved, returned, saved or played. A scan result does not
prove that its media matches the requested TMDb identity.
"""
import argparse
import ast
import copy
import zipfile
from dataclasses import dataclass

import tmdbmovies_identity_lock as identity
from tmdbmovies_source_chain import dotted, render

BOUNDARY = '_petflix_discovery_boundary'
SAFE_FIELDS = frozenset(('provider_id','tmdb_id','imdb_id','season','episode',
                         'episode_id','asset_id','file_id','stream_id','source_id'))
MAX_RECORDS = 1000


class DiscoveryBoundary:
    """One-use shape-only capture; never returns a source, URI, or credential."""
    def __init__(self, lock):
        identity.need(isinstance(lock, identity.RequestLock), 'INVALID_REQUEST_LOCK')
        self._lock = lock
        self._closed = False

    def _active(self):
        identity.need(not self._closed, 'DISCOVERY_CLOSED')
        self._lock._guard()

    def miss(self):
        self._active()
        return None

    def unavailable(self):
        self._closed = True
        raise identity.Hold('DISCOVERY_UNAVAILABLE')

    def capture(self, records, was_canceled):
        try:
            self._active()
            identity.need(was_canceled is False, 'SCAN_CANCELED_OR_UNKNOWN')
            identity.need(type(records) in (list, tuple) and 0 < len(records) <= MAX_RECORDS,
                          'SOURCE_LIST_UNAVAILABLE_OR_OVERSIZED')
            counts = dict.fromkeys(sorted(SAFE_FIELDS), 0)
            for record in records:
                identity.need(type(record) is dict, 'UNREVIEWED_SOURCE_RECORD')
                for field in counts:
                    # Only field presence. Never expose a value or claim that a
                    # request-derived metadata field attests provider identity.
                    counts[field] += int(field in record)
            self._lock._guard()
            return {'records': len(records), 'field_presence': counts,
                    'provider_identity_proven': False, 'playback_authorized': False}
        finally:
            self._closed = True


@dataclass(frozen=True)
class Anchors:
    pack: int = 5394
    cache: int = 5404
    extraction: int = 5582
    capture: int = 5583


def call(method, *args):
    return ast.Call(func=ast.Attribute(value=ast.Name(id=BOUNDARY, ctx=ast.Load()),
                                       attr=method, ctx=ast.Load()),
                    args=list(args), keywords=[])


def name(n, value):
    return isinstance(n, ast.Name) and n.id == value


def exact_assignment(n, targets):
    return (isinstance(n, ast.Assign) and len(n.targets) == 1
            and ((len(targets) == 1 and name(n.targets[0], targets[0]))
                 or (isinstance(n.targets[0], (ast.Tuple, ast.List))
                     and len(n.targets[0].elts) == len(targets)
                     and all(name(x, y) for x, y in zip(n.targets[0].elts, targets)))))


def unique(nodes, line, predicate, reason):
    found = [n for n in nodes if getattr(n, 'lineno', None) == line and predicate(n)]
    identity.need(len(found) == 1, reason)
    return found[0]


def truncate(container, target, replacement):
    """Keep the prefix along the exact statement path. No later sibling
    selection, cache-write or dispatch statements remain executable.
    Reject loops, context managers and finally blocks enclosing the cutoff.
    """
    for index, statement in enumerate(container):
        if statement is target:
            container[index:] = [statement, replacement]
            return True
        if not any(n is target for n in ast.walk(statement)):
            continue
        if isinstance(statement, ast.If):
            groups = (statement.body, statement.orelse)
        elif isinstance(statement, ast.Try) and not statement.finalbody:
            groups = (statement.body, statement.orelse,
                      *(h.body for h in statement.handlers))
        else:
            raise identity.Hold('UNREVIEWED_CAPTURE_CONTROL_FLOW')
        for group in groups:
            if truncate(group, target, replacement):
                container[index+1:] = []
                return True
        raise identity.Hold('CAPTURE_PATH_UNAVAILABLE')
    return False


class PrefixRewrite(ast.NodeTransformer):
    def __init__(self, replacements):
        self.replacements = replacements
        self.misses = set()
        self.denied_dispatch = 0

    def visit_FunctionDef(self, node):
        return node
    visit_AsyncFunctionDef = visit_FunctionDef
    visit_ClassDef = visit_FunctionDef
    visit_Lambda = visit_FunctionDef

    def visit_Return(self, node):
        # Original early returns may represent cache, stale data or other
        # exits. Only the single new capture return is allowed.
        if (isinstance(node.value, ast.Call)
                and dotted(node.value.func) == BOUNDARY + '.capture'):
            return node
        return ast.copy_location(ast.Expr(value=call('unavailable')), node)

    def visit_Call(self, node):
        if id(node) in self.replacements:
            self.misses.add(self.replacements[id(node)])
            return ast.copy_location(call('miss'), node)
        if dotted(node.func) == 'xbmcplugin.setResolvedUrl':
            identity.need(len(node.args) >= 2 and isinstance(node.args[1], ast.Constant)
                          and node.args[1].value is False, 'UNREVIEWED_NATIVE_DISPATCH')
            self.denied_dispatch += 1
            return ast.copy_location(call('unavailable'), node)
        return self.generic_visit(node)


def adapt(original, flag, anchors=Anchors(), override_anchors=()):
    """Build and compile a private discovery function. Never execute real code."""
    identity.need(not any((isinstance(n, ast.Name) and n.id == BOUNDARY)
                         or (isinstance(n, ast.arg) and n.arg == BOUNDARY)
                         for n in ast.walk(original)), 'BOUNDARY_NAME_COLLISION')
    module, wrapped = identity.clone(original, flag, override_anchors)
    fn = module.body[0]
    fn.name = 'list_sources_discovery'
    fn.args.args.append(ast.arg(arg=BOUNDARY))
    nodes = list(identity.scope_nodes(fn))
    pack = unique(nodes, anchors.pack, lambda n: isinstance(n, ast.Call)
                  and dotted(n.func) == '_continue_pack_source', 'PACK_ANCHOR_UNAVAILABLE')
    cache = unique(nodes, anchors.cache, lambda n: isinstance(n, ast.Call)
                   and dotted(n.func) == 'cache_db.get_source_cache', 'CACHE_ANCHOR_UNAVAILABLE')
    extraction = unique(nodes, anchors.extraction, lambda n: exact_assignment(n, ['result'])
                        and isinstance(n.value, ast.Call)
                        and dotted(n.value.func) == 'scan_result.get', 'SCAN_EXTRACTION_UNAVAILABLE')
    target = unique(nodes, anchors.capture,
                    lambda n: exact_assignment(n, ['new_streams','new_error','new_empty','was_canceled'])
                    and name(n.value, 'result'), 'SCAN_HANDOFF_UNAVAILABLE')
    identity.need(extraction.lineno < target.lineno and pack.lineno < target.lineno
                  and cache.lineno < target.lineno, 'UNREVIEWED_SCAN_ORDER')
    # The reviewed raw handoff must be immediately after the extraction in
    # precisely the same statement list, not in an unrelated branch.
    adjacent = any(isinstance(v, list) and any(a is extraction and b is target
                   for a, b in zip(v, v[1:]))
                   for node in ast.walk(fn) for _,v in ast.iter_fields(node))
    identity.need(adjacent, 'UNREVIEWED_SCAN_HANDOFF_ORDER')
    ret = ast.copy_location(ast.Return(value=call('capture',
                            ast.Name(id='new_streams', ctx=ast.Load()),
                            ast.Name(id='was_canceled', ctx=ast.Load()))), target)
    identity.need(truncate(fn.body, target, ret), 'SCAN_CUTOFF_UNAVAILABLE')
    rw = PrefixRewrite({id(pack): 'pack', id(cache): 'source_cache'})
    fn.body = [rw.visit(n) for n in fn.body]
    identity.need(rw.misses == {'pack','source_cache'}, 'SOURCE_CACHE_BOUNDARY_UNAVAILABLE')
    # Other branch paths must not fall through to a successful return.
    fn.body.append(ast.Expr(value=call('unavailable')))
    # Audit retained direct call sites, even nested definitions. This does
    # not attest indirect callbacks or dependency side effects.
    forbidden = {'setResolvedUrl','play','play_stream','play_selected_stream','ResultsWindow',
                 '_pick_autoplay_index','_pick_binge_index','_resolve_selected_index',
                 'set_source_cache','get_source_cache','_continue_pack_source'}
    calls = [n for n in ast.walk(fn) if isinstance(n, ast.Call)]
    residual = [n for n in calls if
                (n.func.attr if isinstance(n.func, ast.Attribute) else
                 n.func.id if isinstance(n.func, ast.Name) else '') in forbidden]
    identity.need(not residual, 'UNREVIEWED_DIRECT_CALL'+
                  ((' at L'+str(residual[0].lineno)) if residual else ''))
    # A nested scanner or progress callback has its own return scope. Its
    # local return cannot return from list_sources_discovery. Keep nested
    # bodies in the forbidden-dispatch audit above, but verify the *outer*
    # function's single capture return rather than counting helper returns.
    outer_returns = [n for n in identity.scope_nodes(fn) if isinstance(n, ast.Return)]
    identity.need(len(outer_returns) == 1 and isinstance(outer_returns[0].value, ast.Call)
                  and dotted(outer_returns[0].value.func) == BOUNDARY + '.capture',
                  'UNREVIEWED_RETURN_PATH')
    nested_returns = sum(isinstance(n, ast.Return) for n in ast.walk(fn)) - len(outer_returns)
    identity.need(not any(isinstance(n, (ast.Yield, ast.YieldFrom)) for n in ast.walk(fn)),
                  'UNREVIEWED_GENERATOR')
    module = ast.fix_missing_locations(module)
    compile(module, '<PETFLIX private discovery preview>', 'exec')
    return module, {'guarded_assignments': len(wrapped),
                    'denied_negative_dispatch_sites': rw.denied_dispatch,
                    'cache_pack_misses': len(rw.misses),
                    'nested_helper_returns': nested_returns}


def scan_evidence(fn):
    """Show only bounded, redacted acquisition wiring, not private literals."""
    rows = []
    for node in identity.scope_nodes(fn):
        if not (5404 < getattr(node, 'lineno', 0) <= 5583):
            continue
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = {n.id for t in targets for n in ast.walk(t)
                     if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
            if names & {'scan_result','scan_thread','scanner','scan_worker','scraper',
                        'source_thread','source_result','result','new_streams'}:
                rows.append((node.lineno, render(node)))
        if isinstance(node, ast.Call):
            label = dotted(node.func) or ''
            if any(s in label.lower() for s in ('scan','scrap','thread','provider','get_sources')):
                rows.append((node.lineno, render(node)))
    return sorted(set(rows))[:30]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backup', required=True)
    arg = parser.parse_args()
    print('PETFLIX private TMDb Movies source-discovery boundary')
    try:
        with zipfile.ZipFile(arg.backup) as z:
            fn = identity.actual_source(z)
        flag = identity.resolver_flag(fn)
        identity.need(flag is not None, 'RESOLVER_FLAG_UNAVAILABLE')
        print('Exact player.py fingerprint: matches reviewed 1.1.382')
        print('Bounded source-acquisition evidence (redacted):')
        for line, row in scan_evidence(fn):
            print(f'  L{line}: {row}')
        _, proof = adapt(fn, flag, override_anchors=((5220,5223,5224),(5231,5240)))
        print('PASS: private capture-only clone compiled against actual source')
        print('  Identity assignments guarded: '+str(proof['guarded_assignments']))
        print('  Reviewed pack/cache lookup calls replaced by in-memory misses: '+str(proof['cache_pack_misses']))
        print('  Direct negative native dispatch calls replaced by denial: '+str(proof['denied_negative_dispatch_sites']))
        print('  Local helper returns (not outer playback exits): '+str(proof['nested_helper_returns']))
        print('  Raw scan source handoff: L5583; later selection code excluded')
        print('  Never returns actual source records or URLs; shape only')
    except identity.Hold as exc:
        print('HOLD: '+str(exc));return 1
    except Exception:
        print('HOLD: boundary unavailable; no sensitive details exposed.');return 1
    print('Compile only. Actual provider scan, cache contracts, dependency isolation and source identity NOT proven.')
    print('No Kodi installation, child permission, provider request or live configuration changed.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
