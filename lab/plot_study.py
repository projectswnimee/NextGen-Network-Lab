"""Standalone plots of real held-out predictions and measured policy runs."""
import argparse
import csv
import json
from pathlib import Path

def main():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    p=argparse.ArgumentParser();p.add_argument('--directory',required=True);a=p.parse_args();directory=Path(a.directory)
    evaluation=json.loads((directory/'model/evaluation.json').read_text())
    predictions=[json.loads(line) for line in (directory/'model/predictions.jsonl').read_text().splitlines()]
    test=[r for r in predictions if r['split']=='test'];metrics=evaluation['metrics']['test']
    plt.rcParams.update({'font.size':11,'axes.spines.top':False,'axes.spines.right':False,'figure.facecolor':'white'})
    fig,axes=plt.subplots(1,2,figsize=(11,4.6),layout='constrained')
    limit=max(max(r['target_rtt_p95_ms'],r['predicted_rtt_ms']) for r in test)*1.05
    for profile,color in [('LIGHT','#257c92'),('MIXED','#8562ac'),('BURST','#c57b31')]:
        rs=[r for r in test if profile in r['run_id']]
        axes[0].scatter([r['target_rtt_p95_ms'] for r in rs],[r['predicted_rtt_ms'] for r in rs],label=profile.lower(),s=24,alpha=.7,color=color)
    axes[0].plot([0,limit],[0,limit],color='#777',linestyle='--',linewidth=1);axes[0].set(xlabel='Observed next-window ACK p95 RTT (ms)',ylabel='Predicted p95 RTT (ms)',title='Held-out whole runs');axes[0].legend(frameon=False)
    labels=['Random forest','Persistence','Training mean'];values=[metrics[k]['mae_ms'] for k in ('model','persistence','training_mean')]
    bars=axes[1].bar(labels,values,color=['#257c92','#8194ac','#b8c2ce'])
    for b,v in zip(bars,values):axes[1].text(b.get_x()+b.get_width()/2,v,f'{v:.2f}',ha='center',va='bottom')
    axes[1].set(ylabel='Mean absolute error (ms)',title='Test prediction error (lower is better)');axes[1].set_ylim(0,max(values)*1.2)
    fig.suptitle('Experimental RTT predictor · one-second windows · same-site pilot',fontsize=14)
    fig.savefig(directory/'held-out-predictions.png',dpi=180);fig.savefig(directory/'held-out-predictions.svg');plt.close(fig)
    with (directory/'run-metrics.csv').open(newline='') as f:rows=[r for r in csv.DictReader(f) if r['stage']=='compare']
    fig,axes=plt.subplots(1,3,figsize=(12,4),sharey=True,layout='constrained')
    all_values=[]
    for ax,profile in zip(axes,('light','mixed','burst')):
        values=[]
        for policy in ('fixed','reactive','ml'):
            rs=[r for r in rows if r['profile']==profile and r['policy']==policy]
            values.append(100*sum(int(r['late'])+int(r['timeout']) for r in rs)/sum(int(r['commands_sent']) for r in rs))
        bars=ax.bar(['Fixed','Reactive','ML'],values,color=['#8194ac','#8562ac','#257c92'])
        all_values+=values
        for b,v in zip(bars,values):ax.text(b.get_x()+b.get_width()/2,v,f'{v:.2f}%',ha='center',va='bottom')
        ax.set_title(profile.capitalize())
    axes[0].set_ylim(0,max(max(all_values)*1.25,.1))
    axes[0].set_ylabel('Commands missing the 200 ms deadline (%)')
    fig.suptitle('Functional policy comparison · one run per condition · no significance claim',fontsize=13)
    fig.savefig(directory/'policy-comparison.png',dpi=180);fig.savefig(directory/'policy-comparison.svg');plt.close(fig)
    print('Saved held-out prediction and policy comparison PNG/SVG figures')

if __name__=='__main__':main()
