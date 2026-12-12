"""Small software renderer for a shaded 3D wheel mesh on an RGBA overlay."""
import math
from PIL import Image, ImageDraw


def wheel_mesh():
    faces=[]
    major, minor, ring_steps, tube_steps = .78, .09, 48, 10
    def point(i,j):
        a=2*math.pi*i/ring_steps
        b=2*math.pi*j/tube_steps
        radius=major+minor*math.cos(b)
        return (radius*math.cos(a), radius*math.sin(a), minor*math.sin(b))
    for i in range(ring_steps):
        for j in range(tube_steps):
            faces.append(([point(i,j),point(i+1,j),point(i+1,j+1),point(i,j+1)], (58,68,78)))
    # Flat extruded trapezoids form three solid spokes.
    for a in (math.pi/2, math.pi/2+2*math.pi/3, math.pi/2+4*math.pi/3):
        radial=(math.cos(a),math.sin(a)); tangent=(-radial[1],radial[0])
        def v(r,t,z): return (radial[0]*r+tangent[0]*t, radial[1]*r+tangent[1]*t, z)
        front=[v(.12,-.11,.045),v(.73,-.075,.045),v(.73,.075,.045),v(.12,.11,.045)]
        back=[(x,y,-.035) for x,y,_ in front]
        faces.append((front,(119,133,144)))
        for n in range(4): faces.append(([front[n],front[(n+1)%4],back[(n+1)%4],back[n]],(72,84,94)))
    # Layered cylindrical hub.
    for radius,z,color in ((.21,.075,(45,57,65)),(.15,.09,(78,91,99)),(.075,.105,(25,182,178))):
        for i in range(32):
            a,b=2*math.pi*i/32,2*math.pi*(i+1)/32
            faces.append(([(0,0,z),(radius*math.cos(a),radius*math.sin(a),z),(radius*math.cos(b),radius*math.sin(b),z)],color))
    return faces

MESH=wheel_mesh()

def render_wheel(angle, size=512):
    angle=math.radians(angle)
    c,s=math.cos(angle),math.sin(angle)
    polygons=[]
    for vertices,color in MESH:
        rotated=[(x*c-y*s,x*s+y*c,z) for x,y,z in vertices]
        a,b,d=rotated[:3]
        u=[b[i]-a[i] for i in range(3)]; v=[d[i]-a[i] for i in range(3)]
        n=(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])
        length=math.sqrt(sum(q*q for q in n)) or 1
        light=max(0,(-.25*n[0]+.45*n[1]+.86*n[2])/length)
        brightness=.48+.52*light
        shade=tuple(min(255,int(channel*brightness)) for channel in color)+(255,)
        points=[]
        for x,y,z in rotated:
            scale=size*.45/(1.15-z*.17)
            points.append((size/2+x*scale,size/2-y*scale))
        polygons.append((sum(p[2] for p in rotated)/len(rotated),points,shade))
    image=Image.new('RGBA',(size,size),(0,0,0,0))
    draw=ImageDraw.Draw(image)
    for _,points,shade in sorted(polygons,key=lambda p:p[0]):
        draw.polygon(points,fill=shade)
    return image
