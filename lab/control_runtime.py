"""Bounded controller session: real RTT collector, HTB actuation and raw telemetry."""
import argparse
import json
import signal
import subprocess
import threading
import time
from pathlib import Path
from .common import identifier,utc,write_json,bandwidth_budgets
from .receiver import serve
from .controller import monitor
from . import shaper

def main():
    p=argparse.ArgumentParser();p.add_argument('--run-id',required=True);p.add_argument('--devices',nargs='+',required=True)
    p.add_argument('--sources',nargs='+',required=True);p.add_argument('--root',required=True);p.add_argument('--duration',type=float,default=60)
    p.add_argument('--policy',choices=['fixed','reactive','ml'],default='reactive');p.add_argument('--model');p.add_argument('--threshold-ms',type=float,default=150);p.add_argument('--apply',action='store_true');a=p.parse_args()
    identifier(a.run_id)
    if not 0<a.duration<=3600:raise ValueError('Controller duration must be bounded')
    if not 0<a.threshold_ms<=60000:raise ValueError('Invalid controller threshold')
    if a.policy=='ml':
        from .ml import Predictor
        Predictor(a.model)
    root=Path(a.root);directory=root/a.run_id;directory.mkdir(parents=True,exist_ok=False)
    state_path=Path('/var/lib/nextgen-lab/shaper.json');stop=threading.Event();errors=[];applied=False
    state=dict(run_id=a.run_id,schema_version=1,fixture=False,utc=utc(),policy=a.policy,threshold_ms=a.threshold_ms,devices=a.devices,sources=a.sources,apply_requested=a.apply,complete=False)
    if a.model:
        from .common import file_hash
        state['model_sha256']=file_hash(a.model)
    write_json(directory/'controller_manifest.json',state)
    def stopped(*_):stop.set()
    signal.signal(signal.SIGTERM,stopped);signal.signal(signal.SIGINT,stopped)
    def protected(function):
        def call():
            try:function()
            except Exception as exc:errors.append(f'{type(exc).__name__}: {exc}');stop.set()
        return call
    def apply_decision(decision):shaper.update('eth0',decision['budgets_mbps'],state_path,allow_router=True)
    threads=[]
    try:
        if a.apply:
            shaper.apply('eth0',bandwidth_budgets(),state_path,allow_router=True);applied=True
        receiver=threading.Thread(target=protected(lambda:serve('10.77.10.1',dict(command=15005,sensor=15006,rtt_report=5010),root,a.sources,ready=directory/'ready.json',stop_event=stop)))
        policy=threading.Thread(target=protected(lambda:monitor(root,a.run_id,a.devices,directory/'decisions.jsonl',stop,apply_callback=apply_decision if a.apply else None,policy_mode=a.policy,threshold_ms=a.threshold_ms,model_path=a.model)))
        for thread in (receiver,policy):thread.start();threads.append(thread)
        deadline=time.monotonic()+a.duration
        previous={};previous_ns=None
        with (directory/'telemetry.jsonl').open('x') as output:
            while not stop.is_set() and time.monotonic()<deadline:
                if Path('stop-'+a.run_id).exists():deadline=min(deadline,time.monotonic()+3)
                query_started=time.monotonic_ns()
                classes=json.loads(subprocess.check_output([shaper.TC,'-j','-s','class','show','dev','eth0'],text=True))
                qdiscs=json.loads(subprocess.check_output([shaper.TC,'-j','-s','qdisc','show','dev','eth0'],text=True))
                now=time.monotonic_ns()
                byte_counts={c['handle']:c.get('stats',{}).get('bytes',0) for c in classes if c.get('class')=='htb'}
                rates={k:(v-previous[k])*8e3/(now-previous_ns) for k,v in byte_counts.items() if previous_ns and k in previous and v>=previous[k]}
                output.write(json.dumps(dict(schema_version=1,fixture=False,run_id=a.run_id,query_started_mono_ns=query_started,sample_mono_ns=now,utc=utc(),classes=classes,qdiscs=qdiscs,class_rates_mbps=rates))+'\n');output.flush()
                previous=byte_counts;previous_ns=now;stop.wait(.2)
    except Exception as exc:errors.append(f'{type(exc).__name__}: {exc}')
    finally:
        stop.set()
        for thread in threads:thread.join(5)
        if applied:
            try:shaper.cleanup('eth0',state_path,allow_router=True)
            except Exception as exc:errors.append('cleanup: '+str(exc))
        state.update(finished_utc=utc(),complete=not errors,errors=errors,shaping_removed=applied and not state_path.exists())
        write_json(directory/'controller_manifest.json',state)
        Path('stop-'+a.run_id).unlink(missing_ok=True)
    print(json.dumps(state),flush=True)
    if errors:raise SystemExit(1)
if __name__=='__main__':main()
