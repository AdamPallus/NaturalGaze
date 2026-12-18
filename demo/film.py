"""Render directly to H.264. No intermediate frame directories."""
from functools import lru_cache
from math import exp
from PIL import Image, ImageDraw, ImageFont
from pathlib import Path
import json
import sys
import subprocess

from studies import FPS, RATE, studies, Shot
from stage import BUILD, portrait

W,H=1280,720
INK='#0c1720'
IVORY='#fff4df'
SOFT='#adc2c7'
MINT='#77e0ce'
AMBER='#ffcb75'
LIB=Path('/System/Library/Fonts')
STYLES={'text':('Avenir Next.ttc',5),'bold':('Avenir Next.ttc',2),
        'title':('Supplemental/Baskerville.ttc',0),'fig':('SFNSMono.ttf',0)}


@lru_cache(maxsize=None)
def font(size,style):
    filename,index=STYLES[style]
    try:
        return ImageFont.truetype(str(LIB/filename),size,index=index)
    except OSError:
        return ImageFont.truetype('DejaVuSerif.ttf' if style=='title' else 'DejaVuSans.ttf',size)


def label(canvas,x,y,string,size=20,style='text',color=IVORY,anchor='lm'):
    canvas.text((x,y),string,font=font(size,style),fill=color,anchor=anchor)


def take(p,blink,span,w=W,h=H,eye_y=.49):
    return cached(p.head,p.center,p.left,p.right,blink,span,w,h,eye_y)


@lru_cache(maxsize=5)
def cached(head,center,left,right,blink,span,w,h,eye_y):
    from types import SimpleNamespace
    p=SimpleNamespace(head=head,center=center,left=left,right=right)
    img=portrait(p,round(w*1.4),round(h*1.4),blink,span,eye_y)
    return img.resize((w,h),Image.Resampling.LANCZOS)


def cap(c,x,y,title):
    label(c,x,y,'  '.join(title.upper().split()),16,'bold',MINT)


def picture(shot,i,number):
    t=i/FPS
    j=round(t*RATE)
    key=shot.key
    if key=='replay':
        im=Image.new('RGB',(W,H),INK)
        c=ImageDraw.Draw(im)
        cap(c,50,52,'10    /    Matched depth change')
        label(c,1230,52,'1/8 speed',23,'text',AMBER,'rm')
        n=round(.55*RATE)+i
        for row,study in enumerate(shot.pair):
            y=101+row*292
            pose=study.frames[n]
            im.paste(take(pose,0,59.,832,258,.49),(396,y))
            label(c,50,y+71,['Depth alone','With saccade'][row],43,'title')
            label(c,50,y+122,'Vergence',21,'text',SOFT)
            label(c,50,y+170,f'{pose.vergence:.1f}°',34,'fig',IVORY)
            c.rounded_rectangle((50,y+213,323,y+217),2,fill='#364851')
            c.rounded_rectangle((50,y+213,50+273*pose.vergence/20,y+217),2,fill=MINT)
        return im
    p=shot.frames[j]
    blink=round(max([0.]+[exp(-((t-b)/.057)**2) for b in shot.blinks]),4)
    if key=='compare':
        im=Image.new('RGB',(W,H),INK)
        c=ImageDraw.Draw(im)
        cap(c,50,49,'02    /    Identical head motion')
        for side,pose in enumerate((shot.control[j],p)):
            x=side*640
            im.paste(take(pose,blink,shot.span,638,548,.49),(x+1,89))
            label(c,x+320,674,['Eyes fixed in the head','Eyes fixed on the camera'][side],29,'text', SOFT if not side else MINT,'mm')
        return im
    im=take(p,blink,shot.span).copy()
    c=ImageDraw.Draw(im)
    cap(c,44,56,f'{number:02}   /   {shot.group}')
    label(c,42,114,shot.title,48 if shot.span>200 else 43,'title')
    label(c,45,162,shot.sub,22 if shot.span>200 else 20,'text',SOFT)
    if key.startswith('turn'):
        for n,(k,value) in enumerate([('At gaze arrival',shot.early),('Total head turn',shot.total)]):
            y=277+n*104
            label(c,45,y,k,21,'text',SOFT)
            label(c,44,y+42,f'{value:.1f}°',31,'fig',IVORY)
    elif key=='track':
        # Screen coordinates reverse anatomical yaw for an observer facing the actor.
        x=640.-shot.metrics[j][2]*12.
        c.rounded_rectangle((258,622,1022,697),16,fill=INK)
        c.line((294,658,986,658),fill='#394c54',width=2)
        for x0 in [340,490,640,790,940]:
            c.line((x0,651,x0,665),fill='#58727a',width=2)
        c.ellipse((x-10,648,x+10,668),fill=AMBER)
        label(c,224,658,'Target',22,'text',AMBER,'rm')
        label(c,1232,53,'Smooth pursuit',20,'text',IVORY,'rm')
        label(c,1232,88,'+ catch-up saccades',20,'text',SOFT,'rm')
    elif key in ('slow','quick'):
        label(c,1232,57,'Vergence',20,'text',SOFT,'rm')
        label(c,1232,99,f'{p.vergence:.1f}°',31,'fig',MINT,'rm')
        label(c,44,653,'Head fixed',21,'text',SOFT)
    elif key in ('exo','eso'):
        label(c,1232,57,'Viewing eye',20,'text',SOFT,'rm')
        label(c,1232,103,p.fixating.title() if p.fixating!='switching' else '…',32,'bold',MINT,'rm')
        label(c,44,653,'14° deviation',21,'text',SOFT)
    elif key.startswith('pattern'):
        label(c,1232,57,'Outward offset',20,'text',SOFT,'rm')
        label(c,1232,99,f'{shot.plan.strabismus.deviation(shot.metrics[j][6]):.1f}°',31,'fig',MINT,'rm')
        label(c,44,653,'Left eye fixating',21,'text',SOFT)
    else:
        label(c,1232,55,'N A T U R A L G A Z E',17,'bold',SOFT,'rm')
    return im


def collect():
    takes=[shot.solve() for shot in studies()]
    match=Shot('replay','Side by side','1/8 speed',
               'Synchronized near shifts, slowed eightfold. Both trials have the same initial and final horizontal vergence. The bottom trace includes a 20° saccade.',
               4.8,None,group='Vergence')
    match.pair=takes[7:9]
    match.metrics=[[a[3],b[3]] for a,b in zip(*[s.metrics[264:552] for s in match.pair])]
    match.events=[]
    takes.insert(9,match)
    return takes


def timeline(takes):
    start=0
    chapters=[]
    for shot in takes:
        fields={k:getattr(shot,k) for k in ['key','title','sub','group','note','duration','events']}
        fields.update(start=start,samples=[[round(x,4) for x in a] for a in shot.metrics],
                      hz=60 if shot.key=='replay' else RATE)
        chapters.append(fields)
        start=round(start+shot.duration,6)
    (BUILD/'chapters.json').write_text(json.dumps(chapters,separators=(',',':')))
    print(len(chapters),'chapters',start,'seconds',flush=True)


def render():
    takes=collect()
    timeline(takes)
    if '--data' in sys.argv:
        return
    if '--proof' in sys.argv:
        for k,shot in enumerate(takes):
            i=round([1.2,1.31,1.31,1.2,1.2,1.2,3.9,1.3,.4,1.92,1.4,.1,2.5,1.0][k]*FPS)
            picture(shot,i,k+1).resize((864,486),Image.Resampling.LANCZOS).save(BUILD/f'{shot.key}.png')
        return
    out=BUILD/'NaturalGaze.mp4'
    with subprocess.Popen(['ffmpeg','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}',
           '-r',str(FPS),'-i','-','-an','-vf','scale=out_color_matrix=bt709,format=yuv420p',
           '-vcodec','libx264','-threads','3','-crf','15','-g','30','-preset','veryfast',
           '-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-movflags','+faststart',
           str(out.with_suffix('.part.mp4'))],stdin=subprocess.PIPE) as enc:
        for k,shot in enumerate(takes):
            print(k+1,shot.title,flush=True)
            for i in range(round(shot.duration*FPS)):
                enc.stdin.write(picture(shot,i,k+1).tobytes())
        enc.stdin.close()
        if enc.wait():
            raise RuntimeError('video encoding failed')
    out.with_suffix('.part.mp4').replace(out)


if __name__=='__main__':
    render()
