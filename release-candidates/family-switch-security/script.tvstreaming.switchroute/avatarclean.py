"""Optional reversible visual-only cleanup for six reviewed avatar JPEGs."""
import hashlib, io, json, os, re, zlib
from pathlib import Path
from xml.etree import ElementTree as ET
from PIL import Image, ImageFilter, ImageDraw
import xbmc, xbmcaddon

FAMILY = 'special://home/addons/script.tvstreaming.profileselector/resources/'
BASE = 'special://masterprofile/addon_data/script.tvstreaming.switchroute/avatars-0.1.5/'
SKIN = 'special://home/addons/skin.arctic.fuse.3/1080i/LoginScreen.xml'
# Exact original size and CRC from the reviewed Family Edition 0.1.1 ZIP.
# Bounding boxes cover only the baked-in names, away from the border and face.
ART = {
    'cricky': (76496,3483502720,(139,327,253,365)),
    'ricky': (62624,1624940998,(143,325,244,363)),
    'christine': (61802,3068732149,(115,325,278,363)),
    'ross': (68617,1893608681,(151,337,240,370)),
    'ria': (67626,1501026647,(165,329,225,366)),
    'guest': (50806,1024955429,(141,329,247,365)),
}
NAMES = tuple('avatar-'+n+'.jpg' for n in ART)

def sha(data): return hashlib.sha256(data).hexdigest()

def verify_original(name,data):
    size,crc,box=ART[name]
    if len(data)!=size or zlib.crc32(data)&0xffffffff!=crc:
        raise ValueError('Original avatar differs from reviewed Family Edition: '+name)
    with Image.open(io.BytesIO(data)) as im:
        if im.size!=(384,384) or im.format!='JPEG':raise ValueError('Unexpected avatar dimensions or format.')
        return im.convert('RGB')

def remove_name(im,box):
    # Detect the light lettering only in the reviewed rectangle, expand slightly
    # to remove its dark antialias/shadow, and interpolate from intact neighbours.
    # No face, crop, border, generation or network operation.
    x0,y0,x1,y1=box; w,h=im.size; pix=im.load()
    mask=Image.new('L',im.size); mp=mask.load()
    for y in range(y0,y1):
        for x in range(x0,x1):
            c=pix[x,y]
            if min(c)>=145 and max(c)-min(c)<=78:mp[x,y]=255
    mask=mask.filter(ImageFilter.MaxFilter(7)); mp=mask.load()
    pts={(x,y) for y in range(y0-3,y1+3) for x in range(x0-3,x1+3) if mp[x,y]}
    if not 120<=len(pts)<=7500:raise ValueError('Unexpected name mask; original image untouched.')
    result=im.copy(); out=result.load()
    dirs=((1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1))
    # Estimate each removed pixel from the nearest unaffected colour in each direction.
    for x,y in pts:
        samples=[]
        for dx,dy in dirs:
            for k in range(1,65):
                xx,yy=x+k*dx,y+k*dy
                if not 0<=xx<w or not 0<=yy<h:break
                if (xx,yy) not in pts:
                    samples.append((1.0/(k*k*(2 if dx and dy else 1)),pix[xx,yy]));break
        if not samples:raise ValueError('Name restoration mask too large.')
        weight=sum(a for a,_ in samples)
        out[x,y]=tuple(round(sum(a*c[j] for a,c in samples)/weight) for j in range(3))
    # Smooth the repaired pixels only; all surrounding artwork remains unchanged.
    for _ in range(8):
        src=result.copy(); p=src.load()
        for x,y in pts:
            out[x,y]=tuple(round((2*p[x,y][j]+p[x-1,y][j]+p[x+1,y][j]+p[x,y-1][j]+p[x,y+1][j])/6) for j in range(3))
    return result

def jpeg(im):
    b=io.BytesIO();im.save(b,format='JPEG',quality=96,subsampling=0);return b.getvalue()

def patch_login(raw):
    text=raw.decode('utf-8'); tree=ET.fromstring(text)
    if tree.tag!='window' or 'word.png' not in text or 'ribbon.gif' not in text or "Who's watching?" not in text:
        raise ValueError('Reviewed Peters+ startup branding required. No skin change.')
    if BASE in text:raise ValueError('Unexpected existing clean artwork references.')
    for n in NAMES:
        old=FAMILY+n; new=BASE+'clean/'+n
        count=text.count(old)
        refs=[e for e in tree.iter('texture') if (e.text or '').strip()==old]
        if count!=len(refs) or not 2<=count<=8:
            raise ValueError('Unexpected startup avatar references: '+n)
        text=text.replace(old,new)
    updated=ET.fromstring(text)
    # Structural proof: only texture text is changed, with all actions preserved.
    for e in updated.iter('texture'):
        if e.text and e.text.startswith(BASE+'clean/'):
            e.text=e.text.replace(BASE+'clean/',FAMILY,1)
    if ET.tostring(updated)!=ET.tostring(tree):raise ValueError('Unexpected startup XML changes.')
    return text.encode('utf-8')

def safe(p):
    if any(x.is_symlink() for x in (p,*p.parents)):raise ValueError('Unexpected avatar path.')
    return p

def paths(path):
    base=safe(path(BASE)); login=safe(path(SKIN)); source=safe(path(FAMILY))
    addon=safe(path(xbmcaddon.Addon('script.tvstreaming.profileselector').getAddonInfo('path'))/'resources')
    if os.path.normcase(os.path.realpath(source))!=os.path.normcase(os.path.realpath(addon)):
        raise ValueError('Unexpected family artwork directory.')
    return base,login,source

def read_json(p,read):return json.loads(read(safe(p)).decode('utf-8'))

def manifest(base,read,active=False):
    state=read_json(base/('active.json' if active else 'preview.json'),read)
    if set(state['files'])!=set(NAMES):raise ValueError('Incomplete preview inventory.')
    for n in NAMES:
        if sha(read(safe(base/'clean'/n)))!=state['files'][n]:raise ValueError('Preview artwork changed.')
    return state

def preview(base,login,source,read,atomic):
    if (base/'active.json').exists():
        manifest(base,read,True)
        return
    originals={n:verify_original(n,read(safe(source/('avatar-'+n+'.jpg')))) for n in ART}
    # Ensure target startup can be patched before generating anything.
    patch_login(read(login))
    cleaned={n:remove_name(im,ART[n][2]) for n,im in originals.items()}
    files={}
    for n,im in cleaned.items():
        name='avatar-'+n+'.jpg'; data=jpeg(im);atomic(safe(base/'clean'/name),data);files[name]=sha(data)
    # Side-by-side comparison at large enough size for manual approval.
    sheet=Image.new('RGB',(1920,760),(16,19,30)); draw=ImageDraw.Draw(sheet)
    draw.text((32,20),'PETERS+  |  ORIGINAL (TOP) / CLEAN PREVIEW (BOTTOM)',fill='white')
    for i,n in enumerate(ART):
        x=24+i*316
        for y,im in ((62,originals[n]),(407,cleaned[n])):
            sheet.paste(im.resize((290,290)),(x,y));draw.text((x+8,y+294),n.title(),fill='white')
    atomic(safe(base/'preview.jpg'),jpeg(sheet));atomic(safe(base/'preview.json'),json.dumps({'files':files},sort_keys=True).encode())

def apply(base,login,source,read,atomic,context):
    state=manifest(base,read)
    if (base/'active.json').exists():
        active=manifest(base,read,True)
        if sha(read(login))!=active['after']:raise ValueError('Startup changed after previous avatar application.')
        return
    # Verify original input and exact live XML; no changes to original images.
    for n in ART:verify_original(n,read(safe(source/('avatar-'+n+'.jpg'))))
    before=read(login); after=patch_login(before)
    backup=safe(base/'LoginScreen.original.xml')
    if backup.exists() and read(backup)!=before:raise ValueError('Existing avatar checkpoint differs. Restore or preserve it.')
    if not backup.exists():atomic(backup,before)
    if read(backup)!=before:raise OSError('Avatar checkpoint not verified.')
    context()
    if read(login)!=before or manifest(base,read)!=state:raise ValueError('Live context changed.')
    active={'files':state['files'],'before':sha(before),'after':sha(after)}
    try:
        atomic(login,after)
        atomic(safe(base/'active.json'),json.dumps(active,sort_keys=True).encode())
        if manifest(base,read,True)!=active or read(login)!=after:raise OSError('Avatar verification failed.')
    except Exception:
        if read(login)==after:atomic(login,before)
        marker=base/'active.json'
        if marker.exists() and not marker.is_symlink():marker.unlink()
        raise

def restore(base,login,read,atomic,context):
    marker=safe(base/'active.json')
    if not marker.exists():return False
    state=read_json(marker,read); backup=safe(base/'LoginScreen.original.xml');before=read(backup);live=read(login)
    if sha(before)!=state['before'] or sha(live)!=state['after'] or patch_login(before)!=live:
        raise ValueError('Startup XML changed; preserve current edits. No restore made.')
    context()
    if read(login)!=live:raise ValueError('Startup changed during restore.')
    atomic(login,before)
    marker.unlink()
    return True

def run(choice,context,path,read,atomic,d,title):
    context();base,login,source=paths(path)
    if choice==6:
        preview(base,login,source,read,atomic)
        d.ok(title,'Preview prepared. Original artwork and startup XML unchanged. Inspect the bottom row; Back returns to Kodi.')
        xbmc.executebuiltin('ShowPicture('+BASE+'preview.jpg)')
    elif choice==7 and d.yesno(title,'Apply only if you have inspected and accepted the clean preview. Original images are preserved. Restart Kodi afterward.'):
        apply(base,login,source,read,atomic,context);d.ok(title,'Both selectors now use the clean artwork. Fully quit and reopen Kodi.')
    elif choice==8 and d.yesno(title,'Restore only the verified original startup avatar references? Original images are untouched.'):
        changed=restore(base,login,read,atomic,context);d.ok(title,'Original avatar references restored. Restart Kodi.' if changed else 'No managed avatar changes to restore.')
