"""Fingerprint-gated installation and restore for five local trace files."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import tempfile

from petflix_shutdown_trace import TARGETS, digest, patch

FINGERPRINTS = json.loads(Path(__file__).with_name('fingerprints.json').read_text(encoding='utf-8'))


def checked_path(root, relative):
    path = root
    for part in relative.split('/'):
        if part in ('', '.', '..') or '\\' in part:
            raise ValueError('Unsafe fixed path')
        path = path / part
        if path.is_symlink():
            raise ValueError('Unexpected linked path')
    return path


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='.petflix-phase-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        if path.read_bytes() != data:
            raise OSError('File read-back mismatch')
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def checked_state(addons, checkpoint):
    if set(FINGERPRINTS) != set(TARGETS):
        raise ValueError('Bundled fingerprint coverage mismatch')
    paths = {name: checked_path(addons, name) for name in TARGETS}
    live = {name: path.read_bytes() for name, path in paths.items()}
    for name in TARGETS:
        if digest(live[name]) not in FINGERPRINTS[name].values():
            raise ValueError('Unexpected installed fingerprint at ' + name)
    receipt = checked_path(checkpoint, 'manifest.json')
    if not receipt.is_file():
        if any(digest(raw) != FINGERPRINTS[name]['original'] for name, raw in live.items()):
            raise ValueError('Trace found but verified rollback checkpoint is missing')
        originals = live.copy()
    else:
        if json.loads(receipt.read_text(encoding='utf-8')) != FINGERPRINTS:
            raise ValueError('Checkpoint manifest differs')
        originals = {name: checked_path(checkpoint, 'original/' + name).read_bytes() for name in TARGETS}
    traced = {}
    for name, raw in originals.items():
        traced[name] = patch(name, raw)
        if digest(traced[name]) != FINGERPRINTS[name]['trace']:
            raise ValueError('Rebuilt trace fingerprint differs at ' + name)
    return paths, live, originals, traced


@contextmanager
def execution_lock(checkpoint):
    checkpoint.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = checked_path(checkpoint, 'install.lock')
    try:
        lock.mkdir()
    except FileExistsError:
        raise ValueError('An installer operation is already active or was interrupted. Leave the existing checkpoint in place.') from None
    try:
        yield
    finally:
        lock.rmdir()


def install_or_restore(addons, checkpoint, guard, *, restore=False):
    with execution_lock(checkpoint):
        guard()
        paths, live, original, traced = checked_state(addons, checkpoint)
        receipt = checked_path(checkpoint, 'manifest.json')
        if not receipt.exists():
            if restore:
                return False
            for name, raw in original.items():
                target = checked_path(checkpoint, 'original/' + name)
                if target.exists() and target.read_bytes() != raw:
                    raise ValueError('Unfinished checkpoint differs at ' + name)
                if not target.exists():
                    atomic(target, raw)
            atomic(receipt, json.dumps(FINGERPRINTS, sort_keys=True).encode('utf-8'))
            checked_state(addons, checkpoint)
        selected = original if restore else traced
        changed = []
        try:
            for name, path in paths.items():
                guard()
                if path.read_bytes() != live[name]:
                    raise ValueError('Source changed after preflight at ' + name)
                if live[name] != selected[name]:
                    changed.append(name)
                    atomic(path, selected[name])
            if any(path.read_bytes() != selected[name] for name, path in paths.items()):
                raise OSError('Final verification failed')
        except Exception:
            failed = []
            for name in reversed(changed):
                path = paths[name]
                try:
                    current = path.read_bytes()
                    if current not in (live[name], selected[name]):
                        raise ValueError('Unexpected bytes')
                    if current != live[name]:
                        atomic(path, live[name])
                except Exception:
                    failed.append(name)
            if failed:
                raise RuntimeError('Automatic rollback incomplete. Keep Kodi open and retain the verified checkpoint.') from None
            raise
        return bool(changed)
