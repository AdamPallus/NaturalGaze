"""Oblique pinhole view of the measured rays and the commanded world mark."""
from functools import lru_cache
from math import cos, sin, radians, pi, hypot, dist
from PIL import Image, ImageDraw
from naturalgaze import direction, rotate
from naturalgaze.geometry import add, sub, times, lerp

W, H = 760, 576
BG='#0c1b26'
TEAL='#72eee0'
LILAC='#c0acff'
GOLD='#ffbf52'
ICE='#e8f8ff'
BLUE='#2a4555'


class Ink:
    # Draw the map at 2x with subpixel motion of the small endpoints.
    def __init__(self,im):
        self.c=ImageDraw.Draw(im)

    def line(self, points, fill=None, width=1):
        self.c.line([(x*2,y*2) for x,y in points],fill,width*2,joint='curve')

    def polygon(self,points,fill,outline=None):
        self.c.polygon([(x*2,y*2) for x,y in points],fill,outline,width=2)

    def ellipse(self,box,**kw):
        kw['width']*=2
        self.c.ellipse(tuple(v*2 for v in box),**kw)



def dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def meeting(p):
    """Forward intersection of measured rays. Reject skew, parallel or deviated pairs."""
    if p.fixating!='both':
        return None
    (l,a),(r,b)=p.rays()
    span=sub(r,l)
    dot_ab=dot(a,b)
    den=1.-dot_ab**2
    if den<1e-10:
        return None
    s=(dot(a,span)-dot_ab*dot(b,span))/den
    t=dot_ab*s-dot(b,span)
    if min(s,t)<=0:
        return None
    x,y=add(l,times(a,s)),add(r,times(b,t))
    return lerp(x,y,.5) if dist(x,y)<.0005 else None


def hit(p,origin,ray):
    """Intersect with a sphere at the current mark's range around the eye midpoint."""
    v=sub(origin,p.center)
    b=dot(v,ray)
    return add(origin,times(ray,-b+max(0.,b*b-dot(v,v)+dist(p.center,p.target)**2)**.5))


def ring(c,p,r,fill=None,line=None,w=1):
    x,y=p
    c.ellipse((x-r,y-r,x+r,y+r),fill=fill,outline=line,width=w)


def dashed(c,a,b,fill,width=2):
    n=max(2,int(dist(a,b)/10))
    for i in range(0,n,2):
        c.line((lerp(a,b,i/n),lerp(a,b,(i+1)/n)),fill,width)


def bead(c,pos,r,kind):
    """Small screen-facing shaded sphere with a glossy key light."""
    low,mid,high=kind
    x,y=pos
    for i in range(13):
        t=i/13
        color=tuple(round(k) for k in (lerp(low,mid,t/.36) if t<.36 else lerp(mid,high,(t-.36)/.64)))
        ring(c,(x-r*t*.32,y-r*t*.54),r*(1.-t),color)


class Map:
    def __init__(self,shot,related=()):
        self.key=key=shot.key
        self.depth=key in ('slow','quick','replay')
        self.tracking=key in ('track','fast','sweep','catch')
        self.profile=key.startswith('pattern')
        self.radius=max(hypot(*p.target) for p in shot.frames)
        # Camera looks down from behind and to the character's right.
        yaw,elevation,back=(34,44,.51) if self.depth else (20,50,.73)
        if self.tracking or key.startswith('turn'):
            yaw,elevation,back=12,54,.68
        if self.profile:
            yaw,elevation,back=41,33,1.16
        if key=='letter':
            yaw,elevation,back=34,36,.58
        a,b=radians(yaw),radians(elevation)
        self.right=(cos(a),sin(a),0.)
        self.up=(-sin(a)*sin(b),cos(a)*sin(b),cos(b))
        self.view=(-sin(a)*cos(b),cos(a)*cos(b),-sin(b))
        self.back=back
        self.marks=list(dict.fromkeys(p.target for p in shot.frames))
        if self.tracking:
            self.marks=[times(direction(x),8) for x in (-25.12,0,26.4)]
        # A single stationary camera covers this whole chapter, including motion
        # of both origins and any intentional off-target eye. No follow zoom.
        bounds=list(self.marks)
        for p in [p for take in (shot,*related) for p in take.frames[::8]]:
            for x in (-.10,.10):
                for y in (-.15,.045):
                    bounds.append(add(p.center,rotate(p.head,(x,y,0))))
            for o,v in p.rays():
                bounds.append(hit(p,o,v))
        if key=='compare':
            self.frozen=(shot.frames[0].left,shot.frames[0].right)
            for p in shot.control[::8]:
                bounds.extend(hit(p,o,r) for o,r in p.rays())
        x,y=zip(*(self.raw(v) for v in bounds))
        self.scale=min((W-120)/(max(x)-min(x)),(H-100)/(max(y)-min(y)))
        self.cx=W*.5-self.scale*(max(x)+min(x))*.5
        self.cy=H*.5-self.scale*(max(y)+min(y))*.5
        self.base=self.grid()

    def raw(self,p):
        z=self.back+dot(p,self.view)
        return dot(p,self.right)/z,-dot(p,self.up)/z

    def project(self,p):
        u,v=self.raw(p)
        return self.cx+u*self.scale,self.cy+v*self.scale

    def grid(self):
        im=Image.new('RGB',(W*2,H*2),BG)
        c=Ink(im)
        uv=self.project
        end=self.radius*1.2
        # A metric grid at eye height. Dense repetitions fade into the horizon.
        spacing=.125 if self.radius<1 else .25 if self.depth else .5
        n=min(24,int(end/spacing)+1)
        far=min(end,spacing*n)
        for i in range(-n,n+1):
            x=i*spacing
            a=(x,-.17,0)
            # Clip lines where their end would fall behind the camera.
            a=(x,max(a[1],(.21-self.back-x*self.view[0])/self.view[1]),0)
            if a[1]>far:
                continue
            c.line([uv(a),uv((x,far,0))],BLUE if i==0 else '#162f40',1)
            if i>=0:
                y=i*spacing
                x1=min(far,(self.back+y*self.view[1]-.16)/-self.view[0])
                c.line([uv((-far,y,0)),uv((x1,y,0))],'#233d4a' if i==0 else '#162f40',1)
        # Concentric range guides in the horizontal plane.
        if self.depth or self.key=='lock' or self.key=='compare':
            for f in (.25,.5,.75,1.):
                arc=[uv(times(direction(i),self.radius*f)) for i in range(-58,59)]
                c.line(arc,'#254253',1)
        if self.tracking or self.key.startswith('turn') or self.key=='saccades':
            arc=[uv(times(direction(i/2),self.radius)) for i in range(-67,68)]
            c.line(arc,'#53636a',2)
        if self.key=='letter':
            paper=[uv((x,.41,-.243+z)) for x,z in ((-.05,-.091),(.13,-.091),(.13,.091),(-.05,.091))]
            c.polygon(paper,'#30404a','#8b928d')
            for n in [-2,-1,0,1,2]:
                c.line((uv((-.023,.41,-.243+.027*n)),uv((.09,.41,-.243+.027*n))),'#677376',2)
        for m in self.marks:
            if abs(m[2])>.001:
                dashed(c,uv((m[0],m[1],0)),uv(m),'#405967')
            ring(c,uv(m),6,BG,'#846c4c',2)
        return im

    def skull(self,c,p):
        uv=self.project
        q=lambda x,y,z=0:uv(add(p.center,rotate(p.head,(x,y,z))))
        # A cutaway of the skull below the line through the sockets.
        # Depth cues and a small nose at the front establish facing direction.
        contour=lambda r,v=0:[q(r*.076*sin(i*pi/48),-.056+r*.093*cos(i*pi/48),v) for i in range(97)]
        for side in (-1,1):
            loop=[q(side*(.077+.009*cos(i*pi/12)),-.057+.021*sin(i*pi/12),-.009) for i in range(25)]
            c.polygon(loop,'#243d4e','#6391a3')
        for i in range(24):
            f=i/24
            color=tuple(int(a) for a in lerp((17,33,47),(42,74,91),f**.74))
            c.polygon(contour(1.-f,-.006),color)
        c.line(contour(1.,-.005),'#6d9aab',2)
        c.line(contour(.85,-.005)[23:74],'#2c495b',1)
        c.line([q(-.031,-.12),q(0,-.10),q(.031,-.12)],'#436679',1)
        c.line([q(0,-.102),q(0,-.035)],'#4d7185',2)
        c.polygon([q(-.012,.023),q(0,.059),q(.012,.023)],'#6d94a8')
        c.line([q(0,.059),q(.012,.024)],'#c4e3e9',2)
        # Exact centers of the two eyes, not the silhouette's floor projection.
        for k,((o,v),col) in enumerate(zip(p.rays(),(TEAL,LILAC))):
            r=max(6.,dist(uv(o),q(0,0))*.36)
            ring(c,uv(o),r,'#2b404d',col,2)
            ring(c,uv(add(o,times(v,.0075))),max(2,r*.42),col)

    def image(self,p,control=None):
        return self._image(p.center,p.head,p.left,p.right,p.target,p.fixating,control is not None)

    @lru_cache(maxsize=4)
    def _image(self,center,head,left,right,target,fixating,compare):
        from naturalgaze import Pose
        p=Pose(0,center,head,left,right,target,0,None,fixating,False)
        im=self.base.copy()
        c=Ink(im)
        uv=self.project
        self.skull(c,p)
        mark=uv(target)
        if compare:
            from dataclasses import replace
            # Dotted lines use the same resting rays as the actual comparison.
            for o,v in replace(p,left=self.frozen[0],right=self.frozen[1]).rays():
                h=uv(hit(p,o,v))
                dashed(c,uv(o),h,'#b97871',2)
                ring(c,h,4,'#fb9989')
        fixation=meeting(p) if self.depth else None
        if self.profile or self.key in ('saccades','letter'):
            if abs(target[2])>.001:
                base=uv((target[0],target[1],0))
                dashed(c,base,mark,'#b19558')
                ring(c,base,4,GOLD)
        for (o,v),col in zip(p.rays(),(TEAL,LILAC)):
            end=uv(fixation if fixation is not None else hit(p,o,v))
            c.line([uv(add(o,times(v,.014))),end],col,3)
            if fixation is None:
                ring(c,end,5,col)
        ring(c,mark,18,None,'#947447',2)
        bead(c,mark,12,((190,97,23),(255,182,53),(255,246,187)))
        if fixation is not None:
            dotpos=uv(fixation)
            ring(c,dotpos,15 if dist(dotpos,mark)<12 else 10,None,ICE,3)
        return im.resize((W,H),Image.Resampling.BILINEAR)
