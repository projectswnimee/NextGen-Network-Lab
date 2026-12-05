"""Summarise real runs and verify deployed predictions against the frozen model."""
import argparse
import csv
import json
from pathlib import Path
from .common import write_json,percentile95,file_hash
from .ml import Predictor
from .train import lines

def main():
    p=argparse.ArgumentParser();p.add_argument('--directory',required=True);p.add_argument('--root',default=str(Path(__file__).resolve().parents[1]));p.add_argument('--model',required=True)
    a=p.parse_args();directory=Path(a.directory);root=Path(a.root);predictor=Predictor(a.model);rows=[];parity=[]
    for stage in ('collect','compare'):
        status=json.loads((directory/(stage+'-status.json')).read_text())
        if any(not item['complete'] for item in status['runs'].values()):raise ValueError('Incomplete study stage')
        for run_id in status['runs']:
            raw=root/'results/raw'/run_id;controller=root/'results/controller'/run_id
            cfg=json.loads((raw/'config.json').read_text());validation=json.loads((raw/'validation.json').read_text())
            health=json.loads((controller/'health_validation.json').read_text());manifest=json.loads((controller/'controller_manifest.json').read_text())
            if not validation['checks_passed'] or not health['accepted'] or not manifest['complete']:raise ValueError('Failed evidence: '+run_id)
            for device in manifest['devices']:
                command=validation['devices'][device+'/command'];sensor=validation['devices'][device+'/sensor'];bulk=validation['devices'][device+'/bulk']['receiver_summary']
                sent=command['sent'];outcomes=command['outcomes']
                rows.append(dict(stage=stage,run_id=run_id,profile=cfg['profile'],policy=cfg['controller_policy'],device_id=device,
                    commands_sent=sent,on_time=outcomes['on_time'],late=outcomes['late'],timeout=outcomes['timeout'],
                    deadline_miss_fraction=(outcomes['late']+outcomes['timeout'])/sent if sent else None,
                    rtt_p95_ms=command['rtt_p95_ms'],sensor_sent=sensor['sent'],sensor_missing=sensor['missing'],
                    bulk_receiver_bytes=bulk['transferred_bytes'],bulk_receiver_mbps=bulk['throughput_mbps'],health_accepted=True))
            if cfg['controller_policy']=='ml':
                records=lines(controller/'predictions.jsonl');valid=[r for r in records if r['predicted_rtt_ms'] is not None]
                if not valid:raise ValueError('No real live predictions: '+run_id)
                errors=[abs(predictor.predict(r['features'])-r['predicted_rtt_ms']) for r in valid]
                if max(errors)>1e-7:raise ValueError('Live/offline parity failed')
                if manifest.get('model_sha256')!=file_hash(a.model):raise ValueError('Deployment model hash mismatch')
                decisions=lines(controller/'decisions.jsonl')
                ticks={r['feature_cutoff_mono_ns'] for r in records}
                ready_ticks=sum(sum(r['predicted_rtt_ms'] is not None for r in records if r['feature_cutoff_mono_ns']==tick)==len(manifest['devices']) for tick in ticks)
                seen_valid=False;fallback_after_valid=False
                for decision in decisions:
                    if decision['reason'].startswith('predicted_'):seen_valid=True
                    elif seen_valid and decision['reason']=='ml_input_unavailable':fallback_after_valid=True
                parity.append(dict(run_id=run_id,predictions=len(valid),max_absolute_difference_ms=max(errors),
                    prediction_rows=len(records),valid_prediction_fraction=len(valid)/len(records),
                    all_device_ready_ticks=ready_ticks,total_prediction_ticks=len(ticks),
                    inference_p95_us=percentile95([r['inference_us'] for r in valid]),
                    applied_modes=sorted({r['mode'] for r in decisions if r['applied']}),
                    safe_fallback_seen=any(r['reason']=='ml_input_unavailable' and r['mode']=='fixed' for r in decisions),fallback_after_valid=fallback_after_valid))
    output=directory/'run-metrics.csv'
    with output.open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    write_json(directory/'study-summary.json',dict(real_runs=len({r['run_id'] for r in rows}),generator_run_records=len(rows),
        all_health_accepted=True,live_offline_parity=parity,
        model_sha256=file_hash(a.model),limitations=['One comparison run per profile/policy; no statistical superiority claim.','Runs share hardware and location; external generalisation untested.','ACK-only prediction target does not replace timeout/deadline accounting.','Sender start times are coordinated over SSH, not synchronised; per-connection bulk averages must not be summed as simultaneous capacity.']))
    print(json.dumps(dict(metrics=str(output),live_offline_parity=parity),indent=2))

if __name__=='__main__':main()
