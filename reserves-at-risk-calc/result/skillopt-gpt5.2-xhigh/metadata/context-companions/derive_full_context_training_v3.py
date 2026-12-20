#!/usr/bin/env python3
"""Private, offline, fail-closed full-context evidence candidate; never a trainer run.

Reuses the native low-level Responses/Chat parsers, NOT its dual-body selector,
legacy tool-ID repair, system-role rewriting, or last-user/8k training window.
No networking, subprocesses, environment credentials, or canonical writes.
Scope: completed, non-truncated method end_turn for the explicitly audited source run.
Prior R1 findings are background basis, never a current-run independent context review.
Other healthy budget-limited/normal-timeout outcomes need separate signed
semantic evidence before support; rejection here never invalidates or reruns them.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
import math
import os
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BATCH = ROOT / 'experiments/gpt52-generalization-xhigh-20261219'
NATIVE = ROOT / 'skill-repair-benchmark/src/benchflow/trajectories/export_prime_sft.py'
NATIVE_SHA = 'd375c9914fa2b5f83ddc6437ca4c3276bf591fc073d3e4799be970d8ea08b8b7'
sys.path.insert(0, str(ROOT / 'skill-repair-benchmark/src'))
from benchflow.trajectories import export_prime_sft as native


class Rejected(ValueError):
    pass


def require(ok: Any, why: str) -> None:
    if not ok:
        raise Rejected(why)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def encoded(obj: Any) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def object_json(data: bytes) -> Any:
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, 'duplicate JSON object key')
            result[key] = value
        return result
    return json.loads(data, object_pairs_hook=unique, parse_constant=lambda x: (_ for _ in ()).throw(Rejected('nonfinite JSON')))


def text_shape(value: Any) -> None:
    if value is None or isinstance(value, str):
        return
    require(isinstance(value, list), 'unsupported nontext content')
    for block in value:
        require(isinstance(block, dict) and set(block) == {'type', 'text'} and block['type'] in ('text', 'input_text', 'output_text') and isinstance(block['text'], str), 'unsupported content block')


def call_shape(call: dict) -> None:
    require(isinstance(call, dict) and {'id', 'type', 'function'} <= set(call) <= {'id', 'type', 'function', 'index'}, 'unknown tool call schema')
    require(isinstance(call['id'], str) and call['id'] and call['type'] == 'function', 'missing tool ID/type')
    require('index' not in call or (isinstance(call['index'], int) and not isinstance(call['index'], bool) and call['index'] >= 0), 'invalid transport tool index')
    f = call['function']
    require(isinstance(f, dict) and set(f) == {'name', 'arguments'} and isinstance(f['name'], str) and f['name'], 'tool function schema')
    require(isinstance(f['arguments'], str), 'tool arguments must retain source JSON string')
    require(isinstance(object_json(f['arguments'].encode()), dict), 'arguments not JSON object')


def message_shape(m: Any, *, response: bool = False) -> None:
    require(isinstance(m, dict), 'message not object')
    if m.get('type') == 'function_call':
        require(set(m) <= {'type', 'call_id', 'id', 'name', 'arguments'} and not (m.get('call_id') and m.get('id') and m['call_id'] != m['id']), 'typed call ID/schema conflict')
        call_shape({'id': m.get('call_id') or m.get('id'), 'type': 'function', 'function': {'name': m.get('name'), 'arguments': m.get('arguments')}})
        return
    if m.get('type') == 'function_call_output':
        require(set(m) <= {'type', 'call_id', 'id', 'output'} and isinstance(m.get('call_id') or m.get('id'), str) and (m.get('call_id') or m.get('id')), 'typed output schema')
        require(not (m.get('call_id') and m.get('id') and m['call_id'] != m['id']), 'typed output ID conflict')
        text_shape(m.get('output'))
        return
    allowed = {'role', 'content', 'tool_calls', 'tool_call_id'}
    if response:
        # Provider auxiliary values are preserved in raw response provenance,
        # never promoted into the assistant training content.
        allowed |= {'function_call', 'provider_specific_fields', 'annotations', 'refusal', 'audio'}
        require(m.get('function_call') is None and m.get('refusal') is None and m.get('audio') is None, 'unsupported response message payload')
    require(set(m) <= allowed and m.get('role') in {'system', 'user', 'assistant', 'tool'}, 'unknown message schema/role')
    text_shape(m.get('content'))
    require('content' in m or bool(m.get('tool_calls')), 'empty message schema')
    if 'tool_calls' in m and m['tool_calls'] is not None:
        require(isinstance(m['tool_calls'], list), 'tool calls not list')
        for c in m['tool_calls']:
            call_shape(c)


def select_prompt(exchange: dict) -> tuple[list, dict]:
    body = exchange['request']['body']
    require(isinstance(body, dict), 'request body missing')
    require(not any(body.get(k) for k in ('previous_response_id', 'conversation', 'prompt')), 'unrecoverable external context state')
    kind = exchange.get('metadata', {}).get('call_type')
    if kind in ('aresponses', 'responses'):
        require('input' in body and isinstance(body['input'], (str, list)), 'Responses input missing')
        if 'instructions' in body:
            require(isinstance(body['instructions'], str), 'instructions not text')
        items = body['input']
        if isinstance(items, list):
            for item in items:
                message_shape(item)
        prompt = native._messages_from_responses_request(body, redact=False)
        source = {k: deepcopy(body[k]) for k in ('input', 'instructions') if k in body}
        reason = 'metadata.call_type identifies Responses input/instructions; messages is nonauthoritative shadow even when request.path is chat'
    elif kind in ('acompletion', 'completion'):
        require(isinstance(body.get('messages'), list), 'Chat messages missing')
        require(not body.get('input') and not body.get('instructions'), 'ambiguous Chat dual-body')
        for m in body['messages']:
            message_shape(m)
        prompt = native._messages_from_chat_request(body, redact=False)
        source = {'messages': deepcopy(body['messages'])}
        reason = 'metadata.call_type identifies complete Chat messages; no compacting/window'
    else:
        raise Rejected('unknown/missing typed call_type')
    require(prompt, 'empty actual prompt')
    return prompt, {'call_type': kind, 'selection_basis': reason, 'selected_source': source,
                    'request_body_sha256': sha(encoded(body)), 'request_path': exchange['request'].get('path'),
                    'shadow_messages_sha256': sha(encoded(body['messages'])) if 'messages' in body and kind in ('aresponses','responses') else None,
                    'normalization': 'native text-block newline joining/None-to-empty; roles/IDs/argument strings unchanged; raw selected source retained'}


def validate_tools(messages: list, tools: list) -> dict:
    known = {t['function']['name'] for t in tools}
    seen, pending = {}, set()
    for m in messages:
        require(not pending or m['role'] == 'tool', 'unresolved tool calls before next conversation turn')
        for c in m.get('tool_calls') or []:
            call_shape(c)
            require(c['id'] not in seen and c['function']['name'] in known, 'duplicate tool ID or undefined tool')
            seen[c['id']] = (c['function']['name'], object_json(c['function']['arguments'].encode()))
            pending.add(c['id'])
        if m['role'] == 'tool':
            require(m.get('tool_call_id') in pending, 'unmatched/repeated tool output ID')
            pending.remove(m['tool_call_id'])
    return seen


def pair(exchange: dict, step: dict, native_row: dict, index: int, line_sha: str) -> dict:
    require(isinstance(exchange, dict) and isinstance(exchange.get('request'), dict) and isinstance(exchange.get('response'), dict), 'exchange schema')
    r = exchange['response']; b = r.get('body')
    require(r.get('status_code') == 200 and isinstance(b, dict) and not b.get('error'), 'provider error')
    require(b.get('object') == 'chat.completion' and isinstance(b.get('choices'), list) and len(b['choices']) == 1, 'unknown/partial response schema')
    c = b['choices'][0]
    require(c.get('finish_reason') in ('stop', 'tool_calls') and isinstance(c.get('message'), dict) and c['message'].get('role') == 'assistant', 'partial/nonassistant completion')
    message_shape(c['message'], response=True)
    require((c['finish_reason'] == 'tool_calls') == bool(c['message'].get('tool_calls')), 'finish reason/tool call conflict')
    usage = b.get('usage')
    require(isinstance(usage, dict) and isinstance(usage.get('total_tokens'), int) and not isinstance(usage['total_tokens'], bool) and usage['total_tokens'] > 0, 'missing/invalid provider total usage')
    for key in ('prompt_tokens', 'completion_tokens', 'input_tokens', 'output_tokens'):
        if key in usage:
            require(isinstance(usage[key], int) and not isinstance(usage[key], bool) and usage[key] >= 0, 'invalid provider split usage: '+key)
    require(isinstance(exchange.get('duration_ms'), (int,float)) and not isinstance(exchange['duration_ms'], bool) and math.isfinite(exchange['duration_ms']) and exchange['duration_ms'] >= 0 and exchange['request'].get('timestamp') and r.get('timestamp'), 'missing timing')
    prompt, selection = select_prompt(exchange)
    completion = native._assistant_from_chat_response(b, redact=False)
    require(completion and completion['role'] == 'assistant', 'missing assistant')
    require(bool(completion.get('tool_calls')) or (isinstance(completion.get('content'), str) and bool(completion['content'].strip())), 'empty assistant completion without tool calls')
    tools = native._tool_defs_from_body(exchange['request']['body'])
    raw_tools = exchange['request']['body'].get('tools', exchange['request']['body'].get('tool_defs', []))
    require(tools == raw_tools, 'lossy/unknown tool definition normalization')
    require(len({t['function']['name'] for t in tools}) == len(tools), 'duplicate tool definition')
    require(step.get('extras', {}).get('exchange_index') == index and step.get('is_truncated') is False and step.get('response') == b and step.get('completion') == [completion], 'native step response/completion/index mismatch')
    require(isinstance(step.get('reward'), (int,float)) and not isinstance(step.get('reward'), bool) and math.isfinite(step['reward']), 'missing native step reward')
    require(tools == native_row['tool_defs'], 'native tool definitions differ')
    row = {'prompt': prompt, 'completion': [completion], 'tool_defs': tools}
    native.validate_prime_sft_row(row)
    validate_tools(prompt + [completion], tools)
    row.update({'info': {'rollout_id': native_row['info']['rollout_name'], 'call_index': index,
                        'training_ready': False, 'training_ready_reason': 'private candidate, no target trainer/tokenizer/max-context validation or adoption',
                        'format_valid': True, 'actual_per_call_context_complete': True,
                        'experiment_count': 1, 'view_granularity': 'one actual provider exchange, not a new experiment or score'},
                'reward': deepcopy(step['reward']), 'native_trial_reward': deepcopy(native_row['reward']),
                'native_step_metadata': {k: deepcopy(v) for k,v in step.items() if k not in ('prompt','completion','response')},
                'provider_usage': deepcopy(usage), 'provider_finish_reason': c['finish_reason'],
                'timing': {'request_timestamp': exchange['request']['timestamp'], 'response_timestamp': r['timestamp'], 'duration_ms': exchange['duration_ms']},
                'source': {'llm_line_sha256': line_sha, 'exchange_index': index, 'selection': selection,
                           'response_body_sha256': sha(encoded(b)), 'prompt_sha256': sha(encoded(prompt)), 'completion_sha256': sha(encoded([completion])),
                           'native_step_prompt_sha256': sha(encoded(step['prompt'])), 'tool_defs_sha256': sha(encoded(tools))}})
    return row


def derive(exchanges: list, native_row: dict, line_shas: list[str]) -> dict:
    require(native_row.get('error') is None and native_row.get('is_completed') is True and native_row.get('is_truncated') is False, 'partial/error native rollout')
    require(isinstance(native_row.get('reward'), (int,float)) and not isinstance(native_row['reward'], bool) and math.isfinite(native_row['reward']), 'missing native reward')
    steps = native_row.get('trajectory')
    require(isinstance(steps, list) and len(steps) == len(exchanges) == len(line_shas) and bool(steps), 'exchange/step coverage mismatch')
    pairs = [pair(e, steps[i], native_row, i, line_shas[i]) for i,e in enumerate(exchanges)]
    global_ids = {}
    for p in pairs:
        for cid, identity in validate_tools(p['prompt'] + p['completion'], p['tool_defs']).items():
            require(cid not in global_ids or global_ids[cid] == identity, 'tool ID semantic conflict across contexts')
            global_ids[cid] = identity
    mismatches = []
    for i in range(len(pairs)-1):
        expected = pairs[i]['prompt'] + pairs[i]['completion']
        actual = pairs[i+1]['prompt']
        if actual[:len(expected)] != expected or any(m['role'] == 'assistant' for m in actual[len(expected):]):
            pos = next((j for j,(a,b) in enumerate(zip(expected, actual)) if a != b), min(len(expected),len(actual)))
            mismatches.append({'after_call_index': i, 'first_different_message_index': pos, 'expected_prefix_sha256': sha(encoded(expected)), 'actual_same_length_prefix_sha256': sha(encoded(actual[:len(expected)])), 'reason': 'exact context prefix differs or unrecorded assistant history added; no argument reformatting or invented history permitted'})
    if pairs[-1]['completion'][0].get('tool_calls'):
        mismatches.append({'after_call_index': len(pairs)-1, 'reason': 'terminal tool calls remain unresolved; no completed flat episode'})
    episode = None
    if not mismatches:
        full = pairs[-1]['prompt'] + pairs[-1]['completion']; first = pairs[0]['prompt']
        require(full[:len(first)] == first, 'episode initial prefix lost')
        episode = deepcopy(native_row)
        episode['prompt'], episode['completion'] = deepcopy(first), deepcopy(full[len(first):])
        episode['trajectory'] = [{**deepcopy(s), 'prompt': deepcopy(p['prompt'])} for s,p in zip(steps,pairs)]
        episode['info'].update({'training_ready': False, 'training_ready_reason': 'private full-prefix candidate; target trainer tokenizer/max-context and adoption not evaluated', 'episode_context_prefix_complete': True})
        native.validate_prime_sft_row(episode)
    return {'pairs': pairs, 'episode': episode, 'episode_context_prefix_ready': not mismatches, 'prefix_mismatches': mismatches}


def load_run(run: Path) -> tuple[dict,dict]:
    require(sha(NATIVE.read_bytes()) == NATIVE_SHA, 'native parser version changed')
    run = run.resolve(); require(run.is_relative_to((BATCH/'runs').resolve()), 'source outside batch runs')
    audit_path = run/'INDEPENDENT_AUDIT.json'; audit = object_json(audit_path.read_bytes())
    require(audit.get('healthy') is True and audit.get('review_complete') is True, 'execution audit not healthy')
    before = {str(p.relative_to(run)): sha(p.read_bytes()) for p in run.rglob('*') if p.is_file()}
    require(not any(p.is_symlink() for p in run.rglob('*')), 'symlink source')
    for name,digest in audit['source_files_sha256'].items():
        require(before.get(name) == digest, 'original audit source changed: '+name)
    method = object_json((run/'method_result.json').read_bytes())
    require(all(method.get(k) is True for k in ('execution_ok','comparable','trajectory_complete','iteration_accounting_complete','protocol_evidence_valid')), 'method incomplete')
    require(not any(method.get(k) for k in ('error','verifier_error','export_error')), 'method error')
    require(method.get('termination_reason') == 'end_turn', 'unsupported export outcome: method end_turn required; execution and score unchanged; do not rerun model')
    roll = Path(method['rollout_dir']).resolve(); require(roll.is_relative_to(run), 'rollout outside run')
    result_raw = (roll/'results.jsonl').read_bytes(); result_lines = result_raw.splitlines()
    require(len(result_lines) == 1, 'native row count')
    native_row = object_json(result_lines[0])
    require(native_row['info']['rollout_name'] == method['rollout_id'] and native_row['reward'] == method['reward'] == audit['native_reward'], 'source identity/reward conflict')
    raw = (roll/'trajectory/llm_trajectory.jsonl').read_bytes(); lines=raw.splitlines(keepends=True)
    require(lines and all(x.strip() for x in lines), 'empty source lines')
    exchanges=[object_json(x) for x in lines]
    require(method['provider_requests'] == len(exchanges), 'source request count')
    candidate=derive(exchanges,native_row,[sha(x) for x in lines])
    after={str(p.relative_to(run)): sha(p.read_bytes()) for p in run.rglob('*') if p.is_file()}
    require(before == after, 'source changed during derivation')
    manifest={'schema':'private-full-context-training-evidence-candidate-v3', 'adopted':False, 'publication_allowed':False, 'model_calls':0, 'network_calls':0, 'training_runs':0,
              'rollout_id':method['rollout_id'], 'experiment_count':1, 'exchange_view_count':len(exchanges),
              'native_trial_reward':native_row['reward'], 'native_score':native_row['score'], 'native_correct_items':audit['native_correct_items'], 'native_total_items':audit['native_total_items'],
              'supported_run_scope':f'Only this independently execution-audited source_run={run.relative_to(ROOT)}, rollout_id={method["rollout_id"]}: healthy completed, non-truncated method end_turn candidate; no claim for other outcome classes',
              'source_method_termination_reason':method['termination_reason'],
              'current_run_context_independent_review':'not performed by converter; separate per-run context review and root adoption required',
              'unsupported_outcome_policy':'Normal max-iteration/budget-limited/normal-timeout low-score runs are not invalidated or rerun by this converter. Support requires separate real signed healthy-normal-timeout evidence and explicit per-call versus completed-episode review.',
              'native_execution_healthy_unchanged':True, 'original_source_files_unchanged':True,
              'native_original_view':'compact row retained byte-for-byte; native training_ready is structural and is not an unconditional complete-context SFT claim',
              'prior_exporter_defect_basis':['Previously established on R1: native messages-first selector ignored authoritative Responses input/instructions','Previously established on R1: native last-user/8k top-level view intentionally omits earlier context'],
              'episode_context_prefix_ready':candidate['episode_context_prefix_ready'], 'episode_flatten_ready':candidate['episode_context_prefix_ready'], 'prefix_mismatches':candidate['prefix_mismatches'],
              'per_exchange_format_valid':True, 'per_exchange_actual_context_complete':True,
              'target_trainer_tokenizer_and_max_context':'not evaluated; provider token counts are not target trainer tokenization',
              'training_ready':False, 'source_run':str(run.relative_to(ROOT)), 'source_files_sha256':before,
              'prior_R1_context_findings_basis_sha256':{p.name:sha(p.read_bytes()) for p in (BATCH/'startup_checks/TRAINER_CONTEXT_FIDELITY_INDEPENDENT_FINDING.json', BATCH/'startup_checks/R1_TRAINER_CONTEXT_SEMANTIC_INDEPENDENT_REVIEW.json', BATCH/'startup_checks/TRAINING_CONTEXT_EXPORT_SEMANTIC_OBSERVATION.json')},
              'source_helper_versions_sha256':{str(p.relative_to(ROOT)):sha(p.read_bytes()) for p in (NATIVE,NATIVE.with_name('results.py'),NATIVE.parents[1]/'providers/litellm_logging.py')},
              'native_original_results_sha256':sha(result_raw), 'native_llm_sha256':sha(raw), 'native_parser_sha256':NATIVE_SHA, 'converter_sha256':sha(Path(__file__).read_bytes()),
              'all_provider_exchanges_accounted_for':True, 'step_reward_source':'native trajectory[i].reward', 'trial_reward_source':'unchanged native results.reward / method_result.reward / audit.native_reward',
              'episode_limitation':'Exact string prefix equality required; semantically equivalent JSON argument formatting is never substituted.'}
    return candidate, {'manifest':manifest,'native_original_bytes':result_raw,'native_row':native_row}


def write_candidate(dest: Path, candidate: dict, evidence: dict) -> None:
    dest = dest.absolute()
    base=(BATCH/'derived-training-candidates').resolve()
    require(dest.parent.resolve() == base and not dest.exists() and dest.name not in ('','.', '..'), 'output must be a new direct derived-training-candidates child')
    base.mkdir(mode=0o700,exist_ok=True); dest.mkdir(mode=0o700)
    def put(name: str, data: bytes) -> None:
        with (dest/name).open('xb') as f:
            os.chmod(f.name,0o600); f.write(data)
    put('native-results.original.jsonl',evidence['native_original_bytes'])
    put('full-context-exchanges.candidate.jsonl',b''.join(encoded(p)+b'\n' for p in candidate['pairs']))
    if candidate['episode'] is not None:
        put('full-context-episode.candidate.jsonl',encoded(candidate['episode'])+b'\n')
    manifest=deepcopy(evidence['manifest'])
    manifest['candidate_artifact_sha256']={p.name:sha(p.read_bytes()) for p in dest.iterdir() if p.is_file()}
    put('MANIFEST.json',json.dumps(manifest,ensure_ascii=False,indent=2,allow_nan=False).encode()+b'\n')


def main() -> None:
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--run',type=Path,required=True); p.add_argument('--out',type=Path)
    a=p.parse_args(); candidate,evidence=load_run(a.run)
    if a.out: write_candidate(a.out,candidate,evidence)
    print(json.dumps({'exchange_views':len(candidate['pairs']),'episode_context_prefix_ready':candidate['episode_context_prefix_ready'],'prefix_mismatches':len(candidate['prefix_mismatches']),'native_trial_reward':evidence['manifest']['native_trial_reward'],'model_calls':0,'network_calls':0,'canonical_adopted':False}))

if __name__ == '__main__': main()
