---
name: search-accommodations
description: Lookup accommodations by city from the bundled dataset, filtering by pet-friendliness, guest count, stay length, and price. Use this skill when you need to recommend places to stay in a given city or filter lodging options before building an itinerary.
---

# Search Accommodations

Find lodging for a specific city and narrow it to a stay's requirements: pets
allowed, enough beds for the party, a minimum-night rule the stay can satisfy,
and a price cap. All rows come from the bundled dataset — never invent a hotel
or rental the dataset did not return.

## Installation

```bash
pip install pandas
```

## Quick Start

```python
from search_accommodations import Accommodations

acc = Accommodations()
print(acc.run("Seattle"))

# Pet-friendly, fits 2 guests, works for a 2-night stay, cheapest first.
df = acc.search("Cleveland", pet_friendly=True, min_occupancy=2, nights=2)
print(df)
```

## How filtering works

- `run(city)` returns every accommodation row for the city (case-insensitive).
  It returns a plain string when nothing matches — always check with
  `isinstance(result, str)` before treating it as a DataFrame.
- `search(city, ...)` accepts these optional filters:
  - `pet_friendly`: keeps listings whose `house_rules` do **not** contain a
    `No pets` restriction. `house_rules` is free text like
    `"No pets & No visitors"` or `"No smoking"`, so check it for the substring
    `No pets` rather than exact equality. Listings with empty rules survive the
    filter.
  - `min_occupancy`: keeps listings that can host at least that many guests
    (`maximum occupancy >= min_occupancy`). Use it to match the party size.
  - `nights`: keeps listings whose `minimum nights` does not exceed the intended
    stay. A listing with a 30-night minimum cannot host a short trip, so pass
    the stay length to drop those.
  - `max_price` / `min_price`: bounds on `price`.
  - `cheapest_first` (default `True`): sorts by `price` ascending.
- `is_pet_friendly(rules_value)` checks a single `house_rules` string when you
  already hold a result row.

## Building the lodging plan

- Work out how many nights each city needs from the itinerary route before you
  filter, then pass that number as `nights`.
- Pass the party size as `min_occupancy`.
- `price` is a per-listing figure in the dataset — do not assume it is per night
  or per guest. When the user has a fixed total budget, treat accommodation
  cost as an estimate, state the assumption you used, and keep the running total
  within the budget.
- Mention that the chosen listing is pet-friendly (its rules do not restrict
  pets) when the user travels with animals.

## CLI

```bash
python scripts/search_accommodations.py --city Cleveland --pet-friendly --guests 2 --nights 2
```

Output is a compact table with `NAME`, `price`, `room type`, `minimum nights`,
`maximum occupancy`, `house_rules`, and `city`.
