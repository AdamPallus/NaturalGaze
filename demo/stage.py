"""Small offline renderer for this demonstration. No dependency of the solver."""
import ctypes as ct
import subprocess
from pathlib import Path
from PIL import Image
from naturalgaze import Gaze, Head

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT/'build'
BUILD.mkdir(exist_ok=True)
cpp=ROOT/'demo/portrait.cpp'
lib=BUILD/'portrait.so'
if not lib.exists() or lib.stat().st_mtime<cpp.stat().st_mtime:
    subprocess.run(['c++','-std=c++17','-O3','-fPIC','-shared',str(cpp),'-o',str(lib)],check=True)
draw=ct.CDLL(str(lib)).draw
draw.argtypes=(ct.c_int,ct.c_int,ct.POINTER(ct.c_double),ct.c_void_p)
draw.restype=None

def portrait(p,w=1280,h=720,blink=0.,span=259.,eye_y=.49):
    data=(ct.c_double*16)(*p.head,*(1000*x for x in p.center),*p.left,*p.right,blink,span,eye_y)
    rgb=ct.create_string_buffer(w*h*3)
    draw(w,h,data,rgb)
    return Image.frombytes('RGB',(w,h),rgb.raw)

if __name__=='__main__':
    for i,(yaw,pitch,roll) in enumerate([(0,0,0),(26,5,-6),(-14,-12,2)]):
        pose=Gaze(head=lambda t:Head.angles(yaw,pitch,roll)).look(0,(0,1,0)).sample(0)[0]
        portrait(pose,1024,640).save(BUILD/f'frame-{i}.png')
