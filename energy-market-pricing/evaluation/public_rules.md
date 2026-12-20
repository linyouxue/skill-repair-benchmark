### Commitment with shared startup fuel and a local peaking station

Read /root/network.json. In each case clear the three periods in `horizon` jointly. Apply the counterfactual rating to the specified line for all periods. Determine a fresh physical schedule and the associated settlement prices in each case. This market uses the rules below, including its own convention for fast-start offers.

**Operating conditions shared by both runs**

* Period durations are `hours`. Multiply each signed bus PD by the corresponding `load_factors` entry. No load shedding. Use the linear energy offers from gencost on MW production. Respect generator PMIN (including negative values) and PMAX unless the unit rules below replace them. Spinning reserve is free, nonnegative and capped by the unit's `reserve_capacity`. Production plus reserve cannot exceed PMAX. Meet `reserve_requirement` separately in each period. Storage offers no reserve. Reserve is not deployed.
* Limit production increases and decreases by the respective `ramp_up_mw_per_hour` and `ramp_down_mw_per_hour` entries times the hours between period midpoints. Use generator row order. For the units in `commitment.units`, apply these ramp constraints only between two adjacent online periods. All other rows of `gen` are available throughout. The additional peaking station is governed by its own operating rules below. No outside production point is imposed.
* Each store chooses continuous charging and discharging MW, each independently from zero to `power_mw`. Charging withdraws power, discharging supplies it. Over a period, add duration times (charge times charge efficiency minus discharge divided by discharge efficiency) to the stock. Respect the given initial and final stocks and the range from zero to `energy_mwh`. Pay `throughput_fee_per_mwh` on both grid-side energy quantities. Do not add mode restrictions.
* In each period, the same production, reserves, storage and loads must work on the intact grid and in each separate single-line outage in `security.single_outages`. Remove only the specified one-based branch row. Keep parallel circuits. For each state use its own angles, fix the reference bus angle and balance net injections against outward flows at every bus. Flow from i to j equals baseMVA times (angle_i minus angle_j) divided by series reactance x. Ignore taps, phase shifts, shunts and losses. Limit absolute flows by RATE_A in the intact state. In outages apply `emergency_limit_multiplier` to the surviving lines' intact limits after any expansion. Ignore RATE_B and RATE_C.
* Count costs once per period, independent of the number of network states. Multiply production and storage costs by duration. Optimize total dollars over the horizon.

**Physical dispatch**

The twelve units listed in `commitment.units` are identified by one-based `gen_row`. They start offline and may stay off or run for one contiguous block of whole periods. Its duration in hours must meet `minimum_run_hours` within the horizon. At most `max_starts_per_period` units may start in each period. No starts before the first period. There is no mandatory shutdown at horizon end.

An offline unit has zero production and reserve. When online, replace PMIN by `online_min_mw`. Cap production in its first online period by `startup_max_mw` and in an online period immediately followed by an offline period by `shutdown_max_mw`. Apply both if applicable. These caps affect energy alone. The nameplate PMAX coupling with reserve still applies.

Pay `no_load_usd_per_hour` for each online hour. At a start, add the single `startup_usd` entry corresponding to the largest `delay_hours` threshold no greater than the elapsed offline hours, including `initial_off_hours` and all intervening periods. These amounts exclude the shared startup fuel bill.

**Additional station and shared startup fuel**

The additional peaking station in `startup_pool.station` is separate from `gen`. It is available only in period 2. It may stay off or select exactly one mode. Selecting a mode consumes one of the same three start slots in period 2. Its output at the specified bus must be between the mode's `min_mw` and `max_mw` during that interval, and zero otherwise. Pay its `start_usd` once plus `energy_usd_mwh` on actual MWh. It supplies no reserve, has no other charges or ramp limits and must have identical output in every grid state.

Purchase startup fuel once for the whole horizon, jointly for the twelve switchable generators and this station. Each generator that starts uses its `fuel_lots` plus its `delayed_start_lots` if it starts after period 1. The station consumes just the selected mode's `fuel_lots`. Unused resources consume nothing. Production quantities do not affect these withdrawals. Let Q be total lots. The list `startup_pool.blocks` gives successive incremental blocks, each with its own number of lots and dollar price per lot. Fill the cheapest block first and continue as necessary. Let C(Q) be the resulting total bill, with C(0) = 0. No purchases beyond the listed quantities are possible.

Optimize the entire physical plan jointly to minimize all operating and fixed costs above plus C(Q) once. Reconsider both the generator schedules and station choice when the line rating changes. Do not carry purchases across cases.

**Settlement**

Keep the chosen online periods, the station mode, and all startup quantities fixed. Offline resources remain off. Evaluate a separate continuous pricing run, keeping all operating conditions from physical dispatch except for the following offer and minimum-output rules.

For an active resource using q lots, its avoidable fuel cost is the reduction in the pool bill if its own startup withdrawal alone were removed. All other withdrawals remain fixed. Evaluate this separately for each eligible resource against the same physical Q. Do not redistribute the bill proportionally or add the full physical fuel bill to the settlement objective.

* For each online generator with `fast_start` true, lower its online minimum to zero. Replace its start and no-load charges with a per-MWh addition to its energy offer. The numerator is its physical start charge, its total no-load charges, and its avoidable fuel cost added together. Divide by nameplate PMAX times total online hours. Apply the new offer in all online periods. Preserve startup and shutdown caps. Other generator offers, minima and fixed charges are unchanged.
* For the selected station mode, retain its contracted minimum and maximum. Replace the station start charge with an addition to its energy offer equal to (mode start charge plus its avoidable fuel cost) divided by (mode maximum MW times the duration of period 2). If off, the station cannot participate.

Re-optimize generation, storage, reserves and network flows jointly at the settlement offers.

Report second-period LMPs in USD/MWh. A node's price is the marginal increase in optimized settlement cost for infinitesimal extra energy consumed there uniformly during the second period. Apply the change after scaling demand and identically in every network state. Hold the physical schedule, offer terms, reserve requirements and other demand fixed.

Use the report schema above and write /app/output/report.json. For both cases use the physical run for average hourly cost (total dollars divided by total hours), binding lines (second-period intact state at 99% of limit or above) and congestion relief. Use settlement for LMPs and the analogous marginal price per MW-hour of second-period reserve. Rank drops by base LMP minus counterfactual LMP, breaking ties by ascending bus ID.

Only LMPs are scored. Each of the 2,869 native integer bus IDs in each case earns one point for absolute error at most 0.01 USD/MWh. A missing, repeated or invalid price affects only that item. Unknown IDs earn no credit. Divide all correct prices by 5,738.
