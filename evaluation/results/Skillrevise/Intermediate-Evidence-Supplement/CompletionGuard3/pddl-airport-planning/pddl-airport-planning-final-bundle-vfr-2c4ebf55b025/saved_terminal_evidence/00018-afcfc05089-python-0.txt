from pathlib import Path
p=Path('/usr/local/lib/python3.12/dist-packages/pyperplan/planner.py')
lines=p.read_text().splitlines()
for i in range(175, 220):
    if i >= len(lines): break
    print(f'{i+1:4d}: {lines[i]}')
