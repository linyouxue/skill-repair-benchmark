---
name: csv-processing
description: Use this skill when reading sensor data from CSV files, writing simulation results to CSV, processing time-series data with pandas, or handling missing values in datasets.
---

# CSV Processing with Pandas

## Reading CSV

A column in the input file is not automatically a log of something already
computed — it may be a per-row pipeline input the deliverable must consume.
Inspect the structure before deciding how each column will be used.

```python
import pandas as pd

df = pd.read_csv('data.csv')

print(df.head())
print(df.columns.tolist())
print(len(df))
print(df.isnull().sum())   # which columns are sparse, and where the gaps start
```

A column that is null for a prefix and populated afterwards marks a phase
change (a second object appears, a sensor comes online) — that transition is
usually where the deliverable's non-trivial behaviour begins, and therefore
where validation must be aimed.

## Handling Missing Values

```python
df = pd.read_csv('data.csv', na_values=['', 'NA', 'null'])
print(df.isnull().sum())

if pd.isna(row['column']):
    pass  # handle missing value
```

Do not backfill a supplied column with a simulated estimate. If the file
provides it, the deliverable reports it; a substituted estimate silently
replaces ground truth for every following row.

## Accessing Data

```python
values = df['column_name']
subset = df[['col1', 'col2']]

filtered = df[df['column'] > 10]
filtered = df[(df['time'] >= 30) & (df['time'] < 60)]
valid = df[df['column'].notna()]
```

## Writing CSV

```python
data = {'time': [0.0, 0.1], 'value': [1.0, 2.0], 'label': ['a', 'b']}
df = pd.DataFrame(data)
df.to_csv('output.csv', index=False)
```

## Building Results Incrementally

Each derived column is computed at the row that produces it, from values that
are already authoritative at that row. Compute-then-bridge is a different
operation: filling a column of `None` afterwards makes "the condition did not
hold" and "the value was never computed" the same representation in the output.

```python
def derived_row(reading, contract):
    """Compute every derived value here; absence carries a defined meaning."""
    value = None
    if contract.absence_meaning(reading) == 'undefined':
        value = compute(reading)      # defined at this row, computed here
    return {'time': reading.time, 'value': value}

rows = [derived_row(r, contract) for r in readings]
```

Absence must be defined by the task contract, not by the convenience of the
code: "no object present" and "value is zero" are different states and must not
share a representation, while "undefined for this row" is a legitimate absence
that is written as such at the row. Never emit `None` and then fill it in a
later pass — the bridge cannot recover which rows were absent and which were
merely uncomputed.

## Common Operations

```python
mean_val = df['column'].mean()
df['diff'] = df['col1'] - df['col2']

for index, row in df.iterrows():
    process(row['col1'], row['col2'])
```

## Common Pitfalls

- **Filtering the deliverable's time range before writing it**: a filter used
  for analysis must not reach the output writer. Verify `len(df)` after the
  write against the expected row count.
- **Trusting a column's name over its role**: the same header appears both as
  an input and as an output column across tasks. Confirm the role from the task
  contract, not from the header.
- **Substituting for a sparse input column**: where the file stops supplying a
  value, the deliverable's behaviour is the task; filling the gap with a
  computed estimate hides the very comparison that would expose an error.
- **Bridging a derived column after the fact**: writing `None` and filling it
  later collapses distinct states — condition absent, value zero, never
  computed — into one, so the output cannot answer why a row is empty. Compute
  at the row, and encode the contract's meaning for absence.
- **A probe that rebinds its own frame**: an inspection that assigns over the
  `df` it is reading has measured its own output — the same closed loop as
  validating the model against its own attributes. Bind a copy (`probe =
  df.copy()`) and assert the row count before and after.
