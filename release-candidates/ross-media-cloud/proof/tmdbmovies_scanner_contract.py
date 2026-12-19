"""Private compile-only scanner dependency factory.

Extracts the exact nested scanner used by the reviewed thread. Builds a
standalone factory whose named dependencies are explicitly bound, rather than
inheriting the parent add-on module or closure. No actual backup code is
executed. All injected dependencies still require isolation, identity and
side-effect review before real provider requests or playback.
"""
import argparse
import ast
import copy
import dis
import types
import zipfile

import tmdbmovies_identity_lock as identity
import tmdbmovies_discovery_boundary as discovery
import tmdbmovies_source_chain as chain

PLAYER = 'resources/lib/playback/player.py'
MAX_DEPENDENCIES = 128
MAX_ROWS = 120


def code_tree(code):
    yield code
    for value in code.co_consts:
        if isinstance(value, types.CodeType):
            yield from code_tree(value)


def instructions(code):
    return [i for c in code_tree(code) for i in dis.get_instructions(c)]


def scanner(original, thread_line=5552):
    """Bind the exact reviewed Thread target, not a same-named fallback."""
    nodes = list(identity.scope_nodes(original))
    launch = [n for n in nodes if isinstance(n, ast.Call)
              and n.lineno == thread_line
              and chain.dotted(n.func) == 'threading.Thread']
    identity.need(len(launch) == 1, 'SCANNER_THREAD_UNAVAILABLE')
    identity.need(not launch[0].args and {k.arg for k in launch[0].keywords} == {'target','daemon'}
                  and len(launch[0].keywords)==2
                  and any(k.arg=='daemon' and isinstance(k.value,ast.Constant)
                          and k.value.value is True for k in launch[0].keywords),
                  'SCANNER_THREAD_ARGUMENTS_UNREVIEWED')
    target = [k.value for k in launch[0].keywords if k.arg == 'target']
    identity.need(len(target) == 1 and isinstance(target[0], ast.Name)
                  and target[0].id == '_run_scan', 'SCANNER_TARGET_UNAVAILABLE')
    found = [n for n in nodes if isinstance(n, ast.FunctionDef) and n.name == target[0].id]
    identity.need(len(found) == 1 and found[0].lineno < thread_line,
                  'SCANNER_DEFINITION_UNAVAILABLE')
    return found[0]


def scanner_code(original, worker):
    mod = ast.fix_missing_locations(ast.Module(body=[copy.deepcopy(original)], type_ignores=[]))
    compiled = compile(mod, '<PETFLIX scanner contract inspection>', 'exec')
    located = [c for c in code_tree(compiled) if c.co_name == worker.name
               and c.co_firstlineno == (worker.decorator_list[0].lineno
                                       if worker.decorator_list else worker.lineno)]
    identity.need(len(located) == 1, 'SCANNER_CODE_UNAVAILABLE')
    return located[0]


def dependency_factory(original, thread_line=5552):
    worker = scanner(original, thread_line)
    code = scanner_code(original, worker)
    ops = instructions(code)
    closure = set(code.co_freevars)
    external = {i.argval for i in ops if i.opname in ('LOAD_GLOBAL','LOAD_NAME')
                and isinstance(i.argval,str)}
    # Explicit globals are not lexical dependencies and could write the
    # surrounding module; do not silently rewrite that behavior.
    identity.need(not any(isinstance(n, ast.Global) for n in ast.walk(worker))
                  and not any(i.opname in ('STORE_GLOBAL','DELETE_GLOBAL') for i in ops),
                  'SCANNER_GLOBAL_MUTATION_UNREVIEWED')
    dependencies = sorted(closure | external)
    identity.need(len(dependencies) <= MAX_DEPENDENCIES and worker.name not in dependencies
                  and all(chain.SAFE_NAME.fullmatch(x) for x in dependencies),
                  'SCANNER_DEPENDENCY_CONTRACT_UNREVIEWED')
    # Thread is invoked without args in the reviewed call. Avoid evaluating
    # any inherited decorator, annotation, or default in the private factory.
    args = worker.args
    identity.need(not (args.posonlyargs or args.args or args.kwonlyargs or args.vararg
                       or args.kwarg or worker.decorator_list),
                  'SCANNER_SIGNATURE_UNREVIEWED')
    isolated = copy.deepcopy(worker)
    isolated.returns = None
    factory = ast.FunctionDef(
        name='bind_private_scanner',
        args=ast.arguments(posonlyargs=[],args=[],vararg=None,
                           kwonlyargs=[ast.arg(arg=n) for n in dependencies],
                           kw_defaults=[None for _ in dependencies],kwarg=None,defaults=[]),
        body=[isolated,ast.Return(value=ast.Name(id=worker.name,ctx=ast.Load()))],
        decorator_list=[])
    if hasattr(factory,'type_params'):factory.type_params=[]
    tree = ast.fix_missing_locations(ast.Module(body=[factory], type_ignores=[]))
    compiled = compile(tree,'<PETFLIX explicit scanner dependencies>', 'exec')
    matches = [c for c in code_tree(compiled) if c.co_name == worker.name]
    identity.need(len(matches)==1,'SCANNER_FACTORY_CODE_UNAVAILABLE')
    private_ops = instructions(matches[0])
    residual = sorted({str(i.argval) for i in private_ops
                       if i.opname in ('LOAD_GLOBAL','LOAD_NAME','STORE_GLOBAL','DELETE_GLOBAL')})
    identity.need(not residual,'SCANNER_FACTORY_GLOBAL_BINDING_UNREVIEWED')
    # Imports and dynamic dependencies are not claimed isolated just because
    # the explicit lexical/global dependency bindings have compiled.
    imports = sum(i.opname == 'IMPORT_NAME' for i in private_ops)
    return tree, {'line':worker.lineno,'closure':sorted(closure),
                  'module_names':sorted(external),'dependencies':dependencies,
                  'direct_imports':imports,'remaining_global_loads':len(residual)}


def worker_rows(worker):
    # Each row is an expression in a single scope; no unredacted string
    # literals, source URLs, function source text, or config values are emitted.
    rows=[]
    for n in identity.scope_nodes(worker):
        expr=None
        if isinstance(n,(ast.Assign,ast.AnnAssign,ast.AugAssign)):expr=n
        elif isinstance(n,ast.If):expr=n.test
        elif isinstance(n,ast.Return):expr=n.value
        elif isinstance(n,ast.Expr) and isinstance(n.value,ast.Call):expr=n.value
        elif isinstance(n,(ast.For,ast.AsyncFor)):expr=n.iter
        elif isinstance(n,(ast.With,ast.AsyncWith)):
            for item in n.items:rows.append((n.lineno,chain.render(item.context_expr)))
        if expr is not None:rows.append((n.lineno,chain.render(expr)))
    return sorted(set(rows))[:MAX_ROWS]


def dependency_rows(z, parent, worker):
    # Trace the actual scanner calls to locally available definitions using
    # the installed add-on import graph. No fallback by similar name.
    index=chain.Index(z)
    rows=[]
    for n in identity.scope_nodes(worker):
        if not isinstance(n,ast.Call):continue
        targets=set(index.resolve(PLAYER,parent,n)) | set(index.resolve(PLAYER,worker,n))
        if len(targets)!=1:continue
        path,fn=next(iter(targets))
        rows.append((n.lineno,path,fn.lineno,chain.signature(fn),index.module(path)[1]))
    return sorted(set(rows))[:24]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backup',required=True)
    arg=parser.parse_args()
    print('PETFLIX exact scanner dependency adaptation')
    try:
        with zipfile.ZipFile(arg.backup) as z:
            fn=identity.actual_source(z)
            worker=scanner(fn)
            print('Exact scanner thread target: _run_scan (L'+str(worker.lineno)+')')
            print('Worker expressions (bounded, redacted):')
            for line,expr in worker_rows(worker):print(f'  L{line}: {expr}')
            print('Direct scanner call bindings (static only):')
            try:
                for line,path,defline,sig,fp in dependency_rows(z,fn,worker):
                    print(f'  L{line}: {path} L{defline} {sig} sha256:{fp}')
            except Exception:
                print('  Local dependency lookup unavailable.')
            # Run the two compile proofs independently so that a failure in
            # one does not erase the actual worker dependency evidence.
            ok=True
            try:
                _,detail=dependency_factory(fn)
                print('PASS: standalone scanner dependency factory compiled')
                print('  Former closure dependencies: '+', '.join(detail['closure']))
                print('  Former global dependencies: '+', '.join(detail['module_names']))
                print('  Explicit required dependency bindings: '+str(len(detail['dependencies'])))
                print('  Remaining global loads: '+str(detail['remaining_global_loads']))
                print('  Direct import instructions (not isolated): '+str(detail['direct_imports']))
            except identity.Hold as exc:
                print('HOLD: scanner factory '+str(exc));ok=False
            except Exception:
                print('HOLD: scanner factory compile failed');ok=False
            try:
                flag=identity.resolver_flag(fn)
                identity.need(flag is not None,'RESOLVER_FLAG_UNAVAILABLE')
                _,detail=discovery.adapt(fn,flag,override_anchors=((5220,5223,5224),(5231,5240)))
                print('PASS: raw capture boundary compiled')
                print('  Nested helper returns preserved: '+str(detail['nested_helper_returns']))
                print('  Single outer capture return; later selection excluded')
            except identity.Hold as exc:
                print('HOLD: raw capture boundary '+str(exc));ok=False
            except Exception:
                print('HOLD: raw capture boundary compile failed');ok=False
    except identity.Hold as exc:
        print('HOLD: '+str(exc));return 1
    except Exception:
        print('HOLD: source contract unavailable; no sensitive details exposed.');return 1
    print('Compile only. The real scanner, injected provider dependencies, actual source identity and playback remain unverified.')
    print('No Kodi installation, provider request, child permission or configuration changed.')
    return 0 if ok else 1


if __name__=='__main__':raise SystemExit(main())
