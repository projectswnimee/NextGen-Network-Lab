"""HTB egress plan, with explicit refusal to replace an existing root qdisc."""
import argparse
import json
import os
import re
import subprocess
import socket
from pathlib import Path
from .common import write_json,bandwidth_budgets
TC='/usr/sbin/tc'

def plan(interface, budgets, cap=10, classifiers=None, equal_video_priority=False):
    if not re.fullmatch(r'[A-Za-z0-9_.-]{1,15}',interface):raise ValueError('Invalid interface')
    if set(budgets)!=set(('command','sensor','bulk','default')):raise ValueError('All four classes required')
    if cap<=0 or any(type(v) not in (int,float) or not .1<=v<=cap for v in budgets.values()) or sum(budgets.values())>cap+1e-9:
        raise ValueError('Positive floors and budgets within parent cap required')
    commands=[[TC,'qdisc','add','dev',interface,'root','handle','1:','htb','default','40'],
        [TC,'class','add','dev',interface,'parent','1:','classid','1:1','htb','rate',f'{cap}mbit','ceil',f'{cap}mbit']]
    for name,num in [('command',10),('sensor',20),('bulk',30),('default',40)]:
        commands.append([TC,'class','add','dev',interface,'parent','1:1','classid',f'1:{num}','htb','rate',f'{budgets[name]}mbit','ceil',f'{cap}mbit','prio',str(0 if name=='default' else 1 if equal_video_priority else num//10)])
        commands.append([TC,'qdisc','add','dev',interface,'parent',f'1:{num}','handle',f'{num}:','fq_codel'])
    classifiers=classifiers or [('17',5005,10),('17',5006,20),('6',5001,30)]
    if len(classifiers)!=3 or any(str(protocol) not in ('6','17') or type(port) is not int or not 1024<=port<=65535 or number not in (10,20,30) for protocol,port,number in classifiers):raise ValueError('Invalid class mapping')
    if len({port for _,port,_ in classifiers})!=3 or {number for _,_,number in classifiers}!={10,20,30}:raise ValueError('Unique ports and all three classes required')
    for protocol,port,number in classifiers:
        commands.append([TC,'filter','add','dev',interface,'parent','1:','protocol','ip','prio','1','u32','match','ip','protocol',protocol,'0xff','match','ip','dport',str(port),'0xffff','flowid',f'1:{number}'])
    return commands

def guard(interface,allow_router=False):
    if os.geteuid()!=0:raise PermissionError('Root needed for tc')
    if interface.startswith('ngv'):return
    if not allow_router or interface!='eth0' or socket.gethostname()!='nextgen-pi4':
        raise ValueError('Router actuation requires verified nextgen-pi4 eth0 and explicit allow_router')
    addresses=json.loads(subprocess.check_output(['ip','-j','-4','addr','show','dev','eth0'],text=True))
    if not any(a['local']=='10.77.20.1' and a['prefixlen']==24 for i in addresses for a in i['addr_info']):
        raise ValueError('Controller Ethernet does not have the expected lab address')

def apply(interface, budgets, state_path,allow_router=False,classifiers=None,cap=10,equal_video_priority=False):
    guard(interface,allow_router)
    path=Path(state_path)
    if path.exists():raise FileExistsError('Shaper ownership state already exists')
    existing=json.loads(subprocess.check_output([TC,'-j','qdisc','show','dev',interface],text=True))
    if any(q.get('kind') not in ('noqueue','pfifo_fast','fq_codel','mq') or (q.get('kind')!='mq' and q.get('handle') not in ('0:',None)) for q in existing):
        raise RuntimeError('Refusing to replace existing qdisc')
    commands=plan(interface,budgets,cap=cap,classifiers=classifiers,equal_video_priority=equal_video_priority)
    commands[0][2]='replace'
    previous_root=next((q['kind'] for q in existing if q.get('root')), 'noqueue')
    try:
        for cmd in commands:subprocess.run(cmd,check=True,capture_output=True,text=True)
    except Exception:
        subprocess.run([TC,'qdisc','del','dev',interface,'root'],capture_output=True)
        if previous_root=='mq':subprocess.run([TC,'qdisc','replace','dev',interface,'root','mq'],check=True)
        raise
    write_json(path,dict(interface=interface,commands=commands,ownership='nextgen-lab-v1',previous_root=previous_root,cap=cap))

def owned(interface,state_path):
    state=json.loads(Path(state_path).read_text())
    current=json.loads(subprocess.check_output([TC,'-j','qdisc','show','dev',interface],text=True))
    if state.get('ownership')!='nextgen-lab-v1' or state.get('interface')!=interface or not any(q.get('root') and q.get('kind')=='htb' and q.get('handle')=='1:' for q in current):
        raise RuntimeError('Shaper ownership/state mismatch; refusing mutation')
    return state

def update(interface,budgets,state_path,allow_router=False,cap=10,equal_video_priority=False):
    guard(interface,allow_router);state=owned(interface,state_path);plan(interface,budgets,cap=cap)
    if not 3.5<=cap<=10:raise ValueError('Bounded lab capacity required')
    parent=[TC,'class','change','dev',interface,'parent','1:','classid','1:1','htb','rate',f'{cap}mbit','ceil',f'{cap}mbit']
    if cap>state.get('cap',10):subprocess.run(parent,check=True,capture_output=True,text=True)
    for name,num in [('command',10),('sensor',20),('bulk',30),('default',40)]:
        subprocess.run([TC,'class','change','dev',interface,'parent','1:1','classid',f'1:{num}','htb','rate',f'{budgets[name]}mbit','ceil',f'{cap}mbit','prio',str(0 if name=='default' else 1 if equal_video_priority else num//10)],check=True,capture_output=True,text=True)
    if cap<=state.get('cap',10):subprocess.run(parent,check=True,capture_output=True,text=True)
    state['cap']=cap;write_json(state_path,state)

def cleanup(interface,state_path,allow_router=False):
    guard(interface,allow_router);state=owned(interface,state_path)
    subprocess.run([TC,'qdisc','del','dev',interface,'root'],check=True,capture_output=True)
    if state.get('previous_root')=='mq':subprocess.run([TC,'qdisc','replace','dev',interface,'root','mq'],check=True,capture_output=True)
    Path(state_path).unlink()

def main():
    p=argparse.ArgumentParser();p.add_argument('--interface',required=True);p.add_argument('--apply',action='store_true');p.add_argument('--state',default='shaper-state.json');a=p.parse_args()
    budgets=bandwidth_budgets()
    if a.apply:apply(a.interface,budgets,a.state)
    else:print(json.dumps(plan(a.interface,budgets),indent=2))
if __name__=='__main__':main()
