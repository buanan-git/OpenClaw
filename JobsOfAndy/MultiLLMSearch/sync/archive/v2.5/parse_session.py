import json

with open('D:/tmp/openclaw/openclaw-2026-05-03.log', 'r', encoding='utf-8') as f:
    lines = f.readlines()

session_id = '46767a0b-8b24-46ee-b140-54e4c69cc190'
run_id = 'a1f3cc77-8977-454e-927a-e57a1d3cab16'

entries = []
for line in lines:
    line = line.strip()
    if not line: continue
    try:
        obj = json.loads(line)
        msg = obj.get('message','')
        t = obj.get('time','').split('+')[0].replace('T',' ')
        if session_id in msg or run_id in msg:
            entries.append(f'{t} | {msg[:300]}')
    except:
        pass

with open('D:/OpenClaw/JobsOfAndy/.claude/freeze_session_detail.txt', 'w', encoding='utf-8') as f:
    f.write(f'Session: {session_id}\nRun: {run_id}\nTotal entries: {len(entries)}\n\n')
    f.write('\n'.join(entries))

print(f'Written {len(entries)} entries')