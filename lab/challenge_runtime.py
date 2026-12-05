"""Bounded root experiment: scripted parent capacity, equal-priority video classes."""
import argparse,json,signal,subprocess,time
from pathlib import Path
from . import shaper
from .common import identifier,write_json,utc
from .challenge_contract import SCENARIOS,capacity,shares

def budgets(values):return dict(zip(('command','sensor','bulk','default'),list(values)+[1.]))
def main():
 p=argparse.ArgumentParser();p.add_argument('--run-id',required=True);p.add_argument('--duration',type=int,required=True);p.add_argument('--scenario',choices=tuple(SCENARIOS),required=True);a=p.parse_args();identifier(a.run_id)
 if not 20<=a.duration<=60:raise ValueError('Bounded experiment required')
 directory=Path('results/challenge-controller')/a.run_id;directory.mkdir(parents=True,exist_ok=False);ownership=Path('/var/lib/nextgen-lab/shaper.json');stop=False;applied=False;errors=[];cap=10.;current=budgets([3.,3.,3.]);started=None
 manifest=dict(run_id=a.run_id,schema_version=1,fixture=False,challenge=True,scenario=a.scenario,duration_s=a.duration,complete=False,created_utc=utc())
 write_json(directory/'controller_manifest.json',manifest)
 def end(*_):
  nonlocal stop
  stop=True
 signal.signal(signal.SIGTERM,end);signal.signal(signal.SIGINT,end)
 try:
  shaper.apply('eth0',current,ownership,allow_router=True,classifiers=[('17',5005,10),('17',5006,20),('17',5010,30)],cap=10,equal_video_priority=True);applied=True;write_json(directory/'ready.json',dict(ready=True));wait_until=time.monotonic()+35;last_seq=-1;last_fresh=time.monotonic();previous={};previous_ns=None
  with (directory/'telemetry.jsonl').open('x') as telemetry,(directory/'decisions.jsonl').open('x') as decisions:
   while not stop:
    now=time.monotonic()
    if Path('challenge-'+a.run_id+'-stop').exists():break
    if started is None and Path('challenge-'+a.run_id+'-start').exists():started=now;manifest['start_mono_ns']=time.monotonic_ns();last_fresh=now
    if started is None and now>wait_until:raise TimeoutError('Start barrier timeout')
    elapsed=now-started if started else None
    if elapsed is not None and elapsed>a.duration+20:break
    wanted_cap=capacity(a.scenario,elapsed,a.duration) if started else 10.
    reason=None
    if wanted_cap!=cap:
     cap=wanted_cap;current=budgets(shares([1,1,1],cap));shaper.update('eth0',current,ownership,allow_router=True,cap=cap,equal_video_priority=True);reason='capacity_stage_equal_reset'
    request=Path('challenge-'+a.run_id+'-request.json')
    if request.exists():
     try:
      r=json.loads(request.read_text());candidate=r['budgets_mbps'];seq=r['request_seq'];shaper.plan('eth0',candidate,cap=cap)
      if r['run_id']!=a.run_id or r['capacity_mbps']!=cap or candidate['default']!=1 or min(candidate[k] for k in ('command','sensor','bulk'))<.4 or type(seq) is not int or seq<0:raise ValueError('Invalid request')
      if seq>last_seq:
       last_seq=seq;last_fresh=now
       if candidate!=current:shaper.update('eth0',candidate,ownership,allow_router=True,cap=cap,equal_video_priority=True);current=candidate;reason='fresh_'+r['policy']
     except (ValueError,KeyError,TypeError,json.JSONDecodeError):pass
    if now-last_fresh>2.5:
     safe=budgets(shares([1,1,1],cap))
     if safe!=current:shaper.update('eth0',safe,ownership,allow_router=True,cap=cap,equal_video_priority=True);current=safe;reason='safe_equal_stale_request'
    if reason:decisions.write(json.dumps(dict(decision_mono_ns=time.monotonic_ns(),elapsed_s=elapsed,capacity_mbps=cap,budgets_mbps=current,reason=reason))+'\n');decisions.flush()
    classes=json.loads(subprocess.check_output([shaper.TC,'-j','-s','class','show','dev','eth0'],text=True));stamp=time.monotonic_ns();counts={c['handle']:c.get('stats',{}).get('bytes',0) for c in classes if c.get('class')=='htb'};rates={k:(v-previous[k])*8e3/(stamp-previous_ns) for k,v in counts.items() if previous_ns and k in previous and v>=previous[k]}
    telemetry.write(json.dumps(dict(run_id=a.run_id,sample_mono_ns=stamp,elapsed_s=elapsed,capacity_mbps=cap,budgets_mbps=current,classes=classes,class_rates_mbps=rates,request_age_s=now-last_fresh))+'\n');telemetry.flush();previous=counts;previous_ns=stamp;time.sleep(.2)
 except Exception as exc:errors.append(str(exc))
 finally:
  if applied:
   try:shaper.cleanup('eth0',ownership,allow_router=True)
   except Exception as exc:errors.append('cleanup: '+str(exc))
  for name in ('start','stop','request.json'):Path('challenge-'+a.run_id+'-'+name).unlink(missing_ok=True)
  manifest.update(complete=not errors,errors=errors,finished_utc=utc(),shaping_removed=applied and not ownership.exists());write_json(directory/'controller_manifest.json',manifest)
 print(json.dumps(manifest),flush=True)
 if errors:raise SystemExit(1)
if __name__=='__main__':main()
