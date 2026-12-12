"""Summarize a private Kodi backup ZIP without exporting profile data."""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile
import xml.etree.ElementTree as ET
from zipfile import BadZipFile, ZipFile

from petflix_audit import ID, PROFILES, VERSION, summarize_log

XML_LIMIT = 1024 * 1024
DB_LIMIT = 1024 * 1024 * 1024


def xml(archive, item):
    if item.file_size > XML_LIMIT:
        raise ValueError('XML limit exceeded')
    return ET.fromstring(archive.read(item))


def profile_roots(archive, index):
    root = xml(archive, index['userdata/profiles.xml'])
    if root.tag != 'profiles':
        raise ValueError('Invalid native profile registry')
    names = Counter((row.findtext('name') or '').strip().casefold() for row in root.findall('profile'))
    profiles = {'master': 'userdata/'}
    for row in root.findall('profile'):
        name = (row.findtext('name') or '').strip().casefold()
        if name not in PROFILES:
            continue
        if names[name] != 1:
            raise ValueError('Ambiguous native profile')
        relative = (row.findtext('directory') or '').replace('\\', '/').strip('/')
        if relative.casefold() in ('', 'special://masterprofile'):  # The default profile can carry a PETFLIX display name.
            profiles[name] = 'userdata/'
        elif re.fullmatch(r'profiles/[^/.:][^/:]*', relative):
            profiles[name] = 'userdata/' + relative + '/'
        else:
            profiles[name] = None
    private_roots = [value for value in profiles.values() if value and value != profiles['master']]
    if len(set(private_roots)) != len(private_roots):
        raise ValueError('Named profiles share a private directory')
    return profiles


def inspect_database(archive, index, item):
    if item.file_size > DB_LIMIT:
        return 'size_limit'
    if any(item.filename + suffix in index for suffix in ('-wal', '-journal')):
        return 'journal_present'
    with tempfile.TemporaryDirectory(prefix='petflix-db-') as folder:
        db = Path(folder) / 'snapshot.db'
        try:
            with archive.open(item) as source, db.open('xb') as destination:
                shutil.copyfileobj(source, destination)
            with closing(sqlite3.connect(db.as_uri() + '?mode=ro&immutable=1', uri=True)) as conn:
                return 'pass' if conn.execute('PRAGMA integrity_check').fetchall() == [('ok',)] else 'fail'
        except sqlite3.DatabaseError:
            return 'fail'


def addon_manifests(archive, index):
    addons = {}
    for name, item in index.items():
        match = re.fullmatch(r'addons/([^/]+)/addon\.xml', name)
        if not match or not ID.fullmatch(match[1]):
            continue
        try:
            root = xml(archive, item)
        except (ValueError, ET.ParseError):
            continue
        version = root.get('version') or ''
        if root.tag != 'addon' or root.get('id') != match[1] or not VERSION.fullmatch(version):
            continue
        addons[match[1]] = {
            'version': version,
            'service': any(node.get('point') == 'xbmc.service' for node in root.findall('extension')),
            'dependencies': sorted(node.get('addon') for node in root.findall('requires/import')
                                   if ID.fullmatch(node.get('addon') or '')),
        }
    return addons


def inspect_archive(archive, check_databases=False):
    index = {item.filename: item for item in archive.infolist()}
    if len(index) != len(archive.infolist()):
        raise ValueError('Duplicate archive entry')
    roots = profile_roots(archive, index)
    addons = addon_manifests(archive, index)
    results = {}
    processed = {}
    for profile, prefix in roots.items():
        if prefix is None:
            results[profile] = {'profile_directory': 'unrecognized'}
            continue
        if prefix in processed:
            results[profile] = dict(processed[prefix], same_scope_as='master')
            continue
        thumbs = prefix + 'Thumbnails/'
        cache = [item for name, item in index.items() if name.startswith(thumbs) and not item.is_dir()]
        dbs = [item for name, item in index.items() if re.fullmatch(re.escape(prefix) + r'Database/[^/]+\.db', name)]
        results[profile] = processed[prefix] = {
            'guisettings_present': prefix + 'guisettings.xml' in index,
            'addon_data_count': len({name[len(prefix + 'addon_data/'):].split('/')[0] for name in index
                                     if name.startswith(prefix + 'addon_data/')} - {''}),
            'thumbnail_entries': len(cache), 'thumbnail_bytes': sum(item.file_size for item in cache),
            'databases': len(dbs),
            'database_results': dict(Counter(inspect_database(archive, index, item) for item in dbs))
            if check_databases else None,
        }
    return {'scopes': results, 'archived_addons': addons, 'scope': 'offline_backup_only'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='mode', required=True)
    backup = modes.add_parser('backup')
    backup.add_argument('path', type=Path)
    backup.add_argument('--check-databases', action='store_true')
    logs = modes.add_parser('log')
    logs.add_argument('path', type=Path)
    logs.add_argument('--backup', type=Path, help='Use archive manifests to attribute known add-on IDs')
    args = parser.parse_args()
    try:
        if args.mode == 'backup':
            with ZipFile(args.path) as archive:
                result = inspect_archive(archive, args.check_databases)
        else:
            known = {'plugin.video.themoviedb.helper', 'script.skinvariables', 'skin.arctic.fuse.3',
                     'script.trakt', 'script.tvstreaming.autorefresh'}
            if args.backup:
                with ZipFile(args.backup) as archive:
                    known.update(addon_manifests(archive, {item.filename: item for item in archive.infolist()}))
            with args.path.open('rb') as stream:
                size = stream.seek(0, 2)
                stream.seek(max(0, size - 4 * 1024 * 1024))
                result = summarize_log(stream.read(), known)
                result.update(bytes=size, tail_limited=size > 4 * 1024 * 1024)
        print(json.dumps(result, indent=2))
    except (BadZipFile, KeyError, OSError, ValueError, RuntimeError, ET.ParseError) as exc:
        parser.exit(1, 'Inspection stopped: ' + type(exc).__name__ + '\n')


if __name__ == '__main__':
    main()
