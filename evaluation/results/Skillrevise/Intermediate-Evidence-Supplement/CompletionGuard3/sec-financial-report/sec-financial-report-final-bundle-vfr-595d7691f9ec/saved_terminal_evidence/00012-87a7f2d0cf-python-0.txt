import pandas as pd
acc='0001193125-25-282901'
df=pd.read_csv('/root/2025-q3/COVERPAGE.tsv', sep='\t', dtype=str, low_memory=False)
row=df[df['ACCESSION_NUMBER']==acc]
print(row[['ACCESSION_NUMBER','REPORTCALENDARORQUARTER','ISAMENDMENT','REPORTTYPE','FILINGMANAGER_NAME','FILINGMANAGER_CITY','FILINGMANAGER_STATEORCOUNTRY','DATEREPORTED']].to_string(index=False))
