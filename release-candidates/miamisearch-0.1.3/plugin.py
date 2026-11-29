"""Two independent native widget readers, no upstream calls."""
import sys
from urllib.parse import parse_qs
from pathlib import Path
import xbmc
import xbmcgui
import xbmcplugin
import xbmcvfs
import core

def main():
    handle=int(sys.argv[1])
    ok=False
    try:
        if xbmc.getInfoLabel('System.ProfileName').strip().casefold()!='diag':
            return
        args=parse_qs(sys.argv[2].lstrip('?'))
        token=args.get('token',[''])[0]
        row=args.get('row',[''])[0]
        path=Path(xbmcvfs.translatePath('special://profile/'))/'addon_data'/core.ADDON_ID/'snapshot.json'
        items=core.read_row(path,token,row)
        batch=[]
        for item in items:
            li=xbmcgui.ListItem(label=item.get('label',''),path=item['file'],offscreen=True)
            li.setArt(item['art'])
            info={'mediatype':item['type'],'title':item.get('title') or item.get('label',''),'plot':item.get('plot','')}
            if item.get('year'): info['year']=item['year']
            if item.get('rating'): info['rating']=item['rating']
            if item.get('genre'): info['genre']=item['genre']
            for key in ('mpaa','premiered'):
                if item.get(key): info[key]=item[key]
            if item.get('runtime'): info['duration']=item['runtime']
            li.setInfo('video',info)
            li.setProperty('TVStreaming.Miami.Meta',core.metadata(item))
            li.setProperty('IsPlayable','true' if row=='movie' else 'false')
            batch.append((item['file'],li,row=='tv'))
        if batch:
            xbmcplugin.addDirectoryItems(handle,batch,len(batch))
        xbmcplugin.setContent(handle,'tvshows' if row=='tv' else 'movies')
        ok=True
    finally:
        xbmcplugin.endOfDirectory(handle,succeeded=ok,cacheToDisc=False)

if __name__=='__main__':
    main()
