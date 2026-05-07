import json, sys, os

log_path = r'D:\tmp\openclaw\openclaw-2026-05-03.log'

with open(log_path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Extract all liveness warnings in chronological order
liveness = []
for line in lines:
    line = line.strip()
    if not line or 'liveness warning' not in line:
        continue
    try:
        obj = json.loads(line)
        msg = obj.get('message', '')
        if 'liveness' in msg:
            liveness.append((obj.get('time',''), msg))
    except:
        pass

print(f'Total liveness warnings: {len(liveness)}')
print()

# Group consecutive liveness into "clusters" with gaps > 120s = new session
prev_time = None
cluster = 0
for t, m in liveness:
    # t is like "2026-05-03T22:06:34.268+08:00"
    if prev_time and t != prev_time:
        try:
            from datetime import datetime
            tf = datetime.fromisoformat(t)
            pf = datetime.fromisoformat(prev_time)
            gap = (tf - pf).total_seconds()
            if gap > 120:
                cluster += 1
                print(f'\n=== Cluster {cluster} (gap {gap:.0f}s from previous) ===')
        except:
            pass
    print(f'  {t} | maxDelay={m.split("eventLoopDelayMaxMs=")[1].split()[0] if "eventLoopDelayMaxMs=" in m else "?"}')
    prev_time = t

print(f'\n\n--- Event summary ---')

# Check for key events
shutdowns = []
readys = []
http_servers = []
config_write = []
pairing = []
models_list_slow = []

for line in lines:
    line = line.strip()
    if not line:
        continue
    try:
        obj = json.loads(line)
        msg = obj.get('message', '')
        t = obj.get('time', '')
        if 'shutdown started' in msg:
            shutdowns.append((t, msg))
        if 'gateway.*ready' in msg or msg == 'ready':
            readys.append((t, msg))
        if 'http server listening' in msg:
            http_servers.append((t, msg))
        if 'Config write rejected' in msg or 'config change detected' in msg:
            config_write.append((t, msg))
        if 'pairing required' in msg or 'device metadata upgrade' in msg:
            pairing.append((t, msg))
        if 'models.list' in msg and ('ms' in msg):
            models_list_slow.append((t, msg))
    except:
        pass

for label, events in [('Shutdowns', shutdowns), ('Ready', readys),
                        ('HTTP server', http_servers), ('Config changes', config_write),
                        ('Pairing events', pairing)]:
    if events:
        print(f'\n{label}:')
        for t, m in events[-5:]:
            print(f'  {t} | {m[:100]}')

print('\nmodels.list response times:')
for t, m in models_list_slow[-5:]:
    print(f'  {t} | {m}')