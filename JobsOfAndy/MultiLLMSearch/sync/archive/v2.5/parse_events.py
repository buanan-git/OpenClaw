import json

entries = []
with open('.claude/freeze_period.json', 'r', encoding='utf-8') as f:
    for line in f:
        obj = json.loads(line)
        t = obj.get('time','').split('+')[0].replace('T',' ')
        m = obj.get('message','')[:200]
        entries.append(f'{t} | {m}')

import sys
sys.stdout.reconfigure(encoding='utf-8')
with open('.claude/freeze_parsed.txt', 'w', encoding='utf-8') as out:
    out.write('\n'.join(entries))

print(f'Written {len(entries)} entries')