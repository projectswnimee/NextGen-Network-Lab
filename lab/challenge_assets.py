"""Generate a hashed quality ladder from our own stored source JPEGs."""
import argparse,hashlib,json,io,math
from pathlib import Path
from .common import write_json,file_hash
from .challenge_wire import wire_size

def generate(source,output):
 from PIL import Image
 import numpy as np
 source=Path(source);out=Path(output);out.mkdir(parents=True,exist_ok=False);original=json.loads((source/'manifest.json').read_text())
 manifest=dict(schema_version=1,generated=True,fixture=False,source_manifest_sha256=file_hash(source/'manifest.json'),levels=[dict(level=0,width=240,height=135,jpeg_quality=30),dict(level=1,width=360,height=202,jpeg_quality=40),dict(level=2,width=480,height=270,jpeg_quality=55),dict(level=3,width=480,height=270,jpeg_quality=80,original_bytes=True)],streams=[])
 for s in original['streams']:
  stream=dict(stream_id=s['stream_id'],title=s['title'],frames=[]);directory=out/str(s['stream_id']);directory.mkdir()
  for frame in s['frames']:
   raw=(source/str(s['stream_id'])/frame['path']).read_bytes();im=Image.open(io.BytesIO(raw)).convert('RGB');variants=[]
   for level in manifest['levels']:
    q=level['level'];image=im.resize((level['width'],level['height']),Image.Resampling.LANCZOS);b=io.BytesIO();image.save(b,format='JPEG',quality=level['jpeg_quality'],subsampling=2);data=raw if q==3 else b.getvalue();name=f"q{q}_frame_{frame['index']:04d}.jpg";(directory/name).write_bytes(data)
    decoded=Image.open(io.BytesIO(data)).convert('RGB').resize(im.size,Image.Resampling.LANCZOS);mse=float(np.mean((np.asarray(im,dtype=float)-np.asarray(decoded,dtype=float))**2));psnr=None if mse==0 else 10*math.log10(255**2/mse)
    variants.append(dict(level=q,path=name,bytes=len(data),wire_bytes=wire_size(len(data)),sha256=hashlib.sha256(data).hexdigest(),psnr_vs_source_db=psnr,exact_original_bytes=q==3))
   stream['frames'].append(dict(index=frame['index'],variants=variants))
  manifest['streams'].append(stream)
 write_json(out/'manifest.json',manifest);print(json.dumps(dict(output=str(out),frames=288,variants=1152)))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--source',required=True);p.add_argument('--output',required=True);a=p.parse_args();generate(a.source,a.output)
