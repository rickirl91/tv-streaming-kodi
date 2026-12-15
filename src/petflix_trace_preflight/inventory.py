"""Read-only inventory; no provider or checkpoint writes."""
import xbmcaddon
import checkpoint as cp

TRACES = {
    "plugin.video.themoviedb.helper/resources/service.py": "785919d28f6cfb48633714c16fb1856ad22c04a2cc0dbb43384f9b859d26fee0",
    "plugin.video.tmdbmovies/resources/lib/service.py": "1dc6730b49225adbb39b0a20b143bab636cb95b5fc7ca7e4a2ea8150f4d6ffdf",
    "plugin.video.tmdbmovies/resources/lib/entry.py": "b01656839766912d5087b1893c681d65943bb4b6f8a6b62c21ea4cc0199ed960",
    "plugin.video.youtube/resources/lib/youtube_plugin/kodion/service_runner.py": "c00b51a7b035075e93e943fe57c3973a0159d99f047180e8b63684186104a4bf",
    "script.embuary.helper/service.py": "4bc936af26b9047b1afa6441a82344b0c0cebebb8de035da46be8ab42fbc7f94"
}

def inspect(home, guard):
    guard()
    root = cp.safe(home, 'addons')
    lines = []
    for i, (name, expected) in enumerate(cp.TARGETS.items(), 1):
        guard()
        addon = name.split('/')[0]
        try:
            version = xbmcaddon.Addon(addon).getAddonInfo('version')
        except Exception:
            version = 'unavailable'
        lines.append(f'{i}. {name} (v{version})')
        try:
            digest = cp.sha(cp.safe(root, name).read_bytes())
            status = 'ORIGINAL' if digest == expected else 'KNOWN TRACE' if digest == TRACES[name] else 'DIFFERS'
            lines.extend([status, digest])
        except (OSError, ValueError) as exc:
            lines.append('UNREADABLE: ' + type(exc).__name__)
    guard()
    return '\n'.join(lines)

def verify_rollback(home, guard):
    """Verify isolated originals against pinned hashes, without writes."""
    import json
    guard()
    work = cp.safe(home, cp.WORKSPACE)
    cp.require(work.is_dir(), 'No isolated checkpoint workspace')
    cp.require(not cp.safe(work, 'install.lock').exists(), 'Transaction lock present')
    cp.require(json.loads(cp.safe(work, 'manifest.json').read_bytes()) == cp.RECEIPT, 'Receipt differs')
    root = cp.safe(home, 'addons')
    for index, (name, expected) in enumerate(cp.TARGETS.items()):
        guard()
        cp.require(cp.sha(cp.safe(work, 'o'+str(index)).read_bytes()) == expected, f'Rollback original {index+1} differs')
        live = cp.sha(cp.safe(root, name).read_bytes())
        cp.require(live in (expected, TRACES[name]), f'Live fingerprint {index+1} unknown')
    guard()
    return 'PASS: five checkpoint originals and receipt match pinned hashes. Live files are recognised. No writes performed. Restore permissions and runtime trace activity remain unverified.'
