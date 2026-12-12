"""Draw an imported wheel mesh (see mesh_import.fit) once into an RGBA picture for the wheel overlay.

The overlay turns the picture itself in 3D, so this runs at load time and again only when the model or its
orientation changes: never per frame. GPU first (moderngl, offscreen, 4x MSAA); a slow painter's-algorithm
software fallback keeps the wheel visible if no GL context can be created.
"""
import math
import struct

from PIL import Image, ImageDraw

LIGHT = (-0.35, 0.5, 0.8)            # from the upper left, towards the viewer (+Z)
AMBIENT = 0.42
EYE = 6.0                            # camera distance in model units (the widest extent of the wheel is 1.0): nearly flat
FILL = 0.95                          # how much of the picture the wheel's widest extent takes, so wheel size = diameter

_VERTEX = """
#version 330
uniform mat4 mvp;
in vec3 in_pos; in vec3 in_nor; in vec2 in_uv;
out vec3 nor; out vec2 uv;
void main() { gl_Position = mvp * vec4(in_pos, 1.0); nor = in_nor; uv = in_uv; }
"""
_FRAGMENT = """
#version 330
uniform vec4 color; uniform vec3 light; uniform float ambient; uniform int use_tex; uniform vec3 emit;
uniform sampler2D tex;
in vec3 nor; in vec2 uv;
out vec4 frag;
void main() {
    vec3 n = normalize(nor);
    if (!gl_FrontFacing) n = -n;
    vec4 base = color;
    if (use_tex == 1) base *= texture(tex, uv);
    float lit = max(dot(n, normalize(light)), 0.0);
    float rim = pow(1.0 - max(n.z, 0.0), 3.0) * 0.12;
    vec3 half_way = normalize(normalize(light) + vec3(0.0, 0.0, 1.0));
    float shine = pow(max(dot(n, half_way), 0.0), 24.0) * 0.22;     // a soft highlight so near-black materials keep their shape
    vec3 rgb = base.rgb * (ambient + (1.0 - ambient) * lit) + vec3(rim + shine);
    frag = vec4(rgb + emit, 1.0);                 // emit: light a part gives off (rev lights, a pressed button's flash)
}
"""


def _perspective_ortho(distance):
    """Column-major mvp for a camera looking down -Z from +Z at `distance`, framing the unit-sized wheel."""
    near, far = 0.1, distance + 2.0
    a = 2.0 * FILL * distance        # x_ndc = a*x / (distance - z): a 1.0-wide object at z=0 spans FILL of the picture
    k = -(far + near) / (far - near)
    m = -2.0 * far * near / (far - near)
    # clip = P * V * p, V translates by -distance in z
    return (a, 0, 0, 0,
            0, a, 0, 0,
            0, 0, k, -1,
            0, 0, k * -distance + m, distance)


def _upload(ctx, image):
    img = image.convert('RGBA')
    tex = ctx.texture(img.size, 4, img.tobytes())
    tex.build_mipmaps()
    tex.filter = (ctx.LINEAR_MIPMAP_LINEAR if hasattr(ctx, 'LINEAR_MIPMAP_LINEAR') else 9987, 9729)
    tex.repeat_x = tex.repeat_y = True
    return tex


def render_gpu(mesh, size=1024):
    import moderngl
    ctx = moderngl.create_standalone_context()
    try:
        program = ctx.program(vertex_shader=_VERTEX, fragment_shader=_FRAGMENT)
        program['mvp'].write(struct.pack('16f', *_perspective_ortho(EYE)))
        program['light'].value = LIGHT
        program['ambient'].value = AMBIENT
        program['tex'].value = 0
        msaa = ctx.framebuffer(color_attachments=[ctx.renderbuffer((size, size), samples=4)],
                               depth_attachment=ctx.depth_renderbuffer((size, size), samples=4))
        out = ctx.framebuffer(color_attachments=[ctx.renderbuffer((size, size))])
        msaa.use()
        ctx.clear(0.0, 0.0, 0.0, 0.0)
        ctx.enable(moderngl.DEPTH_TEST)
        ctx.disable(moderngl.CULL_FACE)
        for part in mesh.parts:
            interleaved = bytearray()
            pos, nor, uv = part.positions, part.normals, part.uvs
            count = len(pos) // 3
            for i in range(count):
                interleaved += struct.pack('8f', pos[i * 3], pos[i * 3 + 1], pos[i * 3 + 2], nor[i * 3], nor[i * 3 + 1],
                                           nor[i * 3 + 2], uv[i * 2], uv[i * 2 + 1])
            vbo = ctx.buffer(bytes(interleaved))
            ibo = ctx.buffer(part.indices.tobytes())
            vao = ctx.vertex_array(program, [(vbo, '3f 3f 2f', 'in_pos', 'in_nor', 'in_uv')], ibo)
            program['color'].value = tuple(part.color)
            texture = None
            if part.image is not None:
                texture = _upload(ctx, part.image)
                texture.use(0)
                program['use_tex'].value = 1
            else:
                program['use_tex'].value = 0
            vao.render()
            for obj in (vao, vbo, ibo, texture):
                if obj is not None:
                    obj.release()
        ctx.copy_framebuffer(out, msaa)
        raw = out.read(components=4)
        image = Image.frombytes('RGBA', (size, size), raw).transpose(Image.FLIP_TOP_BOTTOM)
        for obj in (msaa, out):
            obj.release()
        return image
    finally:
        ctx.release()


def render_soft(mesh, size=512):
    """Painter's algorithm in PIL: slow for big meshes but needs no GL. Flat shaded, per-part base colour only."""
    scale = size * FILL
    light = LIGHT
    ll = math.sqrt(sum(v * v for v in light))
    light = tuple(v / ll for v in light)
    polygons = []
    for part in mesh.parts:
        pos, idx = part.positions, part.indices
        base = part.color
        for t in range(0, len(idx) - 2, 3):
            tri = [(pos[idx[t + k] * 3], pos[idx[t + k] * 3 + 1], pos[idx[t + k] * 3 + 2]) for k in range(3)]
            u = [tri[1][i] - tri[0][i] for i in range(3)]
            v = [tri[2][i] - tri[0][i] for i in range(3)]
            n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
            length = math.sqrt(sum(q * q for q in n)) or 1.0
            if n[2] < 0:
                n = (-n[0], -n[1], -n[2])
            lit = max(0.0, (n[0] * light[0] + n[1] * light[1] + n[2] * light[2]) / length)
            shade = AMBIENT + (1 - AMBIENT) * lit
            color = tuple(min(255, int(255 * c * shade)) for c in base[:3]) + (255,)
            depth = sum(p[2] for p in tri) / 3
            points = [(size / 2 + p[0] * scale / (1 - p[2] / EYE), size / 2 - p[1] * scale / (1 - p[2] / EYE)) for p in tri]
            polygons.append((depth, points, color))
    image = Image.new('RGBA', (size * 2, size * 2), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    for _, points, color in sorted(polygons, key=lambda p: p[0]):
        draw.polygon([(x * 2, y * 2) for x, y in points], fill=color)
    return image.resize((size, size), Image.LANCZOS)


VIEWS = ('front', 'side', 'back', 'top')
VIEW_ANGLES = {'front': (0, 0), 'side': (90, 0), 'back': (180, 0), 'top': (0, 90)}      # (yaw about Y, pitch about X) in degrees


def turned(mesh, view):
    """A copy of a fitted wheel (spin axis on +Z, face to the camera) turned so the camera sees it from the 'front', 'side' (its left
    edge), 'back' or 'top'. The picture code only looks down -Z, so the model is turned instead of the camera."""
    if view not in VIEW_ANGLES:
        return mesh
    return rotated(mesh, *VIEW_ANGLES[view])


def rotated(mesh, yaw, pitch):
    """A copy of a fitted wheel turned about the up axis by `yaw` degrees, then tipped about the side axis by `pitch` degrees."""
    from array import array
    import mesh_import
    if not yaw % 360 and not pitch:
        return mesh
    cy, sy = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    cp, sp = math.cos(math.radians(pitch)), math.sin(math.radians(pitch))

    def move(x, y, z):
        x, z = x * cy + z * sy, -x * sy + z * cy
        return (x, y * cp - z * sp, y * sp + z * cp)

    parts = []
    for part in mesh.parts:
        pos, nor = array('f'), array('f')
        p, n = part.positions, part.normals
        for i in range(0, len(p), 3):
            pos.extend(move(p[i], p[i + 1], p[i + 2]))
            nor.extend(move(n[i], n[i + 1], n[i + 2]))
        pivot = move(*part.pivot) if part.pivot is not None else None
        parts.append(mesh_import.Part(pos, nor, part.uvs, part.indices, part.color, part.image, part.name, part.node, pivot))
    out = mesh_import.Mesh(parts, mesh.source)
    for field in ('real_diameter', 'radius'):
        if hasattr(mesh, field):
            setattr(out, field, getattr(mesh, field))
    return out


def render_mesh(mesh, size=1024):
    """The wheel picture; (image, backend) where backend is 'gpu' or 'soft'."""
    try:
        return render_gpu(mesh, size), 'gpu'
    except Exception:       # no GL context, driver trouble: still show the wheel
        return render_soft(mesh, min(size, 512)), 'soft'
