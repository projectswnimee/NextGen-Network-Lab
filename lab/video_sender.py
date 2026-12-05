"""Pi-side prerecorded JPEG sender, stdlib only; paced at a varying target rate."""
import argparse
import json
import math
import socket
import time
from pathlib import Path
from .common import write_json,utc,percentile95
from .video_wire import fragments,PORTS,REPORT,ACK_HEADER,ACK

def main():
    p=argparse.ArgumentParser();p.add_argument('--run-id',required=True);p.add_argument('--token',required=True);p.add_argument('--stream',type=int,choices=[1,2,3],required=True)
    p.add_argument('--receiver',default='10.77.20.2');p.add_argument('--duration',type=int,default=30);p.add_argument('--assets',default='video-assets/v1');p.add_argument('--seed',type=int,default=1);a=p.parse_args()
    from .common import identifier
    identifier(a.run_id)
    if not 10<=a.duration<=60:raise ValueError('Bounded duration required')
    token=bytes.fromhex(a.token);root=Path(a.assets);meta=json.loads((root/'manifest.json').read_text());stream=meta['streams'][a.stream-1]
    images=[(root/str(a.stream)/f['path']).read_bytes() for f in stream['frames']]
    out=Path('results/video')/a.run_id;out.mkdir(parents=True,exist_ok=False)
    sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);sock.bind(('0.0.0.0',0));sock.setblocking(False);peer=(a.receiver,PORTS[a.stream])
    start=time.monotonic();seq=0;packets=0;wire_bytes=0;payload_bytes=0;report_seq=0;next_report=start;next_packet=start;rtts=[];acked=set();errors=[]
    state=dict(schema_version=1,fixture=False,run_id=a.run_id,stream_id=a.stream,device_id=socket.gethostname(),duration_s=a.duration,assets_sha256=__import__('hashlib').sha256((root/'manifest.json').read_bytes()).hexdigest(),complete=False)
    def report():
        nonlocal report_seq
        now=time.monotonic();obj=dict(report_seq=report_seq,elapsed_s=now-start,sent_frames=seq,sent_packets=packets,estimated_wire_bytes=wire_bytes,jpeg_bytes=payload_bytes,latest_source_index=index,frame_ack_rtt_p95_ms=percentile95(rtts[-50:]))
        sock.sendto(REPORT+token+bytes([a.stream])+json.dumps(obj,separators=(',',':')).encode(),peer);report_seq+=1
    index=0
    try:
        with (out/'sent.jsonl').open('x') as log:
            while time.monotonic()-start<a.duration:
                elapsed=time.monotonic()-start;phase=a.seed*.37
                rate=2.35+.1*math.sin(2*math.pi*elapsed/18+phase)+.3*math.sin(2*math.pi*elapsed/12+(a.stream-1)*2*math.pi/3+phase)
                index=int(elapsed*meta['source_fps'])%len(images);jpeg=images[index];stamp=time.monotonic_ns();count=0
                for raw in fragments(token,a.stream,seq,index,packets,jpeg,stamp,rate):
                    wait=next_packet-time.monotonic()
                    if wait>0:time.sleep(wait)
                    sock.sendto(raw,peer);packets+=1;count+=1;wire_bytes+=len(raw)+66;next_packet=max(next_packet,time.monotonic())+(len(raw)+66)*8/(rate*1e6)
                payload_bytes+=len(jpeg);log.write(json.dumps(dict(seq=seq,index=index,send_mono_ns=stamp,jpeg_bytes=len(jpeg),packets=count,target_mbps=rate,elapsed_s=elapsed))+'\n');seq+=1
                while True:
                    try:raw,source=sock.recvfrom(1024)
                    except BlockingIOError:break
                    if source==peer and len(raw)==ACK_HEADER.size:
                        magic,tok,s,n,original=ACK_HEADER.unpack(raw)
                        if magic==ACK and tok==token and s==a.stream and n not in acked:
                            acked.add(n);rtts.append((time.monotonic_ns()-original)/1e6)
                if time.monotonic()>=next_report:report();next_report=time.monotonic()+.5;log.flush()
        for _ in range(3):report();time.sleep(.05)
    except Exception as exc:errors.append(str(exc))
    finally:
        state.update(finished_utc=utc(),complete=not errors,errors=errors,sent_frames=seq,sent_packets=packets,jpeg_bytes=payload_bytes,estimated_wire_bytes=wire_bytes,actual_duration_s=time.monotonic()-start,frame_ack_rtt_p95_ms=percentile95(rtts));write_json(out/'sender.json',state);sock.close()
    print(json.dumps(state),flush=True)
    if errors:raise SystemExit(1)

if __name__=='__main__':main()
