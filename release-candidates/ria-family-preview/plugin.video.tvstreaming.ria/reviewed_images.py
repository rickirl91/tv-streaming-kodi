"""Fixed public show image references for the three exact catalogue identities.
No runtime discovery, arbitrary URLs, playback routes, credentials or policy writes.
The references are public artwork links, not copies bundled in the add-on.
"""
from pathlib import Path
import catalogue as cat

# Ms. Rachel (2025): TMDb Season 1 cast/crew poster, TV Insider Netflix-series key art.
# Teletubbies (1997): IMDb original-series poster, GQ Japan 2014 original-series image.
# Clangers (2015): TV Time / TVDB 2015 poster, BBC Player Clangers brand image.
# See candidate README for exact source pages. Prefer existing matched TMDb paths.
REVIEWED = {
    'ms-rachel': (
        'https://image.tmdb.org/t/p/w500/jP9CpIPLfjeoYxymaD8Trm3DYa9.jpg',
        'https://ntvb.tmsimg.com/assets/p29262461_b_h10_ab.jpg?h=720&w=1280',
    ),
    'teletubbies': (
        'https://m.media-amazon.com/images/M/MV5BZWM5ZjNkOWItNmU0Zi00YzdiLTg0MTAtMzkxMTZmZGI4NmQ2XkEyXkFqcGc%40._V1_FMjpg_UX1000_.jpg',
        'https://media.gqjapan.jp/photos/5d2719c11e86ab00088f831c/master/w_1600%2Cc_limit/teletubbies.jpg',
    ),
    'clangers': (
        'https://artworks.thetvdb.com/banners/posters/5d34d6ed367a3.jpg',
        'https://player.bbc.com/static/1585642051-78d076a82b29f32688332acaedec39aea9cac4cd.jpg',
    ),
}

def images(data,key):
    """Only add static reviewed links to titles already in the visible catalogue."""
    cat.title(data,key)
    poster,hero=REVIEWED.get(key,('',''))
    return cat.poster(data,key) or poster,cat.backdrop(data,key) or hero

def list_art(data,key):
    poster,hero=images(data,key)
    poster=poster or str(Path(__file__).parent/'resources'/'media'/(key+'.png'))
    art={'poster':poster,'thumb':poster,'icon':poster}
    if hero:art.update(fanart=hero,landscape=hero)
    return art

def coverage(data):
    pairs=[images(data,k) for k in cat.shown(data,'all')]
    return sum(bool(p) for p,h in pairs),sum(bool(h) for p,h in pairs)
