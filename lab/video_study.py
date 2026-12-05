"""Predeclare six real video runs before model fitting; password stays in memory."""
import getpass
import json
from pathlib import Path
from .common import write_json,utc
from .video_demo import VideoDemo
from .video_model import train
from .pilot import ROOT

def main():
    directory=ROOT/'results/video-study-20261205';directory.mkdir(exist_ok=False)
    splits={s:['VIDEO_'+s.upper()+'_'+str(i)+'_20261205' for i in (1,2)] for s in ('train','validation','test')}
    plan=dict(fixture=False,created_utc=utc(),splits=splits,duration_s=30,policy='fixed',purpose='Small real generated-video demand prediction pilot; split by complete runs')
    write_json(directory/'plan.json',plan);password=getpass.getpass('Controller sudo password for video study (memory only): ');demo=VideoDemo(str(Path.home()/'.ssh/nextgen_lab_ed25519'),password)
    results=[]
    for index,(split,run_id) in enumerate([(s,r) for s,rs in splits.items() for r in rs],1):
        print(json.dumps(dict(starting=run_id,index=index,total=6)),flush=True)
        results.append(demo.run(run_id,30,'fixed',seed=index+1));write_json(directory/'collection.json',results);print(json.dumps(dict(completed=run_id,index=index,total=6)),flush=True)
    train(directory/'plan.json',ROOT,ROOT/'results/video-model');password=None

if __name__=='__main__':main()
