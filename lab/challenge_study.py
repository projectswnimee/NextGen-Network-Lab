"""Predeclared collection/comparison plans; original attempts are never overwritten."""
import argparse,getpass,json,time
from pathlib import Path
from .pilot import ROOT
from .common import write_json,utc,identifier
from .challenge_demo import ChallengeDemo
from .challenge_report import comparison_report
from .experiment_lease import exclusive_suite

@exclusive_suite
def collection(demo,suite_id,duration=30,active_streams=(1,2,3)):
 identifier(suite_id)
 if demo.model_path.parent.exists():raise ValueError('Model output already exists; use --model-path with a new output directory before collecting again')
 directory=ROOT/'results/challenge-studies'/suite_id;directory.mkdir(parents=True,exist_ok=False)
 definitions=[('train','waves',31),('train','bursts',32),('validation','waves',81),('validation','bursts',82),('test','steps',901),('test','surprise',902)];splits={k:[] for k in ('train','validation','test')};runs=[]
 for n,(split,workload,seed) in enumerate(definitions,1):
  run_id=suite_id+'_'+str(n);splits[split].append(run_id);runs.append(dict(run_id=run_id,split=split,workload=workload,seed=seed))
 plan=dict(schema_version=1,fixture=False,created_utc=utc(),splits=splits,runs=runs,duration_s=duration,scenario='steady',policy='fixed',target='Observed unadapted nominal demand counters; never future scheduled inputs',active_streams=list(active_streams),held_out_workloads=['steps','surprise']);write_json(directory/'plan.json',plan)
 accepted=[]
 for item in runs:
  demo.run(item['run_id'],duration,'fixed','steady',item['workload'],item['seed'],active_streams=active_streams);accepted.append(item['run_id']);write_json(directory/'progress.json',dict(accepted=accepted,total=len(runs)))
 from .challenge_model import train
 metrics=train(directory/'plan.json',ROOT,demo.model_path.parent);write_json(directory/'finished.json',dict(accepted_runs=accepted,metrics=metrics));return dict(suite_id=suite_id,metrics=metrics)

@exclusive_suite
def comparison(demo,suite_id,duration=30,seeds=(101,202,303),active_streams=(1,2,3)):
 identifier(suite_id);demo.cancel_requested.clear();directory=ROOT/'results/challenge-comparisons'/suite_id;model_hash=__import__('lab.common',fromlist=['file_hash']).file_hash(demo.model_path)
 if (directory/'plan.json').exists():
  plan=json.loads((directory/'plan.json').read_text())
  if plan['duration_s']!=duration or plan['active_streams']!=list(active_streams) or plan['model_sha256']!=model_hash:raise ValueError('Resume must keep topology, duration and frozen model unchanged')
 else:
  directory.mkdir(parents=True,exist_ok=False);runs=[];policies=('fixed','reactive','ml')
  for scenario,workload in [('capacity_drop','waves'),('busy_link','bursts')]:
   for k,seed in enumerate(seeds):
    for policy in policies[k%3:]+policies[:k%3]:runs.append(dict(run_id=suite_id+'_'+str(len(runs)+1),logical_id=suite_id+'_'+str(len(runs)+1),scenario=scenario,workload=workload,seed=seed,policy=policy))
  plan=dict(schema_version=1,fixture=False,root=str(ROOT),created_utc=utc(),duration_s=duration,runs=runs,order='Cyclic policy order balanced over3 paired seeds; scenarios run in listed order',active_streams=list(active_streams),source_adaptation='Identical quality/fps feedback algorithm in every policy',model_sha256=model_hash)
  write_json(directory/'plan-original.json',plan);write_json(directory/'plan.json',plan)
 try:
  for n,item in enumerate(plan['runs'],1):
   if demo.cancel_requested.is_set():break
   with demo.lock:demo.suite_progress=dict(suite_id=suite_id,run_number=n,total_runs=len(plan['runs']))
   existing=ROOT/'results/challenge'/item['run_id']
   if existing.exists():
    accepted=(existing/'run.json').exists() and json.loads((existing/'run.json').read_text())['complete']
    if accepted:
     cfg=json.loads((existing/'config.json').read_text())
     if any(cfg[k]!=item[k] for k in ('policy','scenario','workload','seed')) or cfg.get('active_streams',[1,2,3])!=list(active_streams) or cfg['duration_s']!=duration:raise ValueError('Accepted run does not match immutable plan')
     continue
    item.setdefault('excluded_attempts',[]).append(item['run_id']);base=item.get('logical_id',item['run_id']);attempt=2
    while (ROOT/'results/challenge'/(base+'_retry'+str(attempt))).exists():attempt+=1
    item['run_id']=base+'_retry'+str(attempt);write_json(directory/'plan.json',plan)
   try:demo.run(item['run_id'],duration,item['policy'],item['scenario'],item['workload'],item['seed'],active_streams=active_streams)
   finally:comparison_report(plan,directory)
 finally:
  result=comparison_report(plan,directory)
  with demo.lock:demo.suite_progress=None;demo.state['message']='Comparison complete' if result['complete'] else 'Comparison stopped or incomplete; accepted evidence retained';demo.state['comparison']=dict(suite_id=suite_id,complete=result['complete'],report_url='/challenge/comparison/'+suite_id+'/report.html')
 return result

def main():
 p=argparse.ArgumentParser();p.add_argument('--key',required=True);p.add_argument('--mode',choices=('acceptance','collect','compare','recovery'),required=True);p.add_argument('--id',required=True);p.add_argument('--duration',type=int,default=30);p.add_argument('--active-streams',nargs='+',type=int,default=[1,2,3]);p.add_argument('--model-path');a=p.parse_args();password=getpass.getpass('Controller sudo password (memory only): ');demo=ChallengeDemo(a.key,password)
 if a.model_path:
  demo.model_path=Path(a.model_path)
  if demo.model_path.name!='model.json':raise ValueError('Use a path ending in model.json')
 if a.mode=='collect':result=collection(demo,a.id,a.duration,active_streams=a.active_streams)
 elif a.mode=='compare':result=comparison(demo,a.id,a.duration,active_streams=a.active_streams)
 else:result=demo.run(a.id,a.duration,'reactive','recovery' if a.mode=='recovery' else 'busy_link','bursts',7,active_streams=a.active_streams)
 print(json.dumps(result),flush=True)
if __name__=='__main__':main()
