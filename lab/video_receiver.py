"""Real JPEG assembly and application-delivery accounting; receiver clock only."""
import collections
import csv
import hashlib
import io
import json
import selectors
import socket
import threading
import time
import zlib
from pathlib import Path
from .common import write_json,utc
from .video_wire import parse,MAGIC,REPORT,ACK,ACK_HEADER,PORTS

def recent_report_rates(previous, current, rates):
    """Same consecutive source-report cadence as the offline training features."""
    if previous is None:return []
    elapsed=current['elapsed_s']-previous['elapsed_s']
    delta=current['estimated_wire_bytes']-previous['estimated_wire_bytes']
    if elapsed<.25 or current['report_seq']!=previous['report_seq']+1 or delta<0:return []
    return (rates+[delta*8e-6/elapsed])[-3:]

class VideoReceiver:
    def __init__(self,assets,token,hosts,directory):
        self.assets=Path(assets);self.token=token;self.hosts=hosts;self.directory=Path(directory);self.directory.mkdir(parents=True,exist_ok=False)
        self.meta=json.loads((self.assets/'manifest.json').read_text());self.lock=threading.RLock();self.stop=threading.Event();self.ready=threading.Event();self.error=None
        self.started=time.monotonic();self.active=True;self.history=[]
        self.streams={i:dict(title=self.meta['streams'][i-1]['title'],packets=set(),completed=set(),pending={},duplicates=0,invalid=0,corrupt=0,bytes=0,jpeg=None,index=0,source_index=0,seq=-1,last_frame=None,max_gap_ms=0,gaps_over_500ms=0,arrivals=collections.deque(),byte_events=collections.deque(),report=None,report_at=None,demand_rates=[],version=0) for i in PORTS}
        self.thread=threading.Thread(target=self.serve,daemon=True)
    def serve(self):
        selection=selectors.DefaultSelector()
        try:
            for i,port in PORTS.items():
                sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);sock.setsockopt(socket.SOL_SOCKET,socket.SO_RCVBUF,2**20);sock.bind(('10.77.20.2',port));sock.setblocking(False);selection.register(sock,selectors.EVENT_READ,i)
            with (self.directory/'packets.csv').open('x',newline='') as f, (self.directory/'reports.jsonl').open('x') as reports:
                writer=csv.writer(f);writer.writerow(['receive_mono_ns','stream_id','packet_seq','frame_seq','bytes'])
                self.ready.set()
                while not self.stop.is_set():
                    for key,_ in selection.select(.01):
                        stream=key.data;sock=key.fileobj
                        for _ in range(128):
                            try:raw,peer=sock.recvfrom(8192)
                            except BlockingIOError:break
                            if peer[0]!=self.hosts[stream]:continue
                            now=time.monotonic()
                            with self.lock:
                                s=self.streams[stream]
                                try:
                                    if raw.startswith(REPORT+self.token+bytes([stream])):
                                        r=json.loads(raw[13:])
                                        for field in ('report_seq','sent_frames','sent_packets','estimated_wire_bytes','latest_source_index'):
                                            if type(r.get(field)) is not int or r[field]<0:raise ValueError('Invalid source report')
                                        if not 0<=r['latest_source_index']<96 or not 0<=r['elapsed_s']<=120:raise ValueError('Invalid source report bounds')
                                        if s['report'] and r['report_seq']<=s['report']['report_seq']:continue
                                        s['demand_rates']=recent_report_rates(s['report'],r,s['demand_rates']);s['report']=r;s['report_at']=now;s['source_index']=r['latest_source_index']
                                        reports.write(json.dumps(dict(stream_id=stream,collector_receive_mono_ns=time.monotonic_ns(),**r))+'\n');reports.flush();continue
                                    r=parse(raw,self.token,stream)
                                    if r['packet'] in s['packets']:s['duplicates']+=1;continue
                                    if r['packet']>250000:raise ValueError('Packet limit')
                                    s['packets'].add(r['packet']);s['bytes']+=len(raw)+66;s['byte_events'].append((now,len(raw)+66));s['source_index']=r['index']
                                    writer.writerow([time.monotonic_ns(),stream,r['packet'],r['seq'],len(raw)]);s['version']+=1
                                    if r['seq'] in s['completed']:continue
                                    pending=s['pending'];frame=pending.setdefault(r['seq'],dict(first=now,parts={},meta=r))
                                    original=frame['meta']
                                    if any(original[k]!=r[k] for k in ('index','count','size','crc','stamp')):raise ValueError('Conflicting frame metadata')
                                    frame['parts'][r['part']]=r['payload']
                                    if len(frame['parts'])==r['count']:
                                        jpeg=b''.join(frame['parts'][n] for n in range(r['count']));del pending[r['seq']]
                                        expected=self.meta['streams'][stream-1]['frames'][r['index']]['sha256']
                                        if len(jpeg)!=r['size'] or zlib.crc32(jpeg)!=r['crc'] or hashlib.sha256(jpeg).hexdigest()!=expected:s['corrupt']+=1;continue
                                        s['completed'].add(r['seq']);s['arrivals'].append(now)
                                        if s['last_frame'] is not None:
                                            gap=(now-s['last_frame'])*1000;s['max_gap_ms']=max(s['max_gap_ms'],gap);s['gaps_over_500ms']+=int(gap>500)
                                        s['last_frame']=now
                                        if r['seq']>s['seq']:s.update(jpeg=jpeg,index=r['index'],seq=r['seq'])
                                        sock.sendto(ACK_HEADER.pack(ACK,self.token,stream,r['seq'],r['stamp']),peer)
                                    for seq in list(pending):
                                        if now-pending[seq]['first']>2 or len(pending)>40:del pending[seq]
                                except (ValueError,KeyError,TypeError,json.JSONDecodeError):s['invalid']+=1
                    f.flush()
        except Exception as exc:self.error=str(exc);self.ready.set()
        finally:
            for k in list(selection.get_map().values()):k.fileobj.close()
            selection.close();self.active=False
    def status(self):
        now=time.monotonic();streams=[]
        with self.lock:
            for i,s in self.streams.items():
                for name in ('arrivals','byte_events'):
                    q=s[name]
                    while q and (q[0] if name=='arrivals' else q[0][0])<now-1:q.popleft()
                report=s['report'];age=now-s['report_at'] if s['report_at'] else None
                streams.append(dict(stream_id=i,title=s['title'],received_packets=len(s['packets']),complete_frames=len(s['completed']),received_mbps=sum(v for _,v in s['byte_events'])*8/1e6,complete_frames_per_s=len(s['arrivals']),source_report=report,source_report_age_s=age,demand_features=list(s['demand_rates']) if len(s['demand_rates'])==3 else None,
                    frame_age_ms=(now-s['last_frame'])*1000 if s['last_frame'] else None,max_gap_ms=s['max_gap_ms'],gaps_over_500ms=s['gaps_over_500ms'],invalid=s['invalid'],corrupt_frames=s['corrupt'],latest_received_seq=s['seq'],reference_index=s['source_index'],received_index=s['index'],frame_version=s['version']))
        return dict(active=self.active,error=self.error,elapsed_s=now-self.started,streams=streams)
    def panel(self,stream):
        from PIL import Image,ImageDraw
        with self.lock:
            s=self.streams[stream];source_index=s['source_index'];jpeg=s['jpeg'];index=s['index'];seq=s['seq']
        source=Image.open(self.assets/str(stream)/f'frame_{source_index:04d}.jpg').convert('RGB').resize((320,180))
        received=Image.open(io.BytesIO(jpeg)).convert('RGB').resize((320,180)) if jpeg else Image.new('RGB',(320,180),'#243348')
        out=Image.new('RGB',(640,210),'#11253a');out.paste(source,(0,30));out.paste(received,(320,30));d=ImageDraw.Draw(out)
        d.text((8,8),f'SOURCE REFERENCE / frame {source_index}',fill='white');d.text((328,8),f'RECEIVED / frame {index} / seq {seq}',fill='white')
        b=io.BytesIO();out.save(b,format='JPEG',quality=85);return b.getvalue()
    def finish(self,senders):
        self.stop.set();self.thread.join(5)
        if self.thread.is_alive() or self.error:raise RuntimeError(self.error or 'Receiver did not stop')
        result=[]
        with self.lock:
            for i,s in self.streams.items():
                source=senders[i];missing=set(range(source['sent_frames']))-s['completed'];lost=set(range(source['sent_packets']))-s['packets']
                if s['completed']-set(range(source['sent_frames'])) or s['packets']-set(range(source['sent_packets'])):raise ValueError('Receiver counts exceed sender evidence')
                result.append(dict(stream_id=i,sent_frames=source['sent_frames'],complete_frames=len(s['completed']),missing_frames=len(missing),missing_frame_ids=sorted(missing),sent_packets=source['sent_packets'],received_packets=len(s['packets']),missing_packets=len(lost),packet_loss_fraction=len(lost)/source['sent_packets'] if source['sent_packets'] else None,
                    frame_loss_fraction=len(missing)/source['sent_frames'] if source['sent_frames'] else None,corrupt_frames=s['corrupt'],invalid=s['invalid'],receiver_gaps_over_500ms=s['gaps_over_500ms'],max_receiver_gap_ms=s['max_gap_ms'],matched_complete_jpeg_bytes=True,frame_ack_rtt_p95_ms=source['frame_ack_rtt_p95_ms']))
        final=dict(fixture=False,finished_utc=utc(),streams=result,note='Application UDP observations; JPEG integrity is separate from frame loss, receiver arrival gaps and frame ACK RTT. No one-way or browser-rendered delay claimed.')
        write_json(self.directory/'receiver-summary.json',final);return final
