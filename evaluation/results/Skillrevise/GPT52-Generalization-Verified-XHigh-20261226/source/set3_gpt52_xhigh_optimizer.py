"""Local set3 optimizer transport shim; do not edit the pinned method snapshot."""
from dataclasses import replace
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
PINNED_CODE = ROOT / 'runs/generalization-gpt52-20261124-r2/code'
sys.path.insert(0, str(PINNED_CODE if PINNED_CODE.is_dir() else ROOT))
from skillrevise.llm import command

# xhigh can exhaust the full budget with hidden reasoning tokens before
# emitting JSON or revised Skill markdown. Retry only a length-capped reply.
RETRY_OUTPUT_CAP = 65536


def install():
    load_config = command.load_config
    post_json = command._post_json
    effort_key = 'SKILL_REVISE_REVISION_LLM_EFFORT'

    def load(env):
        if command.get_env(env, effort_key) != 'xhigh':
            raise command.LLMCommandError('Set3 optimizer requires explicit xhigh')
        clean = dict(env)
        # Let the original config loader validate every other option.
        clean[effort_key] = ''
        config = load_config(clean)
        if (config.provider, config.model) != ('openai', 'gpt-5.2'):
            raise command.LLMCommandError('Set3 xhigh optimizer requires openai/gpt-5.2')
        return replace(config, effort='xhigh')

    def send(url, headers, payload, timeout_seconds):
        try:
            return post_json(url, headers, payload, timeout_seconds)
        except TimeoutError as exc:
            # The original wrapper only catches URLError. A socket read timeout
            # can be raised directly; classify it for the existing bounded retry.
            raise command.LLMCommandError('Set3 GPT-5.2 HTTP request timeout') from exc

    def post(url, headers, payload, timeout_seconds):
        # The pinned command uses the Claude-style "effort" field.
        # GPT-5.2 uses OpenAI's "reasoning_effort" field, as verified by the probe.
        if (payload.get('model') != 'gpt-5.2' or payload.get('effort') != 'xhigh'
                or not url.rstrip('/').endswith('/chat/completions')):
            raise command.LLMCommandError('Set3 optimizer request did not match the xhigh GPT-5.2 route')
        wire = dict(payload)
        wire.pop('effort')
        wire['reasoning_effort'] = 'xhigh'
        # Use the original HTTP helper so it saves the final wire payload and response.
        reply = send(url, headers, wire, timeout_seconds)
        choices = reply.get('choices') or []
        if choices and choices[0].get('finish_reason') == 'length':
            limit_key = 'max_completion_tokens'
            if not isinstance(wire.get(limit_key), int) or wire[limit_key] >= RETRY_OUTPUT_CAP:
                raise command.LLMCommandError('Set3 xhigh completion hit the output cap')
            # A fresh, bounded retry, never reuse a truncated answer.
            retry = {**wire, limit_key: RETRY_OUTPUT_CAP}
            reply = send(url, headers, retry, timeout_seconds)
            choices = reply.get('choices') or []
            if choices and choices[0].get('finish_reason') == 'length':
                raise command.LLMCommandError('Set3 xhigh completion hit the retry output cap')
        return reply

    command.load_config = load
    command._post_json = post


def self_test():
    captured = []
    def fake_post(url, headers, payload, timeout_seconds):
        captured.append((url, payload))
        if len(captured) == 1:
            raise TimeoutError('mock socket timeout')
        if len(captured) == 2:
            return {'choices': [{'finish_reason': 'length', 'message': {'content': ''}}]}
        return {'choices': [{'message': {'content': 'OK'}}]}
    command._post_json = fake_post
    install()
    env = {'SKILL_REVISE_REVISION_LLM_PROVIDER': 'openai',
           'SKILL_REVISE_REVISION_LLM_MODEL': 'gpt-5.2',
           'SKILL_REVISE_REVISION_LLM_BASE_URL': 'https://example.invalid/v1',
           'SKILL_REVISE_REVISION_LLM_API_KEY': 'offline-test-key',
           'SKILL_REVISE_REVISION_LLM_MAX_TOKENS': '32768',
           'SKILL_REVISE_REVISION_LLM_HTTP_RETRY_ATTEMPTS': '2',
           'SKILL_REVISE_REVISION_LLM_HTTP_RETRY_BASE_DELAY_SECONDS': '0',
           'SKILL_REVISE_REVISION_LLM_EFFORT': 'xhigh'}
    assert command.complete_prompt('offline test', env) == 'OK'
    assert len(captured) == 3
    url, wire = captured[0]
    assert url.endswith('/chat/completions')
    assert wire['reasoning_effort'] == 'xhigh' and 'effort' not in wire
    assert wire['max_completion_tokens'] == 32768
    assert captured[1][1]['max_completion_tokens'] == 32768
    assert captured[2][1]['max_completion_tokens'] == RETRY_OUTPUT_CAP
    assert captured[2][1]['reasoning_effort'] == 'xhigh'
    for incorrect in ({'SKILL_REVISE_REVISION_LLM_EFFORT': 'high'},
                      {'SKILL_REVISE_REVISION_LLM_MODEL': 'another-model'}):
        try:
            command.complete_prompt('reject invalid config', {**env, **incorrect})
        except command.LLMCommandError:
            pass
        else:
            raise AssertionError('Unexpected configuration accepted')
    assert len(captured) == 3
    print('PASS: GPT-5.2 xhigh wire payload, timeout and bounded length retry, and fail-closed configuration tests')


if __name__ == '__main__':
    if sys.argv[1:] == ['--self-test']:
        self_test()
    else:
        install()
        command.main()
