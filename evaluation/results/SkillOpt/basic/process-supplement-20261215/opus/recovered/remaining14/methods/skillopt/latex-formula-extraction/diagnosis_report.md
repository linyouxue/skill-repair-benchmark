# Diagnosis Report: skillopt / latex-formula-extraction

## 1. 诊断修复前轨迹
- baseline_result: `/Users/elsie/Desktop/SkillOpt-eva/experiments/opus47-remaining14-skillopt-opus47-tatu-20261205/baseline/original-skill/latex-formula-extraction/benchmark_result.json`
- baseline comparable/pass: `True` / `False`
- baseline error category: `None`
- rollout_dir: `/Users/elsie/Desktop/SkillOpt-eva/experiments/opus47-remaining14-skillopt-opus47-tatu-20261205/jobs/baseline-original-skill/latex-formula-extraction-opus47-original-skill-r001`

## 2. 诊断定位的 skill，以及如何修复
- overall diagnosis: Across all three samples, the agent used the marker skill to convert the PDF to markdown but failed in two consistent ways: (1) it extracted only 4 of 5 expected display formulas, missing one equation, and (2) it did not detect a bracket-mismatch typo (`\left[` paired with `\right)` in the H_{i,M} Hamiltonian formula) and therefore did not append a corrected 'fixed' version as the task requires. The marker/SKILL.md gives correct conversion instructions but lacks task-specific guidance for exhaustively enumerating display-mode formulas, preserving LaTeX verbatim, auditing delimiter/bracket pairings, and emitting fixed versions. The pdf skill is not directly implicated since marker was the primary extraction tool.
- diff: `/Users/elsie/Desktop/SkillOpt-eva/experiments/opus47-remaining14-skillopt-opus47-tatu-20261205/methods/skillopt/latex-formula-extraction/diff.patch`
- `marker/SKILL.md` diagnosed=True confidence=0.85
  - diagnosis: The marker skill converts PDFs to Markdown while preserving LaTeX, but provides no guidance for the downstream formula-extraction workflow that this task requires: (a) exhaustively enumerating every display-mode equation (`$$...$$`, `\[...\]`, `equation`/`align`/`gather` environments) and cross-checking the count against the PDF — the agent missed 1 of 5 formulas; (b) preserving LaTeX tokens verbatim (don't swap `\text{sgn}`↔`\mathrm{sgn}`, don't re-space subscripts, don't collapse `\left(...\right)`); (c) stripping trailing equation tags (`\tag{...}`, `(1)`, trailing commas/periods) and normalizing to single-line `$$...$$`; (d) auditing each formula for syntax issues, especially mismatched `\left`/`\right` delimiter shapes (e.g., `\left[ ... \right)`) and unbalanced braces; and (e) applying the 'fixed version' convention of appending a corrected copy after the original only for true syntax/typo errors, never semantic physics changes.
  - repair: Add a 'Displayed-formula extraction workflow' section to marker/SKILL.md covering: (1) After running marker_single, parse the markdown and enumerate every display-math block (`$$...$$`, `\[...\]`, `\begin{equation|align|gather|multline}...\end{...}`); cross-check the count against page images (e.g., via pdftoppm) or numbered equations in the PDF to ensure no equation is missed — warn that marker may merge, split, or drop equations, especially multi-line or closely-spaced ones. (2) Preserve LaTeX verbatim: do not substitute `\text{sgn}`↔`\mathrm{sgn}`, do not add/remove spaces in sub/superscripts, do not rewrite `^N`→`^{N}`, do not collapse `\left(...\right)` to bare parens. (3) Provide a regex/parser snippet that extracts each display block, strips trailing `\tag{...}`, parenthesized equation numbers like `(1)`, trailing commas/periods, and outer whitespace, and emits one formula per line as `$$...$$`. (4) Add a 'LaTeX syntax audit' subsection with a helper (e.g., a `\left`/`\right` matcher) that checks balanced delimiter *shapes* (`\left[` must pair with `\right]`, `\left(` with `\right)`), balanced braces, and flags unknown commands or stray characters. (5) Document the fix convention: keep the original (possibly buggy) formula, then append the corrected formula as an additional `$$...$$` block on a new line, correcting only syntax/typo issues (bracket mismatch, misspelled commands) while leaving physics meaning untouched. Include a short end-to-end Python example demonstrating extraction → normalization → audit → emit original+fixed.
  - change_summary: ['append:applied_append']
  - diff_stats: {'added_lines': 137, 'removed_lines': 0}
- `pdf/SKILL.md` diagnosed=False confidence=n/a
  - diagnosis: 
  - repair: 
  - change_summary: []
  - diff_stats: {'added_lines': 0, 'removed_lines': 0}

## 3. 是否修复成功及原因
- comparable/pass: `True` / `True`
- skill_exposure_verified: `True`
- outcome_category: `repair_success`
- analysis: The method-skill run is comparable and passed the task verifier.

## 4. 修复时间及成本开销
- optimizer total tokens: `6519`
- optimizer duration sec: `13.791`
- baseline evaluation: `{'wall_time_sec': 3481.2, 'cost_usd': None, 'provider_requests': 24, 'agent_iterations': 24, 'termination_reason': 'end_turn'}`
- method evaluation: `{'wall_time_sec': 15540.8, 'cost_usd': 0.67041125, 'provider_requests': 16, 'agent_iterations': 16, 'termination_reason': 'end_turn'}`
- known_total_cost_usd: `0.67041125`
