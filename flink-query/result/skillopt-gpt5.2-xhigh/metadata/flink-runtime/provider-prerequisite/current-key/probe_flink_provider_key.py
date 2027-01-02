"""One current-key liveness call on the approved GPT5.2 Azure route.

Default: zero network, writes or key reads. Explicit execution is diagnostic,
not a formal trial, and never changes provider/source/plan/approval records.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import time
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
BATCH = ROOT / 'experiments/gpt52-generalization-xhigh-20261219'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run-approved', action='store_true')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if not args.run_approved:
        print(json.dumps({'dry_run': True, 'model_calls': 0, 'writes': 0, 'key_reads': 0}))
        return
    assert args.output is not None
    output = args.output.absolute()
    assert output.parent == BATCH / 'provider_probes' and not output.exists()
    for node in (output, *output.parents):
        assert not node.is_symlink()
    sha = lambda path: hashlib.sha256(Path(path).read_bytes()).hexdigest()
    planfile = BATCH / 'plan.json'
    assert sha(planfile) == 'c1418f9aabb6e97205a4bf16f813f215161633aa4dfd5f3b04dd848a44f90640'
    plan = json.loads(planfile.read_bytes())
    runtimefile = ROOT / '.local/tatu-network/runtime.json'
    assert sha(runtimefile) == plan['network_environment']['runtime_sha256']
    runtime = json.loads(runtimefile.read_bytes())
    proxy = runtime['proxy_url']
    parsed = urlsplit(proxy)
    assert parsed.hostname == '127.0.0.1' and parsed.scheme == 'http' and parsed.port
    assert not parsed.username and not parsed.password
    assert runtime['target_tls_verification_enabled'] is True
    config = {}
    for line in (ROOT / '.env').read_text().splitlines():
        if '=' in line and not line.lstrip().startswith('#'):
            key, value = line.split('=', 1)
            config[key.strip()] = value.strip().strip('"').strip("'")
    key = config.get('TATU_API_KEY', '')
    assert key and config.get('TATU_BASE_URL', '').rstrip('/') == 'https://maas.tatucloud.com'
    from scripts.gpt52_azure_route_candidate import BASE_URL, validate_azure_request_body
    body = {'model': 'gpt-5.2', 'messages': [{'role': 'user', 'content': 'Reply with exactly OK and nothing else.'}],
            'reasoning_effort': 'xhigh', 'max_completion_tokens': 32768, 'stream': False}
    validate_azure_request_body(body)
    output.mkdir(parents=True, mode=0o700)

    def save(name, value):
        fd = os.open(output / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w') as stream:
            json.dump(value, stream, indent=2)
            stream.write('\n')

    save('REQUEST.json', body)
    report = {'schema': 'current-key-Flink-preflight-diagnostic-v1', 'passed': False, 'formal_trial': False,
              'code_sha256': sha(Path(__file__)), 'plan_sha256': sha(planfile),
              'api_key_sha256': hashlib.sha256(key.encode()).hexdigest(),
              'base_url': BASE_URL, 'requested_model': body['model'], 'reasoning_effort': 'xhigh',
              'TLS_verified': True, 'redirects_followed': False, 'automatic_retries': 0,
              'formal_configuration_changed': False, 'requests_attempted': 0,
              'started_at': datetime.now(timezone.utc).isoformat()}
    began = time.monotonic()
    try:
        import httpx
        with httpx.Client(proxy=proxy, verify=True, trust_env=False, follow_redirects=False, timeout=3600) as client:
            report['requests_attempted'] = 1
            response = client.post(BASE_URL + '/chat/completions', json=body,
                                   headers={'Authorization': 'Bearer ' + key, 'Connection': 'close'})
        report['HTTP_status'] = response.status_code
        report['response_bytes_sha256'] = hashlib.sha256(response.content).hexdigest()
        descriptor = os.open(output / 'RESPONSE_LOCAL_ONLY.bin', os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(response.content)
        save('RESPONSE_LOCAL_ONLY.json', response.json())
        assert response.status_code == 200
        result = response.json()
        choice = result['choices'][0]
        content = choice['message']['content']
        usage = result['usage']
        assert isinstance(content, str) and content.strip() == 'OK' and choice['finish_reason'] == 'stop'
        assert result['model'] in ('gpt-5.2', 'gpt-5.2-2025-12-11')
        assert type(usage['total_tokens']) is int and usage['total_tokens'] > 0
        report.update(passed=True, actual_model=result['model'], content=content,
                      finish_reason=choice['finish_reason'], usage=usage)
    except Exception as error:
        report['error_type'] = type(error).__name__
    finally:
        report.update(elapsed_seconds=time.monotonic() - began, ended_at=datetime.now(timezone.utc).isoformat())
        save('REPORT.json', report)
    print(json.dumps({'passed': report['passed'], 'HTTP_status': report.get('HTTP_status'),
                      'requests_attempted': report['requests_attempted'], 'formal_trial': False}))
    if not report['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    import sys
    sys.path.insert(0, str(ROOT))
    main()
