import csv
import datetime as dt
import hashlib
import json
import math
import os
import re
import socket
import time
from pathlib import Path

VERSION = 1
ID = re.compile(r'^[A-Za-z0-9_-]{1,100}$')
MAX_DATAGRAM = 8192

def bandwidth_budgets(priority=False):
    # Reserve 1 Mbps and highest HTB priority for management/default traffic.
    return dict(command=5,sensor=2,bulk=2,default=1) if priority else dict(command=2,sensor=2,bulk=5,default=1)

def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat().replace('+00:00', 'Z')

def identifier(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise ValueError('Invalid identifier')
    return value

def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    os.replace(temp, path)

def load_config(path):
    cfg = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if cfg.get('schema_version') != 1 or type(cfg.get('fixture')) is not bool:
        raise ValueError('schema_version=1 and explicit fixture boolean required')
    if cfg.get('fixture') and not cfg.get('run_id', '').startswith('FIXTURE_'):
        raise ValueError('Fixture run_id must begin FIXTURE_')
    identifier(cfg['run_id'])
    if cfg.get('device_id'):
        identifier(cfg['device_id'])
    ports = cfg.get('ports', {})
    if len(set(ports.values())) != len(ports):
        raise ValueError('Service ports must differ')
    for port in ports.values():
        if type(port) is not int or not 1024 <= port <= 65535:
            raise ValueError('Nonprivileged integer ports required')
    for name in ('duration_s',):
        if name in cfg and not 0 < cfg[name] <= 3600:
            raise ValueError('Duration must be in (0,3600] seconds')
    if 'command' in cfg:
        c = cfg['command']
        if not 0 < c['deadline_ms'] <= c['timeout_ms'] <= 60000:
            raise ValueError('Require 0 < deadline <= timeout <= 60000 ms')
        if not 0 < c['interval_ms'] <= 60000:
            raise ValueError('Invalid command interval')
    if 'sensor' in cfg and not 0 < cfg['sensor']['interval_ms'] <= 60000:
        raise ValueError('Invalid sensor interval')
    burst=cfg.get('sensor',{}).get('burst')
    if burst and not (0<burst['active_s']<=burst['period_s']<=3600 and 1<=burst['interval_ms']<=60000):
        raise ValueError('Invalid real traffic burst settings')
    for service in ('command','sensor'):
        if service in cfg and (type(cfg[service]['payload_bytes']) is not int or not 0<=cfg[service]['payload_bytes']<=4096):
            raise ValueError('Payload bytes must be an integer in [0,4096]')
    if 'rtt_report' in cfg:
        r=cfg['rtt_report']
        if not 0<r['interval_ms']<=r['window_ms']<=60000:
            raise ValueError('RTT interval must be positive and no greater than window')
        if 'command' in cfg and math.ceil(r['interval_ms']/cfg['command']['interval_ms'])>40:
            raise ValueError('At most 40 nominal command samples per RTT report')
    offered=cfg.get('bulk',{}).get('offered_mbps')
    if offered is not None and (type(offered) not in (int,float) or not math.isfinite(offered) or not 0<offered<=100):
        raise ValueError('Bulk offered_mbps must be finite in (0,100]')
    buffer=cfg.get('bulk',{}).get('write_buffer_bytes')
    if buffer is not None and (type(buffer) is not int or not 1024<=buffer<=131072):
        raise ValueError('Bulk write buffer must be an integer in [1024,131072]')
    return cfg

def packet(run_id, device, service, fixture, **fields):
    return dict(schema_version=1, fixture=fixture, run_id=run_id,
                device_id=device, service=service, **fields)

def encode(value):
    raw = json.dumps(value, separators=(',', ':'), allow_nan=False).encode()
    if len(raw) > MAX_DATAGRAM:
        raise ValueError('Datagram exceeds size limit')
    return raw

def decode(raw, expected_service=None):
    if len(raw) > MAX_DATAGRAM:
        raise ValueError('Oversize datagram')
    value = json.loads(raw)
    if not isinstance(value, dict) or value.get('schema_version') != 1:
        raise ValueError('Unsupported packet schema')
    identifier(value.get('run_id'))
    identifier(value.get('device_id'))
    if type(value.get('fixture')) is not bool:
        raise ValueError('Missing fixture boolean')
    if value['fixture'] and not value['run_id'].startswith('FIXTURE_'):
        raise ValueError('Unlabelled fixture')
    if expected_service and value.get('service') != expected_service:
        raise ValueError('Wrong service')
    if value.get('service') in ('command', 'sensor'):
        if type(value.get('seq')) is not int or not 0 <= value['seq'] < 2**53:
            raise ValueError('Invalid sequence')
        payload = value.get('payload', '')
        if not isinstance(payload, str) or len(payload.encode()) > 4096:
            raise ValueError('Invalid payload')
    return value

class CsvLog:
    def __init__(self, path, fields):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        # Exclusive creation prevents accidental destruction of an earlier run.
        self.handle = path.open('x', newline='', encoding='utf-8')
        self.fields = fields
        self.writer = csv.DictWriter(self.handle, fieldnames=fields, extrasaction='ignore')
        self.writer.writeheader()
        self.handle.flush()

    def add(self, row):
        self.writer.writerow({k: '' if row.get(k) is None else row.get(k) for k in self.fields})
        self.handle.flush()

    def close(self):
        self.handle.close()

def percentile95(values):
    if not values:
        return None
    ordered = sorted(values)
    return ordered[math.ceil(.95 * len(ordered)) - 1]

def outcome(send_ns, ack_ns, deadline_ms, timeout_ms):
    if ack_ns is None or ack_ns - send_ns > timeout_ms * 1_000_000:
        return 'timeout', None
    elapsed = (ack_ns - send_ns) / 1_000_000
    if elapsed < 0:
        raise ValueError('Negative RTT')
    return ('on_time' if elapsed <= deadline_ms else 'late'), elapsed

def file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def local_info():
    import platform
    from . import __version__
    return dict(hostname=socket.gethostname(), python=platform.python_version(),
                platform=platform.platform(), software_version=__version__, utc=utc(), monotonic_clock=time.get_clock_info('monotonic').implementation)
