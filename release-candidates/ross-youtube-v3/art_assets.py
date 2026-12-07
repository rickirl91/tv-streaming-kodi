"""Generate original neutral and branded gradients at build time (stdlib only)."""
import math, struct, zlib

def png(width,height,fn):
    def chunk(tag,data):
        return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(tag+data)&0xffffffff)
    rows=[]
    for y in range(height):
        row=bytearray([0])
        for x in range(width):row.extend(fn(x,y,width,height))
        rows.append(row)
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',width,height,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(b''.join(rows),6))+chunk(b'IEND',b'')

PALETTES=((105,34,65),(32,76,108),(37,89,80),(104,69,37),(77,50,112),(45,70,95),(109,54,49),(39,87,107))
def gradient(color):
    def pixel(x,y,w,h):
        u=x/max(1,w-1);v=y/max(1,h-1)
        light=max(0,1-math.hypot((u-.22)*1.1,(v-.3)*.65))
        band=8 if u+v*.45>.95 else 0
        return tuple(min(255,int(17+(c-17)*(.22+.68*light)+band)) for c in color)+(255,)
    return pixel

def scrim(x,y,w,h):
    u=x/max(1,w-1);v=y/max(1,h-1)
    alpha=int(172+62*v+12*(1-u))
    return (8,10,17,min(247,alpha))

def assets():
    neutral=png(960,540,gradient((44,66,91)))
    # Remote artwork is rendered underneath this dark translucent scrim by Kodi.
    overlay=png(256,144,scrim)
    cards={'youtube_v3_card_%d.png'%i:png(640,360,gradient(color)) for i,color in enumerate(PALETTES)}
    cards['youtube_v3_card_index.png']=png(640,360,gradient((55,76,102)))
    cards['youtube_v3_background.png']=neutral
    skin={**cards,'youtube_v3_scrim.png':overlay,'youtube_v3_duration.png':png(4,4,lambda *_:(12,14,20,225))}
    return {**{'resources/media/'+k:v for k,v in cards.items()},
            **{'resources/skins/default/media/'+k:v for k,v in skin.items()}}
