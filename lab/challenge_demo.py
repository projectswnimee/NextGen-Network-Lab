"""Windows hardware orchestration for repeatable Network Challenge experiments."""
import concurrent.futures,json,shlex,subprocess,threading,time,uuid,zipfile
from pathlib import Path
from .video_demo import VideoDemo,HOSTS
from .pilot import ROOT
from .common import write_json,utc,file_hash,identifier
from . import health
from .challenge_contract import validate,SCENARIOS,shares,smooth,faults
from .challenge_receiver import ChallengeReceiver
from .video_model import DemandModel
from .experiment_lease import exclusive_run

class ChallengeDemo(VideoDemo):
 def __init__(self,key,password):
  super().__init__(key,password,ROOT/'media/challenge-v1');self.cancel_requested=threading.Event();self.model_path=ROOT/'results/challenge-model/model.json';self.state=dict(active=False,phase='idle',message='Ready for Network Challenge',history=[])
 def status(self):
  with self.lock:result=dict(self.state);rx=self.rx
  if rx:result['receiver']=rx.status()
  result['suite_progress']=getattr(self,'suite_progress',None)
  result['recent_reports']=[]
  for folder in sorted((ROOT/'results/challenge').glob('*'),key=lambda p:p.stat().st_mtime,reverse=True):
   if (folder/'report.html').exists() and (folder/'run.json').exists():
    accepted=json.loads((folder/'run.json').read_text())['complete'];result['recent_reports'].append(dict(run_id=folder.name,accepted=accepted,url='/challenge/report/'+folder.name+'/report.html'))
   if len(result['recent_reports'])>=5:break
  result['recent_comparisons']=[]
  for folder in sorted((ROOT/'results/challenge-comparisons').glob('*'),key=lambda p:p.stat().st_mtime,reverse=True):
   if (folder/'comparison.json').exists():
    record=json.loads((folder/'comparison.json').read_text());result['recent_comparisons'].append(dict(suite_id=folder.name,accepted_runs=record['accepted_runs'],planned_runs=record['planned_runs'],active_streams=record.get('active_streams'),url='/challenge/comparison/'+folder.name+'/report.html'))
   if len(result['recent_comparisons'])>=3:break
  result['report_available']=bool(result.get('run_id') and (ROOT/'results/challenge'/result['run_id']/'report.html').exists())
  evaluation=self.model_path.with_name('evaluation.json')
  result['model_evaluation']=json.loads(evaluation.read_text())['metrics'] if evaluation.exists() else None
  result.update(assets_available=(self.assets/'manifest.json').exists(),challenge_model_available=self.model_path.exists(),scenarios=SCENARIOS)
  return result
 def deploy(self,directory):
  package=directory/'deployed-source.zip'
  with zipfile.ZipFile(package,'w',zipfile.ZIP_DEFLATED) as z:
   for p in (ROOT/'lab').glob('*.py'):z.write(p,'lab/'+p.name)
  source_hash=file_hash(package);asset_hash=file_hash(self.assets/'manifest.json');source_files={p.name:file_hash(p) for p in (ROOT/'lab').glob('*.py')}
  def prepare(item):
   i,ip=item
   check="import hashlib;from pathlib import Path;wanted="+repr(source_files)+";print('VERIFIED' if all((Path('lab')/name).is_file() and hashlib.sha256((Path('lab')/name).read_bytes()).hexdigest()==digest for name,digest in wanted.items()) else 'REFRESH')"
   found=self.ssh(ip,'cd ~/nextgen-lab-v1 && python3 -c '+shlex.quote(check)).strip()
   if found!='VERIFIED':
    self.scp(package,'nextgen@'+ip+':nextgen-lab-v1/challenge-source.zip');self.ssh(ip,'cd ~/nextgen-lab-v1 && python3 -m zipfile -e challenge-source.zip . && printf %s '+source_hash+' > .challenge-source-sha256')
   if i==4:return
   found=self.ssh(ip,'cd ~/nextgen-lab-v1 && test -f challenge-assets/v1/manifest.json && sha256sum challenge-assets/v1/manifest.json || true').split()
   if not found or found[0]!=asset_hash:
    archive=directory/('assets-'+str(i)+'.zip')
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_STORED) as z:
     z.write(self.assets/'manifest.json','challenge-assets/v1/manifest.json')
     for p in (self.assets/str(i)).iterdir():z.write(p,'challenge-assets/v1/'+str(i)+'/'+p.name)
    self.scp(archive,'nextgen@'+ip+':nextgen-lab-v1/challenge-assets.zip');self.ssh(ip,'cd ~/nextgen-lab-v1 && python3 -m zipfile -e challenge-assets.zip .')
   code="import json,hashlib;from pathlib import Path;p=Path('challenge-assets/v1');m=json.loads((p/'manifest.json').read_text());assert all(hashlib.sha256((p/str("+str(i)+")/v['path']).read_bytes()).hexdigest()==v['sha256'] for f in m['streams']["+str(i-1)+"]['frames'] for v in f['variants']);print('VERIFIED')"
   self.ssh(ip,'cd ~/nextgen-lab-v1 && python3 -c '+shlex.quote(code))
  with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:list(pool.map(prepare,list({**self.active_hosts,4:'10.77.20.1'}.items())))
  return dict(source_sha256=source_hash,assets_sha256=asset_hash)
 def command_file(self,run_id,name,value=None):
  base='challenge-'+run_id+'-'
  code="import json,os;from pathlib import Path;p=Path("+repr(base+name)+");"
  code+=("p.touch()" if value is None else "t=p.with_suffix('.tmp');t.write_text("+repr(json.dumps(value))+");os.replace(t,p)")
  self.ssh('10.77.20.1','cd ~/nextgen-lab-v1 && python3 -c '+shlex.quote(code))
 def telemetry(self,run_id):
  code="from pathlib import Path;p=Path("+repr('results/challenge-controller/'+run_id+'/telemetry.jsonl')+");print(p.read_text().splitlines()[-1] if p.exists() and p.stat().st_size else '{}')"
  return json.loads(self.ssh('10.77.20.1','cd ~/nextgen-lab-v1 && python3 -c '+shlex.quote(code)))
 @exclusive_run
 def run(self,run_id,duration=36,policy='reactive',scenario='capacity_drop',workload='waves',seed=1,active_streams=(1,2,3)):
  identifier(run_id);validate(duration,scenario,workload,policy,seed)
  if list(active_streams) not in ([1,2],[1,2,3]):raise ValueError('Choose all3 generators or healthy Pi1/Pi2 mode')
  self.active_hosts={i:HOSTS[i] for i in active_streams}
  if policy=='ml' and not self.model_path.exists():raise ValueError('Challenge model is not trained')
  model=DemandModel(self.model_path,expected_format='nextgen_challenge_demand_v1') if policy=='ml' else None
  directory=ROOT/'results/challenge'/run_id;directory.mkdir(parents=True,exist_ok=False);controller_dir=directory/'controller';controller_dir.mkdir()
  with self.lock:self.rx=None;self.state=dict(active=True,phase='preparing',run_id=run_id,policy=policy,scenario=scenario,workload=workload,duration_s=duration,message='Verifying selected hardware, source code and stored quality variants',active_streams=list(active_streams),history=[])
  hosts=['10.77.20.1']+list(self.active_hosts.values());token=uuid.uuid4().bytes[:8];stop=threading.Event();process=None;log=None;rx=None;watch=None;pool=None;futures={};errors=[];final=None;source_results={};root=None
  config=dict(schema_version=1,fixture=False,run_id=run_id,duration_s=duration,policy=policy,scenario=scenario,scenario_definition=SCENARIOS[scenario],workload=workload,seed=seed,model_sha256=file_hash(self.model_path) if model else None,active_streams=list(active_streams),excluded_sources=[i for i in HOSTS if i not in active_streams],all_policies_share_sender_adaptation=True,polling='Interactive dashboard/health polling may be present; browser data explicitly recorded when available')
  write_json(directory/'config.json',config)
  try:
   pre=health.sweep(hosts,self.key);assessed=health.assess(pre,hosts);write_json(directory/'preflight.json',dict(samples=pre,**assessed))
   identity={v:'nextgen-pi'+str(k) for k,v in {**HOSTS,4:'10.77.20.1'}.items()}
   if not assessed['accepted'] or any(r.get('device_id')!=identity[r['host']] for r in pre):raise RuntimeError('SSH identity or power preflight failed')
   config.update(self.deploy(directory));write_json(directory/'config.json',config)
   rx=ChallengeReceiver(self.assets,token,self.active_hosts,directory/'receiver',run_id,policy,duration);self.rx=rx;rx.thread.start();rx.ready.wait(5)
   if rx.error or not rx.ready.is_set():raise RuntimeError(rx.error or 'Receiver not ready')
   args=['sudo','-S','-p','CHALLENGE_SUDO: ','systemd-run','--quiet','--collect','--wait','--pipe','--unit','nextgen-'+run_id.lower(),'--property','RuntimeMaxSec='+str(duration+80),'--working-directory=/home/nextgen/nextgen-lab-v1','/usr/bin/python3','-m','lab.challenge_runtime','--run-id',run_id,'--duration',str(duration),'--scenario',scenario]
   log=(controller_dir/'launch.log').open('x');process=subprocess.Popen(['ssh.exe','-T','-i',self.key,'-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','nextgen@10.77.20.1',shlex.join(args)],stdin=subprocess.PIPE,stdout=log,stderr=subprocess.STDOUT,text=True);process.stdin.write(self.password+'\n');process.stdin.flush();process.stdin.close()
   root='~/nextgen-lab-v1/results/challenge-controller/'+run_id
   for _ in range(30):
    if self.ssh('10.77.20.1','test -f '+root+'/ready.json && echo ready || true').strip()=='ready':break
    if process.poll() is not None:raise RuntimeError('Controller failed during preparation')
    time.sleep(.1)
   else:raise RuntimeError('Controller ready timeout')
   watch=threading.Thread(target=health.watch,args=(hosts,self.key,directory/'health.jsonl',stop),daemon=True);watch.start()
   pool=concurrent.futures.ThreadPoolExecutor(max_workers=3)
   def send(i):
    args=['python3','-m','lab.challenge_sender','--run-id',run_id,'--token',token.hex(),'--stream',str(i),'--duration',str(duration),'--policy',policy,'--scenario',scenario,'--workload',workload,'--seed',str(seed)]
    return self.ssh(HOSTS[i],'cd ~/nextgen-lab-v1 && '+shlex.join(args),timeout=duration+50)
   futures={i:pool.submit(send,i) for i in self.active_hosts};until=time.monotonic()+20
   while not rx.hello_ready():
    if rx.error or time.monotonic()>until or any(f.done() for f in futures.values()):raise RuntimeError('Sender start barrier failed')
    time.sleep(.05)
   self.command_file(run_id,'start');rx.mark_start();old=[3.,3.,3.];seq=0
   with self.lock:self.state.update(phase='streaming',message='Live challenge: configured capacity and quality adaptation')
   with (directory/'allocations.jsonl').open('x') as history:
    while not all(f.done() for f in futures.values()):
     tick=time.monotonic();t=self.telemetry(run_id);status=rx.status();cutoff=time.monotonic_ns();elapsed=status['elapsed_s'];cap=t.get('capacity_mbps',10);pred=[None]*3;features=[None]*3;current=[None]*3;fresh=True
     for row in status['streams']:
      rates=row['demand_rates'];features[row['stream_id']-1]=list(rates) if len(rates)==3 else None;value=rates[-1] if rates else None;current[row['stream_id']-1]=value;x=model.predict(rates) if model and len(rates)==3 else value;pred[row['stream_id']-1]=x
      fresh=fresh and row['source_report_age_s'] is not None and row['source_report_age_s']<1.5 and value is not None
     target=shares([v or 0 for v in (pred if fresh and policy=='ml' else current)] if fresh and policy!='fixed' else [1 if i in self.active_hosts else 0 for i in (1,2,3)],cap);old=smooth(old,target,cap);budgets=dict(zip(('command','sensor','bulk'),old));budgets['default']=1.
     fault=faults(scenario,elapsed,duration);enabled=not fault['feedback_outage'];rx.controls(old,enabled)
     if enabled:self.command_file(run_id,'request.json',dict(run_id=run_id,request_seq=seq,capacity_mbps=cap,budgets_mbps=budgets,policy=policy));seq+=1
     record=dict(active_streams=list(self.active_hosts),elapsed_s=elapsed,feature_cutoff_mono_ns=cutoff,forecast_features=features,nominal_demand_mbps=current,forecast_mbps=pred if policy!='fixed' else [None,None,None],forecast_sources=['not participating' if i not in self.active_hosts else 'RF' if model and x is not None else 'persistence warm-up' for i,x in enumerate(features,1)] if policy!='fixed' else ['none']*3,forecast_type='challenge demand RF (persistence during warm-up)' if model else 'persistence (reactive)' if policy=='reactive' else 'no forecast (equal fixed allocation)',requested_floors_mbps=list(old),capacity_mbps=cap,telemetry=t,received_mbps=[next((r['received_mbps'] for r in status['streams'] if r['stream_id']==i),None) for i in (1,2,3)],emitted_mbps=[next((r['emitted_mbps'] for r in status['streams'] if r['stream_id']==i),None) for i in (1,2,3)],source_quality=[next((r['source_quality'] for r in status['streams'] if r['stream_id']==i),None) for i in (1,2,3)],delivered_quality_levels=[next((r['quality'] for r in status['streams'] if r['stream_id']==i),None) for i in (1,2,3)],fresh_inputs=fresh,planned_feedback_outage=not enabled)
     history.write(json.dumps(record)+'\n');history.flush()
     with self.lock:self.state['history']=(self.state['history']+[record])[-180:];self.state['telemetry']=t
     if rx.error:raise RuntimeError(rx.error)
     time.sleep(max(0,.8-(time.monotonic()-tick)))
   for i,f in futures.items():source_results[i]=json.loads(f.result().strip().splitlines()[-1])
   with self.lock:self.state.update(phase='collecting',message='Collecting sender evidence, browser observations and controller decisions')
   time.sleep(1)
   for i,ip in self.active_hosts.items():
    dest=directory/('sender-'+str(i));dest.mkdir()
    for name in ('sender.json','frames.jsonl'):self.scp('nextgen@'+ip+':nextgen-lab-v1/results/challenge/'+run_id+'/'+name,str(dest/name))
    actual=json.loads((dest/'sender.json').read_text())
    if actual!=source_results[i] or not actual['complete']:raise RuntimeError('Incomplete or conflicting sender evidence')
   final=rx.finish(source_results);write_json(directory/'summary.json',final)
  except Exception as exc:errors.append(str(exc))
  finally:
   if pool:pool.shutdown(wait=True)
   if final is None and futures:
    for i,ip in self.active_hosts.items():
     dest=directory/('sender-'+str(i));dest.mkdir(exist_ok=True)
     for name in ('sender.json','frames.jsonl'):
      try:self.scp('nextgen@'+ip+':nextgen-lab-v1/results/challenge/'+run_id+'/'+name,str(dest/name))
      except Exception:pass
   if rx and rx.thread.is_alive():rx.stop.set();rx.thread.join(5)
   if process:
    try:self.command_file(run_id,'stop')
    except Exception as exc:errors.append('controller stop request: '+str(exc))
    try:process.wait(timeout=duration+45)
    except Exception as exc:errors.append('controller wait: '+str(exc))
    if log:log.close()
    try:
     for name in ('controller_manifest.json','telemetry.jsonl','decisions.jsonl'):self.scp('nextgen@10.77.20.1:nextgen-lab-v1/results/challenge-controller/'+run_id+'/'+name,str(controller_dir/name))
    except Exception as exc:errors.append('controller collection: '+str(exc))
   stop.set()
   if watch:watch.join(15)
   rows=[json.loads(x) for x in (directory/'health.jsonl').read_text().splitlines()] if (directory/'health.jsonl').exists() else [];assessed=health.assess(rows,hosts);write_json(directory/'health-validation.json',assessed)
   controller=json.loads((controller_dir/'controller_manifest.json').read_text()) if (controller_dir/'controller_manifest.json').exists() else {}
   if not assessed['accepted']:errors.append('Health validation rejected: '+','.join(sorted({r['host']+':'+r['reason'] for r in assessed['issues']})))
   complete=bool(final and not errors and assessed['accepted'] and controller.get('complete') and controller.get('shaping_removed') and (not process or process.returncode==0))
   write_json(directory/'run.json',dict(run_id=run_id,complete=complete,errors=errors,health_ok=assessed['accepted'],controller=controller,finished_utc=utc()))
   with self.lock:self.state.update(active=False,phase='complete' if complete else 'failed',message='Challenge complete; actual counts reconciled and shaper removed' if complete else 'Challenge failed; original evidence retained',final=final)
  from .challenge_report import run_report,failure_report
  if final:run_report(directory)
  else:failure_report(directory)
  if not complete:raise RuntimeError('Challenge failed: '+str(errors))
  try:
   from .challenge_audit import audit
   audit(directory)
  except Exception as exc:
   result=json.loads((directory/'run.json').read_text());result['complete']=False;result['errors'].append('Evidence audit: '+str(exc));write_json(directory/'run.json',result)
   with self.lock:self.state.update(phase='failed',message='Evidence audit failed; attempt excluded')
   run_report(directory);raise
  return dict(run_id=run_id,complete=True,summary=final)
