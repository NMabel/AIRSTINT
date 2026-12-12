"""Artifact-style fallback line art for the selected controller hand.

SteamVR's own Index SVG is preferred. This drawing is used only while that
artwork is unavailable, and follows the fallback sketch in Inputs.dc.html.
"""
from functools import lru_cache

from PIL import Image, ImageDraw, ImageOps

WIDTH, HEIGHT = 528, 580
_SCALE = 3
_K1 = '#0A0B0D'
_K2 = '#111317'
_K4 = '#23272E'
_LINE2 = '#3A404A'
_DIM = '#7E8692'
_SILVER = '#AEB7C4'
_WHITE = '#F1F3F6'


def _dashed(draw, points, fill, width, dash=5, gap=6):
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        dx, dy = x1 - x0, y1 - y0
        length = (dx * dx + dy * dy) ** .5
        if not length:
            continue
        ux, uy = dx / length, dy / length
        at = 0.0
        while at < length:
            end = min(length, at + dash)
            draw.line((round(x0 + ux * at), round(y0 + uy * at),
                       round(x0 + ux * end), round(y0 + uy * end)), fill=fill, width=width)
            at += dash + gap


@lru_cache(maxsize=2)
def fallback_image(hand='right'):
    """Draw the artifact's controller silhouette and leader lines; callouts are live UI keys."""
    s = _SCALE
    image = Image.new('RGBA', (WIDTH * s, HEIGHT * s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    leaders = ((105, 170, 56), (176, 185, 150), (236, 206, 244),
               (205, 222, 338), (248, 290, 432), (130, 420, 526))

    # Hand-held body and upper tracking shell from the artifact's placeholder SVG.
    device = Image.new('RGBA', (312 * s, HEIGHT * s), (0, 0, 0, 0))
    device_draw = ImageDraw.Draw(device)
    body = Image.new('RGBA', (170 * s, 350 * s), (0, 0, 0, 0))
    ImageDraw.Draw(body).rounded_rectangle((8 * s, 8 * s, 124 * s, 338 * s), radius=54 * s,
                                           fill=_K2, outline=_SILVER, width=3 * s)
    body = body.rotate(8, resample=Image.Resampling.BICUBIC, expand=False)
    device.alpha_composite(body, (92 * s, 210 * s))
    device_draw.ellipse((45 * s, 130 * s, 255 * s, 250 * s), fill=_K2, outline=_SILVER, width=3 * s)
    trigger = Image.new('RGBA', (48 * s, 120 * s), (0, 0, 0, 0))
    ImageDraw.Draw(trigger).rounded_rectangle((0, 0, 32 * s, 90 * s), radius=16 * s,
                                              fill=_K2, outline=_SILVER, width=3 * s)
    trigger = trigger.rotate(10, resample=Image.Resampling.BICUBIC, expand=False)
    device.alpha_composite(trigger, (232 * s, 245 * s))

    for box, degrees, center in (((158, 165, 194, 205), -18, (176, 185)),):
        shell = Image.new('RGBA', (box[2] - box[0] + 8, box[3] - box[1] + 8), (0, 0, 0, 0))
        ImageDraw.Draw(shell).ellipse((4, 4, shell.width - 4, shell.height - 4), outline=_WHITE, width=3)
        shell = shell.rotate(degrees, resample=Image.Resampling.BICUBIC, expand=False)
        device.alpha_composite(shell, (box[0] * s - 4 * s, box[1] * s - 4 * s))
    for x, y, r in ((105, 170, 19), (205, 222, 11), (236, 206, 11)):
        device_draw.ellipse(((x-r)*s, (y-r)*s, (x+r)*s, (y+r)*s), outline=_WHITE, width=3*s)
    _dashed(device_draw, [(x*s, y*s) for x, y in ((118, 330), (108, 400), (112, 470), (140, 520))],
            _DIM, 3*s, 3*s, 8*s)
    for x, y in ((105, 170), (176, 185), (236, 206), (205, 222), (248, 290), (130, 420)):
        device_draw.ellipse(((x-4)*s, (y-4)*s, (x+4)*s, (y+4)*s), fill=_WHITE)

    if hand == 'left':
        device = ImageOps.mirror(device)
    image.alpha_composite(device, (0, 0))
    for x, y, row in leaders:
        start_x = 312 - x if hand == 'left' else x
        _dashed(draw, ((round(start_x*s), round(y*s)), (312*s, round(row*s))), _LINE2, 2*s, 5*s, 6*s)

    return image.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)


def fallback_regions(hand='right', origin=(0, 0), scale=1.0):
    """Approximate clickable regions matching the six labeled areas in the fallback sketch."""
    ox, oy = origin

    def x(value):
        return 312 - value if hand == 'left' else value

    def ellipse(cx, cy, rx, ry):
        return ('ellipse', ox + x(cx) * scale, oy + cy * scale, rx * scale, ry * scale, 0.0)

    def poly(points):
        return ('poly', [(ox + x(px) * scale, oy + py * scale) for px, py in points])

    return {
        'stick': ellipse(105, 170, 27, 24),
        'pad': ellipse(176, 185, 45, 30),
        'b': ellipse(236, 206, 18, 16),
        'a': ellipse(205, 222, 18, 16),
        'trigger': poly(((232, 245), (264, 245), (272, 320), (232, 330))),
        'grip': poly(((104, 305), (211, 288), (218, 420), (177, 518), (137, 520), (108, 466))),
        'slide': ellipse(176, 185, 54, 39),
        'curl': poly(((116, 330), (206, 330), (190, 460), (140, 485))),
        'tight': poly(((122, 370), (204, 370), (178, 474), (140, 488))),
    }
