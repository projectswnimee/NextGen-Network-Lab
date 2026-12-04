"""Validate controller evidence separately from traffic delivery accounting."""
import argparse
import json
from pathlib import Path
from .common import write_json

def validate(directory):
    directory=Path(directory);manifest=json.loads((directory/'controller_manifest.json').read_text())
    decisions=[json.loads(line) for line in (directory/'decisions.jsonl').read_text().splitlines()]
    samples=[json.loads(line) for line in (directory/'telemetry.jsonl').read_text().splitlines()]
    classes={};rates={}
    for sample in samples:
        for c in sample['classes']:
            if c.get('class')!='htb':continue
            name=c['handle'];classes[name]=max(classes.get(name,0),c.get('stats',{}).get('bytes',0));rates.setdefault(name,set()).add(c['rate'])
    reports=[json.loads(line) for line in (directory/'rtt_reports.jsonl').read_text().splitlines()] if (directory/'rtt_reports.jsonl').exists() else []
    complete=manifest['complete'] and manifest.get('shaping_removed') and all(classes.get(n,0)>0 for n in ('1:10','1:20','1:30','1:40'))
    result=dict(schema_version=1,run_id=manifest['run_id'],controller_complete=manifest['complete'],cleanup_confirmed=manifest.get('shaping_removed'),
                class_bytes_max=classes,class_rates_mbps={k:sorted(v*8/1e6 for v in values) for k,values in rates.items()},
                received_rtt_reports=len(reports),samples=len(samples),applied_modes=sorted({d['mode'] for d in decisions if d['applied']}),
                checks_passed=bool(complete),note='Classification and actuation validation; no claim of controller or ML performance gain.')
    if manifest['policy']=='reactive':
        result['priority_then_stale_fallback']=any(d['mode']=='priority' and d['applied'] for d in decisions) and decisions[-1]['mode']=='fixed' and decisions[-1]['reason']=='stale_or_missing_report'
        result['threshold_ms']=manifest['threshold_ms']
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument('directory');a=p.parse_args();value=validate(a.directory);write_json(Path(a.directory)/'validation.json',value);print(json.dumps(value,indent=2))
    if not value['checks_passed']:raise SystemExit(1)
if __name__=='__main__':main()
