import pandas as pd
from pathlib import Path
Q2 = Path('/root/2025-q2/COVERPAGE.tsv')
df = pd.read_csv(Q2, sep='\t', dtype=str, low_memory=False)
accs = ['0000950123-25-008361','0000950123-25-008343']
sub = df[df['ACCESSION_NUMBER'].isin(accs)].copy()
cols = ['ACCESSION_NUMBER','REPORTCALENDARORQUARTER','ISAMENDMENT','AMENDMENTNO','AMENDMENTTYPE','DATEREPORTED','FILINGMANAGER_NAME','FILINGMANAGER_CITY','FILINGMANAGER_STATEORCOUNTRY','REPORTTYPE','FORM13FFILENUMBER','SECFILENUMBER']
print('rows', len(sub))
print(sub[cols].to_string(index=False))
