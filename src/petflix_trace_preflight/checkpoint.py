"""One-shot, checkpoint-only review. No writes beneath installed add-ons."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import tempfile

TARGETS = {
    'plugin.video.themoviedb.helper/resources/service.py': 'de35ad0ff97bcceae228aa26bf7ae0069b2c2e1ef74f1263a682a8d0d1891cca',
    'plugin.video.tmdbmovies/resources/lib/service.py': '929a4eee00a31b07cfb9ce430745855d26ef8b99b1c26afd03ac503c66bcc0f9',
    'plugin.video.tmdbmovies/resources/lib/entry.py': 'bcf6ea1b40656c036debe70584b0c04d7875312c721e629f8423d4f8312d9ebe',
    'plugin.video.youtube/resources/lib/youtube_plugin/kodion/service_runner.py': 'cfa8dbd175197319013cd376f7b89fa33cf9313990ad0f37f2977ea65d7c2cce',
    'script.embuary.helper/service.py': 'c12a8904ad1094ecaaea7ebcf0a257341a9ae99af3c3cca3a067c45ef4a49449',
}
WORKSPACE = 'pftrace'
RECEIPT = {'format': 1, 'targets': TARGETS, 'scope': 'checkpoint-only'}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def safe(root, rel):
    path = root
    for part in rel.split('/'):
        require(part not in ('', '.', '..') and '\\' not in part and ':' not in part, 'Invalid fixed path')
        path = path / part
        require(not path.is_symlink(), 'Linked path refused')
    return path


@contextmanager
def stage(label):
    try:
        yield
    except OSError as exc:
        errno = getattr(exc, 'errno', None)
        winerror = getattr(exc, 'winerror', None)
        raise ValueError(f'{label}: {type(exc).__name__}; errno={errno}; winerror={winerror}') from None


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def originals(home, guard):
    guard()
    root = safe(home, 'addons')
    raw = {}
    for i, (name, expected) in enumerate(TARGETS.items()):
        guard()
        with stage(f'Read source {i+1}'):
            data = safe(root, name).read_bytes()
        require(sha(data) == expected, f'Source fingerprint {i+1} differs')
        raw[name] = data
    return raw


def save_exclusive(path, raw):
    with path.open('xb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    require(path.read_bytes() == raw, 'Checkpoint readback differs')


def rehearse(work):
    # This file is NOT an original, and is never placed in an add-on directory.
    probe = safe(work, 'probe')
    save_exclusive(probe, b'first')
    fd, temp = tempfile.mkstemp(prefix='p', dir=work)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(b'second')
            stream.flush()
            os.fsync(stream.fileno())
        require(Path(temp).read_bytes() == b'second', 'Temporary readback differs')
        os.replace(temp, probe)
        require(probe.read_bytes() == b'second', 'Replace readback differs')
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
    probe.unlink()


def verify(home, guard):
    raw = originals(home, guard)
    work = safe(home, WORKSPACE)
    require(work.is_dir(), 'No checkpoint workspace yet')
    require(not safe(work, 'install.lock').exists(), 'Interrupted/active transaction: preserve workspace; HOLD')
    with stage('Read receipt and checkpoint'):
        require(json.loads(safe(work, 'manifest.json').read_bytes()) == RECEIPT, 'Receipt differs')
        for i, name in enumerate(TARGETS):
            guard()
            require(safe(work, 'o'+str(i)).read_bytes() == raw[name], f'Checkpoint {i+1} differs')
    guard()
    return len(raw)


def prepare(home, guard):
    # Fail closed before workspace writes if the current originals differ.
    raw = originals(home, guard)
    work = safe(home, WORKSPACE)
    require(not work.exists(), 'Workspace already exists: use Verify only; never overwrite')
    guard()
    with stage('Create isolated short workspace'):
        work.mkdir(mode=0o700, exist_ok=False)
    lock = safe(work, 'install.lock')
    # Leave the lock on failure. No automated retries or lock removal on error.
    with stage('Create exclusive transaction lock'):
        stream = lock.open('xb')
    with stream:
        guard()
        with stage('Rehearse write, flush, replace and cleanup on dummy file'):
            rehearse(work)
        for i, name in enumerate(TARGETS):
            guard()
            with stage(f'Checkpoint source {i+1}'):
                save_exclusive(safe(work, 'o'+str(i)), raw[name])
        guard()
        require(originals(home, guard) == raw, 'Live source changed during checkpoint')
        with stage('Write verified receipt'):
            save_exclusive(safe(work, 'manifest.json'), json.dumps(RECEIPT, sort_keys=True).encode('utf-8'))
    with stage('Release completed transaction lock'):
        lock.unlink()
    return verify(home, guard)
