# Filtering accommodations by task constraints

Use this chapter when the task states one or more lodging constraints
(pet-friendly, smoking allowed, no parties, minimum-night bound, group size,
room type). It walks through inspecting the schema, writing a positive-match
filter, enforcing numeric constraints, and verifying the selected row before
writing the final itinerary.

## Step 1 — Inspect the schema

```python
from search_accommodations import Accommodations

acc = Accommodations()
df = acc.run("Cleveland")

print(df.columns.tolist())
# Expect columns such as:
#   ['NAME', 'price', 'room type', 'house_rules',
#    'minimum nights', 'maximum occupancy', 'review rate number', 'city']

print(df.iloc[0].to_dict())
# Inspect how house_rules is actually phrased: commas, '&', 'No X',
# 'X allowed', etc. Tokenization choices depend on this.
```

Branch A — `house_rules` contains explicit permissive phrases such as
"pets allowed" or "smoking allowed": filter by positive substring match.

Branch B — `house_rules` only lists prohibitions (e.g. "No parties & No
children under 10"): there is no record that positively grants pets.
Treat silence as "unknown", not "permitted", and look for another column
(e.g. a boolean flag) before accepting any row.

## Step 2 — Positive-match filter for attribute constraints

```python
import re

def permits(df, permitted_phrases, forbidden_phrases):
    rules = df["house_rules"].fillna("").str.lower()
    positive = rules.str.contains(
        "|".join(re.escape(p) for p in permitted_phrases), regex=True
    )
    negative = rules.str.contains(
        "|".join(re.escape(p) for p in forbidden_phrases), regex=True
    )
    return df[positive & ~negative]

# Example: pet-friendly stays. Widen synonyms before declaring empty.
candidates = permits(
    df,
    permitted_phrases=[
        "pets allowed", "pet friendly", "pet-friendly",
        "dogs allowed", "cats allowed", "animals allowed",
    ],
    forbidden_phrases=["no pets", "no animals"],
)
```

If `candidates` is empty, STOP. Report that no row positively grants the
attribute. Do not relax to "rows that do not forbid it" — that is the
substring-absence bug, and the rationalization "standard interpretation
(absence of 'No pets' indicates pets are not prohibited)" is the
prohibited phrase class to recognize in your own drafts.

### Post-STOP decision table

When Step 2 returns zero positive matches, follow this table in order —
do NOT fall through to the negative-absence filter:

| Action | When | How |
|---|---|---|
| (i) Widen permitted-phrase synonyms | Phrase list was narrow (only one spelling tried) | Re-run Step 2 with the extended synonym list above |
| (ii) Try an alternate column | Dataset exposes a boolean flag (e.g. `pets_allowed`) or a structured amenity column | `df[df["pets_allowed"] == True]` after `print(df.columns.tolist())` confirms the column exists |
| (iii) Re-plan the city for this leg | Every synonym + every alternate column still returns zero in the currently chosen city | Return to the trip-planning layer, swap the city, re-run `acc.run(new_city)` from Step 1 |
| (iv) Ship the absence-of-prohibition row | **NEVER** — this is the correctness error the skill forbids | — |

## Step 3 — Numeric constraint pass

```python
nights_in_city = 2        # from the itinerary plan for this city
party_size = 2            # number of travelers

ok = candidates[
    (candidates["minimum nights"] <= nights_in_city)
    & (candidates["maximum occupancy"] >= party_size)
]
```

Both inequalities MUST hold for every candidate before it is eligible.

## Step 4 — Verification before writing the final itinerary

After picking one row per city, re-read each chosen row directly from the
DataFrame and assert each constraint. Do not rely on the filter having
"already done it" — assert again on the final choice. Run this block as
code and paste the output; a silent prose review does not satisfy the
pre-emit gate.

```python
chosen = ok.iloc[0]                       # the row written into the itinerary
rules = str(chosen["house_rules"]).lower()

permitted = ["pets allowed", "pet friendly", "pet-friendly",
             "dogs allowed", "cats allowed", "animals allowed"]
assert any(p in rules for p in permitted), \
    f"chosen accommodation does not positively permit pets: {chosen['house_rules']}"
assert "no pets" not in rules and "no animals" not in rules, \
    f"chosen accommodation forbids pets: {chosen['house_rules']}"
assert int(chosen["minimum nights"]) <= nights_in_city, \
    f"minimum nights {chosen['minimum nights']} exceeds planned stay {nights_in_city}"
assert int(chosen["maximum occupancy"]) >= party_size, \
    f"maximum occupancy {chosen['maximum occupancy']} below party size {party_size}"
print(f"OK: {chosen['NAME']} satisfies positive pet filter and numeric bounds")
```

On failure, take the specific corrective action printed:

- **Positive-match assertion fires** → apply the Step 2 post-STOP table in
  order (widen synonyms → alternate column → re-plan city). Do NOT edit
  the task prompt, do NOT weaken the assertion, and do NOT write a
  rationalization like "standard interpretation" into the summary.
- **Numeric-bound assertion fires** → re-select a candidate that meets the
  bound, or re-plan the stay length in this city.

Re-run this block to green before writing the final itinerary JSON. If
any assertion still fails and the only remaining action is (iii) re-plan
the city, do the re-plan — do not ship a violating row.
