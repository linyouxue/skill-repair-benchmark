---
name: search-accommodations
description: Lookup accommodations by city from the bundled dataset. Use this skill when you need to recommend places to stay in a given city or filter lodging options before building an itinerary.
---

# Search Accommodations
Find the accommodations for a specific city. Notice all the
## Installation
```bash
pip install pandas
```
## Quick Start
```python
from search_accommodations import Accommodations
acc = Accommodations()
result = acc.run("Seattle")
print(result)
```
## Selecting a pet-friendly listing
Print the full result frame (pandas truncates columns, so raise the display width) and inspect the `house_rules` (and any `amenities`/`pets` style) columns for every candidate before choosing — never infer pet-friendliness from a rule merely *not* saying "No pets". Prefer a listing whose rules/amenities explicitly allow pets; if no listing states it outright, pick the one whose rules contain no pet prohibition and say so in the itinerary text. Pick exactly one lodging per night and reuse that same city's lodging whenever a night is spent in that city. The final night before returning home also needs a listed lodging — do not leave the last day's `accommodation` as `"-"`.
