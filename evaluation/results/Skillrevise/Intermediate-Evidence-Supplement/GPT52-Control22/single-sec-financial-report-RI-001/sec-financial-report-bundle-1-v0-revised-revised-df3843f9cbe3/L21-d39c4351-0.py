import pandas as pd
cusip='69608A108'
q='2025-q3'
inf=pd.read_csv(f'/root/{q}/INFOTABLE.tsv', sep='\t', dtype={'CUSIP':str,'ACCESSION_NUMBER':str})
inf['VALUE']=inf['VALUE'].astype(float)
sub=inf[inf['CUSIP'].str.upper()==cusip]
print('rows', len(sub))
top=sub.groupby('ACCESSION_NUMBER', as_index=False)['VALUE'].sum().sort_values('VALUE', ascending=False).head(10)
print(top.head(10).to_string(index=False))

cov=pd.read_csv(f'/root/{q}/COVERPAGE.tsv', sep='\t', dtype=str)
name_map=cov.set_index('ACCESSION_NUMBER')['FILINGMANAGER_NAME'].to_dict()

top3=top.head(3)
for i,(acc,val) in enumerate(zip(top3['ACCESSION_NUMBER'], top3['VALUE']), start=1):
    print(i, acc, val, name_map.get(acc))
