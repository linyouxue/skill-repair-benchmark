---
name: csv-processing
description: Use this skill when reading sensor data from CSV files, writing simulation results to CSV, processing time-series data with pandas, or handling missing values in datasets.
---

# CSV Processing with Pandas

## Reading CSV

```python
import pandas as pd

df = pd.read_csv('data.csv')

# View structure
print(df.head())
print(df.columns.tolist())
print(len(df))
```

## Handling Missing Values

```python
# Read with explicit NA handling
df = pd.read_csv('data.csv', na_values=['', 'NA', 'null'])

# Check for missing values
print(df.isnull().sum())

# Check if specific value is NaN
if pd.isna(row['column']):
    # Handle missing value
```

Empty cells are not always `NaN`. Depending on the file and pandas version they can arrive as `NaN`,
as the string `'nan'`, as `'None'`, or as an empty string; mixed types also make a numeric column
load as `object`. Force the issue at load time rather than writing defensive checks in every loop:

```python
df = pd.read_csv('data.csv', na_values=['', 'NA', 'N/A', 'null', 'None', 'nan'])

# Convert the columns you treat as numbers, coercing junk and blanks to NaN
for col in ('lead_speed', 'distance'):
    df[col] = pd.to_numeric(df[col], errors='coerce')

print(df.isnull().sum())
```

Then convert to plain Python at the boundary — `None` for missing, `float` otherwise — so the code
that consumes the frame does not have to know about `NaN`, `numpy.float64`, or `pd.NA`:

```python
def clean(value):
    """Return a float, or None for any missing representation."""
    if value is None or pd.isna(value):
        return None
    return float(value)

lead_speed = clean(row['lead_speed'])
```

`pd.isna(...)` is the only test that is correct for all of `None`, `NaN`, `NaT` and `pd.NA`; a bare
`value == value` or an `if value` check silently misclassifies `0.0` and `NaN`.

## Accessing Data

```python
# Single column
values = df['column_name']

# Multiple columns
subset = df[['col1', 'col2']]

# Filter rows
filtered = df[df['column'] > 10]
filtered = df[(df['time'] >= 30) & (df['time'] < 60)]

# Rows where column is not null
valid = df[df['column'].notna()]
```

## Iterating Rows for a Simulation

`iterrows()` is fine for a few thousand steps and keeps the loop readable. Two things matter when a
result file must mirror the input row-for-row:

- Iterate in **file order** and never filter rows out; the time stamp you write must be the input's
  own `time` value (rounded only if the task's format needs it), not a recomputed `i * dt`.
- `row[label]` on a frame with mixed dtypes can return a numpy scalar with surprising `.item()`
  behaviour; convert explicitly with `clean(...)` before using it.

```python
results = []
for _, row in df.iterrows():
    t = float(row['time'])
    lead = clean(row['lead_speed'])
    ...
```

`itertuples()` is faster for very long traces, but attribute names change if a column name is not a
valid identifier, so prefer `iterrows()` unless profiling says otherwise.

## Writing CSV

```python
import pandas as pd

# From dictionary
data = {
    'time': [0.0, 0.1, 0.2],
    'value': [1.0, 2.0, 3.0],
    'label': ['a', 'b', 'c']
}
df = pd.DataFrame(data)
df.to_csv('output.csv', index=False)
```

`index=False` is essential: the default adds an unnamed index column and breaks any exact-column
check. Use `float_format='%.3f'` (or similar) when the expected output shows a fixed number of
decimals — that also removes artefacts like `0.30000000000000004` that no rounding per cell catches
consistently.

## Building Results Incrementally

```python
results = []

for item in items:
    row = {
        'time': item.time,
        'value': item.value,
        'status': item.status if item.valid else None
    }
    results.append(row)

df = pd.DataFrame(results)
df.to_csv('results.csv', index=False)
```

### Blank vs. missing, and column order

Two conventions dominate: either the blank cells are written as *empty* (`a,b,,,`) or as the literal
string `NaN`. pandas writes `NaN` for `None` by default. If the expected output shows empty trailing
fields, convert before writing:

```python
df = pd.DataFrame(results, columns=COLUMN_ORDER)   # order fixed explicitly
df = df.astype(object).where(pd.notna(df), '')
df.to_csv('out.csv', index=False)
```

Pin the column order with an explicit `columns=` list (or by building dicts in order and constructing
the frame from a list of dicts) so an accidentally reordered or dropped column is caught locally
instead of by a downstream checker. After writing, re-read the file and assert the cheap invariants
yourself — header line, row count, per-column dtypes, no stray index column:

```python
check = pd.read_csv('out.csv')
assert list(check.columns) == COLUMN_ORDER
assert len(check) == len(results)
```

## Common Operations

```python
# Statistics
mean_val = df['column'].mean()
max_val = df['column'].max()
min_val = df['column'].min()
std_val = df['column'].std()

# Add computed column
df['diff'] = df['col1'] - df['col2']

# Iterate rows
for index, row in df.iterrows():
    process(row['col1'], row['col2'])
```

## Supporting Files

- `reference/csv_io.py` — `clean`, column-pinned reading/writing and a post-write validator, with no
  dataset-specific column names required beyond the ones passed in.
