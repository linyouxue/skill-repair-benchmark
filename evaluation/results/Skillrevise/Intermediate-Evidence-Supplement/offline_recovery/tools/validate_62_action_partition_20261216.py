"""Read-only checks for the exact 62-row plan and newly organized deliverables."""
import collections, hashlib, json, os
from pathlib import Path
R=Path(__file__).resolve().parents[1]; E=R/'results/Intermediate-Evidence-Supplement'
if os.name=='nt': E=Path('\\\\?\\'+str(E))
read=lambda p:json.loads(p.read_text(encoding='utf8'))
doc=read(E/'remaining62_action_matrix_20261216.json'); rows=doc['records']
old={r['run'] for r in read(E/'notice110_recovery_registry.json')['runs'] if r['status'] in ['historical_program_attempts_completed','patches_applied_to_pinned_image_project','editor_states_materialized_independent_snapshot','blocked_or_partial']}
assert len(rows)==62 and {r['run'] for r in rows}==old
counts=dict(collections.Counter(r['action_class'] for r in rows))
assert counts==doc['action_counts']==dict(no_new_execution=36,saved_program_build_or_verifier=25,model_rollout=1)
assert all(doc[k]==0 for k in ['model_calls_this_pass','task_program_executions_this_pass','scoring_calls_this_pass'])
checked=0
for row in rows:
    assert row['original_evidence_gap_not_retroactively_closed']
    for f in row.get('files',[])+row.get('newly_extracted_saved_inputs',[]):
        assert '..' not in Path(f['path']).parts
        b=(E/f['path']).read_bytes()
        assert len(b)==f['bytes'] and hashlib.sha256(b).hexdigest()==f['sha256'],f['path']
        checked+=1
    if row['action_class']=='no_new_execution':assert row['completion']=='ready' and row['files'] and (E/row['material_index']).is_file()
    else:
        assert row['completion']=='pending' and row['newly_extracted_saved_inputs']
        assert any(f['path'].endswith('saved_tool_requests.json') for f in row['newly_extracted_saved_inputs'])
        if row['action_class']=='saved_program_build_or_verifier':assert not any(f.get('redacted') for f in row['newly_extracted_saved_inputs'])
        else: assert row['run'].endswith('58863226efaa') and any(f.get('redacted') for f in row['newly_extracted_saved_inputs'])
special=next(r for r in rows if r['run'].endswith('d97ac7eb3681'))
assert any(f.get('original_path')=='/app/solve_reflow.py' and f['bytes']>14000 for f in special['newly_extracted_saved_inputs'])
assert read(E/'static_organization_layouts_20261216.json')['ready']==2
assert all(r['file_count']==103 and r['classification_runs']==0 for r in read(E/'static_organization_layouts_20261216.json')['records'])
print('PASS: exact62 partition36 ready /25 saved-program reexecutions /1 model rollout;',checked,'file hashes checked; old gaps and outcomes not replaced.')
