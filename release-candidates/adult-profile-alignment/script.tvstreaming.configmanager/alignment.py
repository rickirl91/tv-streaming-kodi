"""Read-only adult route inventory; only route classes and counts leave memory."""
import json
from collections import Counter
from urllib.parse import urlsplit
from pathlib import Path
import re

NAMES = ('Cricky', 'Ricky', 'Christine')
NODE = Path('addon_data/script.skinvariables/nodes/skin.arctic.fuse.3')
SEARCH_ADDONS = ('script.tvstreaming.miamisearch', 'script.tvstreaming.miamisearchlauncher',
                 'script.tvstreaming.safesearch', 'script.tvstreaming.searchpreview')
WIDGET_FIELDS = ('widget_path', 'path')
MAX_SIZE = 2_000_000

def rows(raw):
    if len(raw) > MAX_SIZE:
        raise ValueError('oversized node')
    obj = json.loads(raw)
    if not isinstance(obj, list) or len(obj) > 500 or not all(isinstance(x, dict) for x in obj):
        raise ValueError('unsupported node')
    return [x for x in obj if str(x.get('disabled', '')).lower() not in ('true', '1')]

def classify(uri):
    if not isinstance(uri, str) or len(uri) > 10000:
        return 'unresolved'
    try:
        p = urlsplit(uri)
    except ValueError:
        return 'unresolved'
    if p.scheme != 'plugin':
        return 'non-plugin or unknown'
    return {
        'plugin.video.streamrow': 'StreamRow wrapper',
        'plugin.video.themoviedb.helper': 'Direct TMDb Helper',
        'plugin.video.tvstreaming.homepersonalisation': 'Personalisation',
        'plugin.video.tvstreaming.realitycollections': 'Reality Collections',
        'plugin.video.tvstreaming.catalogue': 'Catalogue preset',
        'plugin.video.tvstreaming.curated': 'Curated catalogue',
    }.get(p.netloc, 'Other plugin')

def widget_counts(items):
    counts = Counter()
    for row in items:
        paths = {row[k] for k in WIDGET_FIELDS if isinstance(row.get(k), str) and row[k].strip()}
        kinds = {classify(p) for p in paths}
        if len(kinds) > 1:
            counts['Mixed saved paths'] += 1
        else:
            counts[next(iter(kinds), 'unresolved')] += 1
    return counts

def search_class(row):
    # Only known labels or explicit PETFLIX search IDs are candidates.
    label = str(row.get('label', '')).strip().lower()
    raw = row.get('path', '')
    if not isinstance(raw, str) or len(raw) > 10000:
        return 'unresolved search' if label in ('search', 'safe search') else None
    action = raw.strip().lower()
    m = re.fullmatch(r'(?:runscript|runaddon)\(\s*([a-z0-9._-]+)(?:,[^)]*)?\)', action)
    if m and m.group(1) in SEARCH_ADDONS:
        return 'Known PETFLIX search launcher'
    if label in ('search', 'safe search'):
        return 'Unverified search action'
    return None

def inventory(root, read, safe, guard):
    base = safe(root, root / NODE)
    counts, searches = Counter(), Counter()
    unknown, files = 0, 0
    if not base.is_dir():
        return counts, searches, 1, 0
    entries = sorted(base.glob('skinvariables-shortcut-*.json'))
    if len(entries) > 150:
        return counts, searches, 1, 0
    for p in entries:
        guard()
        try:
            data = rows(read(safe(root, p), MAX_SIZE))
        except Exception:
            unknown += 1
            continue
        files += 1
        for row in data:
            kind = search_class(row)
            if kind:
                searches[kind] += 1
        if re.fullmatch(r'skinvariables-shortcut-(?:homewidgets|11\d\dwidgets)\.json', p.name):
            counts.update(widget_counts(data))
    return counts, searches, unknown, files

def report(profiles, reference, read, safe, guard):
    lines = ['Adult shared-feature inventory (saved nodes only).',
             'No raw routes, titles, accounts, child or Guest files inspected by this inventory.',
             'StreamRow presence is not proof of See All, lazy loading or working cache.',
             'Unverified search actions require route evidence; no search or widget writes.', '']
    for name in NAMES:
        guard()
        root = profiles.get(reference if name == 'Cricky' else name)
        lines.append(name + ':')
        if root is None:
            lines.append('HOLD: profile unavailable')
            continue
        counts, searches, unknown, files = inventory(root, read, safe, guard)
        lines.append('%d node files; %d unreadable or unsupported' % (files, unknown))
        lines.append('Search: ' + (', '.join('%s=%d' % x for x in sorted(searches.items())) or 'No classified saved action'))
        lines.append('Widget routes: ' + (', '.join('%s=%d' % x for x in sorted(counts.items())) or 'No classified rows'))
        lines.append('')
    return '\n'.join(lines)

def batch_selection(mode, count, manual=None):
    if mode == 0:
        return list(range(count))
    if mode != 1 or manual is None:
        return []
    if any(type(i) is not int or not 0 <= i < count for i in manual) or len(set(manual)) != len(manual):
        raise ValueError('invalid selection')
    return list(manual)
