"""Real challenge assembly, feedback, arrival logs and optional browser observations."""
import collections,csv,hashlib,json,selectors,socket,threading,time,zlib,math
from pathlib import Path
from .common import write_json,utc
from .challenge_wire import PORTS,REPORT,HELLO,CONTROL,ACK,ACK_HEADER,parse,message,unpack
from .challenge_contract import consecutive_rates

class ChallengeReceiver:
 def __init__(self,assets,token,hosts,directory,run_id,policy,duration,bind='10.77.20.2',ports=None):
  self.bind=bind;self.ports=dict(ports or PORTS);self.assets=Path(assets);self.meta=json.loads((self.assets/'manifest.json').read_text());self.token=token;self.hosts=hosts;self.directory=Path(directory);self.directory.mkdir(parents=True,exist_ok=False);self.run_id=run_id;self.policy=policy;self.duration=duration
  self.lock=threading.RLock();self.stop=threading.Event();self.ready=threading.Event();self.thread=threading.Thread(target=self.serve,daemon=True);self.error=None;self.started=None;self.active=True;self.running=False;self.control_enabled=True;self.budgets=[3.,3.,3.];self.control_seq=0;self.browser={}
  self.streams={i:dict(peer=None,title=self.meta['streams'][i-1]['title'],packets=set(),completed=set(),pending={},invalid=0,corrupt=0,duplicates=0,report=None,report_at=None,rates=[],emitted_rate=None,packet_events=collections.deque(),arrival_events=collections.deque(),last_frame=None,max_gap_ms=0,gaps=0,latest_seq=-1,latest_index=0,quality=3,jpeg=None,quality_counts={str(q):0 for q in range(4)},mse_total=0.) for i in hosts}
 def mark_start(self):
  with self.lock:self.started=time.monotonic();self.running=True
 def controls(self,budgets,enabled=True):
  with self.lock:self.budgets=list(budgets);self.control_enabled=enabled
 def hello_ready(self):
  with self.lock:return all(s['peer'] is not None for s in self.streams.values())
 def serve(self):
  selection=selectors.DefaultSelector();last_feedback=0
  try:
   for i in self.hosts:
    port=self.ports[i]
    sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);sock.setsockopt(socket.SOL_SOCKET,socket.SO_RCVBUF,2**20);sock.bind((self.bind,port));sock.setblocking(False);selection.register(sock,selectors.EVENT_READ,i)
   with (self.directory/'packets.csv').open('x',newline='') as packet_file,(self.directory/'frames.csv').open('x',newline='') as frame_file,(self.directory/'reports.jsonl').open('x') as reports:
    packets=csv.writer(packet_file);packets.writerow(['receive_mono_ns','stream_id','packet_seq','frame_seq','bytes']);frames=csv.writer(frame_file);frames.writerow(['complete_mono_ns','stream_id','seq','index','quality','jpeg_bytes','psnr_vs_source_db']);self.ready.set()
    while not self.stop.is_set():
     for key,_ in selection.select(.01):
      i=key.data;sock=key.fileobj
      for _ in range(192):
       try:raw,peer=sock.recvfrom(8192)
       except BlockingIOError:break
       if peer[0]!=self.hosts[i]:continue
       now=time.monotonic()
       with self.lock:
        s=self.streams[i]
        try:
         if raw.startswith(HELLO):
          value=unpack(raw,HELLO,self.token,i)
          if value.get('ready') is True and value.get('device_id')=='nextgen-pi'+str(i):s['peer']=peer
          continue
         if peer!=s['peer']:continue
         if raw.startswith(REPORT):
          r=unpack(raw,REPORT,self.token,i)
          for field in ('report_seq','sent_frames','sent_packets','nominal_wire_bytes','estimated_wire_bytes','input_frames','intentional_skips','latest_source_index','quality_level'):
           if type(r.get(field)) is not int or not 0<=r[field]<=1000000000:raise ValueError('Invalid report counters')
          if type(r.get('elapsed_s')) not in (int,float) or not math.isfinite(r['elapsed_s']) or not 0<=r['elapsed_s']<=90 or r['latest_source_index']>=96 or r['quality_level']>3:raise ValueError('Invalid report bounds')
          if s['report'] and r['report_seq']<=s['report']['report_seq']:continue
          if s['report'] and any(r[k]<s['report'][k] for k in ('sent_frames','sent_packets','nominal_wire_bytes','estimated_wire_bytes','input_frames','intentional_skips')):raise ValueError('Source counters decreased')
          previous=s['report']
          if previous and r['elapsed_s']-previous['elapsed_s']>=.25:s['emitted_rate']=(r['estimated_wire_bytes']-previous['estimated_wire_bytes'])*8e-6/(r['elapsed_s']-previous['elapsed_s'])
          s['rates']=consecutive_rates(previous,r,s['rates']);s['report']=r;s['report_at']=now;reports.write(json.dumps(dict(stream_id=i,collector_receive_mono_ns=time.monotonic_ns(),**r))+'\n');reports.flush();continue
         r=parse(raw,self.token,i)
         if r['packet'] in s['packets']:s['duplicates']+=1;continue
         s['packets'].add(r['packet']);s['packet_events'].append((now,r['packet'],len(raw)+66));packets.writerow([time.monotonic_ns(),i,r['packet'],r['seq'],len(raw)])
         if r['seq'] in s['completed']:continue
         pending=s['pending'];f=pending.setdefault(r['seq'],dict(first=now,meta=r,parts={}))
         if any(f['meta'][k]!=r[k] for k in ('index','quality','count','size','crc','stamp')):raise ValueError('Conflicting fragment metadata')
         if r['part'] in f['parts']:raise ValueError('Conflicting duplicate fragment')
         f['parts'][r['part']]=r['payload']
         if len(f['parts'])==r['count']:
          jpeg=b''.join(f['parts'][n] for n in range(r['count']));del pending[r['seq']];expected=self.meta['streams'][i-1]['frames'][r['index']]['variants'][r['quality']]
          if len(jpeg)!=r['size'] or zlib.crc32(jpeg)!=r['crc'] or hashlib.sha256(jpeg).hexdigest()!=expected['sha256']:s['corrupt']+=1;continue
          s['completed'].add(r['seq']);s['quality_counts'][str(r['quality'])]+=1;s['arrival_events'].append(now);psnr=expected['psnr_vs_source_db'];s['mse_total']+=0 if psnr is None else 65025/10**(psnr/10)
          if s['last_frame'] is not None:gap=(now-s['last_frame'])*1000;s['max_gap_ms']=max(s['max_gap_ms'],gap);s['gaps']+=int(gap>500)
          s['last_frame']=now
          if r['seq']>s['latest_seq']:s.update(latest_seq=r['seq'],latest_index=r['index'],quality=r['quality'],jpeg=jpeg)
          frames.writerow([time.monotonic_ns(),i,r['seq'],r['index'],r['quality'],len(jpeg),psnr]);sock.sendto(ACK_HEADER.pack(ACK,self.token,i,r['seq'],r['stamp']),peer)
         for seq in list(pending):
          if now-pending[seq]['first']>1 or len(pending)>32:del pending[seq]
        except (ValueError,KeyError,TypeError,json.JSONDecodeError):s['invalid']+=1
     now=time.monotonic()
     if self.running and now-last_feedback>=.2:
      with self.lock:
       if self.control_enabled:
        for key in selection.get_map().values():
         i=key.data;s=self.streams[i]
         if s['peer']:key.fileobj.sendto(message(CONTROL,self.token,i,dict(seq=self.control_seq,start=True,policy=self.policy,budget_mbps=self.budgets[i-1],gap_ratio=self.gap_ratio(s,now))),s['peer'])
        self.control_seq+=1
      last_feedback=now
     packet_file.flush();frame_file.flush()
  except Exception as exc:self.error=str(exc);self.ready.set()
  finally:
   for k in list(selection.get_map().values()):k.fileobj.close()
   selection.close();self.active=False
 def gap_ratio(self,s,now):
  while s['packet_events'] and s['packet_events'][0][0]<now-1:s['packet_events'].popleft()
  ids=[p for _,p,_ in s['packet_events']]
  if len(ids)<2:return 0.
  span=max(ids)-min(ids)+1;return max(0,(span-len(set(ids)))/span)
 def status(self):
  now=time.monotonic();out=[]
  with self.lock:
   for i,s in self.streams.items():
    gap=self.gap_ratio(s,now)
    while s['arrival_events'] and s['arrival_events'][0]<now-1:s['arrival_events'].popleft()
    age=now-s['report_at'] if s['report_at'] else None;frame_age=(now-s['last_frame'])*1000 if s['last_frame'] else None;r=s['report']
    state='waiting' if r is None else 'stale source' if age>2 else 'planned source pause' if r.get('source_paused') else 'receiving' if frame_age is not None and frame_age<1000 else 'no recent complete frame'
    out.append(dict(stream_id=i,title=s['title'],ready=s['peer'] is not None,application_state=state,source_report=r,source_report_age_s=age,demand_features=list(s['rates']) if len(s['rates'])==3 else None,demand_rates=list(s['rates']),complete_frames=len(s['completed']),received_packets=len(s['packets']),received_mbps=sum(v for _,_,v in s['packet_events'])*8e-6,receiver_fps=len(s['arrival_events']),emitted_mbps=s['emitted_rate'],source_quality=r.get('quality_level') if r else None,provisional_packet_gap_ratio=gap,frame_age_ms=frame_age,max_receiver_gap_ms=s['max_gap_ms'],gaps_over_500ms=s['gaps'],latest_seq=s['latest_seq'],index=s['latest_index'],quality=s['quality'],invalid=s['invalid'],corrupt_frames=s['corrupt']))
   return dict(active=self.active,error=self.error,elapsed_s=now-self.started if self.started else 0,playback_active=self.running and self.started is not None and now-self.started<self.duration+.5,streams=out,browser_observations=list(self.browser.values()))
 def frame(self,stream,after=-1):
  with self.lock:
   s=self.streams[stream]
   if s['latest_seq']<=after or not s['jpeg']:return None
   return dict(jpeg=s['jpeg'],seq=s['latest_seq'],index=s['latest_index'],quality=s['quality'],run_id=self.run_id)
 def browser_report(self,value):
  # Browser timing is observational, not a controller input or security decision.
  if not isinstance(value,dict) or value.get('run_id')!=self.run_id or value.get('measurement_version')!=2:raise ValueError('Wrong browser run or measurement version')
  client=value.get('client_id','');stream=value.get('stream_id')
  if not isinstance(client,str) or not 8<=len(client)<=64 or not all(c.isalnum() or c=='-' for c in client) or type(stream) is not int or stream not in self.streams:raise ValueError('Invalid browser identity')
  for k in ('sample_seq','frames_drawn','visible_ms','hidden_ms','freeze_events','freeze_total_ms','longest_freeze_ms'):
   if type(value.get(k)) not in (int,float) or not math.isfinite(value[k]) or not 0<=value[k]<=180000:raise ValueError('Invalid browser metric')
  if value.get('startup_ms') is not None and (type(value['startup_ms']) not in (int,float) or not math.isfinite(value['startup_ms']) or not 0<=value['startup_ms']<=90000):raise ValueError('Invalid startup metric')
  if any(type(value[k]) is not int for k in ('sample_seq','frames_drawn','freeze_events')):raise ValueError('Integer browser counters required')
  if value['freeze_total_ms']>value['visible_ms']+1000:raise ValueError('Impossible freeze duration')
  key=client+':'+str(stream)
  with self.lock:
   old=self.browser.get(key)
   if old and value['sample_seq']<=old['sample_seq']:return
   if len(self.browser)>=12 and key not in self.browser:raise ValueError('Browser client limit')
   if old and any(value[k]<old[k] for k in ('frames_drawn','visible_ms','hidden_ms','freeze_events','freeze_total_ms')):raise ValueError('Browser counters decreased')
   row=dict(value,measurement_method='New received sequence decoded and drawn in requestAnimationFrame; document visible and canvas intersection>=60%; hidden_ms includes off-screen time',collector_receive_mono_ns=time.monotonic_ns());self.browser[key]=row
   with (self.directory/'browser.jsonl').open('a') as f:f.write(json.dumps(row)+'\n')
 def finish(self,senders):
  self.stop.set();self.thread.join(5)
  if self.thread.is_alive() or self.error:raise RuntimeError(self.error or 'Receiver did not stop')
  streams=[]
  with self.lock:
   for i,s in self.streams.items():
    source=senders[i];missing=set(range(source['sent_frames']))-s['completed'];lost=set(range(source['sent_packets']))-s['packets']
    if s['completed']-set(range(source['sent_frames'])) or s['packets']-set(range(source['sent_packets'])):raise ValueError('Unreconciled sender identity')
    mse=s['mse_total']/len(s['completed']) if s['completed'] else None
    streams.append(dict(stream_id=i,sent_frames=source['sent_frames'],complete_frames=len(s['completed']),missing_frames=len(missing),sent_packets=source['sent_packets'],missing_packets=len(lost),frame_loss_fraction=len(missing)/source['sent_frames'] if source['sent_frames'] else None,packet_loss_fraction=len(lost)/source['sent_packets'] if source['sent_packets'] else None,input_frames=source['input_frames'],intentional_skips=source['intentional_skips'],delivered_input_fraction=len(s['completed'])/source['input_frames'] if source['input_frames'] else None,received_quality_frames=s['quality_counts'],codec_psnr_db=None if not mse else 10*math.log10(65025/mse),all_received_frames_exact_source=mse==0,integrity_failures=s['corrupt'],invalid=s['invalid'],receiver_gaps_over_500ms=s['gaps'],max_receiver_gap_ms=s['max_gap_ms'],frame_ack_rtt_p95_ms=source['frame_ack_rtt_p95_ms'],source_events=source['events']))
  result=dict(run_id=self.run_id,fixture=False,streams=streams,browser_observations=list(self.browser.values()),finished_utc=utc(),note='Received JPEGs hash-match the selected quality variant. Codec PSNR excludes missing frames. Browser measurements exist only when a visible instrumented page runs; receiver gaps are separate. No cross-host one-way delay inferred.')
  write_json(self.directory/'summary.json',result);return result
