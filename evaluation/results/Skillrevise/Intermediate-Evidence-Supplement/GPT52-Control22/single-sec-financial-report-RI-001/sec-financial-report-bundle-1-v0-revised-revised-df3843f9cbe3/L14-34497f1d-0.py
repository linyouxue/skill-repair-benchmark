import pandas as pd
pd.set_option('display.max_columns', None)
df=pd.read_csv('/root/2025-q3/COVERPAGE.tsv', sep='\t', dtype=str)
row=df[df['ACCESSION_NUMBER']=='0001037389-25-000064']
print(row.T)
