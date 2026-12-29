"""Generate an original silent test reel for the isolated demo."""
import os, json, subprocess, random, math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter
import numpy as np
root=Path(__file__).resolve().parent
base=root/'demo/youtube/lake-demo01'
base.mkdir(parents=True,exist_ok=True)
out=base/'original.mp4'
if out.exists():raise SystemExit()
ff=root.parent/'bin/ffmpeg'
w,h=960,540
enc=subprocess.Popen([str(ff),'-v','error','-f','rawvideo','-pix_fmt','rgb24','-s','960x540','-r','24','-i','-','-an','-c:v','libx264','-threads','2','-preset','veryfast','-crf','21','-pix_fmt','yuv420p','-movflags','+faststart',str(out)],stdin=subprocess.PIPE)
for shot,(top,bottom,light,ink,sx,sy,r) in enumerate([((75,109,140),(255,159,113),(255,219,161),(9,31,46),605,195,72),((55,87,120),(235,183,163),(252,231,180),(12,33,52),290,160,108),((28,46,90),(216,112,118),(255,187,127),(6,22,43),482,249,52)]):
    rng=random.Random(884+shot)
    y,x=np.mgrid[:h,:w]
    mix=np.minimum(y/330,1)[:,:,None]**.92
    sky=np.array(top)*(1-mix)+np.array(bottom)*mix
    dist=np.hypot(x-sx,y-sy)
    sky=sky+(np.array(light)-sky)*np.exp(-dist[:,:,None]/160)*.85
    sky[dist<r]=[255,241,189]
    im=Image.fromarray(sky.astype('uint8'))
    draw=ImageDraw.Draw(im)
    for i in range(6):
        k=i/6
        tint=tuple(int(a*(1-k)*.83+b*(k+.17)) for a,b in zip(bottom,ink))
        offset=rng.random()*6
        pts=[]
        for j in range(960):
            v=round(220+i*31-abs(j/480-1)*82+sum(26/(q**1.12)*math.sin(j/80*q**1.8+q*offset) for q in range(1,24)))
            pts.append((j,v))
        draw.polygon([(0,h),*pts,(960,h)],tint)
        if i>2:
            for j,v in pts:
                a=rng.randint(1,3+i)
                draw.line((j,v,j,v-a),tint)
    arr=np.array(im)
    level=390
    for yy in range(level,h):
        arr[yy]=np.roll(arr[2*level-yy],rng.randint(-6,6),axis=0)*.7+np.array(bottom)*.28
    im=Image.fromarray(arr)
    draw=ImageDraw.Draw(im)
    for j in range(600):
        px=rng.randrange(w);py=rng.randrange(391,540)
        if abs(px-sx)<rng.randrange(100):
            draw.line((px,py,px+rng.randint(1,25),py),light)
    for side in (0,1):
        for a in range(150):
            px=rng.randrange(0,310)
            bh=int((1-px/310)**1.4*rng.uniform(80,350))+5
            xx=959-px if side else px
            draw.line((xx,h,xx,h-bh),ink,2)
            for yy in range(bh):
                b=yy*rng.uniform(.03,.17)
                draw.line((xx-b,h-bh+yy,xx+b,h-bh+yy),ink)
    for n in range(96):
        frame=im.copy()
        draw=ImageDraw.Draw(frame)
        for i,(xx,yy) in enumerate([(230,145),(189,158),(148,149),(203,180),(282,132),(248,183)]):
            px=xx+n*1.3+shot*135;py=yy-18*math.sin(n/40+i)+shot*8
            a=5*math.sin(n/6+i*5)
            draw.line([(px-9,py-a),(px-4,py-a*.72),(px,py+2),(px+5,py-a*.8),(px+10,py-a)],ink,2)
        j=int(n*.32)
        enc.stdin.write(frame.crop((j,12,912+j,525)).resize((960,540)).tobytes())
enc.stdin.close()
assert enc.wait()==0
shots=[]
for i,title in enumerate(['夕阳下，飞鸟掠过层叠的山脊，湖面泛起金色的波光。','镜头靠近落日，鸟群从画面中央飞过。','暮色渐深，远山与松林在湖面形成倒影。']):
    shots.append(dict(shot_id=f'{i+1:06d}',start=4*i,end=4*i+4,start_frame=i*96,end_frame=i*96+96,duration=4,caption_zh=title,caption_en='',tags={'场景':['湖畔','山林'],'光照':['落日'],'镜头语言':['景别/远景']},scores={'自然':.94,'动物':.67,'城市':.08}))
doc=dict(video_id=base.name,file=out.name,width=w,height=h,duration=12,fps=24,codec='h264',frame_count=288,shot_count=3,shots=shots,description='山间湖泊从黄昏到入夜的三段画面。',tags={'内容分类':['自然风光']},title='暮色山湖 · 飞鸟归林',status='待复核')
(base/'original.json').write_text(json.dumps(doc,ensure_ascii=False))
