import gzip
import json
import os
import shutil
from pathlib import Path

import openpyxl
import run_skilltta_controlled as core
from audited_adapter import AuditedCaller, file_map, retrieve, sha256, write_json

root = Path(__file__).resolve().parents[1]
training = root / 'training'
inputs = training / 'inputs'
attempt = training / os.environ.get('RAR_ADAPTER_ATTEMPT', 'adapter-a18')
attempt.mkdir()
evidence = attempt / 'method_evidence'
caller = AuditedCaller(core.read_env(Path(os.environ['WML_GPT52_ENV_FILE']))['WML_API_KEY'], evidence / 'model_calls')
prompt = (inputs / 'task_prompt.md').read_text()
corpus = root / 'method_source/BigCodeBench-v0.1.1.jsonl.gz'
ids = retrieve(prompt, corpus)

def workbook(path):
    book = openpyxl.load_workbook(path, read_only=False, data_only=False)
    try:
        sheets = {}
        for ws in book:
            cells = {cell.coordinate: cell.value
                     for row in ws.iter_rows() for cell in row if cell.value is not None}
            sheets[ws.title] = {
                'rows': ws.max_row,
                'columns': ws.max_column,
                'cells': cells,
            }
        return sheets
    finally:
        book.close()

write_json(evidence / 'input-provenance.json', {
    'training_split': 'A-2023',
    'training_sha256': file_map(inputs),
    'retrieval_sha256': sha256(corpus),
    'retrieved_task_ids': ids,
    'holdout_accessed': False,
})
feedback = json.loads((inputs / 'outputs/allowed_feedback.json').read_text())
acp = [json.loads(line) for line in (inputs / 'records/acp_trajectory.jsonl').read_text().splitlines()]
failure = {
    'execution_index': json.loads((inputs / 'index.json').read_text()),
    'training_workbooks': {name: workbook(inputs / 'inputs' / name)
                           for name in ('test-rar.xlsx', 'gold-prices.xlsx')},
    'actual_failed_workbook': workbook(inputs / 'outputs/rar_result.xlsx'),
    'allowed_feedback': feedback,
    'complete_acp': acp,
}
import gzip
with gzip.open(evidence / 'training-context.json.gz', 'wt', encoding='utf-8') as stream:
    json.dump(failure, stream, ensure_ascii=False, separators=(',', ':'))
Path(evidence / 'training-context.json').unlink(missing_ok=True)
def compact_events(events):
    compact = []
    for index, event in enumerate(events, 1):
        row = {'index': index, 'type': event.get('type')}
        for key in ('status', 'title', 'text', 'tool_call_id'):
            if event.get(key) is not None:
                value = str(event[key])
                row[key] = (value[:360] if key in ('title','text') and event.get('type') in ('user_message','agent_message','agent_thought') else value[:90]) + ('…' if len(value) > 360 else '')
        content = event.get('content')
        if content is not None:
            value = json.dumps(content, ensure_ascii=False, default=str)
            row['content_excerpt'] = value[-150:] if any(term in value.lower() for term in ('error','traceback','exception','exit code: 1')) else ''
        compact.append(row)
    return compact

diagnosis_context = {
    'task_id': 'reserves-at-risk-calc',
    'split': 'A-2023 training',
    'training_inputs_sha256': file_map(inputs),
    'prompt': prompt,
    
    'failed_workbook_answer_sheet': failure['actual_failed_workbook'].get('Answer', {}),
    'verifier_failed_items': [item for item in feedback.get('tests', []) if item.get('status') == 'failed'],
    'baseline_execution_metadata': failure['execution_index'],
    'baseline_trajectory_relevant_events': compact_events(acp)[-8:],
    'baseline_trajectory_full_sha256': sha256(inputs / 'records/acp_trajectory.jsonl'),
    'original_skill_bundle_sha256': file_map(inputs / 'original_skills'),
}
write_json(evidence / 'diagnosis-context.json', diagnosis_context)
del failure, diagnosis_context, acp
import shutil
reuse = root / 'training/adapter-a10'
synthesis_evidence = reuse / 'method_evidence'
if (reuse / 'method_evidence/synthesis.json').is_file():
    shutil.copytree(synthesis_evidence / 'model_calls/synthesis-r0',
                    evidence / 'model_calls/synthesis-r0')
    shutil.copy2(synthesis_evidence / 'synthesis.json', evidence / 'synthesis.json')
    synthesis = json.loads((evidence / 'synthesis.json').read_text())
else:
    synthesis = core.model_json(caller, 'synthesis-r0', 'skilltta_retrieval_synthesis',
    'You are the temporary-synthesis stage of SkillTTA. Return JSON only.',
    {'task_prompt': prompt, 'retrieved_passing_examples': core.load_bigcodebench(corpus, ids),
     'instruction': 'Synthesize a reusable temporary task-guidance Skill transferring useful patterns from the examples. Return skill_markdown and rationale. Use YAML frontmatter with name: skilltta-task-guidance. Avoid hard-coded answers.'})
assert isinstance(synthesis['skill_markdown'], str) and synthesis['skill_markdown'].strip()
write_json(evidence / 'synthesis.json', synthesis)
bundle = attempt / 'working_skill'
shutil.copytree(inputs / 'original_skills', bundle)
guidance = bundle / 'skilltta-task-guidance/SKILL.md'
guidance.parent.mkdir()
guidance.write_text(synthesis['skill_markdown'].rstrip() + '\n')
diagnosis_source = os.environ.get('RAR_REUSE_DIAGNOSIS_FROM')
if diagnosis_source:
    source = root / 'training' / diagnosis_source
    source_call = source / 'method_evidence/model_calls/diagnosis-r0'
    proof = json.loads((source_call / 'attempt-001/receipt.json').read_text())
    assert proof['http_status'] == '200' and proof['finish_reason'] == 'stop'
    assert proof['model'] == 'gpt-5.2@AIHUBMIX-default' and proof['reasoning_effort'] == 'xhigh'
    assert proof['response_sha256'] == sha256(source_call / 'attempt-001/response.raw.json')
    shutil.copytree(source_call, evidence / 'model_calls/diagnosis-r0')
    diagnosis = json.loads((source / 'method_evidence/diagnosis.json').read_text())
else:
    diagnosis = core.model_json(caller, 'diagnosis-r0', 'evidence_grounded_diagnosis',
        'You are the evidence-grounded diagnosis stage of SkillTTA. Return one concise diagnosis JSON now. Do not narrate analysis.',
        {'task_prompt': prompt, 'current_skill_files': {'xlsx/SKILL.md': core.text_files(bundle)['xlsx/SKILL.md']},
         'other_bundle_files': {name: sha256(bundle / name) for name in file_map(bundle) if name != 'xlsx/SKILL.md'}, 'training_failure_evidence': {'execution_index': json.loads((inputs / 'index.json').read_text()), 'failed_verifier_items': json.loads((evidence / 'diagnosis-context.json').read_text())['verifier_failed_items'], 'complete_baseline_acp': json.loads((evidence / 'diagnosis-context.json').read_text())['baseline_trajectory_relevant_events'], 'actual_failed_workbook': json.loads((evidence / 'diagnosis-context.json').read_text())['failed_workbook_answer_sheet'], 'training_context_sha256': sha256(evidence / 'training-context.json.gz')},
         'instruction': 'Return strict JSON now with exactly one highest-impact reusable defect. Include diagnoses, affected_files, repair_plan, preservation_constraints, and confidence. Cite failed item names and trace event indices in brief phrases. No prose outside JSON. Do not calculate answers or use holdout data.'})
write_json(evidence / 'diagnosis.json', diagnosis)
affected = diagnosis['affected_files']
if isinstance(affected, list):
    affected = [item if isinstance(item, str) else item.get('path', item.get('file')) for item in affected]
repair_paths = sorted(set(affected))
if not repair_paths or not set(repair_paths) <= core.text_files(bundle).keys():
    mapping = core.model_json(caller, 'diagnosis-file-mapping-r0', 'diagnosis_skill_file_mapping',
        'Map an evidence-grounded diagnosis to existing Skill files only. Return strict concise JSON.',
        {'diagnosis': diagnosis, 'available_skill_files': list(core.text_files(bundle)),
         'instruction': 'The diagnosis may name a generated task artifact instead of an editable Skill. Identify only Skill file(s) whose reusable procedure should change to prevent the diagnosed defect. Return affected_files as exact paths from available_skill_files, plus concise rationale. Choose xlsx/SKILL.md if the defect concerns spreadsheet instructions. No prose outside JSON.'})
    mapped = mapping.get('affected_files', [])
    if isinstance(mapped, list):
        mapped = [item if isinstance(item, str) else item.get('path', item.get('file')) for item in mapped]
    repair_paths = sorted(set(mapped))
    assert repair_paths and set(repair_paths) <= core.text_files(bundle).keys(), mapping
    write_json(evidence / 'diagnosis-file-mapping.json', mapping)
    diagnosis['initial_model_affected_files'] = diagnosis['affected_files']
    diagnosis['affected_files'] = repair_paths
    write_json(evidence / 'diagnosis.json', diagnosis)
for number in (1, 2):
    previous = json.loads((evidence / 'repair-round-1.json').read_text()) if number == 2 else None
    results = {}
    for index, name in enumerate(repair_paths, 1):
        response = core.model_json(caller, f'repair-r{number}-file{index}', 'iterative_repair',
            'You are the iterative repair stage of SkillTTA. Return JSON only.',
            {'repair_round': number, 'task_prompt': prompt, 'diagnosis': diagnosis, 'official_allowed_feedback': feedback,
             'previous_round': previous, 'path': name, 'current_content': (bundle / name).read_text(),
             'instruction': 'Repair or review only the supplied Skill file. Preserve unrelated correct guidance and attachments. Avoid train-specific answers. Return updated_content as complete replacement text or null if no change is warranted, rationale, and residual_risks.'})
        replacement = response['updated_content']
        if replacement is not None:
            core.apply_updates(bundle, {name: replacement})
        results[name] = response
    write_json(evidence / f'repair-round-{number}.json', results)
    candidate = attempt / f'round-{number}'
    shutil.copytree(bundle, candidate)
    write_json(evidence / f'round-{number}-sha256.json', file_map(candidate))
write_json(attempt / 'adapter-summary.json', {'rounds': 2, 'repaired_files': repair_paths, 'retrieval_ids': ids})
