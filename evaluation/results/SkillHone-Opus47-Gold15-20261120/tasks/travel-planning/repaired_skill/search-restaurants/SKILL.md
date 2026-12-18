---
name: search-restaurants
description: Retrieve restaurants by city from the bundled dataset, filtering by cuisine, cost, rating, or name. Use this skill when recommending places to eat or validating dining options for a destination.
---

# Search Restaurants

Query restaurants for a given city and narrow them by cuisine, cost, rating, or
name. Every row comes from the bundled dataset, so use these results for meal
recommendations instead of relying on your own knowledge.

## Installation

```bash
pip install pandas
```

## Quick Start

```python
from search_restaurants import Restaurants

restaurants = Restaurants()

# All restaurants in a city (returns a DataFrame, or a message if none match).
print(restaurants.run("San Francisco"))

# Filter by cuisine; keeps rows whose Cuisines column contains ANY listed cuisine.
df = restaurants.search("Cleveland", cuisines=["American", "Italian"], max_cost=60)
print(df)
```

## How filtering works

- `run(city)` returns every restaurant row for that city (case-insensitive).
  It returns a plain string when the city has no rows — always check with
  `isinstance(result, str)` before treating the value as a DataFrame.
- `search(city, cuisines=..., ...)` accepts these optional filters:
  - `cuisines`: a list of cuisine labels (or a single string). A row matches if
    **any** requested cuisine appears in its comma-separated `Cuisines` value.
    `Cuisines` cells hold several labels (e.g. `"Tea, Pizza, Bakery, Italian"`),
    so always filter through this helper rather than exact string equality.
  - `max_cost` / `min_cost`: bounds on `Average Cost`.
  - `min_rating`: minimum `Aggregate Rating`.
  - `name_contains`: case-insensitive substring on the restaurant name.
  - `cheapest_first` (default `True`): sorts by `Average Cost` ascending, so the
    cheapest qualifying option is the first row. Pass `False` to keep dataset order.
- `cuisines_available(city)` lists the cuisine labels present (pass no city for
  the whole dataset) — use it to confirm a requested cuisine exists before
  planning meals around it.
- `find_cuisine_anywhere(cuisine)` lists the cities that offer a cuisine.

## Building meals

When planning meals for an itinerary, query each city you visit and pick one
restaurant per meal slot, preferring the cuisines the user asked for. Report the
restaurant name and cuisine, and note the `Average Cost` if you are tracking a
budget. Reuse the same result set for the meals you place in a day, and skip a
meal (represent it as `"-"`) rather than inventing a venue that the dataset did
not return.

## CLI

```bash
python scripts/search_restaurants.py --city Cleveland --cuisine American --cuisine Italian --max-cost 60
python scripts/search_restaurants.py --city Cleveland --list-cuisines
```

The `--cuisine` flag may be repeated to match several cuisines. Output is a
compact table with `Name`, `Average Cost`, `Cuisines`, `Aggregate Rating`, and
`City`.
