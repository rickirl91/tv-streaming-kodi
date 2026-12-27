import hashlib
import json
import re
import runpy
from pathlib import Path

import runtime
import alignment

TITLE = runtime.TITLE
ADULTS = ('Ricky', 'Christine')
NAMES = ADULTS + ('Guest', 'Ross', 'Ria')
LEGACY_WRITE = ('subtitles.preferdefaultflag', 'subtitles.preferforcedflag')
HELPER = 'plugin.video.themoviedb.helper'
HELPER_PREF = 'player_episode_groups'
HELPER_VALUES = ('default', 'select', 'group')


class Hold(Exception):
    pass


def need(ok, message):
    if not ok:
        raise Hold(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def serialized(value):
    return runtime.fmt(value) if value is not None else None


def managed_key(key, core):
    return key in runtime.REPAIR + LEGACY_WRITE if core else key == HELPER_PREF


def valid_text(key, text, core):
    if not core:
        return text in HELPER_VALUES
    if key in LEGACY_WRITE:
        return text in ('true', 'false')
    return runtime.saved_value(key, text) is not None


def current(saved, key, default, core):
    if key not in saved:
        return None, 'not saved'
    raw, attrs = saved[key]
    value = serialized(runtime.saved_value(key, raw)) if core else raw if valid_text(key, raw, False) else None
    if dict(attrs).get('default') == 'true':
        if core and default is not None and value == default:
            return value, 'saved default (inferred)'
        return None, 'default needs target verification'
    return value, 'saved override' if value is not None else 'unsupported value'


def fragment(data, key, core):
    pattern = rb'<setting\s+id="' + re.escape(key.encode('ascii')) + rb'"(?:\s+default="(?:true|false)")?\s*>[ \t]*([A-Za-z0-9]{1,16})[ \t]*</setting>'
    matches = list(re.finditer(pattern, data))
    need(len(matches) == 1 and valid_text(key, matches[0].group(1).decode('ascii'), core), 'unsupported setting encoding')
    return matches[0]


def patch(data, key, desired, parse, core):
    need(managed_key(key, core) and key not in LEGACY_WRITE and valid_text(key, desired, core), 'setting not eligible')
    before, _ = parse(data, core)
    need(key in before and valid_text(key, before[key][0], core), 'recognised saved setting required')
    match = fragment(data, key, core)
    need(match.group(1).decode('ascii') == before[key][0], 'setting encoding disagrees with XML')
    if before[key][0] == desired:
        return data, None
    new = ('<setting id="%s">%s</setting>' % (key, desired)).encode('ascii')
    result = data[:match.start()] + new + data[match.end():]
    after, _ = parse(result, core)
    need(after.pop(key) == (desired, ()), 'new setting did not read back')
    before.pop(key)
    need(before == after, 'unexpected XML change')
    return result, {'key': key, 'old': match.group().decode('ascii'), 'new': new.decode('ascii')}


def undo(data, changes, parse, core):
    for change in reversed(changes):
        key = change['key']
        need(managed_key(key, core), 'unapproved recovery key')
        old, new = (change[k].encode('ascii') for k in ('old', 'new'))
        need(fragment(old,key,core).group() == old and fragment(new,key,core).group() == new, 'invalid recovery fragment')
        match = fragment(data, key, core)
        def setting_value(raw):
            return parse(b'<settings>' + raw + b'</settings>', core)[0][key]
        present = setting_value(match.group())
        if present == setting_value(old):
            continue
        need(present == setting_value(new), 'setting changed after repair')
        data = data[:match.start()] + old + data[match.end():]
    parse(data, core)
    return data


def recovery_rows(data):
    need(data.get('state') in ('pending', 'verified'), 'invalid recovery journal')
    rows = data.get('targets')
    need(isinstance(rows, dict) and rows and set(rows) <= set(ADULTS), 'protected recovery target')
    if data.get('version') == 1:
        return [(name, 'core', entry) for name, entry in rows.items()]
    need(data.get('version') == 2, 'invalid recovery version')
    need(all(isinstance(v, dict) and v and set(v) <= {'core', 'helper'} for v in rows.values()), 'unsafe recovery destination')
    return [(name, kind, entry) for name, files in rows.items() for kind, entry in files.items()]


def player_status(sync, root, reference):
    settings_file, player_file, _ = sync['paths'](root)
    try:
        found = sync['read'](player_file, 32768)
        settings = sync['settings'](sync['read'](settings_file))
        if found != reference:
            return 'existing player differs'
        mismatched = sum(sync['value'](settings.get(k),k) != v for k,v in sync['EXPECTED'].items() if k != HELPER_PREF)
        return 'existing player matches; %d playback setting differences' % mismatched
    except (OSError, ValueError, sync['Hold']):
        return 'player or settings unavailable'


def main():
    import xbmc,xbmcgui,xbmcaddon,xbmcvfs
    d=xbmcgui.Dialog();opened=False
    try:
        def dep(id,version):
            a=xbmcaddon.Addon(id);need(a.getAddonInfo('version')==version,'Required utility version missing: '+id+' '+version);return runpy.run_path(str(Path(xbmcvfs.translatePath(a.getAddonInfo('path')))/'default.py'))
        a=dep('script.tvstreaming.configaudit','0.1.1');s=dep('script.tvstreaming.configsync','0.1.1');read,parse,registry,safe,canon=[a[k] for k in ('read','settings','registry','safe','canonical')];atomic=s['atomic']
        master=Path(xbmcvfs.translatePath('special://masterprofile/'));reg=master/'profiles.xml';active=xbmc.getInfoLabel('System.ProfileName')
        def guard(unlock=True):
            need(active in ('Cricky','Standard') and xbmc.getInfoLabel('System.ProfileName')==active and canon(xbmcvfs.translatePath('special://profile/'))==canon(master),'Run from Cricky master profile')
            need(xbmc.getCondVisibility('System.HasLocks') and (not unlock or xbmc.getCondVisibility('System.IsMaster')),'Native master authentication required')
            need(not xbmc.Player().isPlaying() and not xbmc.Monitor().abortRequested(),'Stop playback first')
        guard(False);original=read(reg);ps=registry(master,original,active)
        if not xbmc.getCondVisibility('System.IsMaster'):
            if not d.yesno(TITLE,'Unlock with your existing Kodi master PIN?'):return
            guard(False);opened=True;xbmc.executebuiltin('Mastermode',True)
        def check():guard();need(read(reg)==original,'Profile registry changed')
        def rpc(method,params):
            check();r=json.loads(xbmc.executeJSONRPC(json.dumps({'jsonrpc':'2.0','id':1,'method':method,'params':params})));return r.get('result',{})
        check()
        mode = d.select(TITLE, ['Targeted comparison / repair preview', 'Restore previous manager repair', 'Power menu comparison (read only)', 'Power menu repair / restore', 'Adult Search and catalogue inventory', 'Exit'])
        if mode == 2:
            import power_route
            lines = ['Saved shortcut comparison only; generated actions not verified.']
            for name in (active,) + NAMES:
                check()
                for menu in ('powermenu', 'powertray', 'powersubmenu'):
                    try:
                        root = ps[name]
                        path = safe(root, root / 'addon_data' / 'script.skinvariables' / 'nodes' / 'skin.arctic.fuse.3' / ('skinvariables-shortcut-' + menu + '.json'))
                        status = power_route.inspect(read(path, 2 * 1024 * 1024))
                    except Exception:
                        status = 'Unavailable'
                    lines.append(name + ' / ' + menu + ': ' + status)
            d.textviewer(TITLE, '\n'.join(lines))
            return
        if mode == 3:
            import power_route
            need(xbmc.getSkinDir() == 'skin.arctic.fuse.3' and xbmcaddon.Addon('skin.arctic.fuse.3').getAddonInfo('version') == '3.7.3', 'Reviewed AF3 required')
            need(xbmcaddon.Addon('script.skinvariables').getAddonInfo('version') == '2.3.20', 'Reviewed Skin Variables required')
            need(xbmcaddon.Addon('script.tvstreaming.switchselector').getAddonInfo('version') == '0.1.5', 'Reviewed selector required')
            names = ('Ricky', 'Christine', 'Guest')
            i = d.select(TITLE, list(names) + ['Exit'])
            if i < 0 or i >= len(names):return
            name = names[i]
            root = ps[name]
            path = safe(root, root/'addon_data/script.skinvariables/nodes/skin.arctic.fuse.3/skinvariables-shortcut-powermenu.json')
            checkpoint = safe(master, master/'addon_data/script.tvstreaming.configmanager'/('power-'+name+'.json'))
            check()
            live = read(path, 2097152)
            if checkpoint.exists():
                old = read(checkpoint, 2097152)
                _, proposed = power_route.plan(old, name)
                desired = power_route.restore(live, old, proposed, name)
                if not d.yesno(TITLE, 'Restore original '+name+' power menu?'):return
            else:
                old, desired = power_route.plan(live, name)
                if old == desired:
                    d.ok(TITLE, 'Already direct selector; no changes.');return
                if not d.yesno(TITLE, name+': '+power_route.inspect(old)+' to direct selector? Generated menu still requires supervised rebuild.'):return
            check()
            need(read(path, 2097152) == live, 'Menu changed since preview')
            if not checkpoint.exists():
                atomic(checkpoint, old)
            need(read(checkpoint, 2097152) == old, 'Checkpoint verification failed')
            check()
            need(read(path, 2097152) == live, 'Menu changed since checkpoint')
            atomic(path, desired)
            need(read(path, 2097152) == desired, 'Menu readback failed; checkpoint retained')
            d.ok(TITLE, 'Saved menu verified. Generated menu not verified. Reopen target under supervision before testing.')
            return
        if mode == 4:
            d.textviewer(TITLE, alignment.report(ps, active, read, safe, check))
            return
        if mode not in (0, 1):
            return
        base = safe(master, master/'addon_data'/'script.tvstreaming.configmanager')
        journal = safe(master, base/'repair.json')

        def target(name, kind):
            root = ps[name]
            relative = 'guisettings.xml' if kind == 'core' else 'addon_data/%s/settings.xml' % HELPER
            return safe(root, root/relative)

        if mode == 1:
            need(journal.is_file(), 'No manager recovery journal')
            before_journal = read(journal, 64000)
            data = json.loads(before_journal)
            plans = []
            for name, kind, entry in recovery_rows(data):
                path = target(name, kind)
                original_xml = read(path, 2000000)
                restored = undo(original_xml, entry['changes'], parse, kind == 'core')
                plans.append((path, original_xml, restored))
            if not d.yesno(TITLE, 'Restore the previous selected settings for ' + ', '.join(data['targets']) + '?'):
                return
            for path, before, after in plans:
                check()
                need(read(journal, 64000) == before_journal and read(path) == before, 'Concurrent target change')
                if before != after:
                    atomic(path, after)
                need(read(path) == after, 'Restore readback failed')
            data['state'] = 'restored'
            atomic(journal, json.dumps(data).encode('ascii'))
            d.ok(TITLE, 'Restore verified. Reopen target profiles.')
            return

        descriptors = rpc('Settings.GetSettings', {'level': 'expert'}).get('settings', [])
        known = {row['id']: row for row in descriptors if row.get('id') in runtime.KEYS}
        live = {k: (serialized(runtime.value(k, v.get('value'))), serialized(runtime.value(k, v.get('default')))) for k, v in known.items()}
        helper = None
        helper_ref = None
        reference_player = None
        try:
            helper = xbmcaddon.Addon(HELPER)
            if helper.getAddonInfo('version') == '6.22.9':
                helper_ref = helper.getSetting(HELPER_PREF)
                reference_player = s['reference'](master, helper.getSetting)
        except (OSError, RuntimeError, ValueError, s['Hold']):
            pass
        snaps = {name: a['snapshot'](p, check) for name, p in ps.items()}
        details = {}
        plans = {}
        lines = ['Cricky runtime and saved copies of the family profiles.',
                 'Selected repairs available for Ricky and Christine.']
        for name in NAMES:
            check()
            settings = snaps[name][0]
            lines_for_profile = []
            for kind, component in (('core', 'Kodi core'), ('helper', HELPER)):
                state = settings.get(component, ('absent', {}))
                core = kind == 'core'
                candidates = []
                for key in runtime.KEYS if core else (HELPER_PREF,):
                    ref, default = live.get(key, (None, None)) if core else (helper_ref, None)
                    old, status = current(state[1], key, default, core)
                    if old != ref or status != 'saved override':
                        lines_for_profile.append('%s: %s / Cricky %s [%s]' % (key, old or '?', ref or '?', status))
                    if state[0] == 'read' and name in ADULTS and ref is not None and old is not None and old != ref and managed_key(key, core) and valid_text(key, ref, core):
                        candidates.append((key, old, ref))
                if candidates:
                    path = target(name, kind)
                    before = read(path, 2000000)
                    after = before
                    repairs = []
                    for key, old, ref in candidates:
                        try:
                            after, change = patch(after, key, ref, parse, core)
                            if change:
                                repairs.append((change, old, ref))
                        except Hold:
                            lines_for_profile.append(key + ': repair withheld because the setting encoding differed')
                    if repairs:
                        need(undo(after, [r[0] for r in repairs], parse, core) == before, 'Rollback rehearsal failed')
                        plans[name, kind] = (path, before, repairs)
            if name in ADULTS:
                lines_for_profile.append('Playback definition: ' + (player_status(s, ps[name], reference_player) if reference_player is not None else 'Cricky reference could not be verified'))
            _, full = a['diff'](snaps[active], snaps[name])
            details[name] = '\n'.join([name] + lines_for_profile + ['', 'Redacted saved-settings comparison:'] + full)
            lines.append('%s: %d eligible settings' % (name, sum(len(plan[2]) for (n, _), plan in plans.items() if n == name)))
        lines.extend(('', 'Cricky live add-ons:'))
        for key in runtime.ADDONS:
            row = rpc('Addons.GetAddonDetails', {'addonid': key, 'properties': ['enabled', 'version']}).get('addon', {})
            info = runtime.addon_state(row)
            if info is not None and row.get('addonid') == key:
                lines.append('%s: %s %s' % (key, 'enabled' if info['enabled'] else 'disabled', info['version']))
        lines.extend(('', alignment.report(ps, active, read, safe, check)))
        d.textviewer(TITLE, '\n'.join(lines))
        while True:
            check()
            result = d.select(TITLE, list(NAMES) + ['Repair preview', 'Exit'])
            if result < 0 or result == len(NAMES) + 1:
                return
            if result == len(NAMES):
                break
            d.textviewer(TITLE, details[NAMES[result]])
        if not plans:
            d.ok(TITLE, 'No eligible differences.')
            return
        options = [(name, kind, change, old, new) for (name, kind), (_, _, repairs) in plans.items() for change, old, new in repairs]
        descriptions = ['%s | %s | %s to %s' % (name, x['key'], old, new) for name, _, x, old, new in options]
        d.textviewer(TITLE, 'Eligible settings only (not navigation or widget repairs):\n' + '\n'.join(descriptions))
        mode = d.select(TITLE, ['Apply all eligible adult settings', 'Select individual settings', 'Cancel'])
        manual = d.multiselect('Select individual settings', descriptions) if mode == 1 else None
        selection = alignment.batch_selection(mode, len(options), manual)
        if not selection or not d.yesno(TITLE, 'Apply %d reviewed eligible settings to the named adult profiles? Search and catalogue routes remain unchanged.' % len(selection)):
            return
        check()
        need(not journal.exists() or json.loads(read(journal, 64000)).get('state') == 'restored', 'Existing manager journal; restore or review first')
        base.mkdir(parents=True, exist_ok=True)
        data = {'version': 2, 'state': 'pending', 'targets': {}}
        final = {}
        for i in selection:
            name, kind, change, _, desired = options[i]
            key = change['key']
            core = kind == 'core'
            ref = serialized(runtime.value(key, rpc('Settings.GetSettingValue', {'setting': key}).get('value'))) if core else helper.getSetting(key)
            need(ref == desired, 'Cricky setting changed since preview')
            path, before, _ = plans[name, kind]
            need(read(path) == before, 'Target changed since preview')
            prior = final.get((name, kind), (path, before, before))[2]
            after, actual = patch(prior, key, desired, parse, core)
            need(actual == change, 'Preview changed')
            final[name, kind] = (path, before, after)
            data['targets'].setdefault(name, {}).setdefault(kind, {'changes': []})['changes'].append(actual)
        for (name, kind), (_, before, after) in final.items():
            entry = data['targets'][name][kind]
            need(len(after) <= 2000000 and undo(after, entry['changes'], parse, kind == 'core') == before, 'Recovery verification failed')
            entry.update(before_sha=digest(before), after_sha=digest(after))
        journal_bytes = json.dumps(data).encode('ascii')
        atomic(journal, journal_bytes)
        for path, before, after in final.values():
            check()
            need(read(journal, 64000) == journal_bytes and read(path) == before, 'Concurrent target change')
            atomic(path, after)
            need(read(path) == after, 'Settings readback failed')
        data['state'] = 'verified'
        atomic(journal, json.dumps(data).encode('ascii'))
        d.ok(TITLE, 'Saved settings and recovery journal verified. Reopen each target and capture runtime.')
    except Hold as e:d.ok(TITLE,'HOLD: '+str(e))
    except Exception:d.ok(TITLE,'HOLD: local configuration or RPC unsupported. Any recovery journal retained; no sensitive details shown.')
    finally:
        if opened:
            try:
                if xbmc.getCondVisibility('System.IsMaster'):xbmc.executebuiltin('Mastermode',True)
                if xbmc.getCondVisibility('System.IsMaster'):d.ok(TITLE,'HOLD: master mode still unlocked. Relock before switching.')
            except Exception:d.ok(TITLE,'HOLD: relock unverified. Restart Kodi before switching.')
if __name__=='__main__':
    import xbmc, xbmcgui
    active=xbmc.getInfoLabel('System.ProfileName')
    if active in ('Cricky','Standard'):
        choice=xbmcgui.Dialog().select(TITLE,['Runtime capture / comparison','Saved settings / selective repair','Exit'])
        if choice==0:
            import runtime
            runtime.main()
        elif choice==1:main()
    elif active in ('Ricky','Christine','Guest'):
        import runtime
        runtime.main()
    else:xbmcgui.Dialog().ok(TITLE,'Adult-supervised maintenance only. Child profiles unchanged.')
