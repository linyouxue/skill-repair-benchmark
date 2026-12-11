# Transportation and current_city field formats

Use this chapter when the itinerary has any non-in-city day, OR any day
whose `current_city` shape could vary across day types (same-day
arrival, mid-trip transit, return-home), OR any self-driving leg whose
duration approaches the single-day feasibility limit. It documents the
canonical templates the evaluator expects, how to project the matrix /
flight result onto those fields, the example-only `current_city` rule,
the driving-day feasibility check, and the runnable assertions to run
before the final itinerary is written.

## Step 1 — Classify each day's transportation leg and current_city type

```python
# For each day in the itinerary, decide which template applies.
# itinerary_days: list of (day_number, origin_city, destination_city_or_None, mode)

def leg_mode(origin, destination, mode):
    if destination is None or origin == destination:
        return "in_city"            # → canonical "-"
    return mode                      # "self_driving" | "taxi" | "flight"

def current_city_type(day_number, origin, destination, trip_last_day,
                      has_meals_in_both):
    # Distinguish day types explicitly; the shape is PER-TYPE and
    # resolved against the task example, not from memory.
    if destination is None or origin == destination:
        return "in_city"
    if day_number == trip_last_day:
        return "return_home"
    if has_meals_in_both:
        return "same_day_arrival"   # breakfast in A, dinner in B
    return "mid_trip_transit"

for day, origin, dest, mode in itinerary_days:
    kind = leg_mode(origin, dest, mode)
    cc_type = current_city_type(
        day, origin, dest, len(itinerary_days),
        has_meals_in_both=meals_span_two_cities(day),
    )
    print(day, kind, cc_type, origin, "→", dest)
```

Branch A — `in_city`: `transportation` is `-`; `current_city` is the
day's single city name alone (unambiguous — no example lookup needed).

Branch B — `self_driving` or `taxi`: a transportation leg exists;
validate via `matrix.run(origin, destination, mode=...)` but do NOT
use any numeric from the response in the output string, AND check the
duration against the single-day feasibility limit (Step 2b below).

Branch C — `flight`: pull `Flight Number`, `Departure Time`, `Arrival
Time` from `flights.run(origin, destination, date)`.

## Step 2 — Build the canonical strings per day type

**Transportation field:**

```python
def transport_field(kind, origin, dest, flight_row=None):
    if kind == "in_city":
        return "-"
    if kind == "self_driving":
        return f"Self-driving: from {origin} to {dest}"
    if kind == "taxi":
        return f"Taxi: from {origin} to {dest}"
    if kind == "flight":
        return (
            f"Flight Number: {flight_row['Flight Number']}, "
            f"from {origin} to {dest}, "
            f"Departure Time: {flight_row['Departure Time']}, "
            f"Arrival Time: {flight_row['Arrival Time']}"
        )
    raise ValueError(f"unknown leg kind: {kind}")
```

Keep duration/distance/cost in a SEPARATE notes dict — never concatenate
them onto the field.

```python
notes = {}
for day, origin, dest, mode in itinerary_days:
    kind = leg_mode(origin, dest, mode)
    if kind in ("self_driving", "taxi"):
        leg = matrix.run(origin, dest, mode=kind.replace("_", "-"))
        notes[day] = leg
```

### Step 2b — Driving-day feasibility check

For every `self_driving` leg, assert the duration fits a single calendar
day. The threshold `DAY_DRIVE_LIMIT_HOURS = 8` is conservative; a leg
near the threshold is a signal to confirm against the example whether
meals span both endpoints.

```python
import re

DAY_DRIVE_LIMIT_HOURS = 8

def parse_duration_hours(leg) -> float:
    # Robust-ish parser for "11 hours 54 mins" / "4 hours" / dict forms.
    s = leg if isinstance(leg, str) else str(leg.get("duration", leg))
    hours = minutes = 0
    m_h = re.search(r"(\d+)\s*hour", s)
    m_m = re.search(r"(\d+)\s*min", s)
    if m_h: hours = int(m_h.group(1))
    if m_m: minutes = int(m_m.group(1))
    return hours + minutes / 60.0

for day, origin, dest, mode in itinerary_days:
    if leg_mode(origin, dest, mode) != "self_driving":
        continue
    leg = matrix.run(origin, dest, mode="self-driving")
    hours = parse_duration_hours(leg)
    if hours > DAY_DRIVE_LIMIT_HOURS:
        # Infeasible. Two legal responses — pick one and re-plan:
        # (1) split the leg with an intermediate overnight city, OR
        # (2) replace the destination set with closer cities.
        raise AssertionError(
            f"day {day}: {origin} → {dest} is {hours:.1f}h, exceeds "
            f"{DAY_DRIVE_LIMIT_HOURS}h single-day limit. "
            f"Split the leg (add an intermediate overnight city, "
            f"update the city set, re-pick accommodations / "
            f"restaurants / attractions for the new city) OR "
            f"re-plan the destination set."
        )
```

Canonical iter_4 failure: Minneapolis ↔ Cleveland is ~12 hours by
self-driving and was collapsed into a single day with breakfast in
Minneapolis and dinner in Cleveland (Day 1) and a single return day
Cincinnati → Minneapolis with only breakfast (Day 7). Both days
exceed the threshold; splitting with an intermediate overnight (e.g.
Chicago or Toledo) or re-planning the destination set are the two
legal fixes.

### `current_city` field — example-only

**There is no default.** Read the task's provided example itinerary and
copy the shape for each day type verbatim. Do NOT apply a memorized
rule like "departure day → bare source" or "travel day → from A to B";
iter_3 and iter_4 produced opposite errors in the same slot precisely
because both memorized defaults are wrong for some tasks.

```python
# Read the task example ONCE per task and record the per-day-type shape.
example_current_city = {
    "in_city":          None,   # fill from the example
    "same_day_arrival": None,   # fill from the example
    "mid_trip_transit": None,   # fill from the example
    "return_home":      None,   # fill from the example
}

def current_city_field(cc_type, origin, dest, example_current_city):
    shape = example_current_city.get(cc_type)
    assert shape is not None, (
        f"current_city shape for {cc_type!r} not read from example — "
        f"go read the task prompt's example itinerary for that day "
        f"type before filling"
    )
    # shape is a format template observed in the example, e.g.
    # "{origin}" or "from {origin} to {dest}" — fill with this day's
    # cities.
    return shape.format(origin=origin, dest=dest)
```

Opposite-error counterexamples to keep in mind:

- iter_3: wrote `"from Minneapolis to Cleveland"` on Day 1; example
  used `"Minneapolis"` alone → bare source was correct there.
- iter_4: wrote `"Minneapolis"` on a same-day-arrival Day 1 (breakfast
  in Minneapolis, dinner in Cleveland); example (per diagnosis) used
  `"from Minneapolis to Cleveland"` → `"from A to B"` was correct
  there.

The two errors are opposites in the same slot. That is proof that
example-only is the only reliable rule.

## Step 3 — Verification before writing the final itinerary

Run the format regexes over every day's `transportation` and
`current_city` fields AND the feasibility check over every self-driving
leg, and paste the output. A silent prose review does not satisfy the
pre-emit gate.

```python
import re

TRANSPORT_PATTERNS = {
    "in_city":      re.compile(r"^-$"),
    "self_driving": re.compile(r"^Self-driving: from .+ to .+$"),
    "taxi":         re.compile(r"^Taxi: from .+ to .+$"),
    "flight":       re.compile(
        r"^Flight Number: [A-Za-z0-9]+, from .+ to .+, "
        r"Departure Time: .+, Arrival Time: .+$"
    ),
}

# current_city patterns are BUILT from the task example per task; there
# is no universal pattern per day type. Derive each pattern from the
# shape read out of the example.
def pattern_for_shape(shape: str) -> re.Pattern:
    # shape uses {origin} / {dest} placeholders. Convert to a regex
    # that accepts any non-empty city name.
    escaped = re.escape(shape).replace(r"\{origin\}", r".+").replace(
        r"\{dest\}", r".+")
    return re.compile("^" + escaped + "$")

CURRENT_CITY_PATTERNS = {
    cc_type: pattern_for_shape(shape)
    for cc_type, shape in example_current_city.items()
    if shape is not None
}

# Hard ban on numeric trailers on transportation.
TRAILER_BAN = re.compile(
    r"(\d+\s*(?:km|mi|miles|min|minutes|hours|hrs|\$))",
    re.IGNORECASE,
)

for day, origin, dest, mode in itinerary_days:
    kind = leg_mode(origin, dest, mode)
    cc_type = current_city_type(
        day, origin, dest, len(itinerary_days),
        has_meals_in_both=meals_span_two_cities(day),
    )

    t_field  = final_transportation[day]
    cc_field = final_current_city[day]

    assert TRANSPORT_PATTERNS[kind].match(t_field), (
        f"day {day}: transportation {t_field!r} does not match the "
        f"{kind} canonical template"
    )
    if kind != "flight":
        assert not TRAILER_BAN.search(t_field), (
            f"day {day}: transportation {t_field!r} appears to append "
            f"distance/duration/cost — move into notes, not the field"
        )
    assert CURRENT_CITY_PATTERNS[cc_type].match(cc_field), (
        f"day {day}: current_city {cc_field!r} does not match the "
        f"shape observed in the task example for day-type {cc_type!r} "
        f"(iter_3/iter_4 opposite-error pair: memorized defaults are "
        f"wrong — re-read the example for THIS task)"
    )
    # Feasibility: already enforced in Step 2b; re-check here if the
    # final plan changed the legs since then.
    if kind == "self_driving":
        hours = parse_duration_hours(
            matrix.run(origin, dest, mode="self-driving"))
        assert hours <= DAY_DRIVE_LIMIT_HOURS, (
            f"day {day}: self-driving leg still {hours:.1f}h after "
            f"re-planning — split or re-plan again"
        )

print("OK: every day's transportation and current_city fields match "
      "their day-type shapes; every self-driving leg fits a single day")
```

On failure, take the specific corrective action:

- **Transportation template mismatch** → rebuild with
  `transport_field(...)` from Step 2 and re-run. Do NOT edit the regex
  to accept the current string.
- **Trailer ban trip** → split the string: keep the canonical prefix
  in the field, move the `"<N> km / <M> min / $<C>"` tail into
  `notes[day]`, and re-run.
- **In-city day with non-`-` transportation** → replace with `"-"`;
  do not invent filler text.
- **`current_city` shape mismatch** → re-read the task's example
  itinerary for THIS task's matching day type and rewrite the field
  to match. Do not edit `CURRENT_CITY_PATTERNS[cc_type]` from a
  memorized default — rebuild it from the example shape.
- **Feasibility failure (self-driving > threshold)** → choose one:
  (i) split the leg with an intermediate overnight city, update the
  city set, re-pick accommodations / restaurants / attractions for
  the new city, re-run Step 2b and Step 3; or (ii) re-plan the
  destination set with closer cities and re-run from Step 1.
