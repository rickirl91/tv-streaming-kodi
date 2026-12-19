"""Build the isolated review ZIP from the exact tracked base; no deployment."""
from pathlib import Path
from art_assets import assets
import hashlib, zipfile, ast, xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
BASE=ROOT/'plugin.video.tvstreaming.curated-0.5.32~rc1.zip'
OUTPUT=HERE/'build'/'plugin.video.tvstreaming.curated-0.5.39~rc1.zip'
PREFIX='plugin.video.tvstreaming.curated/'
def build():
    # Match the tracked Git blob, not a similarly named replacement.
    raw=BASE.read_bytes()
    if hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()!='70312df76174a3a8409ab6dddd0b286d931e667d':
        raise ValueError('Wrong base package')
    overlays={PREFIX+p.relative_to(HERE/'overlay').as_posix():p.read_bytes()
              for p in (HERE/'overlay').rglob('*')
              if p.is_file() and '__pycache__' not in p.relative_to(HERE/'overlay').parts
              and p.suffix not in ('.pyc', '.pyo')}
    overlays.update({PREFIX+k:v for k,v in assets().items()})
    with zipfile.ZipFile(BASE) as old:
        assert old.testzip() is None
        entries={info.filename:old.read(info) for info in old.infolist()}
    entries.update(overlays)
    # Preserve the existing supervised Cricky test and bind its one handoff to the observer.
    helper=PREFIX+'youtube_parent_playback.py'
    old=entries[helper].decode('utf-8')
    anchor='        launch(target)\n        return True'
    if old.count(anchor)!=1:raise ValueError('Unexpected parent playback helper')
    entries[helper]=old.replace(anchor,"        from youtube_parent_observe import observe\n        return observe(video,guard,dialog,lambda:launch(target))").encode('utf-8')
    # Optional injected controller factory; production default remains fail-closed.
    watchdog=PREFIX+'ross_watchdog.py'
    source=entries[watchdog].decode('utf-8')
    for before,after in [
        ('''        self.started = False

    def onAVStarted(self):
        with self.started_lock:
            self.started = True

    def consume_start(self):
        with self.started_lock:
            result = self.started
            self.started = False
            return result''',
         '''        self.started = 0

    def onAVStarted(self):
        with self.started_lock:
            self.started = min(2, self.started + 1)

    def consume_starts(self):
        with self.started_lock:
            result = self.started
            self.started = 0
            return result

    def consume_start(self):
        return bool(self.consume_starts())'''),
        ('def service(request_async=None):','def service(request_async=None, controller_factory=None):'),
        ('    import youtube_dynamic\n','    controller = controller_factory(player) if controller_factory else None\n    import youtube_dynamic\n'),
        ('            active_status(player, watchdog)','            if controller is None or not controller.tick():\n                active_status(player, watchdog)'),
        ('        stop.set()','        try:\n            if controller is not None:controller.close()\n        finally:\n            stop.set()')
    ]:
        if source.count(before)!=1:raise ValueError('Unexpected watchdog source')
        source=source.replace(before,after)
    entries[watchdog]=source.encode('utf-8')
    directory=PREFIX+'directory.py'
    source=entries[directory].decode('utf-8')
    anchor='def main(handle,query):\n'
    if source.count(anchor)!=1:raise ValueError('Unexpected directory source')
    source=source.replace(anchor,anchor+''' if query.startswith('?youtube-select='):
  ok=False
  try:
   from youtube_selection import submit
   root=ross_context()
   q=parse_qs(query[1:],strict_parsing=True,max_num_fields=2)
   if set(q)!={'youtube-select','channel'} or any(len(v)!=1 for v in q.values()):raise ValueError('Invalid selection')
   ok=submit(xbmcgui.Window(10000),q['channel'][0],q['youtube-select'][0],ross_context,root)
  except Exception:pass
  finally:xbmcplugin.endOfDirectory(handle,succeeded=ok,cacheToDisc=False)
  return
''')
    entries[directory]=source.encode('utf-8')
    for name,value in entries.items():
        if name.endswith('.py'):ast.parse(value,filename=name)
        if name.endswith('.xml'):ET.fromstring(value)
    OUTPUT.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(OUTPUT,'w',zipfile.ZIP_DEFLATED) as out:
        for name,value in sorted(entries.items()):out.writestr(name,value)
    with zipfile.ZipFile(OUTPUT) as out:assert out.testzip() is None
    print(OUTPUT.name,hashlib.sha256(OUTPUT.read_bytes()).hexdigest())
    return OUTPUT
if __name__=='__main__':build()

