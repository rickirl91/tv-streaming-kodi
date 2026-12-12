"""Generate verified temporary service timing probes from a private Xbox archive."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

PREFIX = '[PETFLIX Service Phase]'
TARGETS = {
    'plugin.video.themoviedb.helper/resources/service.py': (
        'de35ad0ff97bcceae228aa26bf7ae0069b2c2e1ef74f1263a682a8d0d1891cca',
        (('DetailsClient().start()', 'helper-details-start'),
         ('ServiceMonitor().run()', 'helper-monitor')),
    ),
    'plugin.video.tmdbmovies/resources/lib/service.py': (
        '929a4eee00a31b07cfb9ce430745855d26ef8b99b1c26afd03ac503c66bcc0f9',
        (('run_service()', 'movies-service'),),
    ),
    'plugin.video.tmdbmovies/resources/lib/entry.py': (
        'bcf6ea1b40656c036debe70584b0c04d7875312c721e629f8423d4f8312d9ebe',
        (('TMDbMonitor().run()', 'movies-monitor'),
         ('_usenet_host.stop()', 'movies-local-server-stop')),
    ),
    'plugin.video.youtube/resources/lib/youtube_plugin/kodion/service_runner.py': (
        'cfa8dbd175197319013cd376f7b89fa33cf9313990ad0f37f2977ea65d7c2cce',
        (('player.cleanup_threads(only_ended=False)', 'youtube-player-cleanup'),
         ('monitor.shutdown_httpd(terminate=True)', 'youtube-http-stop', 'if monitor.httpd:'),
         ('provider.tear_down()', 'youtube-provider-teardown'),
         ('context.tear_down()', 'youtube-context-teardown')),
    ),
    'script.embuary.helper/service.py': (
        'c12a8904ad1094ecaaea7ebcf0a257341a9ae99af3c3cca3a067c45ef4a49449',
        (('sync_library_tags()', 'embuary-tags'),
         ('addon_data_cleanup()', 'embuary-data-cleanup'),
         ('Service()', 'embuary-monitor')),
    ),
}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def bracket(source, statement, name, predecessor=None):
    lines = source.splitlines(keepends=True)
    matches = [i for i, line in enumerate(lines) if line.strip() == statement
               and (predecessor is None or (i > 0 and lines[i - 1].strip() == predecessor))]
    if len(matches) != 1:
        raise ValueError(f'Probe anchor is missing or ambiguous: {name}')
    i = matches[0]
    line = lines[i]
    indent = line[:len(line) - len(line.lstrip())]
    ending = '\r\n' if line.endswith('\r\n') else '\n'

    def log(phase):
        # The diagnostic effect is limited to fixed text. A diagnostic error
        # must not suppress a service call or replace the original exception.
        return [
            indent + 'try:' + ending,
            indent + f'    __import__("xbmc").log("{PREFIX} {name} {phase}", 1)' + ending,
            indent + 'except Exception:' + ending,
            indent + '    pass' + ending,
        ]

    # Use a normal-return marker so an exception cannot look like success.
    lines[i:i + 1] = log('begin') + [indent + statement + ending] + log('returned')
    return ''.join(lines)


def patch(path, raw):
    expected, probes = TARGETS[path]
    if digest(raw) != expected:
        raise ValueError(f'Unexpected source fingerprint: {path}')
    text = raw.decode('utf-8')
    for probe in probes:
        text = bracket(text, *probe)
    result = text.encode('utf-8')
    compile(result, path, 'exec')
    return result


def generate(archive_path, destination):
    # The output is private and deliberately outside the installation. Capture
    # every old/new byte and digest before any independent deployment review.
    with ZipFile(archive_path) as archive:
        originals = {path: archive.read('addons/' + path) for path in TARGETS}
    candidates = {path: patch(path, raw) for path, raw in originals.items()}
    destination.mkdir(parents=True, mode=0o700, exist_ok=False)
    manifest = {}
    for path, old in originals.items():
        new = candidates[path]
        for kind, raw in (('original', old), ('trace', new)):
            out = destination / kind / path
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(raw)
            if out.read_bytes() != raw:
                raise OSError('Trace snapshot verification failed')
        manifest[path] = {'original': digest(old), 'trace': digest(new)}
    (destination / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('private_output', type=Path)
    args = parser.parse_args()
    print(f'Prepared {len(generate(args.archive, args.private_output))} private source pairs. Xbox unchanged.')
