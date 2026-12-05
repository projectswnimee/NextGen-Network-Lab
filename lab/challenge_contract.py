"""Versioned, bounded challenge inputs and causal allocation helpers (stdlib)."""
import math,random
VERSION=1
POLICIES=('fixed','reactive','ml')
SCENARIOS={
 'capacity_drop':dict(title='Link squeeze: 10 → 4.5 → 10 Mbit/s',caps=[(0,10),(.25,4.5),(.67,10)],fault=False),
 'busy_link':dict(title='Busy link: 10 → 3.5 → 7 Mbit/s',caps=[(0,10),(.20,3.5),(.70,7)],fault=False),
 'recovery':dict(title='Recovery: paused source + missing control feedback',caps=[(0,10),(.25,4.5),(.75,10)],fault=True),
 'steady':dict(title='Steady 10 Mbit/s for demand collection',caps=[(0,10)],fault=False),
}
WORKLOADS=('waves','bursts','steps','surprise')
def validate(duration,scenario,workload,policy,seed):
 if type(duration) is not int or not 20<=duration<=60 or scenario not in SCENARIOS or workload not in WORKLOADS or policy not in POLICIES or type(seed) is not int or not 0<=seed<=100000:raise ValueError('Invalid challenge settings')
def capacity(scenario,elapsed,duration):
 stages=SCENARIOS[scenario]['caps'];return next(v for at,v in reversed(stages) if elapsed>=at*duration)
def faults(scenario,elapsed,duration,stream=None):
 if not SCENARIOS[scenario]['fault']:return dict(source_pause=False,feedback_outage=False)
 f=elapsed/duration;return dict(source_pause=stream==2 and .30<=f<.42,feedback_outage=.52<=f<.66)
def demand_fps(workload,elapsed,stream,seed):
 # This generates synthetic application inputs; it is never used by the predictor.
 phase=seed*.37+stream*2.094
 if workload=='waves':return 8+4*math.sin(2*math.pi*elapsed/14+phase)
 if workload=='steps':return (5,12,7,11)[int(elapsed/5+stream-1)%4]
 rng=random.Random(seed*997+stream*71+int(elapsed/(2.5 if workload=='bursts' else 1.4)))
 return rng.choice((4,6,8,12) if workload=='bursts' else (3,5,10,12))
def shares(values,cap):
 if not math.isfinite(cap) or not 3.5<=cap<=10 or len(values)!=3 or any(not math.isfinite(x) or x<0 for x in values):raise ValueError('Invalid allocation')
 available=cap-1;minimum=.4;total=sum(values)
 result=[minimum+(available-3*minimum)*(v/total if total else 1/3) for v in values]
 result=[round(x,6) for x in result];result[-1]=round(available-sum(result[:2]),6);return result
def smooth(old,target,cap,step=.3):
 # Capacity changes take precedence over ordinary smoothing and preserve all floors.
 if len(target)!=3 or any(not math.isfinite(v) or v<.4 for v in target) or abs(sum(target)-(cap-1))>1e-5:raise ValueError('Invalid target floors')
 if abs(sum(old)-(cap-1))>1e-5:return list(target)
 lo=[max(.4,x-step) for x in old];hi=[x+step for x in old];a=-20;b=20
 for _ in range(60):
  shift=(a+b)/2;out=[max(l,min(h,t+shift)) for l,h,t in zip(lo,hi,target)]
  if sum(out)>cap-1:b=shift
  else:a=shift
 out=[round(x,6) for x in out];out[-1]=round(cap-1-sum(out[:2]),6);return out

def consecutive_rates(previous,current,rates):
 if previous is None:return []
 dt=current['elapsed_s']-previous['elapsed_s'];delta=current['nominal_wire_bytes']-previous['nominal_wire_bytes']
 if dt<.25 or current['report_seq']!=previous['report_seq']+1 or delta<0:return []
 return (rates+[delta*8e-6/dt])[-3:]
