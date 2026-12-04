"""Reconcile sender and receiver observations without merging their clocks."""
import argparse
import csv
import json
from pathlib import Path
from .common import write_json, percentile95, file_hash

def rows(path):
    with Path(path).open(newline='',encoding='utf-8') as stream:return list(csv.DictReader(stream))

def summarize(sender_root, receiver_root, run_id):
    source=Path(sender_root)/run_id; receiver=Path(receiver_root)/run_id
    report=dict(schema_version=1,run_id=run_id,devices={},checks_passed=True,
                note='Application observations; no one-way delay or ML performance inferred.')
    for manifest in sorted(source.glob('*/*_manifest.json')):
        state=json.loads(manifest.read_text()); device=state['device_id']; service=state['service']
        result=dict(complete=state['complete'],fixture=state['fixture'],service=service)
        if service in ('command','sensor'):
            sent=rows(manifest.parent/(service+'_sent.csv')); seqs=[int(r['seq']) for r in sent]
            received_path=receiver/(service+'_received.csv')
            observed=[r for r in rows(received_path) if r['device_id']==device] if received_path.exists() else []
            observed_seqs=[int(r['seq']) for r in observed]; unique=set(observed_seqs)
            result.update(sent=len(sent),received_records=len(observed),unique_received=len(unique),
                          duplicates=len(observed_seqs)-len(unique),missing=len(set(seqs)-unique),
                          unexpected_sequences=len(unique-set(seqs)),sender_sequence_valid=seqs==list(range(len(seqs))),
                          reordered=sum(a>b for a,b in zip(observed_seqs,observed_seqs[1:])),
                          receiver_evidence_present=received_path.exists())
            if service=='command':
                final=rows(manifest.parent/'command.csv'); outcomes={name:sum(r['outcome']==name for r in final) for name in ('on_time','late','timeout','unresolved')}
                rtts=[float(r['rtt_ms']) for r in final if r['rtt_ms']]
                final_seqs=[int(r['seq']) for r in final]
                result.update(outcomes=outcomes,final_records=len(final),
                    accounting_valid=len(final_seqs)==len(set(final_seqs)) and set(final_seqs)==set(seqs),
                    rtt_mean_ms=sum(rtts)/len(rtts) if rtts else None,rtt_p95_ms=percentile95(rtts))
                report['checks_passed'] &= result['accounting_valid']
            report['checks_passed'] &= result['sender_sequence_valid'] and not result['unexpected_sequences'] and result['receiver_evidence_present']
        elif service=='bulk':
            result['sender_summary']=rows(manifest.parent/'bulk_summary.csv')[-1:]
            host_file=Path(receiver_root).parent/'hosts.json'
            host_map=json.loads(host_file.read_text()) if host_file.exists() else {}
            source_ips=[ip for ip,info in host_map.items() if info['hostname']==device]
            receiver_csv=Path(receiver_root).parent/'bulk_receiver.csv';matches=[]
            if receiver_csv.exists():
                for row in csv.reader(receiver_csv.read_text().splitlines()):
                    if len(row)<9 or row[1] not in source_ips:continue
                    try:
                        start,end=map(float,row[6].split('-'))
                        if start==0:matches.append(dict(source_ip=row[1],duration_s=end,transferred_bytes=int(row[7]),throughput_mbps=int(row[8])/1e6))
                    except (ValueError,IndexError):continue
            received=max(matches,key=lambda x:x['duration_s']) if matches else None
            result['receiver_summary']=received
            result['byte_totals_match']=bool(received and result['sender_summary'] and received['transferred_bytes']==int(result['sender_summary'][0]['transferred_bytes']))
            report['checks_passed'] &= result['byte_totals_match']
        report['devices'][device+'/'+service]=result
        report['checks_passed'] &= bool(result['complete'])
    if not report['devices']:report['checks_passed']=False
    report['artifacts_sha256']={str(p.relative_to(source)):file_hash(p) for p in source.rglob('*') if p.is_file()}
    return report

def main():
    p=argparse.ArgumentParser();p.add_argument('--sender-root',required=True);p.add_argument('--receiver-root',required=True)
    p.add_argument('--run-id',required=True);p.add_argument('--output',required=True);a=p.parse_args()
    value=summarize(a.sender_root,a.receiver_root,a.run_id);write_json(a.output,value);print(json.dumps(value,indent=2))
    if not value['checks_passed']:raise SystemExit(1)
if __name__=='__main__':main()
