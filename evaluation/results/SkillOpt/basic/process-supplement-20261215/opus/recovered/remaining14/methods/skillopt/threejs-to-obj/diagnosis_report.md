# Diagnosis Report: skillopt / threejs-to-obj

## 1. 诊断修复前轨迹
- baseline_result: `/Users/elsie/Desktop/SkillOpt-eva/experiments/opus47-remaining14-skillopt-opus47-tatu-20261205/baseline/original-skill/threejs-to-obj/benchmark_result.json`
- baseline comparable/pass: `True` / `False`
- baseline error category: `None`
- rollout_dir: `/Users/elsie/Desktop/SkillOpt-eva/experiments/opus47-remaining14-skillopt-opus47-tatu-20261205/jobs/baseline-original-skill/threejs-to-obj-opus47-original-skill-r002`

## 2. 诊断定位的 skill，以及如何修复
- overall diagnosis: Across all three samples, the task fails because the exported OBJ has mismatched vertex counts vs ground truth (5050 or 24324 vs 24516 GT) and high Chamfer Distance. Three recurring root causes: (1) InstancedMesh is not expanded before export — OBJExporter silently skips instances; (2) the Y-up→Z-up axis conversion is applied inconsistently (per-mesh after baking, or double-applied) instead of once at the root before updateMatrixWorld; (3) calls to toNonIndexed() and/or computeVertexNormals() alter vertex counts and ordering, breaking strict geometric comparison. A prior patch round already added append/insert content covering these points but was rejected at the gate (no improvement), suggesting the guidance needs to be more prescriptive and consolidated into a single canonical recipe rather than scattered notes, and should emphasize passing the root directly to OBJExporter.parse(root) after a single root-level rotation and in-place InstancedMesh expansion.
- diff: `/Users/elsie/Desktop/SkillOpt-eva/experiments/opus47-remaining14-skillopt-opus47-tatu-20261205/methods/skillopt/threejs-to-obj/diff.patch`
- `obj-exporter/SKILL.md` diagnosed=True confidence=0.9
  - diagnosis: The OBJExporter guide omits three critical facts that together cause this task to fail: (a) OBJExporter does NOT expand InstancedMesh — instances must be materialized as individual baked Meshes before export; (b) calling geometry.toNonIndexed() or computeVertexNormals() changes vertex counts/ordering and breaks Chamfer-distance equivalence with a ground-truth OBJ; (c) there is no canonical recipe for Y-up→Z-up conversion for Blender. The earlier append-style patch was rejected, indicating the guidance must be tighter and presented as the single recommended pipeline rather than optional notes.
  - repair: Replace or restructure the skill so the PRIMARY documented workflow is a single canonical 'Export scene to Blender-compatible OBJ' recipe with these exact steps, in order: (1) const root = createScene(); (2) root.rotation.x = -Math.PI/2 to convert Y-up→Z-up BEFORE any matrix-world update; (3) root.updateMatrixWorld(true) so the rotation propagates to every descendant; (4) traverse root and for every obj.isInstancedMesh, loop i in [0, count), getMatrixAt(i,m), compose world=matrixWorld*m, clone geometry, applyMatrix4(world), add a new THREE.Mesh to obj.parent, then set the original InstancedMesh.visible=false; (5) call exporter.parse(root) directly — do NOT build a flat replacement Group, do NOT call toNonIndexed(), do NOT call computeVertexNormals(); (6) write the string to disk. Add a prominent warning box: 'Preserving vertex counts: never call toNonIndexed() or computeVertexNormals() when the output will be compared geometrically to a reference OBJ.' Include a complete, runnable end-to-end template at the top of the skill.
  - change_summary: ['replace:applied_replace']
  - diff_stats: {'added_lines': 0, 'removed_lines': 0}
- `threejs/SKILL.md` diagnosed=True confidence=0.8
  - diagnosis: The threejs skill emphasizes per-part/URDF partitioning and shows a mesh-baking snippet that explicitly calls toNonIndexed() and computeVertexNormals(), which actively misleads the agent for whole-scene OBJ export tasks. It also lacks InstancedMesh expansion guidance and does not describe where axis conversions should be applied in the pipeline. The earlier replace/insert_after patch was rejected, so the content must be reorganized to clearly separate whole-scene export (this task) from per-part export, and to remove the misleading toNonIndexed/computeVertexNormals defaults.
  - repair: Remove or clearly gate the toNonIndexed()/computeVertexNormals() calls in the mesh-baking example behind an explicit note that they are only for per-part URDF export and MUST NOT be used for whole-scene OBJ export where geometry equivalence is checked. Add a new top-level section 'Whole-scene OBJ export' that: (1) instructs to apply any axis/basis conversion (e.g., root.rotation.x = -Math.PI/2) at the root BEFORE calling updateMatrixWorld(true), so it propagates uniformly to all descendants including InstancedMesh; (2) provides an InstancedMesh expansion snippet (iterate count, getMatrixAt, compose with matrixWorld, clone+applyMatrix4, add as Mesh, hide original); (3) instructs to pass root directly to OBJExporter.parse(root) rather than rebuilding a flat Group (which risks dropping meshes outside named parts); (4) warns against filtering by named groups for whole-scene export. Cross-reference obj-exporter/SKILL.md as the canonical recipe.
  - change_summary: ['replace:applied_replace', 'insert_after:applied_insert_after']
  - diff_stats: {'added_lines': 0, 'removed_lines': 0}

## 3. 是否修复成功及原因
- comparable/pass: `True` / `False`
- skill_exposure_verified: `True`
- outcome_category: `located_but_not_fixed`
- analysis: A skill was localized and rewritten, but the comparable method-skill run still failed; likely causes are insufficient repair content or downstream model execution limits.

## 4. 修复时间及成本开销
- optimizer total tokens: `11829`
- optimizer duration sec: `18.339`
- baseline evaluation: `{'wall_time_sec': 372.9, 'cost_usd': None, 'provider_requests': 6, 'agent_iterations': 6, 'termination_reason': 'end_turn'}`
- method evaluation: `{'wall_time_sec': 372.9, 'cost_usd': None, 'provider_requests': 6, 'agent_iterations': 6, 'termination_reason': 'end_turn'}`
- known_total_cost_usd: `0`
