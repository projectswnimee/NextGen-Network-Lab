"""Causal features shared by offline training and live inference (stdlib only)."""
import math
from .common import percentile95

FEATURES=['recent_ack_p95_ms','recent_ack_mean_ms','rolling_p95_ms','report_age_ms',
          'ack_age_ms','pending','sent_per_s','timeouts_per_s','command_mbps','sensor_mbps','bulk_mbps','default_mbps']
HORIZON_NS=1_000_000_000

def acknowledgements(reports):
    seen=set();result=[]
    for report in sorted(reports,key=lambda r:r['collector_receive_mono_ns']):
        for ack in report.get('new_acks',[]):
            if ack['seq'] not in seen:
                seen.add(ack['seq']);result.append((report['collector_receive_mono_ns'],ack['rtt_ms']))
    return result

def features(reports,telemetry,now_ns):
    # Filter before doing any aggregation: no future rows can influence a feature.
    past=sorted((r for r in reports if r['collector_receive_mono_ns']<=now_ns),key=lambda r:r['collector_receive_mono_ns'])
    if len(past)<2:return None
    recent=[r for r in past if r['collector_receive_mono_ns']>now_ns-HORIZON_NS]
    if len(recent)<2 or any(b['report_seq']!=a['report_seq']+1 for a,b in zip(recent,recent[1:])):return None
    latest=past[-1];age=(now_ns-latest['collector_receive_mono_ns'])/1e6
    if age>1000 or latest.get('last_valid_ack_age_ms') is None or latest['last_valid_ack_age_ms']+age>2000:return None
    values=[v for t,v in acknowledgements(past) if now_ns-HORIZON_NS<t<=now_ns]
    before=[r for r in past if r['collector_receive_mono_ns']<=now_ns-HORIZON_NS]
    stats=[t for t in telemetry if 0<=now_ns-t['sample_mono_ns']<=1e9]
    if not values or not before or not stats or latest.get('window_rtt_p95_ms') is None:return None
    old=before[-1];elapsed=(latest['collector_receive_mono_ns']-old['collector_receive_mono_ns'])/1e9
    if now_ns-old['collector_receive_mono_ns']>2e9 or any(b['report_seq']!=a['report_seq']+1 for a,b in zip([old]+recent,recent)):return None
    if elapsed<=0:return None
    sent=latest['sent_total']-old['sent_total'];timeouts=latest['timeout_total']-old['timeout_total']
    if min(sent,timeouts)<0:return None
    rates=max(stats,key=lambda t:t['sample_mono_ns']).get('class_rates_mbps',{})
    handles=['1:10','1:20','1:30','1:40']
    if any(h not in rates for h in handles):return None
    vector=[percentile95(values),sum(values)/len(values),latest['window_rtt_p95_ms'],age,
            latest['last_valid_ack_age_ms']+age,latest['pending_total'],sent/elapsed,timeouts/elapsed]+[rates[h] for h in handles]
    return dict(zip(FEATURES,vector)) if all(math.isfinite(x) and x>=0 for x in vector) else None

def target(reports,now_ns):
    if not reports or max(r['collector_receive_mono_ns'] for r in reports)<now_ns+HORIZON_NS:return None
    future=sorted((r for r in reports if now_ns<r['collector_receive_mono_ns']<=now_ns+HORIZON_NS),key=lambda r:r['collector_receive_mono_ns'])
    prior=[r for r in reports if r['collector_receive_mono_ns']<=now_ns]
    if not prior or not future:return None
    chain=[max(prior,key=lambda r:r['collector_receive_mono_ns'])]+future
    if any(b['report_seq']!=a['report_seq']+1 for a,b in zip(chain,chain[1:])):return None
    values=[v for t,v in acknowledgements(reports) if now_ns<t<=now_ns+HORIZON_NS]
    return percentile95(values)
