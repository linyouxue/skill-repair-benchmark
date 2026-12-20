---
name: csv-processing
description: Use this skill when reading sensor data from CSV files, writing simulation results to CSV, processing time-series data with pandas, or handling missing values in datasets.
---

# CSV Processing with Pandas
## Reading CSV
```python
import pandas as pd
df = pd.read_csv('data.csv')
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
The recorded sensor data has a lead vehicle only for part of the run. Rows outside that span come back as `NaN` in `lead_speed`/`distance` — convert them to `None` before calling the controller so it selects `cruise` mode.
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
## Writing CSV
```python
import pandas as pd
data = {
    'time': [0.0, 0.1, 0.2],
    'value': [1.0, 2.0, 3.0],
    'label': ['a', 'b', 'c']
}
df = pd.DataFrame(data)
df.to_csv('output.csv', index=False)
```
## Fixed Column Order, Blank Fields, and Rounding
When the spec shows an exact header and blank cells for absent values, build the dict in that literal order and let `None` become an empty cell:
```python
row = {
    'time': round(t, 3),
    'ego_speed': round(ego_speed, 3),
    'acceleration_cmd': round(accel, 3),
    'mode': mode,
    'distance_error': round(dist_err, 3) if dist_err is not None else None,
    'distance': round(distance, 3) if distance is not None else None,
    'ttc': round(ttc, 3) if ttc is not None else None,
}
```
Rounding every float suppresses binary floating-point noise (`0.30000000000000004`) while leaving `None` fields blank. Do not pass `na_rep` overrides and do not let pandas reorder columns.
## Building Results Incrementally
```python
results = []
for item in items:
    results.append(row_dict)
df = pd.DataFrame(results, columns=COLUMN_ORDER)
df.to_csv('results.csv', index=False)
```
## Verifying the Written File
```python
out = pd.read_csv('simulation_results.csv')
print(len(out), out.columns.tolist())
print(out.head(3))
print(out.tail(3))
print(out['mode'].value_counts())
```
Line count must be `1 + number of timesteps` (header included). Assert this rather than eyeballing it.
## Common Operations
```python
mean_val = df['column'].mean()
max_val = df['column'].max()
min_val = df['column'].min()
std_val = df['column'].std()
df['diff'] = df['col1'] - df['col2']
for index, row in df.iterrows():
    process(row['col1'], row['col2'])
```
