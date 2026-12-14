"""The two built-in wheel designs, shared by the headset and preview."""
from functools import lru_cache

from PIL import Image
import paths
import wheel_mesh


@lru_cache(maxsize=8)
def _airstint(size):
    path = paths.RESOURCE / 'assets' / 'wheels' / 'airstint.png'
    with Image.open(path) as source:
        image = source.convert('RGBA')
        image.thumbnail((size, size), Image.Resampling.LANCZOS)
    return image


def render(style='airstint', angle=0, size=512):
    if style == 'legacy':
        return wheel_mesh.render_wheel(angle, size)
    image = _airstint(size)
    return image.rotate(angle, resample=Image.Resampling.BICUBIC) if angle else image.copy()
