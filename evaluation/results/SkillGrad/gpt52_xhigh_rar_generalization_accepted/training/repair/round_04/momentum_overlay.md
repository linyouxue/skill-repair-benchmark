### [reserves-at-risk-calc (round 3)] wrong annualization (near-term vs annualized volatility) caused systematically too-large exposure and RaR%
- signal: failure
- pattern: horizon-unit-alignment-sanity-check
- anchor: financial-models
- gap: executor selected the Step 1 **annualized** 3‑month volatility as the shock input when building the “valuation exposure (95% shock)” formula, even though the task hint framed the output as a “near-term valuation swing” (implying the non‑annualized recent volatility should be used, or an explicit horizon scaling should be applied). The workflow verified “recalc success + numeric cells,” but did not do a unit/horizon sanity check (annualized vs period; percent vs decimal) that would have caught this systematic scale error.
- proposed_change: add an explicit “units & horizon sanity-check” rule under L2 ## Financial models: before propagating formulas that multiply by vol/shock rates, (a) identify intended horizon from prompt, (b) label candidate inputs’ horizons/units, (c) convert explicitly (including √time scaling when needed) rather than substituting annualized numbers by default, and (d) do a back-of-envelope 1‑country spot check using both plausible inputs to confirm magnitude prior to mass fill.

## WORKFLOW-THEMES

- (none this iteration)
