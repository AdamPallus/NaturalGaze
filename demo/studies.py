"""Reproducible comparison shots. The film's portrait renderer consumes only poses."""
from dataclasses import dataclass, replace
from naturalgaze import Gaze, Head, Strabismus, bearing, direction, rotate, rotation
from naturalgaze.geometry import ease, sub, times
from naturalgaze.solver import RATE

LENS = (0., .74, 0.)
NECK = (0., .066, .044)
FPS = 60


def mark(yaw, pitch=0, r=4):
    return times(direction(yaw, pitch), r)


def attitude(t):
    keys = [(0,0,0,0),(.36,0,0,0),(1.18,22,5,7),(1.48,22,5,7),
            (2.50,-21,-6,-4),(2.8,-21,-6,-4),(3.53,-4,9,-8),(4.25,0,0,0)]
    for a,b in zip(keys,keys[1:]):
        if t < b[0]:
            f = ease((t-a[0])/(b[0]-a[0]))
            q = rotation(*(x+(y-x)*f for x,y in zip(a[1:],b[1:])))
            return Head(sub(rotate(q,NECK),NECK), q)
    return Head()


def moving(t):
    # Different speeds and a reversal, with genuine pauses at both ends.
    x = max(0., min(1.1,t-.55))*24
    x -= max(0., min(1.84,t-2.17))*28
    x += max(0., min(1.28,t-4.53))*19.625
    return mark(x, r=8)


def head(p):
    return bearing(rotate(p.head,(0.,1.,0.)))[0]


def series(p):
    gaze = sum(bearing(v)[0] for o,v in p.rays())/2
    return [head(p), gaze, bearing(sub(p.target,p.center))[0], p.vergence,
            bearing(p.left)[0], bearing(p.right)[0], bearing(p.left)[1],
            max(p.errors()), Head(p.center,p.head).demands(p.target,.064)[2]]


@dataclass
class Shot:
    key: str
    title: str
    sub: str
    note: str
    duration: float
    plan: Gaze
    blinks: tuple = ()
    group: str = 'Gaze'
    span: float = 248

    def solve(self):
        self.frames = self.plan.sample(self.duration, RATE)[:-1]
        assert not any(p.limited for p in self.frames), self.key
        self.metrics = [series(p) for p in self.frames]
        self.events = []
        for i,p in enumerate(self.frames):
            if p.saccade:
                if i==0 or self.frames[i-1].saccade!=p.saccade:
                    self.events.append([i,i,p.saccade])
                self.events[-1][1]=i
        if self.key.startswith('turn'):
            origin=self.metrics[0][0]
            self.early=self.metrics[self.events[0][1]][0]-origin
            self.total=self.metrics[-1][0]-origin
        if self.key=='compare':
            initial=self.frames[0]
            self.control=[replace(p,left=initial.left,right=initial.right) for p in self.frames]
        return self


def studies():
    hold=Gaze(head=attitude).look(0,LENS)
    yield Shot('lock','Eye contact','Fixed on the camera',
               'The target is the camera. Watch the pupils while the head turns, tilts and nods.',4.65,hold,(.23,2.71),'Stabilization',269)
    yield Shot('compare','Same head motion','Eyes held in their sockets versus locked to the camera',
               'The two heads have identical motion. Only the eyes on the right compensate. This illustrates the visible effect of the vestibulo-ocular reflex (VOR).',
               4.65,hold,(.23,2.71),'Stabilization',290)
    g=Gaze(follow=0).look(0,LENS)
    for t,y,p in [(.56,15,1),(1.10,20,-3),(1.74,-14,5),(2.54,-6,-12),(3.14,0,0)]:
        g.look(t,mark(y,p,.74))
    yield Shot('saccades','Saccades','Head fixed',
               'The face stays still. Several eye movements of different sizes link five points at the same range.',3.9,g,(2.29,),span=203)
    for i,(initial,subtext) in enumerate([(-10,'10° against the turn'),(0,'Eyes start centered'),(10,'10° into the turn')]):
        g=Gaze(initial=(-10-initial,0), neck=NECK).look(0,mark(-10,r=100)).look(.73,mark(20,r=100))
        yield Shot('turn'+str(i),'One 30° shift',subtext,
                   'The world targets stay the same across three trials. Head contribution ends when gaze arrives. Total travel includes the rest of the turn.',2.2,g,(), 'Eye and head',264)
    yield Shot('track','Pursuit','Head free',
               'The gold dot shows target azimuth in camera view. The eyes follow smoothly between brief corrective saccades. In the graph, positive yaw is toward the character’s right.',
               6.65,Gaze(neck=NECK).track(0,moving),(), 'Tracking',279)
    # Equal binocular demand at both endpoints across pure and combined trials.
    near=(0.,.195,0.)
    a=20.
    # Solve for the eccentric far mark giving exactly the same 1.05 degree demand.
    low,high=.8,4.
    for _ in range(40):
        r=(low+high)/2
        if Head().demands(mark(-a,r=r),.064)[2] > Head().demands((0.,2.,0.),.064)[2]:
            low=r
        else:
            high=r
    for k,title,subtext,far in [('slow','Slow vergence','Depth alone',(0.,2.,0.)),('quick','Fast vergence','Depth + a 20° saccade',mark(-a,r=r))]:
        g=Gaze(follow=0).look(0,far).look(.72,near).look(2.05,far).look(3.23,near)
        yield Shot(k,title,subtext,
                   'Head fixed. Both depth trials use the same start and end vergence. The second adds a horizontal saccade to each change of depth.',4.3,g,(), 'Vergence',165)
    for kind,title in [('exo','Exotropia'),('eso','Esotropia')]:
        cfg=Strabismus(kind,14)
        g=Gaze(follow=0,strabismus=cfg).look(0,LENS).switch(.94,'right').switch(2.1,'left').switch(3.04,'right')
        yield Shot(kind,title,'One stationary target',
                   'The viewing eye changes while the mark stays on the lens. Both eyes move. Left and right refer to the character.',3.95,g,(), 'Fixation switch',186)
    for pattern in ['A','V']:
        cfg=Strabismus('exo',12,pattern,spread=22,fixating='left')
        g=Gaze(follow=0,strabismus=cfg).look(0,mark(0)).look(.63,mark(0,20)).look(1.81,mark(0,-20)).look(2.97,mark(0,20)).look(3.97,mark(0))
        desc='down' if pattern=='A' else 'up'
        yield Shot('pattern'+pattern,pattern+' pattern','Exotropia',
                   'The left eye fixates. The right eye turns farther outward when looking '+desc+'. The two trials reverse the relationship between elevation and horizontal deviation.',4.6,g,(), 'Patterns',184)


if __name__=='__main__':
    for s in studies():
        s.solve()
        print(s.key,s.duration,s.events, 'head %.2f / %.2f'%(s.early,s.total) if s.key.startswith('turn') else '')
