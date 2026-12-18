"""Second cut. The behavioral package and the first cut stay independent."""
import json
from film import BUILD, collect
from studies import FPS, RATE, NECK, LENS, Shot, mark
from naturalgaze import Gaze, Head, Strabismus, bearing, rotate, rotation
from naturalgaze.geometry import ease, sub
from naturalgaze.pursuit import Pursuit

W,H=1600,900
BG='#0b151f'
EDGE='#2b414d'
FRAMES_PER_TICK=RATE//FPS
TITLES={
    'lock':'Camera lock', 'compare':'With and without VOR', 'saccades':'Fixed-head saccades',
    'turn0':'30° · Eyes against turn', 'turn1':'30° · Eyes centered',
    'turn2':'30° · Eyes into turn','track':'Original pursuit','fast':'Twice the speed',
    'sweep':'Fast crossing','catch':'Catch-ups · 1/8 speed','slow':'Slow vergence',
    'quick':'Disjunctive saccades','replay':'Depth replay · 1/8 speed',
    'exo':'Exotropia · Switch','eso':'Esotropia · Switch','patternA':'A pattern',
    'patternV':'V pattern','letter':'Reading a letter',
}


def ramp(factor=2., middle=2.):
    """Change the speed of the target alone. Fixed arc, start, holds and head."""
    dt=1.1/factor
    back=1.84/middle
    end=1.28/factor
    turn=.55+dt+.52
    home=turn+back+.52
    def path(t):
        x=max(0.,min(dt,t-.55))*24*factor
        x-=max(0.,min(back,t-turn))*28*middle
        x+=max(0.,min(end,t-home))*19.625*factor
        return mark(x,r=8)
    return path


def measure(shot):
    """Replay the smooth controller to integrate only the corrective component."""
    controller=Pursuit()
    onsets={a for a,b,kind in shot.events if kind=='catch-up'}
    origin=bearing(shot.frames[0].target)
    shot.pulses=[]
    for i,p in enumerate(shot.frames[1:],1):
        dt=p.time-shot.frames[i-1].time
        angle=bearing(p.target)
        controller.step(dt,(angle[0]-origin[0],angle[1]-origin[1]))
        assert controller.saccading==(p.saccade=='catch-up')
        if i in onsets:
            shot.pulses.append(dict(start=i,end=i,amplitude=0.,exposures=0))
        if controller.saccading:
            item=shot.pulses[-1]
            item['end']=i
            item['amplitude']+=controller.saccade_velocity[0]*dt
            item['exposures']+=int(i%FRAMES_PER_TICK==0)
    for item in shot.pulses:
        item['ms']=23.+2.7*abs(item['amplitude'])


def reading(t):
    """A tiny independent acting study. No production shot or casting change."""
    def between(start, end):
        return ease((t-start)/(end-start))
    look=between(1.23,1.86)-between(4.56,5.13)
    nod=between(3.5,3.76)-between(3.76,4.13)
    q=rotation(-5+6*look+3*between(2.2,2.83),-10+11*look-4*nod,2-6*between(2.1,2.86)+4*between(4.37,4.94))
    return Head(sub(rotate(q,NECK),NECK),q)


def cut():
    takes=collect()
    normal=takes[6]
    normal.title='Head-free pursuit'
    normal.sub='Original motion'
    normal.note='The target moves at 24, 28 and 19.6°/s. The six brief corrections occur as pursuit starts and stops.'
    fast=Shot('fast','Same path, twice as fast','Faster target',
              'Direction, range and pauses are unchanged. The target now moves at 48, 56 and 39.25°/s. Only target speed changed.',
              4.55,Gaze(neck=NECK).track(0,ramp()),group='Tracking',span=252).solve()
    sweep=Shot('sweep','Catching up in motion','Fast crossing',
               'The return pass reaches 84°/s. Watch for two corrective saccades while the target is still moving at a constant speed.',
               4.25,Gaze(neck=NECK).track(0,ramp(middle=3.)),group='Tracking',span=252).solve()
    for sh in (normal,fast,sweep):
        measure(sh)
        # The speed on the slate is the target's angular command about the
        # fixed world origin. The translated midpoint sees slightly different motion.
        for row,p in zip(sh.metrics,sh.frames):
            row[2]=bearing(p.target)[0]
    # Read exact simulated poses at 480 Hz, one per 60 Hz playback frame.
    lo,hi=892,1072
    slow=Shot('catch','Two catch-up saccades','1/8 speed',
              'Close-up replay of the uninterrupted 84°/s pass. The counter shows the corrective component alone. The head and smooth pursuit keep moving.',
              (hi-lo)/FPS,None,group='Tracking',span=119.)
    slow.frames=sweep.frames[lo:hi]
    slow.metrics=sweep.metrics[lo:hi]
    slow.events=[[a-lo,b-lo,kind] for a,b,kind in sweep.events if lo<=a<hi]
    slow.pulses=[dict(p,start=p['start']-lo,end=p['end']-lo) for p in sweep.pulses if lo<=p['start']<hi]
    assert len(slow.events)==2
    takes[7:7]=[fast,sweep,slow]
    paper=(.084,.41,-.243)
    actor=Gaze(head=reading,strabismus=Strabismus('exo',6,pattern='A',spread=11,fixating='right'))
    actor.look(0,paper).look(.52,(.035,.41,-.243)).look(1.15,LENS).switch(2.78,'left').look(4.5,paper).look(5.4,(.02,.41,-.243))
    takes.append(Shot('letter','The letter','A-pattern exotropia',
                  'A reader lifts their eyes from a letter, switches fixation while looking at the same person, nods and returns to the page.',
                  6.15,actor,(.92,3.68,5.97),'Acting study',252).solve())
    for shot in takes:
        shot.name=TITLES[shot.key]
        shot.rate=.125 if shot.key in ('catch','replay') else 1.
        if shot.key=='compare':
            shot.note='The two heads have identical motion. Only the lower pair compensates for it. The dotted lines show the uncompensated gaze.'
    return takes


def metadata(takes):
    start=0
    chapters=[]
    for shot in takes:
        fields={k:getattr(shot,k) for k in ('key','title','name','sub','group','note','duration','events','rate')}
        fields.update(start=start/FPS, samples=[[round(x,5) for x in a] for a in shot.metrics],
                      hz=int(RATE*shot.rate))
        chapters.append(fields)
        start+=round(shot.duration*FPS)
    (BUILD/'space-chapters.json').write_text(json.dumps(chapters,separators=(',',':')))
    report={sh.key:sh.pulses for sh in takes if getattr(sh,'pulses',None) and sh.key!='catch'}
    (BUILD/'pursuit-pulses.json').write_text(json.dumps(report,indent=2))
    print('Length',start/FPS, 'seconds',start,'frames',flush=True)


if __name__=='__main__':
    takes=cut()
    metadata(takes)
    for sh in takes:
        print(sh.key, len(sh.frames) if hasattr(sh,'frames') else '-', sh.duration, sh.events, [round(q['amplitude'],2) for q in getattr(sh,'pulses',[])])
