#!/usr/bin/env python3
"""Private, offline, fail-closed full-context evidence candidate; never a trainer run.

Reuses the native low-level Responses/Chat parsers, NOT its dual-body selector,
legacy tool-ID repair, system-role rewriting, or last-user/8k training window.
No networking, subprocesses, environment credentials, or canonical writes.
Scope: Only exact new Flink fixed-AIHUBMIX-SSE execution sources, archived per-run
plan/receipt, and independently healthy end_turn/normal60-parent evidence.
Does not adopt, regenerate or relabel either historical nonstream context.
Prior R1 findings are background basis, never a current-run independent context review.
Other healthy budget-limited/normal-timeout outcomes need separate signed
semantic evidence before support; rejection here never invalidates or reruns them.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[6]
BATCH = ROOT / 'experiments/gpt52-generalization-xhigh-20261219'
NATIVE = ROOT / 'skill-repair-benchmark/src/benchflow/trajectories/export_prime_sft.py'
NATIVE_SHA = 'd375c9914fa2b5f83ddc6437ca4c3276bf591fc073d3e4799be970d8ea08b8b7'
sys.path.insert(0, str(ROOT / 'skill-repair-benchmark/src'))
from benchflow.trajectories import export_prime_sft as native

# Exact candidate execution identity; final source review/adoption is separate.
SUPPORTED_EXECUTION_SOURCES = {'backend_route_helper_sha256': '17828b791629aaa16bae870dd44d30b679d795a90b1af9fb1a93be4513d752ad', 'controller_sha256': '882c94d7d4f2c83dd7bd5b11d95833511b58061a10070588b19e8b8b644bf91c', 'gateway_connection_policy_helper_sha256': '34f36528dfa6ed31466ac62e1e0f555ae5c4a226b9809375c5f7a1c734a66b34', 'gateway_log_retention_helper_sha256': '6f9fffcac6dca44a9874f11db4738b085c367590729a9e773da459860e4715cd', 'gateway_timeout_helper_sha256': '1428325ee08f2966ddd40f0cb5edcc10dafe90f2abf1628f0fe53100ed882f8e', 'network_helper_sha256': '599459146ed0d884d5f90a8bb534c0bbe28ca6b759e0f38d8817cd452a729906', 'resource_collector_sha256': '6bf98f52530388c5dc74a1e90aad22516a44316ec845a67f0f737f079f337237', 'runtime_check_script_sha256': '28659b5bdc123a49dc5528ad725f92222c24d12199d077b8d341f0747c76baa4', 'sse_child_sha256': '3cc0f2f2007fcdd8d7f2ab977c7b153fc61b48254f06fea17453e7b6c701efe1', 'sse_parent_sha256': 'f7b147f2643f0d7565336169a54277bafbb5cad098ebdfb729641feef0fedb49'}
EXPECTED_SSE_TRANSPORT = {'allowed_wire_delta': ['stream=true', 'stream_options.include_usage=true'], 'child_sha256': '3cc0f2f2007fcdd8d7f2ab977c7b153fc61b48254f06fea17453e7b6c701efe1', 'child_source': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/aihubmix-native-diagnostic-candidate/sse_child.py', 'close_seconds': 10, 'collection_elapsed_seconds': 3600, 'epoch': 'flink-fixed-AIHUBMIX-SSE-v1', 'formal_parent_iterations': 60, 'formal_wall_seconds': 21600, 'frontend_stream': False, 'historical_nonstream_provider_proof_is_SSE_proof': False, 'long_wait_stability_or_900_boundary_proven': False, 'native_idle_seconds': 3600, 'native_retry_policy_changed': False, 'output_cap_policy': 'preserve original presence and value; unspecified remains unspecified', 'parent_sha256': 'f7b147f2643f0d7565336169a54277bafbb5cad098ebdfb729641feef0fedb49', 'parent_source': 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/aihubmix-native-diagnostic-candidate/sse_parent.py', 'schema': 'Flink-fixed-AIHUBMIX-SSE-transport-v1', 'task': 'flink-query', 'upstream_stream': True}
EXPECTED_HOST_SOURCES = {'skill-repair-benchmark/.venv/lib/python3.12/site-packages/litellm/llms/custom_httpx/aiohttp_transport.py': '2ef66e1c27a4146775ede4a19f5b6f4321659785ad774e655cc83846d44cfa49',
 'skill-repair-benchmark/.venv/lib/python3.12/site-packages/litellm/llms/openai/openai.py': '847fa3da3f31f669695dec3c4934bdc20e9750ad4ecda28f343b1af93f8711f6',
 'skill-repair-benchmark/.venv/lib/python3.12/site-packages/openai/_streaming.py': '3178ebb721f4ff3cda6d479520ba2bddcdc7096e2a99827c6a0bc150fe44534a',
 'skill-repair-benchmark/.venv/lib/python3.12/site-packages/openai/_version.py': '46f399cea7330df998e07f49f8eb6a820a137a93d640a20b6e565906ab984140',
 'skill-repair-benchmark/.venv/lib/python3.12/site-packages/openai/lib/streaming/chat/_completions.py': 'df1c194a233bb80dfb1aac694a04cd5906defe29c279c2641d846de2aa8d2aa4',
 'skill-repair-benchmark/src/benchflow/providers/litellm_config.py': '81867e463878fa07947cb6931e9503197b46a5789f7d059e1de7799420a59392',
 'skill-repair-benchmark/src/benchflow/providers/litellm_logging.py': '70e7029deb03bc0a6d3de72d9f2edadbf269c3579193b5f6c269a07bac3d6681',
 'skill-repair-benchmark/src/benchflow/providers/litellm_runtime.py': '7177a2a41ea1d805e2dff4497448bc9141b722254ee4baf6a77e928c32a6308d'}
EXPECTED_HOST_VERSIONS = {'openai': '2.38.0', 'litellm': '1.91.0', 'httpx': '0.28.1', 'aiohttp': '3.14.3'}

EXPECTED_BACKEND_ROUTE = {'schema': 'controlled-AIHUBMIX-GPT52-formal-route-v1', 'base_url': 'https://maas.tatucloud.com/deployer/AIHUBMIX-default/v1', 'requested_backend': 'AIHUBMIX-default', 'requested_model': 'ai360/gpt-5.2', 'upstream_model': 'gpt-5.2', 'route_helper_sha256': '17828b791629aaa16bae870dd44d30b679d795a90b1af9fb1a93be4513d752ad', 'actual_short_evidence': {'profile': 'short', 'result_file': '<WORKSPACE>/experiments/gpt52-generalization-xhigh-20261219/provider_probes/native-aihubmix-sse-short-8c0a392b0d43/RESULT.json', 'result_sha256': 'f5c3363d3934ca5ef84e0c0c5a57d5cc6d4a52b879d629c5b16736a38a46e35d', 'review_file': '<WORKSPACE>/experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/aihubmix-native-diagnostic-candidate/actual-short01-independent-review/INDEPENDENT_ACTUAL_SHORT_REVIEW.json', 'review_sha256': '05e48ccd18ed1c9fb539fecef2295a6644e65936d4c7a3a5c553cd3f6cf9b189', 'source_ledger_file': '<WORKSPACE>/experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/aihubmix-native-diagnostic-candidate/actual-short01-independent-review/ACTUAL_SOURCE_HASHES.json', 'source_ledger_sha256': 'c70b8be52c8885ffbaea15acd71795a35e2fcb1c87cc30d6900644136a42486f', 'profile_sha256': '9015cbb46377b8942e68562a1575df0f99ff6f857b8b7f744e5682ba1be7513b', 'execution_driver_sha256': '5b1f09355cc7b7c02aa3b98ed76fc433cf858ed627eae2d19408ef95518ab205', 'root_adoption_file': '<WORKSPACE>/experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/aihubmix-native-diagnostic-candidate/root-short01-approval/ROOT_ACTUAL_SHORT_EVIDENCE_ADOPTION.json', 'root_adoption_sha256': '377447e7cc4e3cbecd2710eabf56872fd2e1a76615081e217e3d9bc9fc1640ac'}, 'actual_diagnostic_identity': {'execution_utility_controller_sha256': '185cfeab833cf88bef283e892445d90df9ca68ce8b6d05285ce6cc0a22b4050f', 'execution_driver_sha256': '5b1f09355cc7b7c02aa3b98ed76fc433cf858ed627eae2d19408ef95518ab205', 'source_scientific_plan_sha256': 'def4d416eea75598d8a27710a0248235401538ab4de996d54b91941ed5cc360f', 'validation_controller_sha256': '2e7439fbdcbf18a7c9589550f561b77e16c8666afe045b645ba35b5c4661a217'}, 'scope': 'Pending Flink trials only; retained historical nonstream deployer is not relabeled', 'long_wait_reliability_or_fault_rootcause_proven': False, 'formal_request_generation_budget_changed': False}
EXPECTED_DIAGNOSTIC_EVIDENCE = {'short': {'profile': 'short', 'result_file': '<WORKSPACE>/experiments/gpt52-generalization-xhigh-20261219/provider_probes/native-aihubmix-sse-short-8c0a392b0d43/RESULT.json', 'result_sha256': 'f5c3363d3934ca5ef84e0c0c5a57d5cc6d4a52b879d629c5b16736a38a46e35d', 'review_file': '<WORKSPACE>/experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/aihubmix-native-diagnostic-candidate/actual-short01-independent-review/INDEPENDENT_ACTUAL_SHORT_REVIEW.json', 'review_sha256': '05e48ccd18ed1c9fb539fecef2295a6644e65936d4c7a3a5c553cd3f6cf9b189', 'source_ledger_file': '<WORKSPACE>/experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/aihubmix-native-diagnostic-candidate/actual-short01-independent-review/ACTUAL_SOURCE_HASHES.json', 'source_ledger_sha256': 'c70b8be52c8885ffbaea15acd71795a35e2fcb1c87cc30d6900644136a42486f', 'profile_sha256': '9015cbb46377b8942e68562a1575df0f99ff6f857b8b7f744e5682ba1be7513b', 'execution_driver_sha256': '5b1f09355cc7b7c02aa3b98ed76fc433cf858ed627eae2d19408ef95518ab205', 'root_adoption_file': '<WORKSPACE>/experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/aihubmix-native-diagnostic-candidate/root-short01-approval/ROOT_ACTUAL_SHORT_EVIDENCE_ADOPTION.json', 'root_adoption_sha256': '377447e7cc4e3cbecd2710eabf56872fd2e1a76615081e217e3d9bc9fc1640ac'}, 'long': {'profile': 'long', 'result_file': '<WORKSPACE>/experiments/gpt52-generalization-xhigh-20261219/provider_probes/native-aihubmix-sse-long-c3a69ac05dd7/RESULT.json', 'result_sha256': '40f6e50b26707aadea88a48759f75c8d13de0a5d85abdbfb3bbe9bc451927cce', 'review_file': '<WORKSPACE>/experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/aihubmix-native-diagnostic-candidate/actual-long01-independent-review/INDEPENDENT_ACTUAL_LONG_REVIEW.json', 'review_sha256': '7fef51faf0c8fc294012bebbaa82caecb403bac290dc2be9fe1cbe5c03da5011', 'source_ledger_file': '<WORKSPACE>/experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/aihubmix-native-diagnostic-candidate/actual-long01-independent-review/ACTUAL_SOURCE_HASHES.json', 'source_ledger_sha256': '7266b0fac73be9c8c836652daa8d347f1b5d83f4e9ab241d197a868792867a0c', 'profile_sha256': '949926ad288a33975339a8398d62887a11702baacf87e40f09215f722da747f3', 'execution_driver_sha256': '5b1f09355cc7b7c02aa3b98ed76fc433cf858ed627eae2d19408ef95518ab205', 'root_adoption_file': '<WORKSPACE>/experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/aihubmix-native-diagnostic-candidate/root-long01-approval/ROOT_ACTUAL_LONG_EVIDENCE_ADOPTION.json', 'root_adoption_sha256': 'b9be105a280377522b34908cfd89010736e74a563f0b3d5c280648f7ec8c6f62'}}
EXPECTED_PREBODY_SCOPE = {'child_helper_sha256': '9814765bef6bc092be9f9621acf322831257eecfb7529ba7f9532bc665ba2746', 'parent_helper_sha256': '4c39ff5a2333a3f05455f7c3b5e763366522b135b774997fad533d9a3b5bf9e8', 'approved_api_base': 'https://maas.tatucloud.com/deployer/AIHUBMIX-default/v1', 'maximum_connection_factory_attempts': 3, 'shared_original_connect_budget_seconds': 3600, 'SDK_max_retries': 0, 'model_HTTP_or_postbody_retry_added': False, 'certificate_timeout_cancel_HTTPstatus_read_errors_retried': False, 'payload_headers_route_generation_parameters_unchanged': True}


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


def valid_gpt52_response_model(value: Any) -> bool:
    # Same explicit plain/registered aliases and exact valid-date family as controller2e.
    if not isinstance(value, str):
        return False
    if value in {'gpt-5.2', 'benchflow-ai360-gpt-5.2', 'benchflow-ai360-gpt-5.2-responses-bridge'}:
        return True
    try:
        return datetime.strptime(value, 'gpt-5.2-%Y-%m-%d').strftime('gpt-5.2-%Y-%m-%d') == value
    except ValueError:
        return False


def sse_epoch_evidence(method: dict, audit: dict, data: dict) -> dict:
    """Identity-only guard: no file/global-state reads or source metadata edits."""
    require(method.get('task_id') == audit.get('task') == audit.get('task_id') == 'flink-query', 'SSE context is Flink-only')
    require(method.get('model') == 'ai360/gpt-5.2' and method.get('reasoning_effort') == 'xhigh', 'SSE model/effort mismatch')
    require(method.get('termination_reason') == audit.get('termination_reason')
            and method['termination_reason'] in ('end_turn', 'max_iterations'), 'SSE termination identity mismatch')
    actual_model = audit.get('provider_evidence', {}).get('actual_response_model')
    require(valid_gpt52_response_model(actual_model), 'SSE fixed provider snapshot changed')
    require(data['exchanges'], 'SSE exchanges missing')
    for exchange in data['exchanges']:
        request, response = exchange.get('request', {}), exchange.get('response', {})
        body, metadata = request.get('body', {}), exchange.get('metadata', {})
        response_body = response.get('body', {})
        require(body.get('model') == metadata.get('request_model') == metadata.get('provider_model') == 'gpt-5.2'
                and ('model' not in metadata or metadata['model'] == 'gpt-5.2')
                and body.get('reasoning_effort') == 'xhigh', 'SSE fixed request/provider metadata mismatch')
        require(response.get('status_code') == 200 and response_body.get('model') == actual_model
                and all(obj.get('error') is None for obj in (exchange, response, response_body)),
                'SSE callback model/status/error disagreement')
        usage = response_body.get('usage', {})
        require(isinstance(usage, dict) and all(type(usage.get(k)) is int and usage[k] >= 0
                for k in ('prompt_tokens', 'completion_tokens', 'total_tokens'))
                and usage['total_tokens'] > 0 and usage['total_tokens'] == usage['prompt_tokens'] + usage['completion_tokens'],
                'SSE actual usage incomplete/inconsistent')
    cfg, req, result, benchmark = (data[k] for k in ('config', 'request', 'result', 'benchmark'))
    require(cfg.get('task_path') == req.get('task_id') == result.get('task_name') == benchmark.get('task_id') == 'flink-query', 'SSE native task identity mismatch')
    require(cfg.get('model') == result.get('model') == benchmark.get('model') == method['model']
            and cfg.get('reasoning_effort') == benchmark.get('reasoning_effort') == 'xhigh'
            and req.get('model_selection') == {'model':'ai360/gpt-5.2','provider_route':'ai360','reasoning_effort':'xhigh'},
            'SSE native model/effort identity mismatch')
    require(cfg.get('agent') == 'openhands' and cfg.get('skill_mode') == 'with-skill'
            and cfg.get('loop') == {'strategy':'single-shot'} and len(cfg.get('scenes', [])) == 1
            and len(cfg['scenes'][0].get('turns', [])) == 1, 'SSE native agent/skill/single-shot mismatch')
    require(req.get('condition') == 'method-skill' and req.get('rollout_id') == result.get('rollout_name')
            == benchmark.get('rollout_id') == method.get('rollout_id')
            and benchmark.get('termination_reason') == method['termination_reason'], 'SSE native rollout/termination mismatch')
    require(type(cfg.get('timeout_sec')) is int and cfg['timeout_sec'] == 21600
            and type(cfg.get('agent_idle_timeout_sec')) is int and cfg['agent_idle_timeout_sec'] == 3600,
            'SSE configured wall/idle budget changed')
    for executor in (cfg['executor'], req['protocol'], result['executor'], result['agent_result']['executor']):
        for key, value in (('max_parent_iterations_per_step',60),('wall_clock_safety_timeout_sec',21600),
                           ('idle_safety_timeout_sec',3600),('llm_request_safety_timeout_sec',3600)):
            require(type(executor.get(key)) is int and executor[key] == value, 'SSE configured protocol budget changed: '+key)
        require(executor.get('delegation_disabled') is True and executor.get('protocol_id') == 'skillrepair-v1', 'SSE native protocol changed')
    require(result['agent_result']['executor'] == result['executor']
            and all(result['executor'].get(k) == v for k,v in cfg['executor'].items()), 'SSE native executor copies disagree')
    for key in ('error', 'error_category', 'verifier_error', 'verifier_error_category', 'export_error',
                'idle_timeout_info', 'agent_timeout_info', 'transport_error_info', 'verifier_timeout_info', 'api_error_info', 'suspected_api_error_info'):
        require(key in result and result[key] is None, 'SSE native runtime error: '+key)
    require(result.get('partial_trajectory') is False and result.get('trajectory_summary', {}).get('partial_trajectory') is False,
            'SSE partial native trajectory')
    for key in ('error', 'error_category', 'verifier_error', 'verifier_error_category', 'export_error'):
        require(method.get(key) is None and benchmark.get(key) is None, 'SSE method/benchmark native error: '+key)
    require(audit.get('healthy') is True and audit.get('review_complete') is True
            and audit.get('ready_for_publication') is True and audit.get('blocking_findings') == [], 'SSE native audit unapproved')
    require(audit.get('frozen_skill_sha256') == '66fd88c422af825df0da40189990687bb8ff6ead014910d9aa3fb6fe5e0007d8', 'SSE frozen Skill changed')
    plan, receipt = data['plan'], data['receipt']
    raw = data['plan_raw']
    require(isinstance(raw, bytes) and object_json(raw) == plan and sha(raw) == data['plan_sha256']
            == audit.get('execution_plan_sha256') == receipt.get('execution_plan_sha256'), 'archived execution plan identity mismatch')
    require(audit.get('execution_controller_sha256') == receipt.get('controller_sha256')
            == SUPPORTED_EXECUTION_SOURCES['controller_sha256'], 'unknown/non-SSE execution controller')
    require({k:plan.get(k) for k in SUPPORTED_EXECUTION_SOURCES} == SUPPORTED_EXECUTION_SOURCES
            and receipt.get('source_sha256') == SUPPORTED_EXECUTION_SOURCES, 'unknown/mixed SSE source set')
    require(plan.get('provider_route') == EXPECTED_BACKEND_ROUTE
            and plan.get('sse_provider_evidence') == EXPECTED_DIAGNOSTIC_EVIDENCE,
            'AIHUB backend or actual prerequisite source identity changed')
    prebody = plan.get('prebody_connection_recovery', {})
    require(all(type(prebody.get(k)) is type(v) and prebody.get(k) == v for k, v in EXPECTED_PREBODY_SCOPE.items()),
            'AIHUB exact prebody source/endpoint/budget changed')
    require(plan.get('sse_transport') == receipt.get('sse_transport') == EXPECTED_SSE_TRANSPORT
            and plan.get('sse_host_sdk_sources') == EXPECTED_HOST_SOURCES
            and plan.get('sse_host_versions') == EXPECTED_HOST_VERSIONS, 'SSE epoch/host contract changed')
    require(plan.get('model') == 'ai360/gpt-5.2' and plan.get('reasoning_effort') == 'xhigh'
            and type(plan.get('parent_iteration_limit')) is int and plan['parent_iteration_limit'] == 60
            and plan['tasks']['flink-query']['frozen_skill_sha256'] == audit['frozen_skill_sha256'], 'SSE plan protocol mismatch')
    require(receipt.get('schema') == 'Flink-SSE-run-execution-identity-v1'
            and receipt.get('actual_execution_not_validation_relabel') is True, 'actual execution receipt missing')
    selected=[s for s in plan['tasks']['flink-query']['slots'] if s.get('split') == audit.get('split') and s.get('trial') == audit.get('trial')]
    require(len(selected)==1, 'ambiguous/missing selected SSE slot')
    selected=selected[0]
    require(receipt.get('selected_slot') == selected and receipt.get('selected_slot_sha256')
            == sha(json.dumps(selected,sort_keys=True,separators=(',', ':')).encode()), 'receipt selected slot/hash mismatch')
    slot=data['slot']
    require(all(slot.get(k)==v for k,v in selected.items())
            and set(slot)-set(selected) <= {'started_at','reasoning_effort','parent_iteration_limit','upstream_transport_timeout_seconds'}, 'runtime slot differs from original selected slot')
    attempt=selected.get('attempt',1)
    require(type(attempt) is int and attempt>0 and audit.get('attempt')==attempt
            and selected.get('task')=='flink-query' and selected.get('split') in ('scale','stages','combined')
            and type(selected.get('trial')) is int and selected['trial'] in (1,2,3), 'SSE selected attempt/matrix mismatch')
    run=Path(data['run']).resolve();roll=Path(method['rollout_dir']).resolve()
    expected=Path(selected.get('output_path', str(BATCH/'runs/flink-query'/selected['split']/f"run_{selected['trial']:02d}"))).resolve()
    rid=sha(selected['label'].encode())[:12]+'-'+selected['label']
    require(expected==run==Path(audit['output']).resolve() and roll==run/'jobs/skillopt'/rid
            and Path(audit['rollout_dir']).resolve()==roll and method.get('rollout_id')==audit.get('rollout_id')==receipt.get('rollout_id')==rid,
            'SSE run/rollout identity mismatch')
    require(run.is_relative_to((BATCH/'runs/flink-query').resolve()), 'SSE run outside Flink batch')
    sse=data['sse_gate'];callback=sse.get('callback_gate',{})
    require(sse.get('passed') is True and sse.get('failure_classes')==[] and callback.get('passed') is True
            and callback.get('failure_classes')==[] and type(callback.get('matched_responses')) is int
            and callback['matched_responses']==len(data['exchanges'])
            and type(sse.get('expected_requests')) is int and type(sse.get('actual_requests')) is int
            and sse['expected_requests']==sse['actual_requests']==len(data['exchanges'])
            and data['environment'].get('sse_transport_gate')==sse, 'SSE terminal/callback gate incomplete')
    require(data['environment'].get('passed') is True and data['artifact'].get('exit_code')==0, 'SSE native gates failed')
    rewards=[method.get('reward'),audit.get('native_reward'),data['native_row'].get('reward'),data['native_row'].get('score'),
             data['result'].get('rewards',{}).get('reward'),data['benchmark'].get('reward')]
    require(all(isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x) for x in rewards)
            and all(x==rewards[0] for x in rewards), 'SSE native score/reward disagreement')
    return {'epoch':EXPECTED_SSE_TRANSPORT['epoch'], 'execution_controller_sha256':SUPPORTED_EXECUTION_SOURCES['controller_sha256'],
            'execution_plan_sha256':data['plan_sha256'], 'selected_slot_sha256':receipt['selected_slot_sha256'],
            'selected_attempt':attempt, 'receipt_is_actual_execution':True, 'canonical_plan_read':False}


def normal_max_evidence(method: dict, audit: dict, data: dict) -> dict:
    """Validate native parent accounting, separately from provider-call count.

    Pure evidence check: never changes native flags, errors, prompts or scores.
    The MaxIterationsReached ACP error is an expected *budget event*, not a
    license to accept a top-level runtime/provider error or partial trajectory.
    """
    def integer(value, expected, why):
        require(type(value) is int and value == expected, why)

    require(method.get('task_id') == audit.get('task') == audit.get('task_id') == 'flink-query', 'max support is Flink-only')
    require(method.get('model') == 'ai360/gpt-5.2' and method.get('reasoning_effort') == 'xhigh', 'max model/effort mismatch')
    require(audit.get('healthy') is True and audit.get('review_complete') is True
            and audit.get('ready_for_publication') is True and audit.get('classification') in ('healthy_pass', 'healthy_fail')
            and audit.get('blocking_findings') == [], 'max native audit not approved')
    require(method.get('termination_reason') == audit.get('termination_reason') == 'max_iterations', 'max tag mismatch')
    require(audit.get('frozen_skill_sha256') == '66fd88c422af825df0da40189990687bb8ff6ead014910d9aa3fb6fe5e0007d8', 'max frozen Skill changed')
    epoch = sse_epoch_evidence(method, audit, data)
    slot, cfg, req, result = (data[k] for k in ('slot', 'config', 'request', 'result'))
    require(slot.get('task') == 'flink-query' and slot.get('split') == audit.get('split')
            and slot.get('trial') == audit.get('trial') and audit.get('attempt') == epoch['selected_attempt'], 'max selected slot mismatch')
    require(slot.get('split') in ('scale', 'stages', 'combined') and type(slot.get('trial')) is int
            and slot['trial'] in (1, 2, 3), 'max slot outside selected matrix')
    require(cfg.get('task_path') == req.get('task_id') == 'flink-query', 'max config/request task identity')
    require(cfg.get('agent') == 'openhands' and cfg.get('model') == method['model']
            and cfg.get('reasoning_effort') == 'xhigh' and cfg.get('skill_mode') == 'with-skill', 'max config identity')
    require(cfg.get('loop') == {'strategy': 'single-shot'} and len(cfg.get('scenes', [])) == 1
            and len(cfg['scenes'][0].get('turns', [])) == 1, 'max is not single-shot')
    require(req.get('condition') == 'method-skill' and req.get('rollout_id') == method.get('rollout_id')
            and result.get('rollout_name') == method['rollout_id'] and result.get('task_name') == 'flink-query', 'max rollout identity')
    integer(data['plan'].get('parent_iteration_limit'), 60, 'plan parent budget')
    integer(slot.get('parent_iteration_limit'), 60, 'slot parent budget')
    integer(method.get('agent_iterations'), 60, 'method parent accounting')
    integer(audit.get('agent_iterations'), 60, 'audit parent accounting')
    integer(cfg.get('timeout_sec'), 21600, 'wall safety changed')
    integer(cfg.get('agent_idle_timeout_sec'), 3600, 'idle safety changed')
    for executor in (cfg['executor'], req['protocol'], result['executor'], result['agent_result']['executor']):
        integer(executor.get('max_parent_iterations_per_step'), 60, 'native parent budget')
        for key, expected in (('wall_clock_safety_timeout_sec', 21600), ('idle_safety_timeout_sec', 3600), ('llm_request_safety_timeout_sec', 3600)):
            integer(executor.get(key), expected, 'native safety budget changed: ' + key)
        require(executor.get('delegation_disabled') is True and executor.get('protocol_id') == 'skillrepair-v1', 'native protocol changed')
    for key, value in cfg['executor'].items():
        require(result['executor'].get(key) == value, 'native executor config changed: ' + key)
    ar, ex = result['agent_result'], result['executor']
    require(ar['executor'] == ex, 'native executor copies disagree')
    for key in ('iteration_accounting_complete', 'iteration_limit_reached'):
        require(ex.get(key) is True, 'missing actual budget accounting: ' + key)
    integer(ex.get('iteration_limit_hits'), 1, 'not exactly one limit hit')
    integer(ar.get('iterations_used'), 60, 'agent parent count')
    integer(ar.get('max_iterations_per_run'), 60, 'agent maximum count')
    require(ar.get('stop_reason') == ex.get('stop_reason') == 'max_iterations'
            and ar.get('acp_stop_reason') == 'max_turn_requests', 'native stop reason mismatch')
    acp, agent_acp = data['acp'], data['agent_acp']
    require(acp == agent_acp and acp, 'ACP copies disagree')
    outcomes = [e for e in acp if e.get('type') == 'agent_iteration_outcome']
    require(len(outcomes) == 1 and acp[-1] == outcomes[0], 'missing/duplicate/nonterminal budget outcome')
    outcome = outcomes[0]
    for key, value in {'prompt_ordinal': 1, 'iterations_used': 60, 'max_iterations': 60, 'preloaded_skill_count': 2}.items():
        integer(outcome.get(key), value, 'budget outcome count: ' + key)
    require(all(outcome.get(k) == v for k, v in {'stop_reason': 'max_iterations', 'acp_stop_reason': 'max_turn_requests',
            'execution_status': 'error', 'error_code': 'MaxIterationsReached', 'skill_context_preloaded': True,
            'skill_bundle_sha256': 'sha256:02e5d03f489a292a0427c7da9655698fee90df0f88ff87a7d472d48c7f9829a1'}.items()), 'not the normal native parent-limit signature')
    require(outcome.get('skill_context_preloaded') is True, 'max Skill preload flag is not boolean true')
    prompt_run = {k: v for k, v in outcome.items() if k != 'type'}
    require(ex.get('prompt_runs') == ar.get('prompt_runs') == [prompt_run], 'native prompt accounting disagrees')
    normal = audit.get('normal_budget_termination', {})
    require(normal.get('kind') == 'parent_iteration_limit' and normal.get('healthy_completed_native_trial') is True
            and normal.get('genuine_wall_timeout') is False and normal.get('voluntary_end_turn_or_finish') is False
            and normal.get('raw_ACP_outcome') == outcome, 'normal-budget semantic audit missing')
    for key in ('error', 'error_category', 'verifier_error', 'verifier_error_category', 'export_error',
                'idle_timeout_info', 'agent_timeout_info', 'transport_error_info', 'verifier_timeout_info', 'api_error_info', 'suspected_api_error_info'):
        require(key in result and result[key] is None, 'native runtime error: ' + key)
    require(result.get('partial_trajectory') is False and result.get('trajectory_summary', {}).get('partial_trajectory') is False, 'partial native max run')
    for key in ('execution_ok', 'comparable', 'trajectory_complete', 'iteration_accounting_complete', 'protocol_evidence_valid'):
        require(method.get(key) is True, 'max method incomplete: ' + key)
    for key in ('error', 'error_category', 'verifier_error', 'verifier_error_category', 'export_error'):
        require(method.get(key) is None, 'max method error: ' + key)
    for key in ('rollout_id', 'task_id', 'reward', 'termination_reason', 'agent_iterations', 'provider_requests',
                'execution_ok', 'comparable', 'trajectory_complete', 'iteration_accounting_complete', 'protocol_evidence_valid',
                'error', 'error_category', 'verifier_error', 'verifier_error_category', 'export_error'):
        require(data['benchmark'].get(key) == method.get(key), 'benchmark/method conflict: ' + key)
    require(data['environment'].get('passed') is True and data['artifact'].get('exit_code') == 0, 'native hard gates failed')
    row, exchanges = data['native_row'], data['exchanges']
    require(row.get('error') is None and row.get('is_completed') is True and row.get('is_truncated') is False
            and row.get('info', {}).get('training_ready') is True, 'max native flags not complete')
    count = len(exchanges)
    require(count > 0 and len(row.get('trajectory', [])) == count, 'max exchange coverage')
    integer(method.get('provider_requests'), count, 'method provider accounting')
    integer(audit.get('provider_requests'), count, 'audit provider accounting')
    require(all(e['request']['body'].get('reasoning_effort') == 'xhigh' and e['response'].get('status_code') == 200
                and e['response']['body'].get('model') == audit['provider_evidence']['actual_response_model'] for e in exchanges), 'max actual model/effort/provider error')
    return {'kind': 'normal_60_parent_iteration_limit', 'raw_ACP_outcome': deepcopy(outcome),
            'parent_iterations': 60, 'provider_exchanges': count, 'provider_count_is_not_parent_count_definition': True,
            'execution_plan_sha256': data['plan_sha256'], 'native_source_flags': {k: deepcopy(row.get(k)) for k in ('is_completed', 'is_truncated', 'error', 'stop_condition')},
            'native_info_training_ready': row['info']['training_ready'], 'native_partial_trajectory': result['partial_trajectory'],
            'execution_epoch_evidence': epoch}


def load_run(run: Path) -> tuple[dict,dict]:
    require(sha(NATIVE.read_bytes()) == NATIVE_SHA, 'native parser version changed')
    run = run.resolve(); require(run.is_relative_to((BATCH/'runs').resolve()), 'source outside batch runs')
    audit_path = run/'INDEPENDENT_AUDIT.json'; audit = object_json(audit_path.read_bytes())
    require(audit.get('healthy') is True and audit.get('review_complete') is True, 'execution audit not healthy')
    require(audit.get('execution_controller_sha256') == SUPPORTED_EXECUTION_SOURCES['controller_sha256'], 'old/unknown execution source is outside V6')
    before = {str(p.relative_to(run)): sha(p.read_bytes()) for p in run.rglob('*') if p.is_file()}
    require(not any(p.is_symlink() for p in run.rglob('*')), 'symlink source')
    for name,digest in audit['source_files_sha256'].items():
        require(before.get(name) == digest, 'original audit source changed: '+name)
    method = object_json((run/'method_result.json').read_bytes())
    require(all(method.get(k) is True for k in ('execution_ok','comparable','trajectory_complete','iteration_accounting_complete','protocol_evidence_valid')), 'method incomplete')
    require(not any(method.get(k) for k in ('error','verifier_error','export_error')), 'method error')
    require(method.get('termination_reason') in ('end_turn', 'max_iterations'), 'unsupported export outcome; native execution/score unchanged; do not rerun model')
    roll = Path(method['rollout_dir']).resolve(); require(roll.is_relative_to(run), 'rollout outside run')
    result_raw = (roll/'results.jsonl').read_bytes(); result_lines = result_raw.splitlines()
    require(len(result_lines) == 1, 'native row count')
    native_row = object_json(result_lines[0])
    require(native_row['info']['rollout_name'] == method['rollout_id'] and native_row['reward'] == method['reward'] == audit['native_reward'], 'source identity/reward conflict')
    raw = (roll/'trajectory/llm_trajectory.jsonl').read_bytes(); lines=raw.splitlines(keepends=True)
    require(lines and all(x.strip() for x in lines), 'empty source lines')
    exchanges=[object_json(x) for x in lines]
    require(method['provider_requests'] == len(exchanges), 'source request count')
    require(set(before) == set(audit['source_files_sha256']) | {'INDEPENDENT_AUDIT.json'}, 'SSE audit full source set changed')
    def read(relative):
        path=run/relative
        require(str(path.relative_to(run)) in audit['source_files_sha256'], 'unaudited SSE evidence: '+relative)
        return object_json(path.read_bytes())
    require('EXECUTION_PLAN.json' in audit['source_files_sha256'], 'unaudited execution plan snapshot')
    plan_raw=(run/'EXECUTION_PLAN.json').read_bytes()
    data={'plan':object_json(plan_raw),'plan_raw':plan_raw,'plan_sha256':sha(plan_raw),
          'receipt':read('EXECUTION_RECEIPT.json'),'run':run,'slot':read('slot.json'),
          'environment':read('ENVIRONMENT_ACCEPTANCE.json'),'artifact':read('ARTIFACT_GATE.json'),
          'sse_gate':read('SSE_TRANSPORT_GATE.json'),'native_row':native_row,'exchanges':exchanges}
    prefix=str(roll.relative_to(run))
    for key,filename in (('config','config.json'),('request','executor_request.json'),('result','result.json'),('benchmark','benchmark_result.json')):
        data[key]=read(prefix+'/'+filename)
    for key,relative in (('acp',prefix+'/trajectory/acp_trajectory.jsonl'),('agent_acp',prefix+'/agent/acp_trajectory.jsonl')):
        require(relative in audit['source_files_sha256'],'unaudited SSE ACP')
        data[key]=[object_json(line) for line in (run/relative).read_bytes().splitlines()]
    epoch=sse_epoch_evidence(method,audit,data)
    termination={'kind':'end_turn','execution_epoch_evidence':epoch}
    if method['termination_reason']=='max_iterations':
        termination=normal_max_evidence(method,audit,data)
    candidate=derive(exchanges,native_row,[sha(x) for x in lines])
    if method['termination_reason'] == 'max_iterations':
        tail = candidate['pairs'][-1]['completion'][0].get('tool_calls') or []
        require(tail and all(c['function']['name'] != 'finish' for c in tail), 'unsupported max tail; do not invent a finish')
        completed = {e.get('tool_call_id') for e in data['acp'] if e.get('type') == 'tool_call' and e.get('status') == 'completed'}
        require(all(c['id'] in completed for c in tail), 'max terminal tool observation missing')
        require(candidate['episode_context_prefix_ready'] is False and candidate['episode'] is None, 'max flat episode unsupported')
        require(sha((run/'EXECUTION_PLAN.json').read_bytes()) == termination['execution_plan_sha256'], 'archived max plan changed during derivation')
    after={str(p.relative_to(run)): sha(p.read_bytes()) for p in run.rglob('*') if p.is_file()}
    require(before == after, 'source changed during derivation')
    manifest={'schema':'private-full-context-training-evidence-candidate-v6', 'adopted':False, 'publication_allowed':False, 'model_calls':0, 'network_calls':0, 'training_runs':0,
              'rollout_id':method['rollout_id'], 'experiment_count':1, 'exchange_view_count':len(exchanges),
              'native_trial_reward':native_row['reward'], 'native_score':native_row['score'], 'native_correct_items':audit['native_correct_items'], 'native_total_items':audit['native_total_items'],
              'execution_epoch_evidence':epoch,
              'supported_run_scope':f'Only this independently execution-audited source_run={run.relative_to(ROOT)}, rollout_id={method["rollout_id"]}: completed non-truncated {method["termination_reason"]}; only the exact archived fixed-AIHUBMIX-SSE epoch and independent normal60-parent evidence are supported',
              'source_termination_evidence':termination,
              'context_fidelity_plane':'official native logged artifact after serializer redaction; not unredacted historical wire bytes',
              'logged_request_output_caps':[{'exchange_index':i,
                  'present_fields':{k:deepcopy(e['request']['body'][k]) for k in ('max_tokens','max_completion_tokens','max_output_tokens') if k in e['request']['body']},
                  'evidence_plane':'audited official callback request; absent fields do not prove wire omission',
                  'diagnostic_cap_inferred':False} for i,e in enumerate(exchanges)],
              'source_method_termination_reason':method['termination_reason'],
              'current_run_context_independent_review':'not performed by converter; separate per-run context review and root adoption required',
              'unsupported_outcome_policy':'Only end_turn and the explicitly guarded normal60-parent Flink max signature are supported. Other budget/timeout/error/partial outcomes are preserved, never invalidated or rerun for this converter; they need separate real independent evidence and review.',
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
