import pandas as pd
from pathlib import Path
acc='0001037389-25-000064'
df=pd.read_csv('/root/2025-q3/COVERPAGE.tsv', sep='\t', dtype=str, low_memory=False)
row=df[df['ACCESSION_NUMBER']==acc]
print(row[['ACCESSION_NUMBER','REPORTCALENDARORQUARTER','ISAMENDMENT','REPORTTYPE','FILINGMANAGER_NAME','FILINGMANAGER_CITY','FILINGMANAGER_STATEORCOUNTRY']].to_string(index=False))
