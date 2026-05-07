import json, os
from datetime import datetime, timezone, timedelta

with open('D:/tmp/openclaw/openclaw-2026-05-03.log', 'r', encoding='utf-8') as f:
    lines = f.readlines()

cst = timezone(timedelta(hours=8))
events = []
for line in lines:
    line = line.strip()
    if not line: continue
    try:
        obj = json.loads(line)
        t_utc = obj.get('time','')
        msg = obj.get('message','')
        if t_utc:
            dt = datetime.fromisoformat(t_utc.replace('Z','+00:00'))
            t_cst = dt.astimezone(cst)
            h = t_cst.hour
            if h == 22 and t_cst.minute >= 0 and t_cst.minute <= 35:
                events.append((t_cst, msg, obj.get('_meta',{}).get('logLevelName','?')))
    except:
        pass

out = []
out.append(f'Total entries 22:00-22:35: {len(events)}')
out.append('')

shown = 0
for dt, msg, level in events:
    if 'liveness' in msg: continue
    if level == 'DEBUG': continue
    out.append(f'{dt.strftime("%H:%M:%S")} [{level}] {msg[:200]}')
    shown += 1

out.append(f'\nTotal non-debug unique events: {shown}')
out.append('')
out.append('=== First high-delay liveness warnings ===')
for dt, msg, level in events:
    if 'liveness' in msg and 'eventLoopDelayMaxMs' in msg:
        try:
            ms = msg.split('eventLoopDelayMaxMs=')[1].split()[0]
            util = msg.split('eventLoopUtilization=')[1].split()[0]
            active = msg.split('active=')[1].split()[0]
            if float(ms) > 5000:
                out.append(f'{dt.strftime("%H:%M:%S")} | delay={ms}ms | util={util} | active={active}')
        except:
            pass

# Also check: what plugins were active
out.append('')
out.append('=== Plugin loading events ===')
for dt, msg, level in events:
    if '[plugins]' in msg and ('loading' in msg or 'installed' in msg or 'staging' in msg):
        out.append(f'{dt.strftime("%H:%M:%S")} | {msg[:200]}')

out.append('')
out.append('=== Connection/disconnection events ===')
for dt, msg, level in events:
    low = msg.lower()
    if any(k in low for k in ['connect', 'disconnect', 'close', 'error', 'pair', 'models', 'http', 'shutdown', 'ready']):
        if 'liveness' not in msg:
            out.append(f'{dt.strftime("%H:%M:%S")} [{level}] {msg[:200]}')

outpath = r'D:\OpenClaw\JobsOfAndy\.claude\freeze_output.txt'
with open(outpath, 'w', encoding='utf-8') as f:
    f.write('\n'.join(out))
print(f'Written to {outpath}')
print(f'Total lines: {len(out)}')