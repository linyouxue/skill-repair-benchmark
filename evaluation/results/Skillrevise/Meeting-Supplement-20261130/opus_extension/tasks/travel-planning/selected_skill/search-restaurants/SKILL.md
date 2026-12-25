# Travel Itinerary Assembly From Bundled Dataset

## Purpose
Produce a verifier-aligned multi-day, multi-city travel itinerary JSON by grounding every city, accommodation, restaurant, and attraction in the bundled dataset, then validating the written artifact against the task's structural and content contract before claiming completion.

## When to Use
Use this skill when the task requests a day-by-day travel plan with explicit constraints such as number of days, origin city, destination cities or region, budget cap, dietary cuisines, accommodation properties (for example pet-friendly), transportation restrictions (for example no flights), and a required JSON output path. Do not use this skill for single-POI lookups or free-form travel advice where no structured artifact is required.

## Procedure
- Parse the task spec into a constraint record: origin, destination region or city list, exact day count, date range, party size, budget cap, required cuisines, accommodation filters, excluded transportation modes, and the exact output path.
- Discover the dataset: list the data directory (default `/app/data`, otherwise search the workspace) and map the available CSV or JSON files to roles (cities, accommodations, restaurants, attractions, distance or routing). Print the discovered files and their roles before any filtering.
- Resolve tooling: try importing the provided search module(s); if import fails or returns no rows, fall back to reading the mapped CSVs directly with pandas. Keep the same filtering semantics in both branches.
- Select destination cities from the dataset only (never from model memory). Enumerate candidates that match the region constraint, then pick the required count using the routing or distance data to minimize backtracking from the origin.
- Build the day-by-day skeleton: assign exactly the required number of days, mark travel days with `current_city` of the form `"from A to B"` and a non-flight `transportation` string, and stationary days with a single city.
- For each day, select:
- Accommodation: filter by positive pet-friendly signal (for example the row's pet policy field explicitly allows pets, or the name/description contains a pet-friendly marker) AND exclude rows that explicitly forbid pets. If zero candidates remain, relax to the next cheapest row in the city whose description does not forbid pets and record the relaxation.
- Meals: match cuisines against the dataset's cuisine field by exact token membership (split on comma and strip), not substring match on the restaurant name. Rotate across the required cuisine set over the trip so each required cuisine appears at least once.
- Attractions: pick at least one, preferably two, attractions from the dataset for the day's primary city. Travel days must still include attractions in either the origin or destination city; never emit `"-"` for `attraction`. Join with `;` and end with a trailing `;`.
- Track a running cost estimate (accommodation per night times party size where applicable, plus meal and transport estimates). If the running total approaches the budget cap, downgrade accommodations or meals before proceeding; never silently exceed the cap.
- Emit the JSON to the exact task-specified output path with top-level keys `plan` (array of day objects in the required schema) and `tool_called` (list of search skills actually invoked).
- Post-write verification checkpoint (mandatory): reload the written file and assert all of the following; on any failure, repair the offending field and rewrite before reporting completion:
- File exists and is readable at the exact task-specified path.
- `plan` length equals the required day count; each day has every required key as a non-empty string (or `"-"` only where the spec permits).
- Required number of distinct destination cities from the dataset appear across `current_city`.
- No transportation string contains the token `flight` or `fly` when flights are excluded.
- Every `accommodation` string carries an explicit pet-friendly signal when pets are required.
- Every required cuisine appears at least once across breakfast/lunch/dinner fields.
- Every `attraction` value is non-empty and ends with `;`.
- Estimated total cost is less than or equal to the budget cap. Print a single PASS summary line listing each check, or raise with the failing field name.

## Constraints / Pitfalls
- Never invent cities, accommodations, restaurants, or attractions; every named entity must come from the discovered dataset rows.
- Do not match cuisines by substring on restaurant names; use the structured cuisine field with tokenized equality.
- Do not treat absence of a "no pets" phrase as pet-friendly; require a positive signal and record a fallback when relaxing.
- Do not switch the output path silently; if writing to the task-specified path fails, diagnose permissions or mounts rather than redirecting.
- Do not skip the post-write reload-and-assert step; claiming success without it is the primary observed failure mode.
- Keep transportation strings consistent with the excluded-modes constraint (for example self-driving or train when flights are excluded).
- Do not hard-code dataset filenames, city lists, or POIs from prior runs; rediscover on each execution.