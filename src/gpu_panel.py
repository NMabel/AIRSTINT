"""Draws the AIRSTINT panel's live parts on the GPU every frame, over a cached static picture.

The static layer (everything that only changes when you click or change a setting) is drawn once with PIL and kept
as a texture. What moves while driving - pedal bars and numbers, steering ring, wheel, angle readout, arrows - is
described by carbon_dashboard.live_spec() and drawn here as textured quads. One renderer serves both the SteamVR
overlay (render into a texture handed to SteamVR) and the desktop window (render to the window).

Coordinates are panel pixels, origin top-left, exactly as the PIL drawing uses. A GL context belongs to one thread;
create and use a renderer on that thread only.
"""
import math
from collections import OrderedDict

import carbon_dashboard as cd
import page_drive as wl

W, H = cd.WIDTH, cd.HEIGHT


def _solid(color):
    """A 1 x 1 picture of one colour, for stretching into a bar body."""
    from PIL import Image
    return Image.new('RGBA', (1, 1), color)

VERTEX = '''
#version 330
in vec2 p;                       // unit square, (0,0) = top-left of the sprite
uniform vec2 panel;              // panel size in pixels
uniform vec2 centre;             // sprite centre in panel pixels
uniform vec2 size;               // sprite size in pixels
uniform float turn;              // clockwise rotation on screen, radians
out vec2 uv;
void main() {
    vec2 local = (p - .5) * size;
    float c = cos(turn), s = sin(turn);
    vec2 px = centre + vec2(local.x * c - local.y * s, local.x * s + local.y * c);
    uv = p;                      // texture row 0 is the top of the picture
    gl_Position = vec4(px.x / panel.x * 2. - 1., 1. - px.y / panel.y * 2., 0., 1.);
}
'''
FRAGMENT = '''
#version 330
uniform sampler2D tex;
in vec2 uv;
out vec4 colour;
void main() { colour = texture(tex, uv); }
'''


class GpuPanelRenderer:
    def __init__(self, ctx, smooth=False):
        """smooth=True is for a window that scales the panel: linear filtering and mipmaps on the static layer."""
        import moderngl
        self.mgl, self.ctx, self.smooth = moderngl, ctx, smooth
        self.program = ctx.program(vertex_shader=VERTEX, fragment_shader=FRAGMENT)
        import struct
        self.quad = ctx.vertex_array(self.program, [(ctx.buffer(struct.pack('8f', 0, 0, 1, 0, 0, 1, 1, 1)), '2f', 'p')])
        self.program['panel'].value = (W, H)
        self.static = None
        self.sprites = {}                      # kind -> OrderedDict(key -> texture)
        self.sprites_created = 0               # counts first draws of a sprite (they are the risky moments)
        self.target = self.fbo = None
        self.submitted_target = self.submitted_fbo = None

    # ----- textures --------------------------------------------------------------------------------

    def _filter(self, linear):
        return (self.mgl.LINEAR, self.mgl.LINEAR) if linear else (self.mgl.NEAREST, self.mgl.NEAREST)

    def set_static(self, image):
        """Replace the cached static picture (a full-size RGBA image from render_panel(layer='static'))."""
        if image.mode != 'RGBA':
            image = image.convert('RGBA')
        if self.static is None or self.static.size != image.size:
            if self.static is not None:
                self.static.release()
            self.static = self.ctx.texture(image.size, 4)
        self.static.write(image.tobytes())
        if self.smooth:
            self.static.build_mipmaps()
            self.static.filter = (self.mgl.LINEAR_MIPMAP_LINEAR, self.mgl.LINEAR)
            self.static.anisotropy = 4.0
        else:
            self.static.filter = self._filter(False)

    def _sprite(self, kind, key, make, limit, linear=False):
        """A texture for a PIL sprite, made on first use. Straight-alpha images are uploaded premultiplied."""
        cache = self.sprites.setdefault(kind, OrderedDict())
        texture = cache.get(key)
        if texture is not None:
            cache.move_to_end(key)
            return texture
        image = make()
        self.sprites_created += 1
        texture = self.ctx.texture(image.size, 4, image.convert('RGBa').tobytes())
        texture.filter = self._filter(linear or self.smooth)
        cache[key] = texture
        while len(cache) > limit:
            cache.popitem(last=False)[1].release()
        return texture

    # ----- drawing ---------------------------------------------------------------------------------

    def _quad(self, texture, x, y, turn=0.0, centre=None, size=None):
        """Draw a texture with its top-left corner at (x, y), or centred on `centre`, turned clockwise by `turn`. `size` stretches it."""
        width, height = size or texture.size
        cx, cy = centre if centre else (x + width / 2, y + height / 2)
        self.program['centre'].value = (cx, cy)
        self.program['size'].value = (width, height)
        self.program['turn'].value = turn
        texture.use(0)
        self.quad.render(self.mgl.TRIANGLE_STRIP)

    def draw(self, spec):
        """Draw the static picture and the live parts into whatever framebuffer is bound."""
        ctx, cd_ = self.ctx, cd
        self.program['tex'].value = 0
        if self.static is not None:
            ctx.disable(self.mgl.BLEND)
            self._quad(self.static, 0, 0)
        if not spec:
            return
        ctx.enable(self.mgl.BLEND)
        ctx.blend_func = self.mgl.ONE, self.mgl.ONE_MINUS_SRC_ALPHA        # sprites are premultiplied
        if spec.get('kind') == 'feel':
            import page_feel
            dot = self._sprite('feel_dot', True, page_feel.dot_sprite, 1, linear=True)
            self._quad(dot, 0, 0, centre=spec['dot'])
            return
        dy, dim = spec.get('dy', 0), bool(spec.get('dim'))
        for pedal in spec['pedals']:
            color = pedal['color']
            for piece in wl.fill_pieces(color, pedal['fill']):
                kind, y = piece[0], piece[1] + dy
                if kind == 'body':
                    body = self._sprite('fill', (color, 'body'), lambda c=color: _solid(c), 4)
                    self._quad(body, pedal['x'], y, size=(wl.PEDAL_W, piece[2]))
                else:
                    cap = self._sprite('fill', (color, kind), lambda c=color, k=kind: wl.pedal_caps()[c][0 if k == 'top' else 1], 8)
                    self._quad(cap, pedal['x'], y)
            key = (pedal['percent'], dim, spec.get('text_scale', 1))
            texture = self._sprite('pedal', key, lambda k=key: wl.number_sprite('pedal', *k)[0], 128)
            dx, off_y = wl.number_sprite('pedal', *key)[1]
            self._quad(texture, pedal['x'] + wl.PEDAL_W / 2 + dx, wl.PEDAL_NUMBER_Y + dy + off_y)
        for dash in spec['dashes']:
            texture = self._sprite('dash', dash, lambda d=dash: wl.gauge_dash(*d)[0], 256, linear=True)
            x, y = wl.gauge_dash(*dash)[1]
            self._quad(texture, x, y + dy)
        wheel = self._sprite('wheel', dim, lambda: wl.wheel_sprite(dim), 2, linear=True)
        self._quad(wheel, 0, 0, turn=math.radians(spec['wheel']), centre=(wl.WHEEL_CENTRE[0], wl.WHEEL_CENTRE[1] + dy))
        key = (spec['angle_text'], dim, spec.get('text_scale', 1))
        texture = self._sprite('angle', key, lambda: wl.number_sprite('angle', *key)[0], 256)
        dx, off_y = wl.number_sprite('angle', *key)[1]
        self._quad(texture, wl.ANGLE_AT[0] + dx, wl.ANGLE_AT[1] + dy + off_y)

    # ----- targets ---------------------------------------------------------------------------------

    def render_to_texture(self, spec):
        """Render at 1:1 into an offscreen texture and return its GL name (for SteamVR's SetOverlayTexture).

        Drawn with the top of the panel at the top of the NDC square, so the texture is stored bottom row first,
        which is how SteamVR reads OpenGL textures: no flip is needed anywhere."""
        if self.target is None:
            self.target = self.ctx.texture((W, H), 4)
            self.target.filter = self._filter(False)
            self.fbo = self.ctx.framebuffer([self.target])
        self.fbo.use()
        self.ctx.viewport = (0, 0, W, H)
        self.draw(spec)
        return self.target.glo

    def mark_submitted(self):
        """Keep SteamVR's current image intact while building the next frame."""
        self.target, self.submitted_target = self.submitted_target, self.target
        self.fbo, self.submitted_fbo = self.submitted_fbo, self.fbo

    def render_to_window(self, spec, width, height, background=(4 / 255, 5 / 255, 6 / 255, 1.0), framebuffer=None, hover_patch=None):
        """Render into the window's framebuffer, letterboxed to keep the panel's aspect ratio."""
        (framebuffer or self.ctx.screen).use()
        self.ctx.viewport = (0, 0, width, height)
        self.ctx.clear(*background)
        scale = min(width / W, height / H)
        shown_w, shown_h = max(1, int(W * scale)), max(1, int(H * scale))
        self.ctx.viewport = ((width - shown_w) // 2, (height - shown_h) // 2, shown_w, shown_h)
        self.draw(spec)
        if hover_patch is not None:
            left, top, key, image = hover_patch
            # The PIL image itself is the cache identity across display frames.
            texture = self._sprite('controller_hover', key, lambda: image, 12)
            self.ctx.enable(self.mgl.BLEND)
            self.ctx.blend_func = self.mgl.ONE, self.mgl.ONE_MINUS_SRC_ALPHA
            self._quad(texture, left, top)
        return (width - shown_w) // 2, (height - shown_h) // 2, scale

    def read_target(self):
        """The offscreen texture as a top-first PIL image (for tests)."""
        from PIL import Image
        data = self.target.read()
        return Image.frombytes('RGBA', (W, H), data).transpose(Image.Transpose.FLIP_TOP_BOTTOM)

    def release_sprites(self):
        """Drop every cached sprite texture; they are rebuilt from the PIL sprites on next use."""
        for cache in self.sprites.values():
            for texture in cache.values():
                texture.release()
        self.sprites.clear()

    def verify_pedals(self, spec, tolerance=14):
        """Read back one thin column through the middle of each pedal bar and compare it with what it should be: the fill colour up to
        the fill height and the track colour above it. Returns [(pedal index, row, expected rgb, found rgb)] for the rows that are wrong.

        Cheap (a 1 x 583 pixel read per pedal). Exists because a pedal column was once seen in the headset full of digit-like garbage;
        this notices a bad frame, and the caller rebuilds the sprites or falls back."""
        if not spec or spec.get('kind') == 'feel':
            return []
        wrong = []
        track = tuple(int(wl.TRACK.lstrip('#')[i:i + 2], 16) for i in (0, 2, 4))
        for index, pedal in enumerate(spec['pedals']):
            x = pedal['x'] + wl.PEDAL_W // 2
            data = self.fbo.read(viewport=(x, H - wl.PEDAL_BOTTOM - spec.get('dy', 0), 1, wl.PEDAL_H), components=3)       # rows come bottom first
            on = tuple(int(pedal['color'].lstrip('#')[i:i + 2], 16) for i in (0, 2, 4))
            fill = pedal['fill']
            for row in range(2, wl.PEDAL_H - 2, 12):
                found = tuple(data[row * 3:row * 3 + 3])
                if abs(row - fill) <= 2:
                    continue                                                                              # on the edge: either is right
                expected = on if row < fill else track
                if max(abs(a - b) for a, b in zip(found, expected)) > tolerance:
                    wrong.append((index, row, expected, found))
        return wrong

    def release(self):
        for cache in self.sprites.values():
            for texture in cache.values():
                texture.release()
        self.sprites.clear()
        for item in (self.static, self.fbo, self.target, self.submitted_fbo, self.submitted_target):
            if item is not None:
                item.release()
        self.static = self.fbo = self.target = self.submitted_fbo = self.submitted_target = None
