"""Native switch compatibility guard; only reviewed upstream code fingerprints.
Never imports or executes Skin Variables source. No full integrity claim.
2.3.23 native switching is separate from unaccepted generator mutation.
"""
import hashlib
from pathlib import Path
import xbmcaddon
import xbmcvfs

REVIEWED = {'2.3.23': {'commit': 'b9a93466a727991c496e5a6d91d753716246ce30', 'files': {'script.py': 'bb394d50a46ddae48f24b7840c1826c55a3b6586eb2922ced91e14f3de98d3de', 'resources/lib/shortcuts/node/lookup.py': 'b9f09a7f1cce84713419b77170cba7b24662c0207e43494599baa898b505c572', 'resources/lib/shortcuts/template/build.py': 'e7950d4cf77e2ae2813b221ebd22cc8e96dc6ced679a266ae591a6fb549d0cda', 'resources/lib/shortcuts/template/document.py': 'c68dc268784d8419319b9307e41221109b696d3b2ff0f269fb0d23a4b1af7b3e', 'resources/lib/shortcuts/template/part.py': '082f269db7d40083e8a55245dc15f7128620910988da4080585aa0df2f26500e', 'resources/lib/scriptwindow/controller.py': 'ba38700684a9d58d6727cca13603eaa8523ec1f44c915370e50b87ee974c82bc', 'resources/lib/xmlhelper/skin.py': '2d5d27ca5e8f29296f20c26ec5d2b106ddc3b99061a2aeee84e554a888ad568b'}}, '2.3.22': {'commit': '83066cfa321fa9b3087f0a2f5d5a00c86577a454', 'files': {'script.py': 'bb394d50a46ddae48f24b7840c1826c55a3b6586eb2922ced91e14f3de98d3de', 'resources/lib/shortcuts/node/lookup.py': '6ae2d012319bb61f9501aa62fea1233497298f09e2b122dca52a8935462865c3', 'resources/lib/shortcuts/template/build.py': '36ba62559f245664c77c8a5bd8de253fd71b46608e2ec9640bb2725eb246b054', 'resources/lib/shortcuts/template/document.py': 'd6434418e48593273c78198f94ea75632b5b5154adfff03a155001cd6cf531e5', 'resources/lib/shortcuts/template/part.py': '49a821d59b59161fe09db47a8f6ccadd4233aa05d15d629011af6cab79e0fc7a', 'resources/lib/scriptwindow/controller.py': 'ba38700684a9d58d6727cca13603eaa8523ec1f44c915370e50b87ee974c82bc', 'resources/lib/xmlhelper/skin.py': '1cb6224de4ba17ecff2c6d7cf760e907f396bf683088b0121b90c7d7ec413aa5'}}, '2.3.21': {'commit': '160cfd3021b36d950e54c59c3a65e9172948147a', 'files': {'script.py': 'bb394d50a46ddae48f24b7840c1826c55a3b6586eb2922ced91e14f3de98d3de', 'resources/lib/shortcuts/node/lookup.py': '6ae2d012319bb61f9501aa62fea1233497298f09e2b122dca52a8935462865c3', 'resources/lib/shortcuts/template/build.py': '36ba62559f245664c77c8a5bd8de253fd71b46608e2ec9640bb2725eb246b054', 'resources/lib/shortcuts/template/document.py': 'd6434418e48593273c78198f94ea75632b5b5154adfff03a155001cd6cf531e5', 'resources/lib/shortcuts/template/part.py': '49a821d59b59161fe09db47a8f6ccadd4233aa05d15d629011af6cab79e0fc7a', 'resources/lib/scriptwindow/controller.py': 'ba38700684a9d58d6727cca13603eaa8523ec1f44c915370e50b87ee974c82bc', 'resources/lib/xmlhelper/skin.py': '1cb6224de4ba17ecff2c6d7cf760e907f396bf683088b0121b90c7d7ec413aa5'}}, '2.3.20': {'commit': '18d63b7ea5300272ec80965498e7c5bac2e5b87d', 'files': {'script.py': 'bb394d50a46ddae48f24b7840c1826c55a3b6586eb2922ced91e14f3de98d3de', 'resources/lib/shortcuts/node/lookup.py': '6ae2d012319bb61f9501aa62fea1233497298f09e2b122dca52a8935462865c3', 'resources/lib/shortcuts/template/build.py': '36ba62559f245664c77c8a5bd8de253fd71b46608e2ec9640bb2725eb246b054', 'resources/lib/shortcuts/template/document.py': 'd6434418e48593273c78198f94ea75632b5b5154adfff03a155001cd6cf531e5', 'resources/lib/shortcuts/template/part.py': '49a821d59b59161fe09db47a8f6ccadd4233aa05d15d629011af6cab79e0fc7a', 'resources/lib/scriptwindow/controller.py': '98b9d10b4ee0e666f5663b76edcb828f8f2991ca85dc58f4e4eda7b28bbe87ef', 'resources/lib/xmlhelper/skin.py': '1cb6224de4ba17ecff2c6d7cf760e907f396bf683088b0121b90c7d7ec413aa5'}}}

def check(generator=False):
    """Return exact reviewed native version, otherwise fail closed."""
    try:
        addon=xbmcaddon.Addon('script.skinvariables')
        version=addon.getAddonInfo('version')
        entry=REVIEWED.get(version)
        if entry is None:
            raise ValueError('Skin Variables version not reviewed.')
        if generator and version=='2.3.23':
            raise ValueError('Skin Variables 2.3.23 menu generation has not been accepted; no menu changes made.')
        expected=Path(xbmcvfs.translatePath('special://home/addons/script.skinvariables/'))
        folder=Path(xbmcvfs.translatePath(addon.getAddonInfo('path')))
        if folder.resolve()!=expected.resolve() or not folder.is_dir() or any(p.is_symlink() for p in (folder,*folder.parents)):
            raise ValueError('Unexpected Skin Variables add-on path.')
        for name,sha in entry['files'].items():
            file=folder/name
            if any(p.is_symlink() for p in (file,*file.parents)) or not file.is_file() or file.stat().st_size>1048576:
                raise ValueError('Skin Variables code unavailable: '+name.rsplit('/',1)[-1])
            if hashlib.sha256(file.read_bytes()).hexdigest()!=sha:
                raise ValueError('Skin Variables source differs: '+name.rsplit('/',1)[-1])
        return version
    except ValueError:raise
    except Exception:raise ValueError('Skin Variables compatibility unavailable.') from None
