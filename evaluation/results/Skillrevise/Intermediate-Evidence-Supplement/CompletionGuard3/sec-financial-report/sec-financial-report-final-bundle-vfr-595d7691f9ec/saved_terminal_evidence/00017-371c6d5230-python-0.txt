import json
from pathlib import Path
obj=json.loads(Path('/root/2025-q3/FORM13F_metadata.json').read_text())
# build map: table url->columns
for tbl in obj['tables']:
    url = tbl.get('url')
    if url in ('INFOTABLE.tsv','SUMMARYPAGE.tsv','COVERPAGE.tsv'):
        print('\nTABLE', url)
        cols = tbl['tableSchema']['columns']
        for c in cols:
            name=c.get('name')
            if name in ('VALUE','TABLEVALUETOTAL','TABLEENTRYTOTAL','CUSIP','ACCESSION_NUMBER','NAMEOFISSUER'):
                print(name, '-', c.get('description'))
