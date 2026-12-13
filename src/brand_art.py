"""AIRSTINT brand artwork drawn with PIL: the app badge, the wordmark, the Barlow fonts and the
'Recentering' card. Standalone on purpose (only PIL and the standard library), so the overlay and
its tests do not depend on the retiring Carbon dashboard module.

The colours and layout numbers match the Carbon look the overlay shipped with.
"""
from functools import lru_cache
from pathlib import Path
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

STOP = '#FF5247'
LINE = '#262A31'
DIM = '#7E8692'
SILVER = '#AEB7C4'
WHITE = '#F1F3F6'
UNLIT = '#25292F'

_FONT_FILES = {
    'display': 'BarlowCondensed-SemiBold.woff2',
    'title': 'BarlowCondensed-BoldItalic.woff2',
    'body': 'Barlow-Regular.woff2',
    'small': 'BarlowSemiCondensed-SemiBold.woff2',
}


def _root():
    return Path(getattr(sys, '_MEIPASS', None) or Path(__file__).resolve().parent.parent)


@lru_cache(maxsize=1)
def assets():
    """The badge and the white wordmark, as RGBA images. A missing file gives None for that name."""
    root = _root() / 'assets' / 'branding' / 'airstint'
    found = {}
    for name, filename in (('badge', 'app-icon.png'), ('wordmark', 'wordmark-white.png')):
        try:
            with Image.open(root / filename) as img:
                found[name] = img.convert('RGBA')
        except OSError:
            found[name] = None
    return found


def dashboard_icon():
    """The badge at 512 x 512, or None when the badge file is missing."""
    badge = assets().get('badge')
    if badge is None:
        return None
    return badge.resize((512, 512), Image.Resampling.LANCZOS)


@lru_cache(maxsize=96)
def font(size, kind='body'):
    try:
        return ImageFont.truetype(str(_root() / 'assets' / 'fonts' / _FONT_FILES.get(kind, _FONT_FILES['body'])), size)
    except OSError:
        return ImageFont.load_default()


def _spaced(draw, x, y, text, fnt, fill, spacing):
    """Draw text vertically centred on y, one character at a time when letter spacing is asked for."""
    if not spacing:
        draw.text((x, y), text, font=fnt, fill=fill, anchor='lm')
        return
    cursor = float(x)
    for char in text:
        draw.text((cursor, y), char, font=fnt, fill=fill, anchor='lm')
        cursor += draw.textlength(char, font=fnt) + spacing


def _led_sprite(color, radius=6):
    """A lit status dot with a soft glow, supersampled for smooth edges."""
    s, pad = 4, 10
    size = radius * 2 + pad * 2
    sheet = Image.new('RGBA', (size * s, size * s), (0, 0, 0, 0))
    c, r = size * s // 2, radius * s
    glow = Image.new('RGBA', sheet.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((c - r - s * 2, c - r - s * 2, c + r + s * 2, c + r + s * 2), fill=color + 'C0')
    sheet.alpha_composite(glow.filter(ImageFilter.GaussianBlur(4.5 * s)))
    ImageDraw.Draw(sheet).ellipse((c - r, c - r, c + r, c + r), fill=color)
    return sheet.reduce(s)


def recenter_image(lamps):
    """The 840 x 420 'Recentering' card. `lamps` (0 to 5) is how many of the five lamps are lit, and
    it is also the number of seconds shown."""
    width, height = 840, 420
    image = Image.new('RGBA', (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((5, 5, 834, 414), radius=34, fill=(12, 14, 18, 247), outline=LINE, width=2)

    led = _led_sprite(STOP)
    image.alpha_composite(led, (int(58 - led.width / 2), int(59 - led.height / 2)))
    _spaced(draw, 81, 59, 'RECENTERING', font(22, 'small'), STOP, 22 * .16)

    _spaced(draw, 46, 126, 'Keep looking ahead', font(58, 'title'), WHITE, 0)

    for index in range(5):
        x = 48 + index * 150
        draw.rounded_rectangle((x, 192, x + 132, 264), radius=14, fill=STOP if index < lamps else UNLIT)

    value, unit = str(lamps), 'S'
    number_font, unit_size = font(78, 'display'), max(15, round(78 * .34))
    _spaced(draw, 48, 333, value, number_font, WHITE, 0)
    gap = 78 * .25
    unit_x = 48 + draw.textlength(value, font=number_font) + gap
    _spaced(draw, unit_x, 333 + 78 * .12, unit, font(unit_size, 'small'), DIM, unit_size * .08)

    _spaced(draw, 184, 315, 'The wheel appears where you are looking.', font(27), SILVER, 0)
    _spaced(draw, 184, 355, 'Open the dashboard to cancel on Drive.', font(24), DIM, 0)
    return image
