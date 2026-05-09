import json

with open(r'D:\tmp\openclaw\openclaw-2026-05-03.log', 'r', encoding='utf-8') as f:
    lines = f.readlines()

liveness = []
for line in lines:
    line = line.strip()
    if not line:
        continue
    try:
        obj = json.loads(line)
        if 'liveness warning' in obj.get('message', ''):
            liveness.append((obj.get('time',''), obj.get('message','')))
    except:
        pass

print(f'Total liveness warnings: {len(liveness)}')
print()
print('First 5:')
for t, m in liveness[:5]:
    print(t, '|', m)
print()
print('Last 10:')
for t, m in liveness[-10:]:
    print(t, '|', m)