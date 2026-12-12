"""Accepted Airstint driver-emblem motion, shared by native startup and export.

Artwork comes exclusively from the approved canonical icons and outlined text.
The three-second sequence matches the driver-motion reference, including its
2.10–3.00 second unified fade. No Centerline artwork is loaded here.
"""
from functools import lru_cache
from pathlib import Path
import sys
import io
import json
import zipfile
import hashlib
from PIL import Image, ImageChops, ImageDraw, ImageFilter

DURATION = 3.0
FRAME_RATE = 120
BACKGROUND = '#080A0E'
PALETTES = ('obsidian', 'cobalt')

class PreparedPlayback:
    """Present pre-rendered 120 Hz frames; image decoding stays off the draw path."""
    kind = 'pre-rendered-png-sequence'

    def __init__(self, folder=None):
        self.path=(Path(folder) if folder else resource_directory())/'startup-obsidian-120.zip'
        self.archive=zipfile.ZipFile(self.path)
        try:
            self.manifest=json.loads(self.archive.read('manifest.json'))
            if (self.manifest['fps']!=120 or self.manifest['frame_count']!=360
                    or len(self.manifest['frames'])!=360 or self.manifest['duration']!=3.0
                    or self.manifest['symbol']!='approved-four-finger-driver'):
                raise ValueError('Invalid startup frame sequence')
            approved=(self.path.parent/'obsidian-icon-1024.png').read_bytes()
            if hashlib.sha256(approved).hexdigest()!=self.manifest['icon_sha256']:
                raise ValueError('Startup sequence does not match approved icon artwork')
        except Exception:
            self.archive.close();raise

    @lru_cache(maxsize=16)
    def _decode(self, name):
        with Image.open(io.BytesIO(self.archive.read(name))) as image:
            return image.convert('RGB')

    def __call__(self, elapsed, size=(640,360), asset_dir=None):
        if tuple(size)!=tuple(self.manifest['size']):
            raise ValueError('Startup frame sequence size mismatch')
        index=min(359,max(0,int(float(elapsed)*120)))
        return self._decode(self.manifest['frames'][index])

    def close(self):
        self._decode.cache_clear()
        self.archive.close()

def prepare_playback():
    return PreparedPlayback()

def resource_directory():
    return Path(getattr(sys, '_MEIPASS', None) or Path(__file__).resolve().parent.parent) / 'assets' / 'branding' / 'airstint'

def progress(t, start, end):
    return min(1.0, max(0.0, (t-start)/(end-start)))

def smooth(p):
    return p*p*p*(p*(p*6-15)+10)

def state_at(elapsed):
    t = min(DURATION, max(0.0, float(elapsed)))
    leaving = smooth(progress(t, 2.10, DURATION))
    return {'opacity':1-leaving, 'scale':1-.018*leaving,
            'badge_enter':smooth(progress(t,.04,.78)),
            'word_reveal':smooth(progress(t,.30,1.03)),
            'light_sweep':smooth(progress(t,.78,1.55))}

STINT_CUT = 761 / 2048       # where AIR ends and STINT begins, along the italic slant, as a share of the wordmark width
STINT_SHEAR = .22            # the wordmark's forward lean (the same 0.22 the reveal uses)


@lru_cache(maxsize=12)
def _sprites(folder, scale, palette, stint=None):
    with Image.open(Path(folder)/(palette+'-icon-1024.png')) as source:
        badge=source.convert('RGBA').resize((round(224*scale),)*2,Image.Resampling.LANCZOS)
    with Image.open(Path(folder)/'wordmark-mask.png') as source:
        mask=source.convert('RGBA').getchannel('A')
        width=round(528*scale)
        mask=mask.resize((width,round(width*mask.height/mask.width)),Image.Resampling.LANCZOS)
    text=Image.new('RGBA',mask.size,'#F0F3FA')
    if stint:
        w,h=mask.size;cut=STINT_CUT*w;lean=STINT_SHEAR*h/2
        blue=Image.new('L',mask.size,0)
        ImageDraw.Draw(blue).polygon([(cut+lean,0),(w,0),(w,h),(cut-lean,h)],fill=255)
        text=Image.composite(Image.new('RGBA',mask.size,stint),text,blue)
    text.putalpha(mask)
    return badge,text

def _opacity(image, amount):
    if amount>=1:return image
    result=image.copy()
    result.putalpha(image.getchannel('A').point([round(v*amount) for v in range(256)]))
    return result

def render_frame(elapsed, size=(640,360), accent=None, asset_dir=None, palette='obsidian', transparent=False, pullback=True, stint=None):
    """Render the accepted motion at any timestamp, including 120 Hz samples.

    transparent=True leaves the background empty (straight-alpha RGBA) so only the emblem and wordmark are drawn;
    pullback=False skips the final 1.8 % shrink so the caller can apply it more cheaply (the VR overlay scales it);
    stint='#RRGGBB' colours the STINT half of the wordmark (AIR stays white)."""
    width,height=map(int,size)
    if width<1 or height<1:raise ValueError('Frame dimensions must be positive')
    if palette not in PALETTES:raise ValueError('Use the approved Obsidian or Cobalt palette')
    t=min(DURATION,max(0.0,float(elapsed)))
    output=Image.new('RGBA',(width,height),(0,0,0,0) if transparent else BACKGROUND)
    state=state_at(t)
    if t<=0 or state['opacity']<=0:return output
    s=min(width/1280,height/720)
    ox=(width-1280*s)/2;oy=(height-720*s)/2
    badge,text=_sprites(str(asset_dir or resource_directory()),s,palette,stint)
    layer=Image.new('RGBA',(width,height))
    entering=state['badge_enter']
    side=round(224*s)
    if entering<1:
        n=max(1,round(side*(.95+.05*entering)))
        badge=badge.resize((n,n),Image.Resampling.LANCZOS)
    layer.alpha_composite(_opacity(badge,entering),
        (round(ox+240*s+(side-badge.width)/2),round(oy+248*s+(side-badge.height)/2+12*s*(1-entering))))
    reveal=state['word_reveal'];text=text.copy();w,h=text.size
    if reveal<1:
        mask=Image.new('L',text.size,0);edge=(w+h*.22)*reveal
        ImageDraw.Draw(mask).polygon([(0,0),(edge,0),(edge-h*.22,h),(0,h)],fill=255)
        text.putalpha(ImageChops.multiply(text.getchannel('A'),mask))
    sweep=state['light_sweep']
    if 0<sweep<1:
        shine=Image.new('L',text.size,0);x=round(-w*.3+w*1.6*sweep);band=max(2,round(w*.065))
        ImageDraw.Draw(shine).polygon([(x,0),(x+band,0),(x+band-h*.22,h),(x-h*.22,h)],fill=90)
        shine=shine.filter(ImageFilter.GaussianBlur(max(1,7*s)))
        gleam=Image.new('RGBA',text.size,'white');gleam.putalpha(ImageChops.multiply(shine,text.getchannel('A')))
        text.alpha_composite(gleam)
    layer.alpha_composite(text,(round(ox+(512+16*(1-reveal))*s),round(oy+360*s-h/2)))
    if pullback and state['scale']<1:
        shrunk=layer.resize((round(width*state['scale']),round(height*state['scale'])),Image.Resampling.LANCZOS)
        layer=Image.new('RGBA',(width,height));layer.alpha_composite(shrunk,((width-shrunk.width)//2,(height-shrunk.height)//2))
    output.alpha_composite(_opacity(layer,state['opacity']))
    return output
