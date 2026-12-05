"""Self-contained experiment reports; missing browser observations stay missing."""

import csv,html,json,math,statistics

from pathlib import Path

from .common import write_json



def rows(path):return [json.loads(x) for x in Path(path).read_text().splitlines()] if Path(path).exists() else []

def browser_latest(directory):

 latest={}

 for row in rows(Path(directory)/'receiver/browser.jsonl'):latest[(row['client_id'],row['stream_id'])]=row

 return list(latest.values())

def metrics(directory):

 d=Path(directory);cfg=json.loads((d/'config.json').read_text());summary=json.loads((d/'summary.json').read_text());streams=summary['streams'];sent=sum(s['sent_frames'] for s in streams);inputs=sum(s['input_frames'] for s in streams);packets=sum(s['sent_packets'] for s in streams)

 received=sum(s['complete_frames'] for s in streams);browsers=browser_latest(d);observed=[r for r in browsers if r.get('measurement_version')==2 and r['visible_ms']>=1000];visible=sum(r['visible_ms'] for r in observed);mse=sum((0 if s['all_received_frames_exact_source'] else 65025/10**(s['codec_psnr_db']/10) if s['codec_psnr_db'] is not None else 0)*s['complete_frames'] for s in streams)/received if received else None

 return dict(run_id=cfg['run_id'],policy=cfg['policy'],scenario=cfg['scenario'],workload=cfg['workload'],seed=cfg['seed'],duration_s=cfg['duration_s'],active_streams=cfg.get('active_streams',[1,2,3]),sent_frames=sent,complete_frames=received,input_frames=inputs,intentional_skips=sum(s['intentional_skips'] for s in streams),frame_loss_fraction=sum(s['missing_frames'] for s in streams)/sent if sent else None,packet_loss_fraction=sum(s['missing_packets'] for s in streams)/packets if packets else None,delivered_input_fraction=received/inputs if inputs else None,max_receiver_gap_ms=max(s['max_receiver_gap_ms'] for s in streams),receiver_gaps_over_500ms=sum(s['receiver_gaps_over_500ms'] for s in streams),max_stream_frame_ack_p95_ms=max((s['frame_ack_rtt_p95_ms'] for s in streams if s['frame_ack_rtt_p95_ms'] is not None),default=None),received_quality_frames={str(q):sum(s['received_quality_frames'][str(q)] for s in streams) for q in range(4)},codec_psnr_db=10*math.log10(65025/mse) if mse else None,all_complete_frames_exact_source=mse==0,browser_freeze_fraction=sum(r['freeze_total_ms'] for r in observed)/visible if visible else None,browser_drawn_fps=sum(r['frames_drawn'] for r in observed)/(visible/1000) if visible else None,browser_observed_streams=sorted({r['stream_id'] for r in observed}),browser_observations=browsers,browser_metrics_available=bool(observed))

def run_report(directory):

 d=Path(directory);result=metrics(d);write_json(d/'metrics.json',result);cfg=json.loads((d/'config.json').read_text());summary=json.loads((d/'summary.json').read_text());run=json.loads((d/'run.json').read_text());history=rows(d/'allocations.jsonl');svg=''

 if history:

  import matplotlib

  matplotlib.use('Agg')

  from matplotlib import pyplot as plt

  fig,axes=plt.subplots(3,1,figsize=(11,8),sharex=True)

  xs=[r['elapsed_s'] for r in history]

  for i in range(3):

   axes[0].plot(xs,[r['received_mbps'][i] for r in history],label='Pi'+str(i+1)+' received')

   axes[1].plot(xs,[r['requested_floors_mbps'][i] for r in history],label='Pi'+str(i+1)+' requested floor')

   axes[2].step(xs,[r.get('delivered_quality_levels',r['source_quality'])[i] for r in history],where='post',label='Pi'+str(i+1)+' last delivered quality')

  axes[0].plot(xs,[r['capacity_mbps'] for r in history],'k--',label='Configured cap');axes[0].set_ylabel('Estimated Mbit/s');axes[1].set_ylabel('Mbit/s');axes[2].set_ylabel('Quality level0â€“3');axes[2].set_xlabel('Windows receiver elapsed seconds')

  for ax in axes:ax.grid(alpha=.2);ax.legend(loc='upper right',fontsize=8,ncol=2)

  fig.tight_layout();fig.savefig(d/'timeline.svg');plt.close(fig);svg=(d/'timeline.svg').read_text(encoding='utf-8');svg=svg[svg.index('<svg'):]

 cells=[]

 for s in summary['streams']:

  cells.append('<tr>'+''.join('<td>'+html.escape(str(v))+'</td>' for v in [s['stream_id'],s['input_frames'],s['intentional_skips'],s['sent_frames'],s['complete_frames'],s['missing_packets'],round(100*s['frame_loss_fraction'],3) if s['frame_loss_fraction'] is not None else 'missing',s['received_quality_frames'],round(s['codec_psnr_db'],2) if s['codec_psnr_db'] is not None else 'exact source' if s['all_received_frames_exact_source'] else 'missing',round(s['frame_ack_rtt_p95_ms'],2) if s['frame_ack_rtt_p95_ms'] is not None else 'missing'])+'</tr>')

 browser='<p>No browser playback observations collected for this run. Receiver arrival gaps are not browser freeze measurements.</p>'

 if result['browser_observations']:

  browser='<p>Version2 observes document visibility and canvas intersection. Short samples with less than1s of visible time and older/unversioned entries are excluded from aggregate browser metrics. Older/unversioned entries count canvas draws while the document was visible; they do not establish that the canvas was on screen.</p><pre>'+html.escape(json.dumps(result['browser_observations'],indent=2))+'</pre>'

 recovery=[]

 for i in cfg.get('active_streams',[1,2,3]):

  src=json.loads((d/('sender-'+str(i))/'sender.json').read_text());sent=rows(d/('sender-'+str(i))/'frames.jsonl');events=src['events'];restores=[e['elapsed_s'] for e in events if e['event']=='feedback_restored']

  regained=[dict(feedback_restored_elapsed_s=t,first_higher_quality_after_restore_s=next((max(0,r['elapsed_s']-t) for r in sent if r['kind']=='sent' and r['elapsed_s']>=t and r['quality']>0),None)) for t in restores]

  recovery.append(dict(stream_id=i,source_events=events,quality_recovery=regained))

 write_json(d/'recovery.json',dict(faults_are_planned_application_pause_and_feedback_outage_not_physical_disconnection=True,streams=recovery))

 style='body{font:15px system-ui;max-width:1250px;margin:35px auto;padding:0 20px;color:#18334a}table{border-collapse:collapse;width:100%;font-size:13px}th,td{border:1px solid #c6d4dc;padding:8px;text-align:left}th{background:#edf4f7}pre{white-space:pre-wrap;background:#f1f5f7;padding:15px}svg{width:100%;height:auto}h1{color:#126b64}'

 body=f'<h1>Network Challenge / {html.escape(result["run_id"])}</h1><p>Complete: {run["complete"]}. Policy: {html.escape(cfg["policy"])}. Scenario: {html.escape(cfg["scenario"])}. Workload: {html.escape(cfg["workload"])}. Seed: {cfg["seed"]}. Active sources: {cfg.get("active_streams",[1,2,3])}.</p><p>All policies share the same source adaptation. Fixed uses equal floors; reactive uses the latest measured nominal demand; ML uses a causal forecast of nominal demand. Configured shaping capacity is not measured Wi-Fi capacity.</p>'+svg+'<h2>Reconciled delivery and intentional adaptation</h2><table><tr>'+''.join('<th>'+h+'</th>' for h in ['Pi','Input frames','Intentional skips','Sent','Complete','Missing packets','Sent-frame loss%','Received quality counts','Codec PSNR dB','Frame ACK p95 ms'])+'</tr>'+''.join(cells)+'</table><p>Codec PSNR compares successfully received frames with their original reference; missing frames are excluded and reported separately. ACK RTT includes frame transmission and assembly, not one-way or glass-to-glass delay. Quality0 is240x135/q30;1 is360x202/q40;2 is480x270/q55;3 uses original480x270 JPEG bytes.</p><h2>Actual browser observations</h2>'+browser+'<h2>Recovery evidence</h2><pre>'+html.escape(json.dumps(recovery,indent=2))+'</pre><h2>Configuration and provenance</h2><pre>'+html.escape(json.dumps(cfg,indent=2))+'</pre>'

 (d/'report.html').write_text('<!doctype html><html><head><meta charset="utf-8"><title>Network Challenge report</title><style>'+style+'</style></head><body>'+body+'</body></html>',encoding='utf-8');return result



def comparison_report(plan,directory):

 d=Path(directory);d.mkdir(parents=True,exist_ok=True);allrows=[]

 for item in plan['runs']:

  run=Path(plan['root'])/'results/challenge'/item['run_id']

  if (run/'run.json').exists() and json.loads((run/'run.json').read_text())['complete']:allrows.append(run_report(run))

 groups=[]

 for scenario in sorted({x['scenario'] for x in allrows}):

  for policy in ('fixed','reactive','ml'):

   items=[r for r in allrows if r['scenario']==scenario and r['policy']==policy]

   if not items:continue

   row=dict(scenario=scenario,policy=policy,n_runs=len(items))

   for key in ('frame_loss_fraction','packet_loss_fraction','delivered_input_fraction','max_receiver_gap_ms','max_stream_frame_ack_p95_ms','codec_psnr_db','browser_freeze_fraction','browser_drawn_fps'):

    values=[r[key] for r in items if r[key] is not None];row[key]=dict(mean=statistics.mean(values),min=min(values),max=max(values)) if values else None

   groups.append(row)

 complete=len(allrows)==len(plan['runs']);result=dict(complete=complete,planned_runs=len(plan['runs']),accepted_runs=len(allrows),active_streams=plan.get('active_streams',[1,2,3]),excluded_attempts=[r for item in plan['runs'] for r in item.get('excluded_attempts',[])],groups=groups,runs=allrows,limitation='Small single-site engineering comparison. Equal source adaptation across policies; whole-run units, paired seeds and balanced execution order. No statistical superiority or independent-site validation is established.')

 write_json(d/'comparison.json',result)

 keys=['run_id','policy','scenario','workload','seed','active_streams','frame_loss_fraction','packet_loss_fraction','delivered_input_fraction','max_receiver_gap_ms','max_stream_frame_ack_p95_ms','codec_psnr_db','browser_freeze_fraction','browser_drawn_fps','browser_metrics_available']

 with (d/'comparison.csv').open('w',newline='') as f:

  writer=csv.DictWriter(f,keys,extrasaction='ignore');writer.writeheader();writer.writerows(allrows)

 chart=''

 if groups:

  import matplotlib

  matplotlib.use('Agg')

  from matplotlib import pyplot as plt

  conditions=sorted({g['scenario'] for g in groups});fig,axes=plt.subplots(1,3,figsize=(14,4));palette=['#478a95','#d8a252','#6779aa']

  for ax,key,title,scale in zip(axes,['browser_freeze_fraction','delivered_input_fraction','codec_psnr_db'],['Observed browser freeze (%)','Delivered input frames (%)','Received-frame codec PSNR (dB)'],[100,100,1]):

   for k,policy in enumerate(('fixed','reactive','ml')):

    positions=[];means=[];below=[];above=[]

    for index,condition in enumerate(conditions):

     g=next((g for g in groups if g['scenario']==condition and g['policy']==policy),None)

     if not g or g[key] is None:continue

     m=g[key];positions.append(index+(k-1)*.23);means.append(m['mean']*scale);below.append(max(0,(m['mean']-m['min'])*scale));above.append(max(0,(m['max']-m['mean'])*scale))

    ax.bar(positions,means,width=.21,yerr=[below,above] if means else None,capsize=3,color=palette[k],label=policy)

   ax.set_xticks(range(len(conditions)),[c.replace('_',' ') for c in conditions]);ax.set_title(title,fontsize=10);ax.grid(axis='y',alpha=.2);ax.set_axisbelow(True)

  axes[0].legend(fontsize=8);fig.suptitle('Two-generator pilot' if len(plan.get('active_streams',[1,2,3]))==2 else 'Three-generator pilot');fig.text(.5,.01,'Bars: mean per-run metrics. Whiskers: observed minimum–maximum, not confidence intervals.',ha='center',fontsize=9);fig.tight_layout(rect=(0,.04,1,.93));fig.savefig(d/'comparison.svg');plt.close(fig);chart=(d/'comparison.svg').read_text(encoding='utf-8');chart=chart[chart.index('<svg'):]

 def display(group,key,scale=1):

  m=group[key]

  return 'not observed' if m is None else f"{m['mean']*scale:.3f} [{m['min']*scale:.3f}, {m['max']*scale:.3f}]"

 active=plan.get('active_streams',[1,2,3]);body='<h1>Network Challenge comparison</h1><p>Accepted '+str(len(allrows))+' of '+str(len(plan['runs']))+' planned runs. Active generator IDs: '+html.escape(str(active))+'.</p>'

 if len(active)==2:body+='<p><strong>Degraded topology: Pi3 was isolated because its power could not be repaired during this session. These are Pi1/Pi2 + controller results, not acceptance of a three-generator comparison.</strong></p>'

 body+='<p>'+html.escape(result['limitation'])+'</p><p>Nominal input demand, source adaptation, completed frames, codec fidelity and browser canvas freezes measure different things. No single score establishes a winning policy. Browser summaries require visible version2 samples.</p>'+chart+'<h2>Means and observed ranges</h2><p>Each cell shows mean [minimum, maximum] across whole runs. These are not confidence intervals.</p><table><tr>'+''.join('<th>'+h+'</th>' for h in ['Condition','Policy','Runs','Sent-frame loss%','Delivered inputs%','Browser freeze%','Codec PSNR dB','Browser frames/s'])+'</tr>'

 for g in groups:body+='<tr>'+''.join('<td>'+html.escape(str(v))+'</td>' for v in [g['scenario'],g['policy'],g['n_runs'],display(g,'frame_loss_fraction',100),display(g,'delivered_input_fraction',100),display(g,'browser_freeze_fraction',100),display(g,'codec_psnr_db'),display(g,'browser_drawn_fps')])+'</tr>'

 body+='</table><p>Codec PSNR excludes missing frames. A low-freeze result can trade off image quality; inspect both. A two-source workload may underload the configured cap. Interactive polling and local preview are part of this protocol.</p><p><a href="comparison.csv">Download per-run CSV</a> · <a href="comparison.svg">Download chart SVG</a> · <a href="comparison.json">Full comparison JSON</a></p><details><summary>Individual run records</summary><table><tr>'+''.join('<th>'+x+'</th>' for x in keys)+'</tr>'

 for row in allrows:body+='<tr>'+''.join('<td>'+html.escape(str(row[x]))+'</td>' for x in keys)+'</tr>'

 body+='</table></details>'

 (d/'report.html').write_text('<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Challenge comparison</title><style>body{font:15px/1.6 system-ui;max-width:1400px;margin:30px auto;padding:0 22px;color:#18334a}h1{color:#126b64}table{border-collapse:collapse;width:100%;font-size:13px}td,th{padding:9px;border:1px solid #c7d4dc;text-align:left}th{background:#edf4f7}svg{width:100%;height:auto}details{overflow-x:auto;margin-top:25px}a{color:#126b64}</style></head><body>'+body+'</body></html>',encoding='utf-8');return result





def failure_report(directory):

 d=Path(directory);run=json.loads((d/'run.json').read_text());health=json.loads((d/'health-validation.json').read_text())

 (d/'report.html').write_text('<!doctype html><meta charset="utf-8"><title>Excluded challenge attempt</title><h1>Excluded attempt: '+html.escape(d.name)+'</h1><p>No accepted performance result is asserted. Original evidence is retained.</p><pre>'+html.escape(json.dumps(dict(run=run,health=health),indent=2))+'</pre>',encoding='utf-8')
