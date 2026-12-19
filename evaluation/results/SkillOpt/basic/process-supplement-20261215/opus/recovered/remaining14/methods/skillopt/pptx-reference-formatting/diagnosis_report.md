# Diagnosis Report: skillopt / pptx-reference-formatting

## 1. 诊断修复前轨迹
- baseline_result: `/Users/elsie/Desktop/SkillOpt-eva/experiments/opus47-remaining14-skillopt-opus47-tatu-20261205/baseline/original-skill/pptx-reference-formatting/benchmark_result.json`
- baseline comparable/pass: `True` / `False`
- baseline error category: `None`
- rollout_dir: `/Users/elsie/Desktop/SkillOpt-eva/experiments/opus47-remaining14-skillopt-opus47-tatu-20261205/jobs/baseline-original-skill/pptx-reference-formatting-opus47-original-skill-r002`

## 2. 诊断定位的 skill，以及如何修复
- overall diagnosis: The agent produced output that failed two verifier checks: (1) title paragraphs on slides 2–6 were not center-aligned at the paragraph level (missing algn='ctr' on <a:pPr>), and (2) the Reference slide body paragraphs lacked <a:buAutoNum> auto-numbered bullets. Both failures stem from the pptx SKILL.md lacking concrete guidance on paragraph-level formatting primitives: setting <a:pPr algn='ctr'> for centering and inserting <a:buAutoNum type='arabicPeriod'> for ordered bullets. The agent centered shapes geometrically rather than setting paragraph alignment, and used plain bullets instead of auto-numbered ones. SKILL.md should be augmented with explicit XML and python-pptx recipes for these two common operations, along with a verification checklist.
- diff: `/Users/elsie/Desktop/SkillOpt-eva/experiments/opus47-remaining14-skillopt-opus47-tatu-20261205/methods/skillopt/pptx-reference-formatting/diff.patch`
- `pptx/SKILL.md` diagnosed=True confidence=0.9
  - diagnosis: The pptx SKILL.md covers unpacking and general XML structure but lacks explicit guidance on two commonly-tested paragraph-level formatting constructs: (a) centering a paragraph via <a:pPr algn="ctr"/> (not just centering the shape/text frame), and (b) applying auto-numbered bullets via <a:buAutoNum type="arabicPeriod"/> inside <a:pPr>. These omissions directly caused the two verifier failures (test_titles_center_aligned and test_reference_body_uses_ordered_bullets).
  - repair: Add a 'Paragraph-level formatting recipes' section to pptx/SKILL.md covering: (1) Paragraph centering — explain that each <a:p> must have an <a:pPr algn="ctr"/> child (create pPr as the first child of <a:p> if missing); in python-pptx use `paragraph.alignment = PP_ALIGN.CENTER`. Emphasize that centering the shape/text frame geometrically is NOT sufficient — verifiers inspect the per-paragraph pPr algn attribute. (2) Auto-numbered (ordered) bullets — each body paragraph needs <a:pPr> containing <a:buAutoNum type="arabicPeriod"/> (other types: alphaLcPeriod, romanUcPeriod, optional startAt attribute). Since python-pptx has no high-level API for buAutoNum, instruct direct XML manipulation via lxml: e.g. `pPr = paragraph._pPr or paragraph._p.get_or_add_pPr(); buAutoNum = OxmlElement('a:buAutoNum'); buAutoNum.set('type','arabicPeriod'); pPr.append(buAutoNum)`. Include a minimal end-to-end example creating a 'Reference' slide with auto-numbered bullets and center-aligned title paragraphs. Add a verification checklist: after saving, re-unpack the pptx and grep for `algn="ctr"` and `a:buAutoNum` in the target slide XML to confirm formatting was applied at the paragraph level.
  - change_summary: ['insert_after:applied_insert_after']
  - diff_stats: {'added_lines': 62, 'removed_lines': 0}

## 3. 是否修复成功及原因
- comparable/pass: `True` / `True`
- skill_exposure_verified: `True`
- outcome_category: `repair_success`
- analysis: The method-skill run is comparable and passed the task verifier.

## 4. 修复时间及成本开销
- optimizer total tokens: `5055`
- optimizer duration sec: `13.155`
- baseline evaluation: `{'wall_time_sec': 561.4, 'cost_usd': None, 'provider_requests': 30, 'agent_iterations': 30, 'termination_reason': 'end_turn'}`
- method evaluation: `{'wall_time_sec': 1920.8, 'cost_usd': 0.8933625, 'provider_requests': 25, 'agent_iterations': 25, 'termination_reason': 'end_turn'}`
- known_total_cost_usd: `0.8933625`
