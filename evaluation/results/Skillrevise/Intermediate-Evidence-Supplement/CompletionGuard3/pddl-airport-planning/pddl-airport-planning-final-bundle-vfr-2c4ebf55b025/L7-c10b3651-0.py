from pathlib import Path
for fn in ['airport/domain01.pddl','airport/task01.pddl','airport/domain02.pddl','airport/task02.pddl']:
    txt=Path(fn).read_text(errors='ignore').splitlines()
    head='\n'.join(txt[:60])
    print('====',fn,'====')
    print(head)
