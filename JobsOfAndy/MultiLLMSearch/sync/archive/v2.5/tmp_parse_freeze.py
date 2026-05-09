import json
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

print(f'Total entries 22:00-22:35: {len(events)}')
print()

shown = 0
for dt, msg, level in events:
    if 'liveness' in msg: continue
    if level == 'DEBUG': continue
    print(f'{dt.strftime("%H:%M:%S")} [{level}] {msg[:200]}')
    shown += 1

print(f'\nTotal non-debug unique events: {shown}')
print()

# Now let's see specifically what's happening RIGHT before the big freeze
# Find the first liveness warning with high delay
print('=== First high-delay liveness warnings ===')
for dt, msg, level in events:
    if 'liveness' in msg and 'eventLoopDelayMaxMs' in msg:
        try:
            ms = msg.split('eventLoopDelayMaxMs=')[1].split()[0]
            util = msg.split('eventLoopUtilization=')[1].split()[0]
            active = msg.split('active=')[1].split()[0]
            if float(ms) > 5000:
                print(f'{dt.strftime("%H:%M:%S")} | delay={ms}ms | util={util} | active={active}')
        except:
            pass