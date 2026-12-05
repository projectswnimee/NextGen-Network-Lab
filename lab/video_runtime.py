"""Root-only bounded video HTB session; requests cannot exceed cap/floors."""
import argparse
import json
import signal
import subprocess
import time
from pathlib import Path
from . import shaper
from .common import identifier,write_json,utc

def main():
    p=argparse.ArgumentParser();p.add_argument('--run-id',required=True);p.add_argument('--duration',type=int,required=True);a=p.parse_args();identifier(a.run_id)
    if not 10<=a.duration<=180:raise ValueError('Bounded session required')
    directory=Path('results/controller')/a.run_id;directory.mkdir(parents=True,exist_ok=False);ownership=Path('/var/lib/nextgen-lab/shaper.json');stop=False;applied=False;errors=[]
    manifest=dict(run_id=a.run_id,schema_version=1,fixture=False,video=True,policy='video',utc=utc(),complete=False)
    write_json(directory/'controller_manifest.json',manifest)
    def finish(*_):
        nonlocal stop
        stop=True
    signal.signal(signal.SIGTERM,finish);signal.signal(signal.SIGINT,finish)
    current=dict(command=3,sensor=3,bulk=3,default=1)
    try:
        shaper.apply('eth0',current,ownership,allow_router=True,classifiers=[('17',5005,10),('17',5006,20),('17',5010,30)]);applied=True
        write_json(directory/'ready.json',dict(ready=True))
        end=time.monotonic()+a.duration;previous={};previous_ns=None;last_request_seq=-1;last_request_time=time.monotonic()
        with (directory/'telemetry.jsonl').open('x') as log,(directory/'decisions.jsonl').open('x') as decisions:
            while not stop and time.monotonic()<end:
                if Path('stop-'+a.run_id).exists():break
                request=Path('budget-'+a.run_id+'.json')
                if request.exists():
                    try:
                        update=json.loads(request.read_text());budgets=update['budgets_mbps'];shaper.plan('eth0',budgets)
                        if update['run_id']!=a.run_id or budgets['default']!=1 or any(budgets[k]<.5 for k in ('command','sensor','bulk')):raise ValueError('Invalid video budget request')
                        request_seq=update['request_seq']
                        if type(request_seq) is not int or request_seq<0:raise ValueError('Invalid request sequence')
                        if request_seq>last_request_seq:last_request_seq=request_seq;last_request_time=time.monotonic()
                        if budgets!=current and time.monotonic()-last_request_time<=2.5:
                            shaper.update('eth0',budgets,ownership,allow_router=True);current=budgets
                            decisions.write(json.dumps(dict(run_id=a.run_id,decision_mono_ns=time.monotonic_ns(),budgets_mbps=current,applied=True,policy=update['policy']))+'\n');decisions.flush()
                    except (ValueError,KeyError,json.JSONDecodeError):pass
                if time.monotonic()-last_request_time>2.5 and current!=dict(command=3,sensor=3,bulk=3,default=1):
                    current=dict(command=3,sensor=3,bulk=3,default=1);shaper.update('eth0',current,ownership,allow_router=True)
                    decisions.write(json.dumps(dict(run_id=a.run_id,decision_mono_ns=time.monotonic_ns(),budgets_mbps=current,applied=True,policy='safe_fixed_stale_request'))+'\n');decisions.flush()
                classes=json.loads(subprocess.check_output([shaper.TC,'-j','-s','class','show','dev','eth0'],text=True));now=time.monotonic_ns()
                counts={c['handle']:c.get('stats',{}).get('bytes',0) for c in classes if c.get('class')=='htb'}
                rates={k:(v-previous[k])*8e3/(now-previous_ns) for k,v in counts.items() if previous_ns and k in previous and v>=previous[k]}
                log.write(json.dumps(dict(run_id=a.run_id,sample_mono_ns=now,classes=classes,class_rates_mbps=rates,budgets_mbps=current))+'\n');log.flush();previous=counts;previous_ns=now;time.sleep(.5)
    except Exception as exc:errors.append(str(exc))
    finally:
        if applied:
            try:shaper.cleanup('eth0',ownership,allow_router=True)
            except Exception as exc:errors.append('cleanup: '+str(exc))
        for path in (Path('stop-'+a.run_id),Path('budget-'+a.run_id+'.json')):path.unlink(missing_ok=True)
        manifest.update(complete=not errors,errors=errors,finished_utc=utc(),shaping_removed=applied and not ownership.exists());write_json(directory/'controller_manifest.json',manifest)
    print(json.dumps(manifest),flush=True)
    if errors:raise SystemExit(1)

if __name__=='__main__':main()
