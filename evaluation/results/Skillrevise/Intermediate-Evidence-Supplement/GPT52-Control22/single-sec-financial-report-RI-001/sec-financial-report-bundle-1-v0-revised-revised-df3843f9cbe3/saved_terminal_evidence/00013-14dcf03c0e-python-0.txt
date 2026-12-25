import pandas as pd
import re
path='/root/2025-q3/COVERPAGE.tsv'
df=pd.read_csv(path, sep='\t', dtype=str)
mask=df['FILINGMANAGER_NAME'].str.contains('Renaissance Technologies', case=False, na=False)
sub=df[mask][['ACCESSION_NUMBER','FILINGMANAGER_NAME','ISAMENDMENT','FORM13FFILENUMBER','REPORTCALENDARORQUARTER']]
print('matches:', len(sub))
print(sub.head(50).to_string(index=False))
