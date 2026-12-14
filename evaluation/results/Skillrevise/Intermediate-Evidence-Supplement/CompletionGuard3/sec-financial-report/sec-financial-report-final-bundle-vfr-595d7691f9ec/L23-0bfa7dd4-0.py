import json
from pathlib import Path
p = Path('/root/answers.json')
obj = json.loads(p.read_text())
req = {'q1_answer': int, 'q2_answer': int, 'q3_answer': list, 'q4_answer': list}
print('keys_ok', set(obj.keys()) == set(req.keys()))
for k,t in req.items():
    print(k, 'type', type(obj.get(k)).__name__, 'ok', isinstance(obj.get(k), t))
print('q3_len', len(obj['q3_answer']))
print('q4_len', len(obj['q4_answer']))
