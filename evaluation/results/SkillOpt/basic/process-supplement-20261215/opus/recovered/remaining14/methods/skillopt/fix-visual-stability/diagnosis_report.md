# Diagnosis Report: skillopt / fix-visual-stability

## 1. 诊断修复前轨迹
- baseline_result: `/Users/elsie/Desktop/SkillOpt-eva/experiments/opus47-remaining14-skillopt-opus47-tatu-20261205/baseline/original-skill/fix-visual-stability/benchmark_result.json`
- baseline comparable/pass: `True` / `False`
- baseline error category: `None`
- rollout_dir: `/Users/elsie/Desktop/SkillOpt-eva/experiments/opus47-remaining14-skillopt-opus47-tatu-20261205/jobs/baseline-original-skill/fix-visual-stability-opus47-original-skill-r001`

## 2. 诊断定位的 skill，以及如何修复
- overall diagnosis: Across all three samples, the agent failed to reduce CLS below 0.1 (final 0.31) and never added width/height attributes to any of the 15 product images. It also never invoked the browser-testing skill to measure CLS iteratively (0 skill invocations), and its space-reservation attempts for async-loaded components (banners, side pane, results bar) used incorrect dimensions. Root causes converge on three skills: (1) react-best-practices lacks a prominent, prioritized CLS repair playbook — image dimensions FIRST, then correctly-sized reservations for async content; (2) web-interface-guidelines mentions the image width/height rule but buries it in a reference table rather than elevating it as a mandatory first-pass fix with a concrete audit recipe; (3) browser-testing advertises measure-cls.ts in its frontmatter but the body only documents waterfall measurement, so the agent never adopted an iterative measure→fix→re-measure workflow.
- diff: `/Users/elsie/Desktop/SkillOpt-eva/experiments/opus47-remaining14-skillopt-opus47-tatu-20261205/methods/skillopt/fix-visual-stability/diff.patch`
- `browser-testing/SKILL.md` diagnosed=True confidence=0.7
  - diagnosis: The frontmatter advertises measure-cls.ts and detect-flicker.ts but the SKILL.md body only documents a generic waterfall-focused measure.ts. The agent made 56 tool calls with 0 skill invocations and never measured CLS during repair, so it couldn't detect that its reservation sizes were wrong (final CLS 0.31, ~3x over threshold) until the final verifier run.
  - repair: Add a prominent 'CLS Repair Workflow — MUST verify before finishing' section at the top documenting measure-cls.ts (and detect-flicker.ts) with: (1) exact command to run against http://localhost:3000; (2) expected output format and the 0.1 threshold; (3) the session-window CLS algorithm matching the verifier's methodology, including scrolling and triggering pagination to catch shifts from late-loading banners, side panes, and results bars; (4) an iterative workflow — baseline CLS → apply one category of fix (start with image dimensions) → re-measure → iterate until CLS < 0.1; (5) sample output interpretation showing which component is causing shifts; (6) explicit instruction: 'Do not declare the task complete without re-measuring CLS end-to-end.'
  - change_summary: ['insert_after:applied_insert_after']
  - diff_stats: {'added_lines': 52, 'removed_lines': 0}
- `react-best-practices/SKILL.md` diagnosed=True confidence=0.9
  - diagnosis: The skill enumerates 45 rules across 8 categories but surfaces no concrete, prioritized CLS repair playbook for this exact failure pattern (product images without dimensions + under-reserved space for async-loaded components). The visual-stability guidance is too abstract and buried, so the agent spent its iteration budget on partial reservation fixes while completely skipping the highest-impact fix (image width/height on 0/15 images) and never verified results.
  - repair: Add a prominent top-of-file 'Visual Stability / CLS Repair Playbook' section with an ordered checklist and concrete code examples: (1) FIRST, audit every <img> and next/image and add explicit width+height attributes (or CSS aspect-ratio) — call out product card images as the most common offender; show a before/after JSX snippet preserving existing className/id/data-testid. (2) For any component that mounts or appears after initial render (banners, side panes, results bars, skeletons), reserve exact space via min-height/min-width or aspect-ratio on the wrapper BEFORE mount; instruct agents to measure the actual rendered height in devtools rather than estimating from padding/line-height. (3) Avoid conditional null↔content rendering; render a sized placeholder instead. (4) Mandatory completion checklist: all <img>/Image tags have width+height, all async components have correctly-sized reserved containers, and CLS has been re-measured with browser-testing's measure-cls.ts and is < 0.1. (5) Explicitly instruct the agent to apply fix→measure→iterate rather than batching edits.
  - change_summary: ['insert_after:applied_insert_after']
  - diff_stats: {'added_lines': 57, 'removed_lines': 0}
- `web-interface-guidelines/SKILL.md` diagnosed=True confidence=0.85
  - diagnosis: The guidelines correctly state '<img> needs explicit width and height (prevents CLS)' but this critical rule is buried in a quick-reference table. The agent failed the test_images_no_cls check with 0/15 images having dimensions, showing the rule was not surfaced strongly enough and no audit recipe was provided for finding violators in an existing codebase.
  - repair: Promote the image-dimensions rule to a dedicated top-level 'Mandatory Image Dimensions (CLS Critical)' section containing: (1) explicit instruction that this is the single highest-impact CLS fix and must be applied FIRST before any other visual-stability work; (2) a grep/ripgrep recipe to find all <img> tags lacking width or height attributes (e.g., `rg '<img(?![^>]*\bwidth=)' --pcre2`); (3) concrete before/after JSX examples showing how to add width/height while preserving className, id, and data-testid attributes; (4) clarify that either width+height attributes OR CSS aspect-ratio are acceptable; (5) a cross-reference to react-best-practices for reserving space for async content as the follow-up fix.
  - change_summary: ['insert_after:applied_insert_after']
  - diff_stats: {'added_lines': 56, 'removed_lines': 0}

## 3. 是否修复成功及原因
- comparable/pass: `True` / `True`
- skill_exposure_verified: `True`
- outcome_category: `repair_success`
- analysis: The method-skill run is comparable and passed the task verifier.

## 4. 修复时间及成本开销
- optimizer total tokens: `9433`
- optimizer duration sec: `18.663`
- baseline evaluation: `{'wall_time_sec': 1729.6, 'cost_usd': None, 'provider_requests': 60, 'agent_iterations': 60, 'termination_reason': 'max_iterations'}`
- method evaluation: `{'wall_time_sec': 2686.5, 'cost_usd': 4.21296875, 'provider_requests': 60, 'agent_iterations': 60, 'termination_reason': 'max_iterations'}`
- known_total_cost_usd: `4.21296875`
