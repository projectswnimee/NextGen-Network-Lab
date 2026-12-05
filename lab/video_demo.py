"""Deploy real stored-video streams and collect bounded, reconciled evidence."""
import concurrent.futures
import hashlib
import json
import math
import shlex
import subprocess
import threading
import time
import uuid
import zipfile
from pathlib import Path
from .common import write_json,utc,file_hash
from .pilot import ROOT
from . import health
from .video_receiver import VideoReceiver

HOSTS={1:'10.77.10.110',2:'10.77.10.124',3:'10.77.10.142'}
def smooth_budgets(old,wanted,step=.25):
    # Project onto sum=9 with a bounded change and .5 Mbit/s minimum per video.
    lo=[max(.5,x-step) for x in old];hi=[x+step for x in old];left=-20;right=20
    for _ in range(60):
        shift=(left+right)/2;values=[max(l,min(h,w+shift)) for l,h,w in zip(lo,hi,wanted)]
        if sum(values)>9:right=shift
        else:left=shift
    values=[round(x,6) for x in values];values[-1]=round(9-values[0]-values[1],6)
    return values

class VideoDemo:
    def __init__(self,key,password,assets=None):
        self.key=key;self.password=password;self.assets=Path(assets or ROOT/'media/video-v2');self.lock=threading.RLock();self.rx=None;self.state=dict(active=False,phase='idle',message='Ready for a video run',history=[])
    def ssh(self,ip,command,timeout=20):
        return subprocess.run(['ssh.exe','-T','-i',self.key,'-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','-o','ServerAliveInterval=5','-o','ServerAliveCountMax=3','nextgen@'+ip,command],stdin=subprocess.DEVNULL,capture_output=True,text=True,check=True,timeout=timeout).stdout
    def scp(self,source,destination):
        subprocess.run(['scp.exe','-i',self.key,'-o','BatchMode=yes','-o','StrictHostKeyChecking=yes',str(source),destination],check=True,capture_output=True,timeout=120)
    def deploy(self):
        manifest_hash=file_hash(self.assets/'manifest.json')
        package=ROOT/'results/video-source.zip';package.parent.mkdir(exist_ok=True)
        with zipfile.ZipFile(package,'w',zipfile.ZIP_DEFLATED) as z:
            for p in (ROOT/'lab').glob('*.py'):z.write(p,'lab/'+p.name)
        for i,ip in {**HOSTS,4:'10.77.20.1'}.items():
            self.scp(package,'nextgen@'+ip+':nextgen-lab-v1/video-source.zip');self.ssh(ip,'cd ~/nextgen-lab-v1 && python3 -m zipfile -e video-source.zip .')
            if i==4:continue
            found=self.ssh(ip,'cd ~/nextgen-lab-v1 && test -f video-assets/v2/manifest.json && sha256sum video-assets/v2/manifest.json || true').split()
            if not found or found[0]!=manifest_hash:
                archive=ROOT/'results'/('video-assets-'+str(i)+'.zip')
                with zipfile.ZipFile(archive,'w',zipfile.ZIP_STORED) as z:
                    z.write(self.assets/'manifest.json','video-assets/v2/manifest.json')
                    for p in (self.assets/str(i)).iterdir():z.write(p,'video-assets/v2/'+str(i)+'/'+p.name)
                self.scp(archive,'nextgen@'+ip+':nextgen-lab-v1/video-assets.zip');self.ssh(ip,'cd ~/nextgen-lab-v1 && python3 -m zipfile -e video-assets.zip .')
            verify="import json,hashlib;from pathlib import Path;p=Path('video-assets/v2');m=json.loads((p/'manifest.json').read_text());s=m['streams']["+str(i-1)+"];assert all(hashlib.sha256((p/str("+str(i)+")/f['path']).read_bytes()).hexdigest()==f['sha256'] for f in s['frames']);assert hashlib.sha256((p/str("+str(i)+")/'reference.mp4').read_bytes()).hexdigest()==s['mp4_sha256'];print('ASSETS_VERIFIED')"
            self.ssh(ip,'cd ~/nextgen-lab-v1 && python3 -c '+shlex.quote(verify))
    def status(self):
        with self.lock:result=dict(self.state);rx=self.rx
        if rx:result['receiver']=rx.status()
        result['assets_available']=(self.assets/'manifest.json').exists()
        result['video_model_available']=(ROOT/'results/video-model/model.json').exists()
        return result
    def run(self,run_id,duration=30,policy='adaptive',seed=1):
        if policy not in ('fixed','adaptive','ml') or not 10<=duration<=60:raise ValueError('Invalid video settings')
        directory=ROOT/'results/video'/run_id;directory.mkdir(parents=True,exist_ok=False);controller_dir=ROOT/'results/controller'/run_id;controller_dir.mkdir(parents=True,exist_ok=False)
        with self.lock:self.rx=None;self.state=dict(active=True,phase='preparing',run_id=run_id,policy=policy,message='Verifying and loading stored videos onto the Pis',history=[])
        token=uuid.uuid4().bytes[:8];stop=threading.Event();process=None;rx=None;health_thread=None;health_started=False;errors=[];source_results={};telemetry=None;final=None
        health_hosts=['10.77.20.1']+list(HOSTS.values())
        pre=health.sweep(health_hosts,self.key);write_json(directory/'preflight.json',dict(samples=pre,**health.assess(pre,health_hosts)))
        if not health.assess(pre,health_hosts)['accepted']:
            with self.lock:self.state.update(active=False,phase='failed',message='Power/SSH preflight failed; no video traffic started')
            raise RuntimeError('Power/SSH preflight failed')
        write_json(directory/'config.json',dict(run_id=run_id,fixture=False,transport='Experimental fragmented JPEG over UDP',duration_s=duration,policy=policy,seed=seed,source_asset_hash=file_hash(self.assets/'manifest.json'),capacity_mbps=10,management_floor_mbps=1,source_target_max_mbps_per_stream=2.75,dashboard_polling=True))
        try:
            self.deploy();rx=VideoReceiver(self.assets,token,HOSTS,directory/'receiver');self.rx=rx;rx.thread.start();rx.ready.wait(5)
            if rx.error or not rx.ready.is_set():raise RuntimeError(rx.error or 'Video receiver not ready')
            args=['sudo','-S','-p','VIDEO_SUDO: ','systemd-run','--quiet','--collect','--wait','--pipe','--unit','nextgen-'+run_id.lower(),'--property','RuntimeMaxSec='+str(duration+90),'--working-directory=/home/nextgen/nextgen-lab-v1','/usr/bin/python3','-m','lab.video_runtime','--run-id',run_id,'--duration',str(duration+75)]
            log=(controller_dir/'launch.log').open('x');process=subprocess.Popen(['ssh.exe','-T','-i',self.key,'-o','BatchMode=yes','-o','ConnectTimeout=5','nextgen@10.77.20.1',shlex.join(args)],stdin=subprocess.PIPE,stdout=log,stderr=subprocess.STDOUT,text=True)
            process.stdin.write(self.password+'\n');process.stdin.flush();process.stdin.close()
            for _ in range(20):
                if self.ssh('10.77.20.1','test -f ~/nextgen-lab-v1/results/controller/'+run_id+'/ready.json && echo yes || true').strip()=='yes':break
                if process.poll() is not None:raise RuntimeError('Video controller failed; inspect launch.log')
                time.sleep(.2)
            else:raise RuntimeError('Video controller not ready')
            health_thread=threading.Thread(target=health.watch,args=(health_hosts,self.key,directory/'health.jsonl',stop),daemon=True);health_thread.start();health_started=True
            with self.lock:self.state.update(phase='streaming',message='Three real stored-video streams are being transmitted')
            pool=concurrent.futures.ThreadPoolExecutor(max_workers=3)
            def send(i):
                cmd=['python3','-m','lab.video_sender','--run-id',run_id,'--token',token.hex(),'--stream',str(i),'--duration',str(duration),'--assets','video-assets/v2','--seed',str(seed)]
                return self.ssh(HOSTS[i],'cd ~/nextgen-lab-v1 && '+shlex.join(cmd),timeout=duration+40)
            futures={i:pool.submit(send,i) for i in HOSTS};old=[3.,3.,3.];samples={i:[] for i in HOSTS};previous={};tick=0
            model=None
            if policy=='ml':
                from .video_model import DemandModel
                model=DemandModel(ROOT/'results/video-model/model.json')
            with (directory/'allocation-history.jsonl').open('x') as history:
                while not all(f.done() for f in futures.values()):
                    now=time.monotonic();cutoff_ns=time.monotonic_ns();status=rx.status();rates=[];predictions=[];feature_vectors=[]
                    for row in status['streams']:
                        i=row['stream_id'];r=row['source_report'];prior=previous.get(i)
                        if r and (not prior or r['report_seq']>prior['report_seq']):
                            if prior and r['elapsed_s']>prior['elapsed_s']:
                                rate=(r['estimated_wire_bytes']-prior['estimated_wire_bytes'])*8e-6/(r['elapsed_s']-prior['elapsed_s']);samples[i].append(rate)
                            previous[i]=r
                        rate=samples[i][-1] if samples[i] else None;rates.append(rate);recent=row['demand_features'] or []
                        feature_vectors.append(recent if len(recent)==3 else None)
                        pred=model.predict(recent) if model and len(recent)==3 else (rate if len(recent)<2 else max(0,rate+.5*(recent[-1]-recent[-2])))
                        predictions.append(pred)
                    fresh=all(row['source_report_age_s'] is not None and row['source_report_age_s']<2 for row in status['streams']) and all(x is not None for x in predictions)
                    target=[3.,3.,3.]
                    if policy!='fixed' and fresh and sum(predictions)>0:
                        target=[.5+7.5*x/sum(predictions) for x in predictions]
                    old=smooth_budgets(old,target);budgets=dict(zip(('command','sensor','bulk'),old));budgets['default']=1
                    update=dict(run_id=run_id,request_seq=tick,budgets_mbps=budgets,policy=policy if fresh else 'safe_fixed_target');tick+=1
                    code="import json,os;from pathlib import Path;p=Path("+repr('budget-'+run_id+'.json')+");t=p.with_suffix('.tmp');t.write_text("+repr(json.dumps(update))+");os.replace(t,p)"
                    self.ssh('10.77.20.1','cd ~/nextgen-lab-v1 && python3 -c '+shlex.quote(code))
                    telemetry_code="import json;from pathlib import Path;p=Path("+repr('results/controller/'+run_id+'/telemetry.jsonl')+");print(p.read_text().splitlines()[-1] if p.exists() else '{}')"
                    telemetry=json.loads(self.ssh('10.77.20.1','cd ~/nextgen-lab-v1 && python3 -c '+shlex.quote(telemetry_code)))
                    record=dict(elapsed_s=status['elapsed_s'],feature_cutoff_mono_ns=cutoff_ns,forecast_features=feature_vectors,observed_mono_ns=time.monotonic_ns(),offered_mbps=rates,received_mbps=[r['received_mbps'] for r in status['streams']],forecast_mbps=predictions,forecast_type='trained video-demand RF' if model else 'trend baseline (not ML)',requested_floors_mbps=old,telemetry=telemetry,fresh_inputs=fresh)
                    history.write(json.dumps(record)+'\n');history.flush()
                    with self.lock:self.state['history']=(self.state['history']+[record])[-120:];self.state['telemetry']=telemetry
                    time.sleep(max(0,1-(time.monotonic()-now)))
                for i,f in futures.items():source_results[i]=json.loads(f.result().strip().splitlines()[-1])
                pool.shutdown()
            with self.lock:self.state.update(phase='collecting',message='Collecting sender evidence and reconciling packet/frame delivery')
            time.sleep(2)
            for i,ip in HOSTS.items():
                dest=directory/('sender-'+str(i));dest.mkdir();self.scp('nextgen@'+ip+':nextgen-lab-v1/results/video/'+run_id+'/sender.json',str(dest/'sender.json'));self.scp('nextgen@'+ip+':nextgen-lab-v1/results/video/'+run_id+'/sent.jsonl',str(dest/'sent.jsonl'))
                actual=json.loads((dest/'sender.json').read_text())
                if actual!=source_results[i] or not actual['complete']:raise ValueError('Sender evidence mismatch')
            final=rx.finish(source_results);write_json(directory/'summary.json',final)
        except Exception as exc:errors.append(str(exc));raise
        finally:
            if 'pool' in locals():pool.shutdown(wait=True)
            if rx and rx.thread.is_alive():rx.stop.set();rx.thread.join(5)
            if process:
                try:self.ssh('10.77.20.1','touch ~/nextgen-lab-v1/stop-'+run_id);process.wait(timeout=duration+100)
                except Exception as exc:errors.append('controller: '+str(exc))
                log.close()
                try:self.scp('nextgen@10.77.20.1:nextgen-lab-v1/results/controller/'+run_id+'/controller_manifest.json',str(controller_dir/'controller_manifest.json'));self.scp('nextgen@10.77.20.1:nextgen-lab-v1/results/controller/'+run_id+'/telemetry.jsonl',str(controller_dir/'telemetry.jsonl'));self.scp('nextgen@10.77.20.1:nextgen-lab-v1/results/controller/'+run_id+'/decisions.jsonl',str(controller_dir/'decisions.jsonl'))
                except Exception as exc:errors.append('collection: '+str(exc))
            stop.set()
            if health_started:health_thread.join(15)
            health_rows=[json.loads(x) for x in (directory/'health.jsonl').read_text().splitlines()] if (directory/'health.jsonl').exists() else []
            health_result=health.assess(health_rows,health_hosts);write_json(directory/'health-validation.json',health_result)
            ctrl=json.loads((controller_dir/'controller_manifest.json').read_text()) if (controller_dir/'controller_manifest.json').exists() else {}
            complete=bool(final and not errors and health_result['accepted'] and ctrl.get('complete') and ctrl.get('shaping_removed') and (not process or process.returncode==0))
            write_json(directory/'run.json',dict(run_id=run_id,complete=complete,errors=errors,health_ok=health_result['accepted'],controller=ctrl,finished_utc=utc()))
            with self.lock:self.state.update(active=False,phase='complete' if complete else 'failed',message='Video run complete; raw sender/receiver counts reconciled' if complete else 'Run failed; inspect saved evidence',final=final)
        if not complete:raise RuntimeError('Video run validation failed: '+str(errors))
        return dict(run_id=run_id,complete=True,summary=final)
