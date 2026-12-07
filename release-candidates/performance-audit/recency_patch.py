"""Offline-only recency candidate. Does not write installed Kodi files."""
import ast
OLD = "            entries.setdefault(\n                ('episode', item['tmdb_id']),\n                dict(item, item_type='episode', last_activity_at=item['playback_paused_at']))"
NEW = "            key = ('episode', item['tmdb_id'])\n            paused_at = item['playback_paused_at']\n            if key not in entries:\n                entries[key] = dict(item, item_type='episode', last_activity_at=paused_at)\n            elif (paused_at or '') > (entries[key]['last_activity_at'] or ''):\n                # Preserve native episode selection and resume mapping; correct recency only.\n                entries[key]['last_activity_at'] = paused_at"
def preview(source):
    if source.count(OLD)!=1:
        raise ValueError('Unrecognised upstream merge; no patch')
    result=source.replace(OLD,NEW,1)
    ast.parse(result)
    return result
