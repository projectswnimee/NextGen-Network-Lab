"""Auditable fixed/reactive policy. This is a baseline, not an ML model."""
import argparse
import json
import time
from pathlib import Path
from .common import utc,bandwidth_budgets

class Policy:
    def __init__(self, stale_ms=2000, hold_ms=2000, threshold_ms=150):
        self.stale_ms=stale_ms;self.hold_ms=hold_ms;self.threshold_ms=threshold_ms
        self.mode='fixed';self.changed_ns=0
    def decide(self, reports, now_ns):
        # Ages use only the collector's local receive clock, never sender clocks.
        fresh=[r for r in reports if 0 <= now_ns-r['collector_receive_mono_ns'] <= self.stale_ms*1e6]
        missing=len(fresh)!=len(reports) or not reports
        degraded=any(r.get('window_rtt_p95_ms') is None or r.get('last_valid_ack_age_ms') is None or r['last_valid_ack_age_ms']>self.stale_ms for r in fresh)
        target='fixed' if missing or degraded else ('priority' if any(r['window_rtt_p95_ms']>self.threshold_ms for r in fresh) else 'fixed')
        reason='stale_or_missing_report' if missing else 'missing_recent_ack' if degraded else 'rtt_threshold' if target=='priority' else 'healthy'
        if target!=self.mode and (missing or degraded or now_ns-self.changed_ns>=self.hold_ms*1e6):
            self.mode=target;self.changed_ns=now_ns
        # Mbps budgets include management/default traffic and sum to a 10 Mbps cap.
        budgets=bandwidth_budgets(self.mode=='priority')
        return dict(mode=self.mode,reason=reason,budgets_mbps=budgets,cap_mbps=10,policy='reactive_baseline_v1',applied=False)

def monitor(root, run_id, devices, output, stop_event, interval=.2, apply_callback=None, policy_mode='reactive', threshold_ms=150):
    path=Path(root)/run_id/'rtt_reports.jsonl';latest={};offset=0;policy=Policy(threshold_ms=threshold_ms);previous=None
    Path(output).parent.mkdir(parents=True,exist_ok=True)
    with Path(output).open('x',encoding='utf-8') as stream:
        while not stop_event.is_set():
            if path.exists():
                with path.open(encoding='utf-8') as source:
                    source.seek(offset)
                    while True:
                        pos=source.tell();line=source.readline()
                        if not line:break
                        try:r=json.loads(line)
                        except json.JSONDecodeError:source.seek(pos);break
                        previous_report=latest.get(r['device_id'])
                        if previous_report is None or r['report_seq']>previous_report['report_seq']:
                            latest[r['device_id']]=r
                    offset=source.tell()
            # One record per expected source; missing sources force safe fixed mode.
            reports=[latest.get(d,dict(collector_receive_mono_ns=-10**30)) for d in devices]
            now=time.monotonic_ns();decision=policy.decide(reports,now)
            if policy_mode=='fixed':
                decision.update(mode='fixed',reason='fixed_policy_selected',policy='fixed_baseline_v1',budgets_mbps=bandwidth_budgets())
            signature=(decision['mode'],decision['reason'])
            if signature!=previous:
                if apply_callback:
                    apply_callback(decision);decision['applied']=True
                stream.write(json.dumps(dict(**decision,utc=utc(),decision_mono_ns=now,run_id=run_id,expected_devices=devices))+'\n');stream.flush();previous=signature
            stop_event.wait(interval)
