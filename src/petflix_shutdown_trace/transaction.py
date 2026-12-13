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


PREFLIGHT_RECEIPT = {
    'format': 1,
    'scope': 'checkpoint-only',
    'targets': {name: result[0] for name, result in TARGETS.items()},
}


def checked_state(addons, checkpoint):
    if set(FINGERPRINTS) != set(TARGETS):
        raise ValueError('Bundled fingerprint coverage mismatch')
    if not checkpoint.is_dir():
        raise ValueError('Run the separate Short Workspace Preflight first')
    receipt = checked_path(checkpoint, 'manifest.json')
    if json.loads(read_bytes(receipt, 'Read preflight receipt')) != PREFLIGHT_RECEIPT:
        raise ValueError('Preflight receipt differs')
    paths = {name: checked_path(addons, name) for name in TARGETS}
    live = {name: read_bytes(path, 'Read installed fingerprint', name) for name, path in paths.items()}
    originals = {}
    traced = {}
    for i, name in enumerate(TARGETS):
        fingerprints = FINGERPRINTS[name]
        if digest(live[name]) not in fingerprints.values():
            raise ValueError('Unexpected installed fingerprint at ' + name)
        backup = checked_path(checkpoint, 'o' + str(i))
        originals[name] = read_bytes(backup, 'Verify preflight original', name)
        traced[name] = patch(name, originals[name])
        if digest(traced[name]) != fingerprints['trace']:
            raise ValueError('Rebuilt trace fingerprint differs at ' + name)
    return paths, live, originals, traced


class IncompleteRollback(RuntimeError):
    """Preserve the transaction lock for manual recovery."""


@contextmanager
def execution_lock(checkpoint):
    if not checkpoint.is_dir():
        raise ValueError('Run the separate Short Workspace Preflight first')
    lock = checked_path(checkpoint, 'install.lock')
    if lock.exists():
        raise ValueError('An installer operation is active or was interrupted. Keep the existing checkpoint.')
    with report_fs('Create exclusive transaction lock file'):
        try:
            stream = lock.open('xb')
        except FileExistsError:
            raise ValueError('An installer operation is active or was interrupted. Keep the existing checkpoint.') from None
    release = True
    try:
        # Keep the handle open while mutating files. Close it before unlinking
        # on Windows. Interrupted or unverified transactions retain the lock.
        with stream:
            yield
    except (IncompleteRollback, KeyboardInterrupt, SystemExit):
        release = False
        raise
    finally:
        if release:
            with report_fs('Release transaction lock file'):
                lock.unlink()


def install_or_restore(addons, checkpoint, guard, *, restore=False):
    with execution_lock(checkpoint):
        guard()
        paths, live, original, traced = checked_state(addons, checkpoint)
        baseline = all(live[name] == original[name] for name in paths)
        if not restore and not baseline and live != traced:
            raise ValueError('Mixed trace state. Restore the verified originals before reapplying.')
        if not restore and baseline:
            # Exercise the actual restore operation using the verified backed-up
            # original bytes before writing any instrumented file. A refusal here
            # leaves provider content unchanged.
            for name, path in paths.items():
                guard()
                if read_bytes(path, 'Recheck provider before restore rehearsal', name) != original[name]:
                    raise ValueError('Source changed before restore rehearsal at ' + name)
                atomic(path, original[name], name)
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
                raise IncompleteRollback('Automatic rollback incomplete. Keep Kodi open and retain the verified checkpoint.') from None
            raise
        return bool(changed)
