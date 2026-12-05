"""Generate deterministic moving test scenes; no external footage or personal data."""
import argparse
import hashlib
import json
import math
import subprocess
from pathlib import Path

def generate(root):
    import numpy as np
    from PIL import Image,ImageDraw,ImageFont
    import imageio_ffmpeg
    root=Path(root);root.mkdir(parents=True,exist_ok=False);rng=np.random.default_rng(20261205)
    font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',17);small=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',12)
    names=['Campus road','Energy courtyard','Warehouse conveyor'];manifest=dict(version=1,generated=True,fixture=False,width=480,height=270,source_fps=12,frames_per_clip=96,jpeg_quality=80,jpeg_subsampling=2,seed=20261205,streams=[])
    for stream,name in enumerate(names,1):
        directory=root/str(stream);directory.mkdir();frames=[]
        texture=np.clip(rng.normal(54,10,(270,480,3)),0,255).astype('uint8')
        for index in range(96):
            im=Image.fromarray(texture.copy());d=ImageDraw.Draw(im);t=index/12
            if stream==1:
                d.rectangle((0,85,480,205),fill='#344454');d.line((0,145,480,145),fill='#e8d177',width=3)
                for n in range(7):
                    x=int((t*65+n*82)%600)-70;y=103 if n%2 else 163
                    d.rounded_rectangle((x,y,x+48,y+22),radius=6,fill=['#64d6bc','#efb85f','#8aa7ed'][n%3]);d.rectangle((x+12,y+4,x+30,y+11),fill='#24364a')
            elif stream==2:
                d.rectangle((30,175,450,240),fill='#224f48')
                for n in range(4):
                    x=75+n*110;d.line((x,195,x,95),fill='#d4e4e5',width=5)
                    for arm in range(3):
                        angle=t*1.6+arm*2*math.pi/3;d.line((x,95,x+int(39*math.cos(angle)),95+int(39*math.sin(angle))),fill='#74d8c8',width=7)
                    d.ellipse((x-6,89,x+6,101),fill='#ffffff')
            else:
                d.rounded_rectangle((15,115,465,220),radius=20,fill='#24394b')
                for n in range(18):
                    x=int((n*30+t*45)%490);d.line((x,120,x-30,215),fill='#53758b',width=4)
                for n in range(5):
                    x=int((n*115+t*48)%600)-70;d.rectangle((x,135,x+52,184),fill='#d7a767');d.line((x+26,135,x+26,184),fill='#a27b4a',width=4)
            d.rectangle((0,0,480,53),fill='#10283e');d.text((14,7),name,fill='#eff7ff',font=font);d.text((14,31),'GENERATED TEST VIDEO  |  '+str(stream)+'  |  frame '+str(index).zfill(3),fill='#8edfcc',font=small)
            d.rectangle((0,245,480,270),fill='#10283e');d.text((12,250),'NextGen Network Lab  /  stored video replay',fill='#bfcee0',font=small)
            path=directory/f'frame_{index:04d}.jpg';im.save(path,quality=80,subsampling=2)
            raw=path.read_bytes();frames.append(dict(index=index,path=path.name,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-hide_banner','-loglevel','error','-framerate','12','-i',str(directory/'frame_%04d.jpg'),'-c:v','libx264','-pix_fmt','yuv420p','-movflags','+faststart',str(directory/'reference.mp4')],check=True)
        with (directory/'reference.mjpg').open('xb') as out:
            for f in frames:out.write((directory/f['path']).read_bytes())
        manifest['streams'].append(dict(stream_id=stream,title=name,frames=frames,mp4_sha256=hashlib.sha256((directory/'reference.mp4').read_bytes()).hexdigest()))
    (root/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    print(json.dumps(dict(root=str(root),streams=3,frames=288,mean_frame_bytes=sum(f['bytes'] for s in manifest['streams'] for f in s['frames'])/288)))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);generate(p.parse_args().root)
