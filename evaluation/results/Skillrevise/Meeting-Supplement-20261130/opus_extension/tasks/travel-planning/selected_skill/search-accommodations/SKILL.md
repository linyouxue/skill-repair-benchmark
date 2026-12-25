# Search Accommodations

## Purpose
Retrieve, validate, and filter lodging rows for a specific city from the bundled accommodations dataset so an itinerary builder can select a stay that provably satisfies pet policy, party size, and length-of-stay constraints. The skill returns a vetted candidate (or an explicit compromise note) rather than a raw query result.

## When to Use
Use when an itinerary task requires picking one or more accommodations in a known city and the task declares constraints such as pet-friendliness, party size, nights of stay, or budget. Do not use for discovering which cities to visit, for restaurants, or for transportation. Do not use when the task provides its own accommodation.

## Procedure
- Discover: Confirm the exact city string from the upstream city-search skill or the task instruction. Record party_size, planned_nights_at_city, per-night budget, and whether pets are required. Install pandas if import fails.
- Retrieve and validate: Call `Accommodations().run(city)` to get a DataFrame. Inspect columns once with `df.columns.tolist()`; expected fields typically include a name/NAME, price, room type, minimum_nights (or `minimum nights`), maximum_occupancy (or `maximum occupancy`), house_rules, and a city/location column. Assert that the city column of every row equals the requested city (case-insensitive, stripped). Drop any row whose city does not match; if all rows are dropped, stop and report a data mismatch instead of guessing.
- Pet-friendly filter (only when pets are required): Lowercase `house_rules` and exclude rows containing any of: `no pets`, `pets not allowed`, `no animals`, `no dogs`, `no cats`. Rows with missing/NaN house_rules are treated as unknown and excluded at this stage. Prefer rows that explicitly mention pets allowed if such text exists.
- Fit filter: Keep only rows where `minimum_nights <= planned_nights_at_city` AND `maximum_occupancy >= party_size`. Then keep rows where `price * planned_nights_at_city` fits remaining budget.
- Rank and select: Sort surviving rows by price ascending (or by closeness to budget midpoint) and pick the top candidate. Emit the chosen row's displayable name verbatim as the accommodation string, prefixed with `Pet-friendly ` only if the pet filter was actually applied and passed.
- Verify before returning: Re-read the selected row and re-assert all four contracts (city match, pet rule not violated, min_nights ok, max_occupancy ok). If any assertion fails, discard and pick the next candidate.
- Bounded fallback: If no row passes the full filter, relax in this fixed order and log the compromise: (1) allow NaN house_rules rows back in, (2) widen price budget by up to 20 percent, (3) accept maximum_occupancy equal to party_size minus 1 only if party_size > 2. Never relax the explicit `no pets` exclusion. If still empty, return a structured "no_match" signal so the caller can choose a different city or split the stay.

## Constraints / Pitfalls
- Do not invert the pet-friendly rule: pet-friendly means `house_rules` does NOT forbid pets, not that it mentions pets.
- Do not select a row whose city column disagrees with the requested city, even if the name sounds plausible; dataset rows can be mislabeled relative to task geography.
- Do not select rows with `minimum_nights > planned_nights_at_city` or `maximum_occupancy < party_size`.
- Do not hard-code accommodation names, prices, or cities in the skill; always derive from the live DataFrame.
- Do not silently fall back; every relaxation step must be recorded so the itinerary layer can surface the compromise.
- Do not call this skill for non-accommodation lookups; it will not resolve restaurants, attractions, or transport.