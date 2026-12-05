"""Bounded reproducible experimental study; passwords remain in process memory."""
import argparse
import datetime
import getpass
import json
import random
from pathlib import Path
from .common import write_json,utc,file_hash
from .pilot import ROOT
from .routed import main as routed

def prepare(directory,duration=25):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=False)
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    groups={k:[] for k in ('train','validation','test')};jobs=[]
    for split,repeats in (('train',2),('validation',1),('test',1)):
        for repeat in range(repeats):
            for profile in ('light','mixed','burst'):
                run_id='STUDY_'+stamp+'_'+split.upper()+str(repeat+1)+'_'+profile.upper()
                groups[split].append(run_id);jobs.append(dict(run_id=run_id,profile=profile,split=split))
    random.Random(20261205).shuffle(jobs)
    plan=dict(schema_version=1,fixture=False,created_utc=utc(),duration_s=duration,splits=groups,jobs=jobs,
        scenario='Experimental one-second RTT regression on the four-Pi Wi-Fi testbed',
        threshold_ms=150,command_deadline_ms=200,timeout_ms=1000,
        target='Next one-second controller-observed p95 of newly reported valid ACK RTTs',
        limitation='Pilot study, not the original 36-run final research protocol or a 5G experiment.')
    if not 10<=duration<=600:raise ValueError('Study duration must be between 10 and 600 seconds')
    plan['profile_hashes']={f.stem:file_hash(f) for f in (ROOT/'traffic/profiles').glob('*.json')}
    write_json(directory/'plan.json',plan);return directory/'plan.json'

def main():
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','collect','compare']);p.add_argument('--directory',required=True)
    p.add_argument('--key');p.add_argument('--iperf');p.add_argument('--model');p.add_argument('--duration',type=int,default=25)
    a=p.parse_args();directory=Path(a.directory)
    if a.stage=='prepare':print(prepare(directory,a.duration));return
    if not a.key or not a.iperf:raise ValueError('Actual SSH key and Windows iperf executable required')
    plan=json.loads((directory/'plan.json').read_text())
    status_path=directory/(a.stage+'-status.json');status=json.loads(status_path.read_text()) if status_path.exists() else dict(plan_sha256=file_hash(directory/'plan.json'),runs={})
    if status['plan_sha256']!=file_hash(directory/'plan.json'):raise ValueError('Study plan changed')
    for profile,digest in plan.get('profile_hashes',{}).items():
        if file_hash(ROOT/'traffic/profiles'/(profile+'.json'))!=digest:raise ValueError('Profile changed after plan freeze: '+profile)
    jobs=plan['jobs']
    if a.stage=='compare':
        if not a.model:raise ValueError('Frozen model required for comparison')
        digest=file_hash(a.model)
        if status.get('model_sha256',digest)!=digest:raise ValueError('Comparison model changed')
        status['model_sha256']=digest
        jobs=[dict(run_id=plan['jobs'][0]['run_id'].split('_TRAIN')[0].split('_VALIDATION')[0].split('_TEST')[0]+'_COMPARE_'+profile.upper()+'_'+policy.upper(),profile=profile,policy=policy)
              for profile in ('light','mixed','burst') for policy in ('fixed','reactive','ml')]
        random.Random(20261206).shuffle(jobs)
    password=getpass.getpass('Controller sudo password (kept in memory for this batch): ')
    for index,job in enumerate(jobs,1):
        run_id=job['run_id']
        if status['runs'].get(run_id,{}).get('complete'):continue
        print(json.dumps(dict(event='starting',index=index,total=len(jobs),**job)),flush=True)
        args=['--hosts','10.77.10.110','10.77.10.124','10.77.10.142','--duration',str(plan['duration_s']),
            '--policy',job.get('policy','fixed'),'--threshold-ms',str(plan['threshold_ms']),
            '--key',a.key,'--iperf',a.iperf,'--run-id',run_id,
            '--config-template',str(ROOT/'traffic/profiles'/(job['profile']+'.json'))]
        if job.get('policy')=='ml':args += ['--model',a.model]
        try:
            result=routed(args,password=password)
            status['runs'][run_id]=dict(complete=True,finished_utc=utc(),**result)
        except (Exception,SystemExit) as exc:
            status['runs'][run_id]=dict(complete=False,finished_utc=utc(),error=str(exc))
            write_json(status_path,status);raise
        write_json(status_path,status)
        print(json.dumps(dict(event='completed',index=index,total=len(jobs),run_id=run_id)),flush=True)
    password=None
    print(json.dumps(dict(stage=a.stage,complete=True,runs=len(status['runs']))),flush=True)

if __name__=='__main__':main()
