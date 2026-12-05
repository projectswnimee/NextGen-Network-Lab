"""Bounded Pi replay with a real quality ladder, receiver feedback and local timeouts."""
import argparse,json,math,socket,time,hashlib
from pathlib import Path
from .common import write_json,utc,identifier,percentile95
from .challenge_contract import validate,demand_fps,faults
from .challenge_wire import PORTS,REPORT,HELLO,CONTROL,ACK,ACK_HEADER,fragments,message,unpack

def select_quality(wire_sizes,budget,fps):
 allowed=.86*budget*1e6/(8*max(1,fps))
 return max((q for q,size in enumerate(wire_sizes) if size<=allowed),default=0)

def main():
 p=argparse.ArgumentParser();p.add_argument('--run-id',required=True);p.add_argument('--token',required=True);p.add_argument('--stream',required=True,type=int,choices=(1,2,3));p.add_argument('--duration',type=int,default=36);p.add_argument('--policy',choices=('fixed','reactive','ml'),required=True);p.add_argument('--scenario',required=True);p.add_argument('--workload',required=True);p.add_argument('--seed',type=int,default=1);p.add_argument('--assets',default='challenge-assets/v1');p.add_argument('--receiver',default='10.77.20.2');a=p.parse_args();identifier(a.run_id);validate(a.duration,a.scenario,a.workload,a.policy,a.seed)
 token=bytes.fromhex(a.token)
 if len(token)!=8:raise ValueError('Bad token')
 root=Path(a.assets);meta=json.loads((root/'manifest.json').read_text());stream=meta['streams'][a.stream-1]
 images=[[ (root/str(a.stream)/v['path']).read_bytes() for v in f['variants']] for f in stream['frames']]
 out=Path('results/challenge')/a.run_id;out.mkdir(parents=True,exist_ok=False)
 sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);sock.bind(('0.0.0.0',0));sock.setblocking(False);peer=(a.receiver,PORTS[a.stream])
 start=None;last_control=None;control_seq=-1;budget=3.;loss=0.;q=3;last_upgrade=0;packets=0;seq=0;nominal_bytes=0;input_frames=0;sent_bytes=0;report_seq=0;index=0;fallback=False;pause=False;rtts=[];acked=set();stamps={};events=[];errors=[];skipped=0;levels={str(k):0 for k in range(4)}
 manifest=dict(schema_version=1,fixture=False,run_id=a.run_id,device_id=socket.gethostname(),stream_id=a.stream,policy=a.policy,scenario=a.scenario,workload=a.workload,seed=a.seed,assets_sha256=hashlib.sha256((root/'manifest.json').read_bytes()).hexdigest(),complete=False)
 def drain():
  nonlocal start,last_control,control_seq,budget,loss
  while True:
   try:raw,source=sock.recvfrom(4096)
   except BlockingIOError:return
   if source!=peer:continue
   try:
    if raw.startswith(CONTROL):
     value=unpack(raw,CONTROL,token,a.stream);n=value['seq'];b=value['budget_mbps'];l=value['gap_ratio']
     if type(n) is not int or n<=control_seq or type(b) not in (int,float) or not math.isfinite(b) or not .15<=b<=9 or type(l) not in (int,float) or not math.isfinite(l) or not 0<=l<=1 or value['policy']!=a.policy:continue
     control_seq=n;budget=b;loss=l;last_control=time.monotonic()
     if start is None and value.get('start') is True:start=last_control
    elif len(raw)==ACK_HEADER.size:
     magic,tok,s,n,stamp=ACK_HEADER.unpack(raw)
     if magic==ACK and tok==token and s==a.stream and stamps.get(n)==stamp and n not in acked:acked.add(n);rtts.append((time.monotonic_ns()-stamp)/1e6)
   except (ValueError,KeyError,TypeError):continue
 def report():
  nonlocal report_seq
  now=time.monotonic();value=dict(report_seq=report_seq,elapsed_s=now-start,sent_frames=seq,sent_packets=packets,estimated_wire_bytes=sent_bytes,nominal_wire_bytes=nominal_bytes,input_frames=input_frames,intentional_skips=skipped,latest_source_index=index,quality_level=q,budget_mbps=budget,feedback_stale=fallback,source_paused=pause,frame_ack_rtt_p95_ms=percentile95(rtts[-24:]))
  sock.sendto(message(REPORT,token,a.stream,value),peer);report_seq+=1
 try:
  waiting=time.monotonic();next_hello=waiting
  while start is None:
   drain();now=time.monotonic()
   if now-waiting>25:raise TimeoutError('No start barrier received')
   if now>=next_hello:sock.sendto(message(HELLO,token,a.stream,dict(ready=True,device_id=socket.gethostname())),peer);next_hello=now+.3
   time.sleep(.01)
  next_input=start;next_report=start;last_sent=-10;last_upgrade=start
  with (out/'frames.jsonl').open('x') as log:
   while time.monotonic()-start<a.duration:
    drain();now=time.monotonic();elapsed=now-start;wanted=demand_fps(a.workload,elapsed,a.stream,a.seed)
    new_fallback=last_control is None or now-last_control>1.5
    if new_fallback!=fallback:events.append(dict(elapsed_s=elapsed,event='feedback_stale' if new_fallback else 'feedback_restored'));fallback=new_fallback
    new_pause=faults(a.scenario,elapsed,a.duration,a.stream)['source_pause']
    if new_pause!=pause:events.append(dict(elapsed_s=elapsed,event='planned_pause' if new_pause else 'planned_resume'));pause=new_pause
    if now>=next_report:report();next_report=now+.5
    if now<next_input:time.sleep(min(.005,next_input-now));continue
    next_input=max(next_input+1/wanted,now);index=int(elapsed*12)%96;variants=stream['frames'][index]['variants'];sizes=[v['wire_bytes'] for v in variants];nominal_bytes+=sizes[3];input_frames+=1
    effective=budget*(.80 if loss>.02 or (rtts and percentile95(rtts[-12:])>350) else 1.)
    desired=0 if fallback else select_quality(sizes,effective,wanted)
    if desired<q:q=desired
    elif desired>q and now-last_upgrade>=1:q+=1;last_upgrade=now
    allowed_fps=min(wanted,4 if fallback else max(2,.86*effective*1e6/(8*sizes[q])))
    if pause or now-last_sent<.95/allowed_fps:
     skipped+=1;log.write(json.dumps(dict(kind='intentional_skip',input_seq=input_frames-1,index=index,elapsed_s=elapsed,reason='planned_pause' if pause else 'source_rate_adaptation'))+'\n');continue
    jpeg=images[index][q];stamp=time.monotonic_ns();stamps[seq]=stamp;count=0;frame_start=time.monotonic();pace=.65/(wanted*max(1,(len(jpeg)+1149)//1150))
    for raw in fragments(token,a.stream,q,seq,index,packets,jpeg,stamp,min(10,max(.01,sizes[3]*wanted*8e-6))):
     due=frame_start+count*pace;wait=due-time.monotonic()
     if wait>0:time.sleep(wait)
     drain();sock.sendto(raw,peer);sent_bytes+=len(raw)+66;packets+=1;count+=1
    levels[str(q)]+=1;last_sent=now;log.write(json.dumps(dict(kind='sent',seq=seq,input_seq=input_frames-1,index=index,quality=q,elapsed_s=elapsed,send_mono_ns=stamp,jpeg_bytes=len(jpeg),packets=count,wire_bytes=sizes[q],psnr_vs_source_db=variants[q]['psnr_vs_source_db'],exact_original_bytes=q==3))+'\n');seq+=1;log.flush()
  until=time.monotonic()+.5
  while time.monotonic()<until:drain();time.sleep(.01)
  for _ in range(3):report();time.sleep(.05)
 except Exception as exc:errors.append(str(exc))
 finally:
  manifest.update(complete=not errors,errors=errors,finished_utc=utc(),sent_frames=seq,sent_packets=packets,estimated_wire_bytes=sent_bytes,nominal_wire_bytes=nominal_bytes,input_frames=input_frames,intentional_skips=skipped,quality_frames=levels,events=events,frame_ack_rtt_p95_ms=percentile95(rtts),actual_duration_s=time.monotonic()-start if start else None)
  write_json(out/'sender.json',manifest);sock.close()
 print(json.dumps(manifest),flush=True)
 if errors:raise SystemExit(1)
if __name__=='__main__':main()
