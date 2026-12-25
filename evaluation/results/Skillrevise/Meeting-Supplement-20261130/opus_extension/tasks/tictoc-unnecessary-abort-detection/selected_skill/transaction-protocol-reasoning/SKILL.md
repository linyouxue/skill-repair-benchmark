# Trace-Driven Abort Classification

## Purpose
Classify each record in a concurrency-control trace as necessary or unnecessary (or any analogous per-record label) by grounding the decision rule in the trace's declared column semantics, testing candidate predicates against boundary cases, and emitting a verifier-aligned output file.

## When to Use
Use when the task supplies trace files (TSV/CSV/Parquet) with named columns and asks for a per-record or per-id classification written to a specified output path. Do not use for pure protocol-spec reading tasks with no trace input.

## Procedure
- Schema discovery: list each input file, print the first and last few rows, confirm column count, delimiter, header presence, and dtype of every field against the task's declared semantics. Record any field the task says is NOT available (e.g., missing read timestamps) and treat it as unknown, not inferable.
- Per-key timeline construction: group write-like records by their key and sort by the timestamp/counter fields the task defines. For each candidate record to classify, extract the local slice of the timeline relevant to its key.
- Candidate predicate enumeration: write down at least two plausible decision rules (e.g., version-window only; version-window AND counter-visibility; version-window OR counter-visibility). For each, state which column it reads and which task-declared semantic justifies it. Reject any predicate that assumes a field the task marked unavailable.
- Boundary-case audit (execution anchor): construct or query example rows covering equality boundaries (local==current, candidate==current), ordering edges (candidate<current), counter edges (write-counter > abort-counter), and the no-intervening-write case. Print the label each candidate predicate assigns and keep only the predicate whose labels are each defensible from the declared semantics.
- Classification task scope: if the task says "detect every X", do not default to the non-X label under ambiguity; instead require an explicit justification (citing a task-declared semantic) before excluding a row from X. Record aggregate counts and verify total_records == labeled_X + labeled_notX.
- Write output at the exact path and shape the task specifies. Then reload it and assert it parses, that ids/elements are unique, sorted as required, and typed as required. Fail loudly if any assertion fails.

## Constraints / Pitfalls
- Do not import predicates from external papers or memory; every clause must cite a column the task defined.
- Do not sample only a handful of rows for self-validation; audit must cover enumerated boundary cases, not random rows.
- Do not silently redirect the output path or change its JSON shape; if writing fails, diagnose permissions or path typos.
- If a needed field is explicitly absent from the trace, state the ambiguity and prefer the predicate that avoids assuming it, rather than inventing a proxy.
- Keep the final output free of duplicates and in the required order; verify by reloading the file, not by trusting the in-memory structure.