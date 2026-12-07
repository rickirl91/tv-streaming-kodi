"""Small display-only helpers; no networking or image decoding."""
import hashlib
import re

def card_asset(channel):
    if not isinstance(channel,str) or not re.fullmatch(r'UC[A-Za-z0-9_-]{22}',channel):
        return 'youtube_v3_card_index.png'
    shade=hashlib.sha256(channel.encode('ascii')).digest()[0]%8
    return 'youtube_v3_card_%d.png'%shade

def duration_label(value):
    if isinstance(value,str):
        m=re.fullmatch(r'PT(?:(\d{1,3})H)?(?:(\d{1,2})M)?(?:(\d{1,2})S)?',value)
        if not m:return ''
        value=sum(int(x or 0)*y for x,y in zip(m.groups(),(3600,60,1)))
    if type(value) is not int or not 0<value<=86400:return ''
    h,r=divmod(value,3600);m,s=divmod(r,60)
    return '%d:%02d:%02d'%(h,m,s) if h else '%d:%02d'%(m,s)
