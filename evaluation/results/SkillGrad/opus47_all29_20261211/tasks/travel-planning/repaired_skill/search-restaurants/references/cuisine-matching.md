# Matching restaurants to cuisine labels

Use this chapter when the task specifies cuisines for meals (explicit
per-day cuisine, or a "preferably include" list spanning the trip). It
covers parsing the ordered `Cuisines` field, the ranked-fit selector
(primary / compatible-secondary / forbidden), preferred-set coverage,
the Name-field sanity check, primary-family coherence, and the pre-emit
verification pass (including the literal meal-string format check).

## Step 1 — Normalize the cuisines column

```python
from search_restaurants import Restaurants

restaurants = Restaurants()
df = restaurants.run("Cincinnati")

def cuisine_list(raw: str) -> list[str]:
    return [c.strip().lower() for c in str(raw).split(",") if c.strip()]

df = df.assign(cuisines_list=df["Cuisines"].map(cuisine_list))
df = df.assign(primary=df["cuisines_list"].map(lambda xs: xs[0] if xs else ""))
```

## Step 2 — Ranked-fit selector within the required city set

Each meal slot has an associated required city set (usually the trip's
destination cities). Load the union of restaurants from those cities;
do NOT widen beyond the required set. Rank every row that contains the
target cuisine at any position, then pick the best rank — not the first
hit.

### The family map

Primary-family coherence is the semantic constraint that was missing
from previous iterations (iter_0–iter_2 and iter_4 substitution bug).
When a restaurant's primary cuisine is from an unrelated regional family,
the pairing is nonsense even if the target cuisine appears later in the
list. Maintain a per-target family map:

```python
FAMILY_MAP = {
    # Each target maps to the set of primary cuisines that are
    # plausibly compatible as a "primary" for a secondary-position match.
    "italian":       {"italian", "european", "mediterranean",
                      "continental", "pizza", "pasta", "cafe",
                      "french", "spanish", "greek"},
    "chinese":       {"chinese", "asian", "thai", "japanese",
                      "korean", "momos", "sichuan", "cantonese",
                      "vietnamese"},
    "american":      {"american", "burger", "bbq", "fast food",
                      "steak", "diner", "southern", "tex-mex",
                      "cafe"},
    "mediterranean": {"mediterranean", "italian", "greek", "turkish",
                      "lebanese", "spanish", "moroccan"},
    # Add further targets as the task's preferred set requires.
}

# Primary cuisines that are clearly incompatible with the above targets.
# An Indian-named restaurant labeled Italian/Chinese/American is the
# canonical iter_4 substitution error.
UNRELATED_PRIMARIES_FOR_WESTERN = {
    "indian", "north indian", "south indian", "mughlai", "punjabi",
    "bengali", "rajasthani", "gujarati", "kerala", "hyderabadi",
    "awadhi", "chettinad", "andhra",
}
```

### The ranked selector

```python
import pandas as pd

def load_required_cities(required_cities):
    frames = []
    for city in required_cities:
        rows = restaurants.run(city)
        if isinstance(rows, str):
            continue  # "There is no restaurant in this city."
        rows = rows.assign(
            cuisines_list=rows["Cuisines"].map(cuisine_list),
            city=city,
        )
        rows = rows.assign(primary=rows["cuisines_list"].map(
            lambda xs: xs[0] if xs else ""))
        frames.append(rows)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()

def rank_candidate(row, target):
    target = target.lower()
    cuisines = row["cuisines_list"] if isinstance(row, dict) else row["cuisines_list"]
    if not cuisines or target not in cuisines:
        return 9  # no match at all
    primary = cuisines[0]
    if primary == target:
        return 1  # rank 1: primary match
    family = FAMILY_MAP.get(target, {target})
    if primary in family:
        return 2  # rank 2: secondary with compatible primary
    return 3      # rank 3: secondary with unrelated primary — FORBIDDEN

def pick_by_cuisine(pool, target):
    target = target.lower()
    hits = pool[pool["cuisines_list"].map(lambda xs: target in xs)]
    if hits.empty:
        return None, "none"
    scored = [(rank_candidate(r, target), i) for i, r in hits.iterrows()]
    scored.sort(key=lambda t: t[0])
    best_rank, best_idx = scored[0]
    if best_rank >= 3:
        return None, "forbidden"  # only rank-3 (nonsense) candidates
    return hits.loc[best_idx], ("primary" if best_rank == 1
                                else "secondary")

pool = load_required_cities(["<City_A>", "<City_B>", "<City_C>"])
chosen_row, source = pick_by_cuisine(pool, "italian")
if chosen_row is None:
    # Branch C below — emit "-" or re-plan the city set.
    chosen = "-"
else:
    chosen = chosen_row
```

### Branch C — unfillable slot (corrective actions, in order)

When `pick_by_cuisine` returns `("none"` or `"forbidden"`) for a target
cuisine, pick ONE:

1. **Emit `-` for the single affected meal slot.** Valid when the
   preferred-cuisine coverage check in Step 3 still passes across the
   rest of the trip.
2. **Re-plan the city choice at the trip-planning layer** and re-run
   Step 1 on the new city set. Valid when too many slots would collapse
   to `-` under option 1, so Step 3 would fail.
3. **NEVER: ship a substitute restaurant with a pasted cuisine label.**
   This includes rank-3 pairings — the iter_4 substitution errors
   ("Italian at Big Chicken", "Chinese at Pind Balluchi", "American at
   Keventers", etc.) all took this forbidden path by treating
   `label ∈ cuisines_list` as sufficient without checking the primary
   family. Under-restriction phrases ("secondary-position match",
   "documented fallback", "standard interpretation", "the
   label-in-cuisines check passed") signal option 3 is being taken —
   stop and apply option 1 or 2.
4. **NEVER: collapse all meal slots to the one cuisine that happens to
   match everywhere.** Over-restriction phrases ("only <cuisine>
   appears as a primary cuisine, so all meals are <cuisine>", "no
   primary matches for other cuisines, so emit '-'") signal that a
   preferred-cuisine set has been collapsed — stop, extend the
   candidate ranking to include rank-2 compatible-secondary hits,
   then fall to option 1 or 2 only if rank-1/2 is genuinely empty.

## Step 3 — Preferred-cuisine set coverage

When the task says "preferably include" cuisines A, B, C, D across the
trip, variety across the trip is the semantic — but each individual
meal must still be a rank-1 or rank-2 fit (never rank-3).

```python
preferred = {"<A>", "<B>", "<C>", "<D>"}

meal_plan = [
    # (day, meal, city, chosen restaurant row index, label)
    (1, "dinner", "<City_A>", 7, "<A>"),
    (2, "lunch",  "<City_A>", 3, "<B>"),
    # ...
]

labels_used = {label for *_, label in meal_plan if label != "-"}
assert labels_used.issubset(preferred), \
    f"meals labeled outside preferred set: {labels_used - preferred}"

missing = preferred - labels_used
assert not missing, (
    f"preferred cuisines not represented across the trip: {missing}; "
    f"re-pick meals using the ranked selector (prefer rank 1, accept "
    f"rank 2 with a compatible primary family) before shipping"
)
```

**Coverage branch**: if `missing` is non-empty, the corrective action is
NOT to ship with the gap. Re-pick one flexible meal slot per missing
cuisine using the ranked selector; if a preferred cuisine has no rank-1
or rank-2 candidate anywhere across the required cities, apply Branch C
option 2 (re-plan the city set) rather than shipping a rank-3
substitute or leaving the cuisine uncovered.

## Step 4 — Verification before writing the final itinerary

Build a table of every meal slot and re-assert SEVEN properties on each
row before the itinerary JSON is written. Run this block as code and
paste the output; a silent prose review does not satisfy the pre-emit
gate.

```python
import re

MEAL_STRING_RE = re.compile(
    r"^(?P<cuisine>[A-Za-z][A-Za-z\- ]*?)\s+(?:cuisine\s+)?at\s+.+,\s*.+$"
)

required_cities = {"<city_a>", "<city_b>", "<city_c>"}
preferred = {"<a>", "<b>", "<c>", "<d>"}

for day, meal, city, idx, label, meal_string in final_meal_rows:
    # Property 1: unfillable slots are emitted as "-", not a substitute.
    if label == "-" or meal_string == "-":
        assert label == "-" and meal_string == "-", (
            f"day {day} {meal}: partial empty — label={label!r}, "
            f"string={meal_string!r}"
        )
        continue

    # Property 2: city belongs to the required city set.
    assert city.lower() in required_cities, (
        f"day {day} {meal}: city {city!r} outside required set "
        f"{required_cities}; emit '-' instead of substituting"
    )

    # Property 3: label appears in cuisines_list at any position.
    # (Necessary but not sufficient — Property 7 adds family coherence.)
    row = restaurants.run(city).iloc[idx]
    cuisines = cuisine_list(row["Cuisines"])
    assert cuisines, f"{row['Name']}: empty cuisines field"
    assert label in cuisines, (
        f"day {day} {meal}: '{label}' not in {row['Name']} cuisines "
        f"{cuisines}; this is a substitution error — emit '-' or re-plan"
    )

    # Property 4: the literal meal-string format carries the cuisine token.
    m = MEAL_STRING_RE.match(meal_string)
    assert m, (
        f"day {day} {meal}: meal string {meal_string!r} does not match "
        f"'<Cuisine> at <Restaurant>, <City>' template"
    )
    assert m.group("cuisine").strip().lower() == label.lower(), (
        f"day {day} {meal}: meal-string leading cuisine "
        f"{m.group('cuisine')!r} does not match plan label {label!r}"
    )

    # Property 5: Name field is clean printable ASCII — no mojibake.
    # Canonical iter_1–iter_3 example of a shipped mojibake row:
    # "Me侓hur 韄z韄elik Aspava" (originally Turkish
    # "Meşhur Özçelik Aspava"). A non-ASCII glyph in the Name is a
    # data-quality red flag; drop and re-pick.
    name = str(row["Name"])
    assert name.isascii() and name.isprintable(), (
        f"day {day} {meal}: Name {name!r} contains non-ASCII / "
        f"non-printable glyphs — drop this row and re-pick a "
        f"different restaurant for the same slot"
    )

    # Property 7: primary-family coherence.
    # The chosen row's primary cuisine (cuisines[0]) must either equal
    # the label (rank 1) or sit in FAMILY_MAP[label] (rank 2).
    # A rank-3 pairing — label in cuisines but primary in an unrelated
    # family — is the iter_4 substitution error, canonically:
    #   "Italian at Big Chicken", "Italian at Master Bakers",
    #   "Italian at Bubba Jax Crab Shack", "Italian at KC Bakers",
    #   "Italian at Bismillah Hotel", "Chinese at Pind Balluchi",
    #   "Chinese at Sanjha Chulha", "American cuisine at Keventers",
    #   "American cuisine at Gopala", "American cuisine at Prem Ji
    #   Delhi Wale".
    primary = cuisines[0]
    family = FAMILY_MAP.get(label.lower(), {label.lower()})
    assert primary == label.lower() or primary in family, (
        f"day {day} {meal}: {row['Name']!r} primary cuisine "
        f"{primary!r} is not in FAMILY_MAP[{label!r}] = {family} — "
        f"this is a rank-3 substitution (canonical iter_4 error). "
        f"Emit '-' for this slot, re-pick a rank-1/2 candidate, or "
        f"re-plan the city set."
    )

# Property 6 (trip-level): preferred-set coverage.
labels_used = {label for *_, label, _ in final_meal_rows if label != "-"}
missing = preferred - labels_used
assert not missing, (
    f"preferred cuisines not represented across the trip: {missing}; "
    f"re-pick with the ranked selector before shipping"
)

print("OK: every meal slot passes label/city/format/name/family assertions")
print("OK: preferred-cuisine coverage satisfied")
```

On any failure, take the specific corrective action printed in the
assertion message:

- **Property 1 partial empty** → set both `label` and `meal_string` to
  `"-"` before re-running Step 4.
- **Property 2 off-city** → the row was pulled from a city outside the
  required set; replace with `-` (Branch C option 1) or re-plan the
  city set (option 2).
- **Property 3 label-not-in-cuisines** → substitution bug. Emit `-`
  for that slot (Branch C option 1), re-plan the city (option 2), or
  relabel the slot to a cuisine the row actually contains (acceptable
  only if that cuisine is in the preferred set and still passes
  Property 7).
- **Property 4 malformed string** → rewrite the string as
  `f"{label.capitalize()} at {row['Name']}, {city}"` and re-run.
- **Property 5 mojibake Name** → drop the row; re-pick a different
  restaurant in the same city for this slot, running Step 4 again
  on the new pick.
- **Property 6 coverage gap** → for each missing preferred cuisine,
  re-pick one flexible meal slot using the ranked selector; if the
  cuisine has no rank-1/2 candidates anywhere across the required
  cities, apply Branch C option 2 (re-plan the city set).
- **Property 7 family incoherence (rank-3 pairing)** → drop the row.
  Do NOT keep the row by rationalizing that "label is in the Cuisines
  list so it's fine" — the family check is what prevents the iter_4
  Indian-named-restaurant-labeled-Italian error. Re-pick a rank-1 or
  rank-2 candidate, emit `-`, or re-plan the city.

Re-run Step 4 to green before writing the final itinerary JSON.
