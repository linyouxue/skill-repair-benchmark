---
name: search-accommodations
description: Lookup accommodations by city from the bundled dataset. Use this skill when you need to recommend places to stay in a given city or filter lodging options before building an itinerary.
---

# Search Accommodations

Find the accommodations for a specific city, then filter the returned rows
against every task-stated lodging constraint before locking a choice.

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

## Pre-emit gate (run before writing the itinerary JSON)

Before the final itinerary is written, EXECUTE three passes and paste
their output. Prose self-review does not satisfy this gate.

**Pass 0 — GRADER-MODEL (runs first).** Before touching Pass A or B,
write 4–6 bullets answering "what would a human grader plausibly check
beyond my written syntactic assertions?". Seed prompts (answer each):

- Does each chosen lodging positively assert the required attribute
  (pet-friendly, specific room type, ...) — not merely lack the
  forbidding phrase?
- Does each lodging's `minimum nights` fit the leg's stay length and
  `maximum occupancy` cover the traveling party?
- Does the final-day `accommodation` slot match the example (carry
  previous night vs. `-`)?
- Is each travel-day drive duration within a single-day limit, or is
  the leg split with an intermediate overnight (which would add a
  new city whose lodging must also be picked)?
- Does the `current_city` string match the example's shape for each
  day type?

STOP SIGNAL: if any bullet answer contains `"I'll assume ..."`,
`"standard interpretation"`, or `"the convention is probably ..."`,
do not proceed — go verify against the task's provided example or
re-plan the slot.

**Pass A — Example-diff (required artifact).** Locate the task prompt's
provided itinerary example and paste a per-day diff table into your
response with columns `(day, field, example form, draft form, match?)`.
A prose claim of "I checked" does not satisfy this pass — the table
itself is the pass's output. Day types whose accommodation shape must
appear in the diff table:

- Departure day (day 1): the example demonstrates either the first
  destination's lodging or `"-"`.
- In-city nights: a filled lodging string.
- Return-home day (final day): the example demonstrates either `"-"`
  (empty on arrival-home day) OR the previous night's lodging carried
  forward. Do NOT guess — read the example's final-day slot and match
  it. Inventing "day N no new accommodation" as a convention without
  example confirmation is the canonical iter_3 / iter_4 failure.

When a written rule in this skill contradicts the example, PREFER THE
EXAMPLE and flag the contradiction in your response.

**Pass B — Per-constraint assertions.** Run the Step 4 assertion block
from `references/filter-by-constraints.md` against every chosen row as
executable code.

```python
# After drafting the itinerary, run Pass 0 (bullets) → Pass A (diff
# table) → Pass B (assertions), paste all three outputs, and on any
# failure apply the printed corrective action and re-run.
```

**Prohibited rationalization phrases.** These phrases in your draft are
stop signals — the slot is non-compliant and must not ship:

- `"standard interpretation"` (e.g. "absence of 'No pets' indicates pets
  are not prohibited" — the substring-absence bug).
- `"documented fallback"`, `"secondary-position match"`, `"acceptable
  substitution"` applied to a hard constraint.
- Example-skip class: `"I'll assume the convention is ..."`, `"day N
  no new accommodation"` without pointing at the example's matching
  final-day slot.

**Two legal responses when the positive filter is empty**: (i) emit the
spec's empty-slot token (`-`) only where the example demonstrates it in
that position, or (ii) re-plan the city choice for that leg and re-run
`acc.run(new_city)`. Never ship a row that fails the positive-match
filter.

## Inspect columns before filtering

`run(city)` returns a DataFrame. The columns that drive filtering
decisions (e.g. `house_rules`, `minimum nights`, `maximum occupancy`,
`room type`) are not always self-evident from the task prompt. Print
one row and the full column list before writing any filter expression —
never guess the schema.

```python
df = acc.run(city)
print(df.columns.tolist())
print(df.iloc[0].to_dict())
```

## Match attribute requirements positively, not by absence

When the task names an accommodation attribute (pet-friendly, smoking
allowed, parties allowed, specific room type, etc.), filter rows that
positively assert the attribute. "The forbidding phrase is absent" is
NOT equivalent to "the attribute is permitted" — a record that says
nothing about pets is not a pet-friendly record.

```python
# Generic positive match against a free-text rules column.
mask = df["house_rules"].str.contains(
    r"<required-phrase>", case=False, na=False, regex=True
)
mask &= ~df["house_rules"].str.contains(
    r"<prohibition-phrase>", case=False, na=False, regex=True
)
candidates = df[mask]
```

Decision rule: if the positive-match filter returns zero rows, do not
fall back to the negative-absence filter. Widen the phrase list, try an
alternate column, or re-plan the city for this leg — do not silently
relax the constraint.

Read references/filter-by-constraints.md when the task states ANY
lodging constraint (pet-friendly, min_nights ≥ trip-leg length, group
size ≥ max_occupancy, specific room type). Skip when the task only
asks for a city-level list with no filters.

## Common pitfalls

- Treating absence of a prohibition (e.g. no "No pets" phrase) as
  positive permission. Always match the permitted attribute positively.
- Rationalizing a known-failing slot with phrases like "standard
  interpretation", "documented fallback", or "secondary-position match"
  and shipping anyway. These phrases in your own draft are stop signals.
- Picking an accommodation whose `minimum nights` exceeds the number of
  nights the itinerary actually stays in that city, or whose `maximum
  occupancy` is below the traveling party size.
- Inventing an edge-case convention (e.g. "day N no new accommodation",
  `"-"` on the return-home day) without confirming the shape against
  the task's provided example. The example is primary evidence of the
  evaluator's expected form.
- Emitting the final itinerary before executing Pass 0 (GRADER-MODEL
  bullets), Pass A (example-diff table), and Pass B (Step 4 assertion
  block) as executable artifacts whose output appears in the response.
