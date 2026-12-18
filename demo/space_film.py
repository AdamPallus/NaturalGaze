"""Camera and 3D target view, plus a high-speed replay of mid-ramp catch-ups."""
import subprocess
import sys
from math import exp, dist
from PIL import Image, ImageDraw
from film import BUILD, take, label, SOFT, MINT, IVORY, AMBER
from spatial import W, H, BG, EDGE, FRAMES_PER_TICK, FPS, RATE, cut, metadata
from space_map import Map, TEAL, GOLD, LILAC, meeting
from naturalgaze import bearing
from naturalgaze.geometry import sub


def measure_label(c,x,title,value,col=IVORY):
    label(c,x,785,title,20,'text',SOFT)
    label(c,x,832,value,34,'bold',col)


def badge(c,x,y,text,colour):
    c.ellipse((x,y-6,x+12,y+6),fill=colour)
    label(c,x+23,y,text,21,'text',IVORY)


def length(d):
    return f'{d*100:.1f} cm' if d<1 else (f'{d:.2f} m' if d<10 else f'{d:.0f} m')


def title(c,sh,k):
    label(c,40,37,f'N A T U R A L G A Z E      /      {k:02}     {sh.group.upper()}',18,'bold',MINT)
    label(c,38,98,('Depth comparison' if sh.key=='replay' else sh.title),52,'title')
    label(c,809,39,'3D VIEW     /     ABOVE AND BEHIND',17,'bold',SOFT)
    badge(c,809,96,'Target',GOLD)
    badge(c,955,96,'Left eye',TEAL)
    badge(c,1108,96,'Right eye',LILAC)
    if sh.key=='compare':
        badge(c,1270,96,'VOR off','#fb9989')
    elif sh.key in ('slow','quick','replay'):
        c.ellipse((1281,89,1295,103),outline=IVORY,width=2)
        label(c,1307,96,'Intersection',21,'text')
    if sh.rate<1:
        label(c,1563,39,'1/8 SPEED',19,'bold',AMBER,'rm')
    c.line((36,738,1564,738),fill=EDGE,width=2)


def legend(sh,p,i,j):
    key=sh.key
    if key=='lock':
        return 'The head turns. The eyes stay on the camera.', 'Fixation error', f'{max(p.errors()):.2f}°'
    if key=='compare':
        return 'The dotted lines show where the eyes drift.', 'Error with VOR off', f'{max(sh.control[j].errors()):.1f}°'
    if key=='saccades':
        return 'The eyes move between marks at the same range.', 'Head motion', 'Fixed'
    if key.startswith('turn'):
        return ('Same two marks. Initial eye position changes.', 'Head at arrival  /  Total',f'{sh.early:.1f}°  /  {sh.total:.1f}°')
    if key in ('track','fast','sweep'):
        brief=dict(track='Follow the gold target as it starts and stops.',
                   fast='Same arc and pauses. Twice the target speed.',
                   sweep='Watch for two jumps during the fast crossing.')
        return brief[key],'Peak target speed',dict(track='28°/s',fast='56°/s',sweep='84°/s')[key]
    if key=='catch':
        return 'Smooth tracking continues between corrections.','Target speed','84°/s'
    if key=='slow' or key=='quick':
        return ('The eyes turn inward, then outward.' if key=='slow' else 'The eyes reach the near mark sooner.',
                'Vergence',f'{p.vergence:.1f}°')
    if key in ('exo','eso'):
        return 'The viewing eye switches. The mark stays still.', 'Viewing eye',p.fixating.capitalize()
    if key.startswith('pattern'):
        value=sh.plan.strabismus.deviation(sum(bearing(ray)[1] for ray in (p.left,p.right))/2)
        return ('The right eye moves farther out in '+('downgaze.' if key=='patternA' else 'upgaze.'),
                'Outward offset',f'{value:.1f}°')
    return 'A reader looks up, switches eyes and nods.','Viewing eye',p.fixating.capitalize()


def subhead(sh,p,j):
    key=sh.key
    if key=='lock':
        return 'Gaze stabilization'
    if key=='compare':
        return 'Same head, same mark'
    if key=='catch':
        return 'Fast crossing, slowed down'
    if key in ('track','fast','sweep'):
        return 'Smooth pursuit + catch-up saccades'
    if key=='letter':
        return 'A-pattern exotropia'
    if key in ('slow','quick'):
        return sh.sub+'   /   Head fixed'
    if key in ('exo','eso'):
        return 'Alternating fixation'
    if key.startswith('pattern'):
        return 'Exotropia   /   Left eye fixating'
    return sh.sub


def place(im,c,sh,p,j,blink):
    key=sh.key
    if key=='compare':
        for row,pose in enumerate((sh.control[j],p)):
            y=138+row*295
            im.paste(take(pose,blink,106.,760,281,.48),(32,y))
            c.rounded_rectangle((46,y+12,156,y+50),9,fill=BG)
            label(c,101,y+31,['VOR off','VOR on'][row],19,'bold',['#ff9986',MINT][row],'mm')
    else:
        span=sh.span
        if sh.key.startswith('turn') or sh.key=='track':
            span=251
        if sh.key=='catch':
            span=164
        im.paste(take(p,blink,span,760,576,.49),(32,138))
    im.paste(sh.camera.image(p,sh.control[j] if key=='compare' else None),(808,138))


def twin(im,c,sh,i):
    for row,study in enumerate(sh.pair):
        y=138+row*295
        p=study.frames[264+i]
        im.paste(take(p,0,70.,760,281,.49),(32,y))
        im.paste(study.camera.image(p).resize((371,281),Image.Resampling.LANCZOS),(808,y))
        label(c,1210,y+76,['Depth alone','With saccade'][row],37,'title')
        label(c,1210,y+128,f'{p.vergence:.1f}° vergence',24,'text',MINT)
        m=meeting(p)
        if m:
            label(c,1210,y+173,length(dist(m,p.center))+' to crossing',21,'text',SOFT)
    label(c,38,807,'Watch the white rings close on the same near mark.',29,'text')
    measure_label(c,930,'Target range',length(dist(p.target,p.center)),AMBER)


def frame(sh,i,k):
    im=Image.new('RGB',(W,H),BG)
    c=ImageDraw.Draw(im)
    title(c,sh,k)
    if sh.key=='replay':
        twin(im,c,sh,i)
        return im
    j=i if sh.rate<1 else i*FRAMES_PER_TICK
    p=sh.frames[j]
    blink=round(max([0.]+[exp(-((i/FPS-b)/.057)**2) for b in sh.blinks]),4)
    place(im,c,sh,p,j,blink)
    msg,title1,value=legend(sh,p,i,j)
    label(c,38,784,subhead(sh,p,j),25,'bold',MINT)
    label(c,38,832,msg,25,'text')
    measure_label(c,810,title1,value)
    measure_label(c,1173,'Target range',length(dist(p.target,p.center)),AMBER)
    if sh.key in ('track','fast','sweep','catch'):
        seen=[q for q in sh.pulses if q['start']<=j]
        elapsed=j-seen[-1]['start'] if seen else 999
        active=seen and j<=seen[-1]['end']
        measure_label(c,1390,'Catch-ups',f'{len(seen)} / {len(sh.pulses)}',MINT)
        if sh.key=='catch':
            if seen and elapsed<=44:
                txt=f"Catch-up {len(seen)}     {abs(seen[-1]['amplitude']):.1f}°"
                col=AMBER if active else IVORY
            else:
                txt='Smooth pursuit'
                col=MINT
            c.rounded_rectangle((51,643,379,699),12,fill=BG)
            label(c,215,670,txt,25,'bold',col,'mm')
            # A highlight of the exact measured pulse under the eyes.
            c.line((395,672,764,672),'#44616a',4)
            for item in sh.pulses:
                a,b=(395+369*item[x]/len(sh.frames) for x in ('start','end'))
                c.line((a,672,b,672),AMBER,7)
            x=395+369*j/len(sh.frames)
            c.ellipse((x-6,665,x+6,679),fill=IVORY)
    elif sh.key in ('slow','quick'):
        m=meeting(p)
        measure_label(c,1390,'To crossing',length(dist(m,p.center)) if m else '—',IVORY)
    else:
        target=bearing(sub(p.target,p.center))
        measure_label(c,1390,'Elevation',f'{target[1]:.1f}°' if abs(target[1])>.05 else '0.0°')
    return im


def setup():
    takes=cut()
    metadata(takes)
    # Use an identical lens across matched conditions.
    for group in ((0,), (1,), (2,), (3,4,5), (6,7,8,9), (10,11), (13,14), (15,16), (17,)):
        for k in group:
            takes[k].camera=Map(takes[k], [takes[n] for n in group if n!=k])
    return takes


def run():
    takes=setup()
    if '--proof' in sys.argv:
        samples=[1.24,1.29,1.33,1.2,1.2,1.2,4.31,1.81,2.02,1.25,.78,.76,1.85,1.1,1.5,2.6,.94,.27]
        for k,(sh,t) in enumerate(zip(takes,samples),1):
            frame(sh,round(t*FPS),k).resize((1040,585),Image.Resampling.LANCZOS).save(BUILD/f'view{k}.png')
        return
    path=BUILD/'NaturalGaze-Space.mp4'
    out=path.with_suffix('.part.mp4')
    with subprocess.Popen(['ffmpeg','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24',
            '-s',f'{W}x{H}','-r',str(FPS),'-i','-','-an','-vf','scale=out_color_matrix=bt709,format=yuv420p',
            '-c:v','libx264','-threads','3','-crf','15','-g','30','-preset','veryfast',
            '-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-movflags','+faststart',
            str(out)],stdin=subprocess.PIPE) as enc:
        for k,sh in enumerate(takes,1):
            print(k,sh.title,flush=True)
            for i in range(round(sh.duration*FPS)):
                enc.stdin.write(frame(sh,i,k).tobytes())
        enc.stdin.close()
        if enc.wait():
            raise RuntimeError('Encoding failed')
    out.replace(path)


if __name__=='__main__':
    run()
