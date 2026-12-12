"""The start-up show drawn on the GPU, so it runs at the headset's refresh rate with continuous time.

The approved driver motion (brand_motion) is reproduced from its own timings: the emblem rises and fades in, the
wordmark is revealed by a slanted wipe with a light sweep, and the whole logo fades out. The black-to-blue morph is a
soft diagonal wipe, in the shader, between two sets of premultiplied sprites (black emblem + white wordmark, blue
emblem + wordmark with a blue STINT). Drawing a frame costs a fraction of a millisecond, against ~25 ms for the same
picture with PIL, which is why this exists.

Coordinates follow brand_motion: a 1280 x 720 layout scaled by `size[0] / 1280`. Rendering is straight into a texture
with the top of the picture at the top of the NDC square, which is how SteamVR wants OpenGL textures: no flips.
"""
import struct

VERTEX = '''
#version 330
in vec2 p;                          // unit square, (0,0) = top-left of the sprite
uniform vec2 panel;                 // frame size in pixels
uniform vec2 origin;                // sprite top-left in frame pixels
uniform vec2 size;                  // sprite size in pixels
out vec2 uv;
void main() {
    uv = p;
    vec2 px = origin + p * size;
    gl_Position = vec4(px.x / panel.x * 2. - 1., 1. - px.y / panel.y * 2., 0., 1.);
}
'''
FRAGMENT = '''
#version 330
uniform sampler2D tex_a;            // black emblem / white wordmark
uniform sampler2D tex_b;            // blue emblem / wordmark with blue STINT
uniform vec2 origin;
uniform vec2 size;
uniform float wipe_on;              // 1 while the recolour wipe is travelling
uniform float wipe_edge;            // u value of the wipe front
uniform float wipe_soft;            // softness of the front, pixels
uniform float wipe_lean;            // tilt of the front
uniform float middle;               // vertical centre of the frame, pixels
uniform float wipe_done;            // 1 once everything is blue, 0 before the wipe starts
uniform float is_text;
uniform float reveal_edge;          // wordmark reveal front (sprite pixels)
uniform float shear;                // wordmark lean, 0.22
uniform float sweep_x;              // light sweep position; < -1e5 = off
uniform float sweep_band;
uniform float soft;                 // 1 px in frame units (the layout scale)
uniform float alpha;                // opacity of this sprite
in vec2 uv;
out vec4 colour;

void main() {
    vec4 a = texture(tex_a, uv);
    vec4 b = texture(tex_b, uv);
    vec2 px = origin + uv * size;
    float u = px.x + wipe_lean * (middle - px.y);
    float blue = wipe_done;
    if (wipe_on > .5) blue = 1. - smoothstep(wipe_edge - 2. * wipe_soft, wipe_edge + 2. * wipe_soft, u);
    vec4 c = mix(a, b, blue);

    vec2 local = uv * size;
    if (is_text > .5) {
        // the wordmark is revealed by a slanted front moving left to right
        float r = clamp(reveal_edge - shear * local.y - local.x + .5 * soft, 0., soft) / soft;
        c *= r;
        if (sweep_x > -1e5) {
            float u2 = local.x + shear * local.y;
            float k = smoothstep(sweep_x - 8. * soft, sweep_x + soft, u2) * (1. - smoothstep(sweep_x + sweep_band - soft, sweep_x + sweep_band + 8. * soft, u2));
            float ga = (90. / 255.) * k * c.a;
            c = vec4(1., 1., 1., 1.) * ga + c * (1. - ga);
        }
    }
    if (wipe_on > .5) {
        // a bright band rides the wipe front
        float d = (u - wipe_edge) / (10. * soft);
        float ga = (150. / 255.) * exp(-d * d) * c.a;
        c = vec4(.92, .95, 1., 1.) * ga + c * (1. - ga);
    }
    colour = c * alpha;
}
'''

STINT_BLUE = '#347EBC'
WIPE_LEAN = .5
WIPE_FEATHER = 60.
LOGO_SPAN = (190, 1090, 200, 520)       # x0, x1, y0, y1 of the logo in the 1280 x 720 layout (the wipe sweeps across this)


class SplashRenderer:
    def __init__(self, ctx, motion, size=(1920, 1080), stint=STINT_BLUE):
        import moderngl
        self.mgl, self.ctx, self.motion = moderngl, ctx, motion
        self.size = tuple(size)
        self.s = size[0] / 1280.0
        folder = str(motion.resource_directory())
        badge_black, text_white = motion._sprites(folder, self.s, 'obsidian', None)
        badge_blue, text_blue = motion._sprites(folder, self.s, 'cobalt', stint)
        self.textures = {name: self._texture(image) for name, image in
                         (('badge_a', badge_black), ('badge_b', badge_blue), ('text_a', text_white), ('text_b', text_blue))}
        self.badge_side = badge_black.width
        self.text_size = text_white.size
        self.program = ctx.program(vertex_shader=VERTEX, fragment_shader=FRAGMENT)
        self.quad = ctx.vertex_array(self.program, [(ctx.buffer(struct.pack('8f', 0, 0, 1, 0, 0, 1, 1, 1)), '2f', 'p')])
        self.program['panel'].value = self.size
        self.program['tex_a'].value, self.program['tex_b'].value = 0, 1
        self.program['soft'].value = self.s
        self.program['middle'].value = size[1] / 2
        self.target = ctx.texture(self.size, 4)
        self.target.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.fbo = ctx.framebuffer([self.target])

    def _texture(self, image):
        texture = self.ctx.texture(image.size, 4, image.convert('RGBa').tobytes())    # premultiplied
        texture.filter = (self.mgl.LINEAR, self.mgl.LINEAR)
        return texture

    def _set(self, **uniforms):
        for name, value in uniforms.items():
            self.program[name].value = value

    def _draw(self, a, b, origin, size, **uniforms):
        self._set(origin=origin, size=size, **uniforms)
        self.textures[a].use(0)
        self.textures[b].use(1)
        self.quad.render(self.mgl.TRIANGLE_STRIP)

    def render(self, motion_time, wipe):
        """Draw the show at `motion_time` (seconds of the approved motion) with the recolour wipe at `wipe` (0..1).
        Returns the GL name of the finished texture."""
        s, state = self.s, self.motion.state_at(motion_time)
        ctx = self.ctx
        self.fbo.use()
        ctx.viewport = (0, 0) + self.size
        ctx.clear(0., 0., 0., 0.)
        if motion_time <= 0 or state['opacity'] <= 0:
            return self.target.glo
        ctx.enable(self.mgl.BLEND)
        ctx.blend_func = self.mgl.ONE, self.mgl.ONE_MINUS_SRC_ALPHA              # premultiplied
        x0, x1, y0, y1 = (v * s for v in LOGO_SPAN)
        lean = WIPE_LEAN
        low = x0 + lean * (self.size[1] / 2 - y1) - WIPE_FEATHER * s
        high = x1 + lean * (self.size[1] / 2 - y0) + WIPE_FEATHER * s
        wipe_on = 1. if 0. < wipe < 1. else 0.
        common = dict(wipe_on=wipe_on, wipe_edge=low + (high - low) * wipe, wipe_soft=WIPE_FEATHER / 2.5 * s,
                      wipe_lean=lean, wipe_done=1. if wipe >= 1. else 0., alpha=state['opacity'])
        # emblem: rises in from 95 % size while fading in
        e = state['badge_enter']
        side = self.badge_side
        n = side if e >= 1 else max(1, round(side * (.95 + .05 * e)))
        bx = round(240 * s + (side - n) / 2)
        by = round(248 * s + (side - n) / 2 + 12 * s * (1 - e))
        self._draw('badge_a', 'badge_b', (bx, by), (n, n), is_text=0., reveal_edge=0., shear=0., sweep_x=-1e6, sweep_band=0.,
                   **{**common, 'alpha': state['opacity'] * e})
        # wordmark: slanted reveal, then a light sweep
        w, h = self.text_size
        reveal = state['word_reveal']
        sweep = state['light_sweep']
        sweep_x = (-w * .3 + w * 1.6 * sweep) if 0 < sweep < 1 else -1e6
        tx = round((512 + 16 * (1 - reveal)) * s)
        ty = round(360 * s - h / 2)
        self._draw('text_a', 'text_b', (tx, ty), (w, h), is_text=1., shear=.22 * 1.0,
                   reveal_edge=(w + h * .22) * reveal if reveal < 1 else 1e6, sweep_x=sweep_x,
                   sweep_band=max(2., round(w * .065)), **common)
        return self.target.glo

    def release(self):
        for texture in self.textures.values():
            texture.release()
        for item in (self.fbo, self.target):
            item.release()
