"""Read-only landscape wall, derived from the Ross poster wall. No playback dispatch."""
import sys
import time
from concurrent.futures import ThreadPoolExecutor
import xbmc
import xbmcgui
import xbmcaddon
import core as c
import youtube_miami as y
from default import ross_context,roots

GRID=50
MAX_PAGES=4  # <=96 video images on screen at once; no unbounded image cache.
PREFETCH=15

class YouTubeWall(xbmcgui.WindowXMLDialog):
    def onInit(self):
        try:
            self.root=ross_context();self.master=roots()[1]
            self.request=y.request_for(self.master);self.grid=self.getControl(GRID)
            self.modern=getattr(self.request,'schema_version',2)==3;self.background_art=None
            self.pages=[];self.history=[None];self.start=0;self.busy=False
            self.last_validation=0;self.stalled=False;self.pending=None;self.validation=None;self.pool=ThreadPoolExecutor(max_workers=1);self.load_first();self.setFocusId(GRID)
            if self.channel:
                import youtube_order
                try:youtube_order.visit(self.channel,self.root,ross_context)
                except Exception:pass
            self.schedule()
        except Exception:self.fail()

    def close(self):
        if getattr(self,"pending",None):self.pending[1].cancel()
        if getattr(self,"validation",None):self.validation[1].cancel()
        if getattr(self,"pool",None):self.pool.shutdown(wait=False)
        super().close()

    def fail(self):
        try:self.grid.reset()
        except Exception:pass
        self.close()

    def retrieve(self,cursor,force_refresh=False):
        if roots()[1]!=self.master or ross_context()!=self.root:raise ValueError('Profile changed')
        rows,nxt,complete,channels=y.fetch_page(self.request,self.root,ross_context,self.section,self.channel,cursor,force_refresh=force_refresh)
        return (rows,nxt,complete),channels

    def fetch(self,cursor,force_refresh=False):
        page,self.channels=self.retrieve(cursor,force_refresh=force_refresh);return page

    def schedule(self):
        if self.pending or self.stalled or not self.pages:return
        cursor=self.pages[-1][1]
        if cursor:self.pending=(cursor,self.pool.submit(self.retrieve_prefetch,cursor))

    def retrieve_prefetch(self,cursor):
        page,channels=self.retrieve(cursor)
        return page,channels,time.monotonic()

    def prefetched(self,cursor):
        if not self.pending:
            self.schedule();return None
        key,future=self.pending
        if key!=cursor:
            future.cancel();self.pending=None;self.schedule();return None
        if not future.done():return None
        self.pending=None
        page,channels,completed=future.result()
        if time.monotonic()-completed>=20:
            self.schedule();return None
        if ross_context()!=self.root or roots()[1]!=self.master:raise ValueError("Profile changed")
        self.channels=channels
        return page

    def load_first(self):
        if self.pending:self.pending[1].cancel();self.pending=None
        if self.validation:self.validation[1].cancel();self.validation=None
        self.history=[None];self.start=0;self.stalled=False
        self.pages=[self.fetch(None)];self.last_validation=time.monotonic()
        self.getControl(10).setLabel((y.clean_text(self.channels[self.channel].get('title'),100)+' · '+y.SECTIONS_MAP[self.section]) if self.channel and self.modern else y.clean_text(self.channels[self.channel].get('title'),150) if self.channel else y.SECTIONS_MAP[self.section])
        self.render();self.schedule()

    def items(self):return [v for page in self.pages for v in page[0]]

    def render(self,selected=None):
        items=self.items();ids=[v['id'] for v in items]
        if len(set(ids))!=len(ids):raise ValueError('Catalogue ordering changed')
        self.grid.reset();self.grid.addItems([y.video_item(xbmcgui,v,self.channels) for v in items])
        if items:self.grid.selectItem(ids.index(selected) if selected in ids else 0)
        self.status()
        self.update_background()

    def update_background(self):
        if not self.modern:return
        v=self.selected()
        art=y.hero_art(v or {},self.channels.get(v['channel'],{}) if v else self.channels.get(self.channel,{}),True)
        if art!=self.background_art:
            self.getControl(12).setImage(art,useCache=True)
            self.background_art=art

    def status(self):
        count=len(self.items());msg=('%d videos in view • Scroll for more' % count) if count else 'No eligible videos'
        if self.stalled:msg+=' • More uploads not yet available; reopen to refresh'
        self.getControl(11).setLabel(msg+' • Playback disabled')

    def selected(self):
        pos=self.grid.getSelectedPosition();items=self.items()
        return items[pos] if 0<=pos<len(items) else None

    def refresh_pages(self,cursors):
        # Worker never touches controls or mutable view state.
        if getattr(self.request,'schema_version',2)==3:
            return y.refresh_visible_pages(self.request,self.root,ross_context,self.section,self.channel,cursors)
        results=[self.retrieve(cursor,force_refresh=True) for cursor in cursors]
        return [page for page,_ in results],results[-1][1]

    def refresh_if_due(self):
        cursors=tuple(self.history[self.start:self.start+len(self.pages)])
        if self.validation:
            old,future=self.validation
            if not future.done():return
            self.validation=None
            fresh,channels=future.result() # Failure closes read-only wall on next action.
            if ross_context()!=self.root or roots()[1]!=self.master:raise ValueError('Profile changed')
            if old!=cursors:
                self.last_validation=0;return
            selected=self.selected();key=selected['id'] if selected else None
            if [[v['id'] for v in p[0]] for p in fresh]!=[[v['id'] for v in p[0]] for p in self.pages]:
                self.load_first();return
            changed=fresh!=self.pages
            self.pages=fresh;self.channels=channels;self.last_validation=time.monotonic()
            if changed:
                if self.pending:self.pending[1].cancel();self.pending=None
                self.render(key);self.schedule()
            return
        if time.monotonic()-self.last_validation>=20 and cursors:
            self.validation=(cursors,self.pool.submit(self.refresh_pages,cursors))

    def forward(self,key):
        if self.stalled:return
        last=self.pages[-1];cursor=last[1]
        if not cursor and not last[2] and not self.stalled:
            # Existing Worker contract: repeat current page to request more indexed uploads.
            # One attempt per visit; never loop or manufacture a cursor.
            tail_cursor=self.history[self.start+len(self.pages)-1]
            if tail_cursor is not None:self.fetch(None)  # existing refresh path
            fresh=self.fetch(tail_cursor,force_refresh=True)
            if [v['id'] for v in fresh[0]]!=[v['id'] for v in last[0]]:
                self.load_first();return
            self.pages[-1]=fresh;cursor=fresh[1]
            if not cursor:self.stalled=True;self.status();return
        if not cursor:self.stalled=True;self.status();return
        self.stalled=False
        index=self.start+len(self.pages)
        if index>=2048: self.stalled=True;self.status();return
        if cursor in self.history[:index]:raise ValueError('Cursor loop')
        page=self.prefetched(cursor)
        if page is None:return
        if not page[0]:self.stalled=True;self.status();return
        ids={v['id'] for v in self.items()}
        if any(v['id'] in ids for v in page[0]):self.load_first();return
        # Remember cursor only, not the evicted video metadata.
        self.history=self.history[:index]+[cursor]
        new=page[0];self.pages.append(page)
        self.grid.addItems([y.video_item(xbmcgui,v,self.channels) for v in new])
        if len(self.pages)>MAX_PAGES:
            removed=self.pages.pop(0)[0];self.start+=1
            for _ in removed:self.grid.removeItem(0)
        self.restore_focus(key);self.schedule()

    def backward(self,key):
        if not self.start:return
        page=self.fetch(self.history[self.start-1])
        if page[1]!=self.history[self.start] or not page[0]:self.load_first();return
        if any(v['id'] in {x['id'] for x in self.items()} for v in page[0]):self.load_first();return
        self.pages.insert(0,page);self.start-=1
        for v in reversed(page[0]):self.grid.addItem(y.video_item(xbmcgui,v,self.channels),0)
        if len(self.pages)>MAX_PAGES:
            removed=self.pages.pop()[0]
            for _ in removed:self.grid.removeItem(self.grid.size()-1)
        self.restore_focus(key)

    def restore_focus(self,key):
        ids=[v['id'] for v in self.items()]
        if key in ids and self.grid.getSelectedPosition()!=ids.index(key):self.grid.selectItem(ids.index(key))
        self.status()
        self.update_background()

    def onAction(self,action):
        a=action.getId()
        if a in (9,10,92,216):self.close();return
        if self.busy:return
        if a not in (1,2,3,4,5,6,104,105,117):return
        self.busy=True
        try:
            if ross_context()!=self.root:raise ValueError('Profile changed')
            self.refresh_if_due();self.update_background();v=self.selected()
            if not v:return
            if a==117:
                if xbmcgui.Dialog().select(y.clean_text(v.get('title'),150),['Toggle favourite','Cancel'])==0:
                    y.toggle_favourite(xbmcgui.Dialog(),self.root,self.master,v['channel'],v['id'],ross_context)
                    if self.section=='favourites':self.load_first()
                return
            pos=self.grid.getSelectedPosition()
            if a in (2,4,6,105) and pos>=len(self.items())-PREFETCH:self.forward(v['id'])
            elif a in (1,3,5,104) and pos<PREFETCH:self.backward(v['id'])
        except Exception:self.fail()
        finally:self.busy=False

    def onClick(self,control):
        if control!=GRID or self.busy:return
        try:
            v=self.selected()
            if not v:return
            if getattr(self.request,'schema_version',2)==3:
                from youtube_selection import submit
                if not submit(xbmcgui.Window(10000),v['channel'],v['id'],ross_context,self.root):
                    xbmcgui.Dialog().ok('YouTube','Protected playback is unavailable.')
                return
            channels=y.current_channels(self.request,self.root,ross_context)
            if v['channel'] not in channels or not y.verify_selection(self.request,v['channel'],v['id']) or ross_context()!=self.root:
                self.load_first();return
            details=y.clean_text(v.get('description') or v.get('plot'),1500)
            metadata=[]
            published=v.get('publishedAt') or v.get('published') or v.get('date')
            if isinstance(published,str):metadata.append(y.clean_text(published[:10],10))
            duration=v.get('durationSeconds',v.get('duration'))
            if type(duration) is int and 0<duration<=86400:metadata.append('%d:%02d' % divmod(duration,60))
            text=' | '.join(metadata)
            if details:text+=('\n\n' if text else '')+details
            xbmcgui.Dialog().textviewer(y.clean_text(v.get('title'),150) or 'YouTube video', (text+'\n\n' if text else '')+'Playback stays disabled. Use the context menu to manage favourites.')
        except Exception:self.fail()





class ChannelsWall(xbmcgui.WindowXMLDialog):
    """Native Kodi image/label composition; no new browsing or playback authority."""
    def onInit(self):
        try:
            self.root=ross_context();self.master=roots()[1]
            self.request=y.request_for(self.master)
            if getattr(self.request,'schema_version',2)!=3:raise ValueError('V3 required')
            self.grid=self.getControl(GRID);self.chosen=None;self.background_art=None
            self.reload()
            self.setFocusId(GRID)
        except Exception:self.close()

    def reload(self):
        if ross_context()!=self.root or roots()[1]!=self.master:raise ValueError('Profile changed')
        from youtube_order import ordered,configured_order
        fresh=y.current_channels(self.request,self.root,ross_context)
        previous=self.selected() if hasattr(self,'channels') else None
        self.channels=fresh;self.keys=[key for key,_ in ordered(fresh,configured_order(self.root))]
        self.grid.reset()
        self.grid.addItems([y.channel_item(xbmcgui,fresh[key]) for key in self.keys])
        if self.keys:self.grid.selectItem(self.keys.index(previous) if previous in self.keys else 0)
        self.getControl(11).setLabel('%d subscribed channels' % len(self.keys))
        self.checked=time.monotonic();self.update_background()

    def selected(self):
        pos=self.grid.getSelectedPosition()
        return self.keys[pos] if 0<=pos<len(self.keys) else None

    def update_background(self):
        key=self.selected()
        art=y.channel_banner(self.channels.get(key,{})) or y.local_art('youtube_v3_background.png')
        if art!=self.background_art:
            self.getControl(12).setImage(art,useCache=True);self.background_art=art

    def onAction(self,action):
        a=action.getId()
        if a in (9,10,92,216):self.close();return
        if a not in (1,2,3,4,5,6,104,105):return
        try:
            if ross_context()!=self.root or roots()[1]!=self.master:raise ValueError('Profile changed')
            if time.monotonic()-self.checked>=20:self.reload()
            self.update_background()
        except Exception:self.close()

    def onClick(self,control):
        if control!=GRID:return
        try:
            key=self.selected()
            if key is None:return
            if ross_context()!=self.root or roots()[1]!=self.master:raise ValueError('Profile changed')
            current=y.current_channels(self.request,self.root,ross_context)
            if key not in current:self.reload();return
            self.chosen=key;self.close()
        except Exception:self.close()


def main():
    args=sys.argv[1:]
    if len(args)==1 and args[0] in ('latest','favourites','discover','channels','shorts','unknown','all'):section,channel=args[0],None
    elif len(args)==2 and args[0] in y.CHANNEL_SECTIONS and y.CHANNEL_ID.fullmatch(args[1]):section,channel=args
    else:return
    root=ross_context();master=roots()[1]
    if xbmc.getSkinDir()!='skin.arctic.fuse.3' or c.home_stage(root)!='personal':return
    modern=getattr(y.request_for(master),'schema_version',2)==3
    path=xbmcaddon.Addon(c.ID).getAddonInfo('path')
    if section=='channels':
        if not modern:return
        chooser=ChannelsWall('RossYouTubeChannels.xml',path,'default','1080i')
        chooser.doModal();channel=getattr(chooser,'chosen',None);del chooser
        if not channel or ross_context()!=root or roots()[1]!=master:return
        section='wall'
    if modern and section=='wall':
        options=['wall','wallshorts','wallunknown','wallall']
        choice=xbmcgui.Dialog().select('Browse channel',[y.SECTIONS_MAP[x] for x in options])
        if choice<0 or ross_context()!=root or roots()[1]!=master:return
        section=options[choice]
    if not modern and section in y.NEW_SECTIONS:return
    short=modern and section in ('shorts','wallshorts')
    ui=YouTubeWall('RossYouTubeShortsV3.xml' if short else 'RossYouTubeWallV3.xml' if modern else 'RossYouTubeWall.xml',path,'default','1080i')
    ui.section=section;ui.channel=channel;ui.doModal();del ui

if __name__=='__main__':
    try:main()
    except Exception:xbmcgui.Dialog().ok('YouTube','Approved catalogue unavailable. Playback remains disabled.')
