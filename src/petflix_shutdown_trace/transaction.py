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


@contextmanager
def report_fs(operation, path=None):
    try:
        yield
    except OSError as exc:
        # Managed paths and user data never appear in the report.
        numbers = []
        for field in ('errno', 'winerror'):
            value = getattr(exc, field, None)
            if isinstance(value, int):
                numbers.append(f'{field}={value}')
        details = ', '.join(numbers)
        message = operation + (f' ({path})' if path else '')
        raise ValueError(f'{message}: {type(exc).__name__}' + (f' [{details}]' if details else '')) from None


def read_bytes(path, operation, label=None):
    with report_fs(operation, label):
        return path.read_bytes()


def atomic(path, data, name=None):
    with report_fs('Create short write temporary', name):
        fd, temporary = tempfile.mkstemp(prefix='p', dir=path.parent)
    try:
        with report_fs('Write and flush temporary', name):
            with os.fdopen(fd, 'wb') as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        if read_bytes(Path(temporary), 'Verify temporary file', name) != data:
            raise ValueError('Temporary file mismatch')
        with report_fs('Replace installed file', name):
            os.replace(temporary, path)
        if read_bytes(path, 'Verify replaced file', name) != data:
            raise ValueError('Replacement read-back mismatch')
    finally:
        if os.path.exists(temporary):
            with report_fs('Remove write temporary', name):
                os.unlink(temporary)


def short_backup_path(checkpoint, name):
    return checked_path(checkpoint, 'o' + str(tuple(TARGETS).index(name)))


def original_backup_path(checkpoint, name):
    flat = short_backup_path(checkpoint, name)
    if flat.is_file():
        return flat
    # Retain compatibility with a complete 0.1.0 checkpoint.
    return checked_path(checkpoint, 'original/' + name)


def save_original(path, data, label):
    with report_fs('Create flat checkpoint file', label):
        with path.open('xb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    if read_bytes(path, 'Verify checkpoint file', label) != data:
        raise ValueError('Checkpoint read-back mismatch')

def checked_state(addons, checkpoint):
    if set(FINGERPRINTS) != set(TARGETS):
        raise ValueError('Bundled fingerprint coverage mismatch')
    paths = {name: checked_path(addons, name) for name in TARGETS}
    live = {name: read_bytes(path, 'Read installed fingerprint', name) for name, path in paths.items()}
    for name in TARGETS:
        if digest(live[name]) not in FINGERPRINTS[name].values():
            raise ValueError('Unexpected installed fingerprint at ' + name)
    receipt = checked_path(checkpoint, 'manifest.json')
    if not receipt.is_file():
        if any(digest(raw) != FINGERPRINTS[name]['original'] for name, raw in live.items()):
            raise ValueError('Trace found but verified rollback checkpoint is missing')
        originals = live.copy()
    else:
        if json.loads(read_bytes(receipt, 'Read checkpoint manifest')) != FINGERPRINTS:
            raise ValueError('Checkpoint manifest differs')
        originals = {name: read_bytes(original_backup_path(checkpoint, name), 'Verify original checkpoint fingerprint', name) for name in TARGETS}
    traced = {}
    for name, raw in originals.items():
        traced[name] = patch(name, raw)
        if digest(traced[name]) != FINGERPRINTS[name]['trace']:
            raise ValueError('Rebuilt trace fingerprint differs at ' + name)
    return paths, live, originals, traced


@contextmanager
def execution_lock(checkpoint):
    with report_fs('Create checkpoint folder'):
        checkpoint.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = checked_path(checkpoint, 'install.lock')
    if lock.exists():
        raise ValueError('An installer operation is active or was interrupted. Keep the existing checkpoint.')
    with report_fs('Create exclusive transaction lock file'):
        try:
            stream = lock.open('xb')
        except FileExistsError:
            raise ValueError('An installer operation is active or was interrupted. Keep the existing checkpoint.') from None
    try:
        # Keep the handle open while mutating files. Close it before unlinking
        # on Windows. The same pathname also excludes the older directory lock.
        with stream:
            yield
    finally:
        with report_fs('Release transaction lock file'):
            lock.unlink()


def install_or_restore(addons, checkpoint, guard, *, restore=False):
    with execution_lock(checkpoint):
        guard()
        paths, live, original, traced = checked_state(addons, checkpoint)
        receipt = checked_path(checkpoint, 'manifest.json')
        if not receipt.exists():
            if restore:
                return False
            for name, raw in original.items():
                target = short_backup_path(checkpoint, name)
                if target.exists() and read_bytes(target, 'Read partial checkpoint', name) != raw:
                    raise ValueError('Unfinished checkpoint differs at ' + name)
                if not target.exists():
                    save_original(target, raw, name)
            save_original(receipt, json.dumps(FINGERPRINTS, sort_keys=True).encode('utf-8'), 'manifest')
            checked_state(addons, checkpoint)
        selected = original if restore else traced
        changed = []
        try:
            for name, path in paths.items():
                guard()
                if read_bytes(path, 'Recheck installed source', name) != live[name]:
                    raise ValueError('Source changed after preflight at ' + name)
                if live[name] != selected[name]:
                    changed.append(name)
                    atomic(path, selected[name], name)
            if any(read_bytes(path, 'Verify final transaction', name) != selected[name] for name, path in paths.items()):
                raise OSError('Final verification failed')
        except Exception:
            failed = []
            for name in reversed(changed):
                path = paths[name]
                try:
                    current = read_bytes(path, 'Check bytes for rollback', name)
                    if current not in (live[name], selected[name]):
                        raise ValueError('Unexpected bytes')
                    if current != live[name]:
                        atomic(path, live[name], name)
                except Exception:
                    failed.append(name)
            if failed:
                raise RuntimeError('Automatic rollback incomplete. Keep Kodi open and retain the verified checkpoint.') from None
            raise
        return bool(changed)
